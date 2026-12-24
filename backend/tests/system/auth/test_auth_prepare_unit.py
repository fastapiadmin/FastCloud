"""登录前用户可用性准备。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.core.exceptions import CustomException
from app.modules.system.auth.service import LoginService


async def test_prepare_disabled() -> None:
    with pytest.raises(CustomException, match="停用"):
        await LoginService.prepare_user_for_login(db=object(), user=SimpleNamespace(status=1, id=1))


async def test_prepare_missing_after_refresh(monkeypatch) -> None:
    import app.modules.system.auth.service as mod

    class C:
        def __init__(self, *a):
            pass

        async def get(self, **k):
            return None

    monkeypatch.setattr(mod, "UserCRUD", C)
    with pytest.raises(CustomException, match="不存在"):
        await LoginService.prepare_user_for_login(db=object(), user=SimpleNamespace(status=0, id=1))


async def test_write_login_log_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.modules.system.auth.service as mod

    class C:
        def __init__(self, *a):
            pass

        async def create(self, **k):
            raise RuntimeError("x")

    monkeypatch.setattr(mod, "LoginLogCRUD", C)
    assert await mod._write_login_log(username="u", status=1, login_ip="1", login_location="x", request_os="o", request_browser="b", msg="m") is None


async def test_captcha_missing_and_bad(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.modules.system.auth.service as mod

    monkeypatch.setattr(mod.settings, "CAPTCHA_ENABLE", True)
    form = SimpleNamespace(captcha_key=None, login_type=1, username="user_1")
    with pytest.raises(CustomException):
        await mod.LoginService.authenticate_user(SimpleNamespace(headers={}, client=None, method="POST", url=SimpleNamespace(path="/")), form, None)
    form2 = SimpleNamespace(captcha_key="k", login_type=1, username="user_1")

    class Cap:
        @staticmethod
        async def check_captcha(**k):
            raise CustomException(msg="bad")

    monkeypatch.setattr(mod, "CaptchaService", Cap)
    from unittest.mock import AsyncMock

    monkeypatch.setattr(mod.LoginService, "_check_login_rate_limit", AsyncMock())
    monkeypatch.setattr(mod.IpLocalUtil, "resolve_location", AsyncMock(return_value="x"))
    with pytest.raises(CustomException):
        await mod.LoginService.authenticate_user(SimpleNamespace(headers={}, client=None, method="POST", url=SimpleNamespace(path="/")), form2, None)


def test_login_service_init() -> None:
    from app.modules.system.auth.service import LoginService

    obj = LoginService(object(), object())
    assert obj.auth is not None and obj.db is not None


async def test_prepare_user_none(monkeypatch) -> None:
    import app.modules.system.auth.service as mod

    class C:
        def __init__(self, *a):
            pass

        async def get(self, **k):
            return None

    monkeypatch.setattr(mod, "UserCRUD", C)
    with pytest.raises(CustomException):
        await mod.LoginService.prepare_user_for_login(None, SimpleNamespace(status=0, id=1))


async def test_refresh_token_edges(monkeypatch) -> None:
    import app.modules.system.auth.service as mod

    payload = SimpleNamespace(is_refresh=True, sub="s")
    monkeypatch.setattr(mod, "decode_access_token", lambda *a, **k: payload)

    class U:
        def __init__(self, *a):
            pass

        async def get(self, **k):
            return None

    async def get_missing(session_id: str):
        return None

    monkeypatch.setattr(mod.SessionStore, "get", staticmethod(get_missing))
    with pytest.raises(CustomException):
        await mod.LoginService.refresh_token(None, "refresh")

    from app.modules.system.auth.session_store import SessionRecord

    now = int(__import__("time").time())
    record = SessionRecord(
        session_id="s",
        user_id=1,
        password_fingerprint="",
        refresh_token_hash=mod.LoginService._refresh_fingerprint("refresh"),
        previous_refresh_token_hash="",
        rotated_at=now,
        created_at=now,
        expires_at=now + 3600,
    )

    async def get_record(session_id: str):
        return record

    monkeypatch.setattr(mod.SessionStore, "get", staticmethod(get_record))
    monkeypatch.setattr(mod, "UserCRUD", U)
    with pytest.raises(CustomException):
        await mod.LoginService.refresh_token(None, "refresh")


async def test_prepare_refresh_none(monkeypatch) -> None:
    import app.modules.system.auth.service as mod

    class C:
        def __init__(self, *a):
            pass

        async def get(self, **k):
            return None

    monkeypatch.setattr(mod, "UserCRUD", C)
    with pytest.raises(CustomException):
        await mod.LoginService.prepare_user_for_login(None, SimpleNamespace(status=0, id=1))


async def test_captcha_states(monkeypatch) -> None:
    import app.modules.system.auth.service as mod

    class Cap(mod.CaptchaService):
        PENDING = 0
        VERIFIED = 1

        @staticmethod
        async def _read_state(captcha_key: str):
            return {"status": 9, "target_x": 0, "issued_at": 0, "fingerprint": "f"}

    monkeypatch.setattr(mod, "CaptchaService", Cap)
    with pytest.raises(CustomException):
        await mod.CaptchaService.slider_complete(request=None, captcha_key="k", position=0)

    class Cap2(Cap):
        @staticmethod
        async def _read_state(captcha_key: str):
            return {"status": 0, "target_x": 0, "issued_at": 0, "fingerprint": "f"}

        @staticmethod
        def _matches(state, request):
            return False

    monkeypatch.setattr(mod, "CaptchaService", Cap2)
    with pytest.raises(CustomException):
        await Cap2.slider_complete(request=None, captcha_key="k", position=0)


async def test_prepare_reloads_roles(monkeypatch) -> None:
    """登录前必须预加载 roles.menus，避免 AsyncSession 懒加载 MissingGreenlet。"""
    from types import SimpleNamespace

    import app.modules.system.auth.service as mod

    captured: dict = {}

    class C:
        def __init__(self, *args):
            pass

        async def get(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(id=1, status=0, last_login=None)

    class DB:
        async def flush(self):
            return None

        async def commit(self):
            return None

    monkeypatch.setattr(mod, "UserCRUD", C)
    user = await mod.LoginService.prepare_user_for_login(db=DB(), user=SimpleNamespace(status=0, id=1))
    assert user.id == 1
    assert captured.get("preload") == ["roles", "roles.menus"]


async def test_prepare_commits_on_sqlite(monkeypatch) -> None:
    """SQLite 下必须提交短事务，避免登录日志独立事务等满写锁超时。"""
    from types import SimpleNamespace

    import app.modules.system.auth.service as mod

    committed = {"value": False}

    class C:
        def __init__(self, *args):
            pass

        async def get(self, **kwargs):
            return SimpleNamespace(id=1, status=0, last_login=None)

    class DB:
        async def flush(self):
            return None

        async def commit(self):
            committed["value"] = True

    monkeypatch.setattr(mod, "UserCRUD", C)
    await mod.LoginService.prepare_user_for_login(db=DB(), user=SimpleNamespace(status=0, id=1))
    assert committed["value"] is True
