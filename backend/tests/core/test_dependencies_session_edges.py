"""认证依赖：SQLite 会话滑动续期、撤销与用户状态校验。"""

from __future__ import annotations

import hashlib
import time
from types import SimpleNamespace

import pytest

import app.core.dependencies as D
from app.core.exceptions import CustomException
from app.modules.system.auth.session_store import SessionRecord


class _Scalars:
    def __init__(self, user):
        self.user = user

    def first(self):
        return self.user


class _Result:
    def __init__(self, user):
        self.user = user

    def scalars(self):
        return _Scalars(self.user)


class _Db:
    def __init__(self, user):
        self.user = user

    async def execute(self, _stmt):
        return _Result(self.user)


class _User:
    def __init__(self, **overrides):
        self.id = 1
        self.username = "u"
        self.name = "U"
        self.dept_id = None
        self.is_superuser = False
        self.status = 0
        self.password = "pw"
        self.roles = []
        for key, value in overrides.items():
            setattr(self, key, value)


def _record(now: int, **overrides) -> SessionRecord:
    values = {
        "session_id": "s",
        "user_id": 1,
        "password_fingerprint": hashlib.sha256(b"pw").hexdigest(),
        "refresh_token_hash": "",
        "previous_refresh_token_hash": "",
        "rotated_at": now,
        "created_at": now,
        "expires_at": now + 3600,
    }
    values.update(overrides)
    return SessionRecord(**values)


def _wire(monkeypatch: pytest.MonkeyPatch, record: SessionRecord | None, user=None):
    calls = {"revoke": [], "extend": []}

    monkeypatch.setattr(
        D,
        "decode_access_token",
        lambda token, verify_exp=True: SimpleNamespace(is_refresh=False, sub="s"),
    )

    async def get(session_id):
        return record

    async def revoke(session_id):
        calls["revoke"].append(session_id)
        return True

    async def extend(session_id, ttl):
        calls["extend"].append((session_id, ttl))

    monkeypatch.setattr(D.SessionStore, "get", staticmethod(get))
    monkeypatch.setattr(D.SessionStore, "revoke", staticmethod(revoke))
    monkeypatch.setattr(D.SessionStore, "extend", staticmethod(extend))
    monkeypatch.setattr(D, "collect_role_permissions", lambda _user: (["system:user:query"], [1, 2]))
    return calls, _Db(_User() if user is None else user)


async def test_websocket_no_token() -> None:
    ws = SimpleNamespace(headers={}, query_params={})
    with pytest.raises(CustomException):
        await D.websocket_authenticate(ws)


async def test_session_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    _calls, db = _wire(monkeypatch, None)
    with pytest.raises(CustomException, match="认证已失效"):
        await D._authenticate("x", db)


async def test_sliding_session_extension(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(D.settings, "TOKEN_SLIDING_EXPIRE", True)
    now = int(time.time())
    record = _record(now, expires_at=now + 1)
    calls, db = _wire(monkeypatch, record)
    auth = await D._authenticate("x", db)
    assert auth.permissions == ["system:user:query"]
    assert auth.menu_ids == [1, 2]
    assert calls["extend"] == [("s", D.settings.REFRESH_TOKEN_EXPIRE_SECONDS)]
    assert calls["revoke"] == []


async def test_sliding_session_absolute_lifetime(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(D.settings, "TOKEN_SLIDING_EXPIRE", True)
    monkeypatch.setattr(D.settings, "SESSION_MAX_LIFETIME_SECONDS", 10)
    now = int(time.time())
    record = _record(now, created_at=now - 100, expires_at=now + 1)
    calls, db = _wire(monkeypatch, record)
    with pytest.raises(CustomException, match="最大存活"):
        await D._authenticate("x", db)
    assert calls["revoke"] == ["s"]
    assert calls["extend"] == []


async def test_disabled_user_revokes_session(monkeypatch: pytest.MonkeyPatch) -> None:
    now = int(time.time())
    calls, db = _wire(monkeypatch, _record(now), _User(status=1))
    with pytest.raises(CustomException, match="停用"):
        await D._authenticate("x", db)
    assert calls["revoke"] == ["s"]


async def test_password_change_revokes_session(monkeypatch: pytest.MonkeyPatch) -> None:
    now = int(time.time())
    calls, db = _wire(monkeypatch, _record(now), _User(password="new-pw"))
    with pytest.raises(CustomException, match="密码已变更"):
        await D._authenticate("x", db)
    assert calls["revoke"] == ["s"]


async def test_deleted_user(monkeypatch: pytest.MonkeyPatch) -> None:
    now = int(time.time())
    _calls, db = _wire(monkeypatch, _record(now), user=None)
    db.user = None
    with pytest.raises(CustomException, match="用户不存在"):
        await D._authenticate("x", db)


async def test_access_jwt_exp_is_always_verified(monkeypatch: pytest.MonkeyPatch) -> None:
    """滑动会话只影响 SQLite 会话 TTL，不能跳过 access JWT exp 校验。"""
    captured = {}

    def decode(token, verify_exp=True):
        captured["verify_exp"] = verify_exp
        return SimpleNamespace(is_refresh=False, sub="s")

    calls, db = _wire(monkeypatch, None)
    monkeypatch.setattr(D, "decode_access_token", decode)
    with pytest.raises(CustomException):
        await D._authenticate("x", db)
    assert captured["verify_exp"] is True
