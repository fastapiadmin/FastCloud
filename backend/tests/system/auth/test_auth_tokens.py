"""登录 token 创建/刷新/退出生命周期（会话存储以 fake 替代）。"""

from __future__ import annotations

import dataclasses
import hashlib
import time
from types import SimpleNamespace

import pytest

from app.core.exceptions import CustomException
from app.modules.system.auth.service import LoginService
from app.modules.system.auth.session_store import SessionRecord


class SessionStoreStub:
    def __init__(self) -> None:
        self.rows: dict[str, SessionRecord] = {}
        self.revoked_users: list[int] = []

    def add_record(
        self,
        session_id: str = "s1",
        *,
        user_id: int = 1,
        refresh: str = "",
        previous: str = "",
        rotated_at: int | None = None,
        created_at: int | None = None,
    ) -> SessionRecord:
        now = int(time.time())
        record = SessionRecord(
            session_id=session_id,
            user_id=user_id,
            password_fingerprint=hashlib.sha256(b"hashed").hexdigest(),
            refresh_token_hash=LoginService._refresh_fingerprint(refresh) if refresh else "",
            previous_refresh_token_hash=previous,
            rotated_at=now if rotated_at is None else rotated_at,
            created_at=now if created_at is None else created_at,
            expires_at=now + 3600,
        )
        self.rows[session_id] = record
        return record

    async def create(self, *, session_id, user_id, password_fingerprint, refresh_token_hash, ttl_seconds):
        now = int(time.time())
        self.rows[session_id] = SessionRecord(
            session_id=session_id,
            user_id=user_id,
            password_fingerprint=password_fingerprint,
            refresh_token_hash=refresh_token_hash,
            previous_refresh_token_hash="",
            rotated_at=now,
            created_at=now,
            expires_at=now + ttl_seconds,
        )

    async def get(self, session_id):
        return self.rows.get(session_id)

    async def revoke(self, session_id):
        return self.rows.pop(session_id, None) is not None

    async def revoke_user_sessions(self, user_id):
        removed = [key for key, row in self.rows.items() if row.user_id == user_id]
        for key in removed:
            self.rows.pop(key)
        self.revoked_users.append(user_id)
        return len(removed)

    async def extend(self, session_id, ttl_seconds):
        self.rows[session_id] = dataclasses.replace(self.rows[session_id], expires_at=int(time.time()) + ttl_seconds)

    async def rotate_refresh(self, *, session_id, refresh_token_hash, previous_refresh_token_hash, rotated_at, ttl_seconds):
        self.rows[session_id] = dataclasses.replace(
            self.rows[session_id],
            refresh_token_hash=refresh_token_hash,
            previous_refresh_token_hash=previous_refresh_token_hash,
            rotated_at=rotated_at,
            expires_at=int(time.time()) + ttl_seconds,
        )


def _user():
    return SimpleNamespace(
        id=1,
        username="u",
        name="U",
        password="hashed",
        avatar=None,
        is_superuser=False,
        status=0,
        dept_id=None,
        mobile=None,
        email=None,
        gender=0,
        last_login=None,
        roles=[],
    )


def _patch_token(monkeypatch, user_override=None):
    import app.modules.system.auth.service as mod

    stub = SessionStoreStub()
    for name in ("create", "get", "revoke", "revoke_user_sessions", "extend", "rotate_refresh"):
        monkeypatch.setattr(mod.SessionStore, name, getattr(stub, name))
    monkeypatch.setattr(mod, "create_access_token", lambda payload: "tok-" + ("refresh" if payload.is_refresh else "access"))
    monkeypatch.setattr(mod, "get_client_ip", lambda request: "1.1.1.1")
    _UserCRUD.user_override = user_override
    monkeypatch.setattr(mod, "UserCRUD", _UserCRUD)

    async def _loc(ip):
        return "BJ"

    monkeypatch.setattr(mod.IpLocalUtil, "resolve_location", staticmethod(_loc))
    return stub


class _UserCRUD:
    user_override = None

    def __init__(self, *args):
        pass

    async def get(self, **kwargs):
        override = _UserCRUD.user_override
        return override if override is not None else _user()


async def test_create_token(monkeypatch: pytest.MonkeyPatch) -> None:
    stub = _patch_token(monkeypatch)
    req = SimpleNamespace(headers={"user-agent": "ua"}, client=SimpleNamespace(host="1.1.1.1"))
    out = await LoginService.create_token(req, _user(), "pc")
    assert out.access_token == "tok-access" and out.refresh_token == "tok-refresh"
    assert len(stub.rows) == 1
    stored = next(iter(stub.rows.values()))
    assert stored.refresh_token_hash == LoginService._refresh_fingerprint(out.refresh_token)
    assert stored.refresh_token_hash != out.refresh_token
    assert len(stored.refresh_token_hash) == 64
    assert stored.password_fingerprint == hashlib.sha256(b"hashed").hexdigest()


async def test_refresh_success_and_replay(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.modules.system.auth.service as mod

    stub = _patch_token(monkeypatch)
    stub.add_record("s1", refresh="old-refresh")
    monkeypatch.setattr(mod, "decode_access_token", lambda token: SimpleNamespace(is_refresh=True, sub="s1"))

    out = await LoginService.refresh_token(None, "old-refresh")
    assert out.access_token == "tok-access"
    rotated = stub.rows["s1"]
    assert rotated.refresh_token_hash == LoginService._refresh_fingerprint(out.refresh_token)
    assert rotated.previous_refresh_token_hash == LoginService._refresh_fingerprint("old-refresh")

    # 未知旧令牌且非宽限期内：判定重放，撤销会话
    with pytest.raises(CustomException, match="失效"):
        await LoginService.refresh_token(None, "unknown-refresh")
    assert "s1" not in stub.rows


async def test_refresh_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.modules.system.auth.service as mod

    stub = _patch_token(monkeypatch)
    monkeypatch.setattr(mod, "decode_access_token", lambda token: SimpleNamespace(is_refresh=False, sub="s"))
    with pytest.raises(CustomException, match="刷新令牌"):
        await LoginService.refresh_token(None, "x")
    stub.add_record("s1", refresh="x")
    monkeypatch.setattr(mod, "decode_access_token", lambda token: SimpleNamespace(is_refresh=True, sub="s1"))

    class MissingUserCRUD:
        def __init__(self, *args):
            pass

        async def get(self, **kwargs):
            return None

    monkeypatch.setattr(mod, "UserCRUD", MissingUserCRUD)
    with pytest.raises(CustomException, match="用户不存在"):
        await LoginService.refresh_token(None, "x")


async def test_logout(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.modules.system.auth.service as mod

    stub = _patch_token(monkeypatch)
    stub.add_record("s1")
    monkeypatch.setattr(mod, "decode_access_token", lambda token: SimpleNamespace(sub="s1"))
    assert await LoginService.logout("x") is True
    assert "s1" not in stub.rows
    monkeypatch.setattr(mod, "decode_access_token", lambda token: SimpleNamespace(sub=None))
    with pytest.raises(CustomException):
        await LoginService.logout("x")


async def test_refresh_family_grace_and_replay(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.modules.system.auth.service as mod

    stub = _patch_token(monkeypatch)
    current = LoginService._refresh_fingerprint("new-refresh")
    previous = LoginService._refresh_fingerprint("old-refresh")
    stub.add_record("s1", refresh="new-refresh", previous=previous, rotated_at=int(time.time()))
    monkeypatch.setattr(mod, "decode_access_token", lambda token: SimpleNamespace(is_refresh=True, sub="s1"))

    # previous 在宽限期内：并发标签页重试允许，不撤销会话
    out = await LoginService.refresh_token(None, "old-refresh")
    assert out.access_token == "tok-access"
    state = stub.rows["s1"]
    assert state.previous_refresh_token_hash == current

    # 超过宽限期：旧 previous 视为重放，撤销会话
    state.previous_refresh_token_hash = previous
    state.rotated_at = int(time.time()) - mod.settings.REFRESH_TOKEN_REUSE_GRACE_SECONDS - 1
    with pytest.raises(CustomException, match="失效"):
        await LoginService.refresh_token(None, "old-refresh")
    assert "s1" not in stub.rows


async def test_revoke_user_sessions(monkeypatch: pytest.MonkeyPatch) -> None:
    stub = _patch_token(monkeypatch)
    stub.add_record("old-1", user_id=1)
    stub.add_record("old-2", user_id=1)
    stub.add_record("keep", user_id=2)
    await LoginService._revoke_user_sessions(1)
    assert set(stub.rows) == {"keep"}
    assert stub.revoked_users == [1]


def test_single_session_policy_bypasses_demo(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.modules.system.auth.service as mod

    monkeypatch.setattr(mod.settings, "MAX_SESSIONS_PER_USER", 1)
    monkeypatch.setattr(mod.settings, "SINGLE_SESSION_BYPASS_DEMO", True)
    assert mod.LoginService.single_session_enforced(demo_enabled=True) is False
    assert mod.LoginService.single_session_enforced(demo_enabled=False) is True
    monkeypatch.setattr(mod.settings, "SINGLE_SESSION_BYPASS_DEMO", False)
    assert mod.LoginService.single_session_enforced(demo_enabled=True) is True
