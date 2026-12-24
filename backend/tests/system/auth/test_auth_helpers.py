"""登录/验证码服务纯函数与状态分支（SQLite 状态存储以 fake 替代）。"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.core.exceptions import CustomException
from app.modules.system.auth.service import CaptchaService, LoginService


def _user(**over):
    data = {
        "id": 1,
        "username": "u",
        "name": "U",
        "password": "hashed",
        "avatar": None,
        "is_superuser": False,
        "status": 0,
        "dept_id": None,
        "mobile": "1",
        "email": None,
        "gender": 0,
        "last_login": None,
        "roles": [],
    }
    data.update(over)
    return SimpleNamespace(**data)


def test_collect_permissions() -> None:
    role_ok = SimpleNamespace(status=0, menus=[SimpleNamespace(id=1, status=0, permission="a"), SimpleNamespace(id=2, status=1, permission="b")])
    role_off = SimpleNamespace(status=1, menus=[SimpleNamespace(id=3, status=0, permission="c")])
    u = _user(roles=[None, role_off, role_ok])
    assert LoginService._collect_permissions(u) == (["a"], [1])
    assert LoginService._collect_permissions(_user(is_superuser=True)) == ([], [])


async def test_login_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.modules.system.auth.service as mod

    calls: list[tuple[str, str, int]] = []
    state = {"count": 1, "fail": False}

    async def increment(namespace: str, key: str, ttl_seconds: int) -> int:
        calls.append((namespace, key, ttl_seconds))
        if state["fail"]:
            raise RuntimeError("db down")
        return state["count"]

    monkeypatch.setattr(mod.AuthStateStore, "increment", staticmethod(increment))
    await LoginService._check_login_rate_limit(None)
    await LoginService._check_login_rate_limit("127.0.0.1")
    await LoginService._check_login_rate_limit("8.8.8.8")
    assert calls and calls[-1][1] == "8.8.8.8"
    state["count"] = 99999
    with pytest.raises(CustomException):
        await LoginService._check_login_rate_limit("8.8.8.8")
    state["fail"] = True
    await LoginService._check_login_rate_limit("8.8.8.8")


def test_build_login_out() -> None:
    token = SimpleNamespace(access_token="a", refresh_token="r", expires_in=1, token_type="bearer")
    u = _user(mobile="138")
    out = LoginService.build_login_out(token, u)
    assert out.access_token == "a"
    assert "mobile" not in out.user_info


async def test_captcha_read_states(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.modules.system.auth.service as mod

    values = [None, b"legacy", '{"status":"pending","fingerprint":"f","issued_at":1,"target_x":2}', "[1]"]

    async def get(namespace: str, key: str):
        assert namespace == "captcha" and key == "k"
        return values.pop(0)

    monkeypatch.setattr(mod.AuthStateStore, "get", staticmethod(get))
    with pytest.raises(CustomException):
        await CaptchaService._read_state("k")
    assert (await CaptchaService._read_state("k"))["status"] == "legacy"
    state = await CaptchaService._read_state("k")
    assert state["fingerprint"] == "f" and state["target_x"] == 2
    assert (await CaptchaService._read_state("k"))["status"] == ""


async def test_captcha_matches_write_check(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.modules.system.auth.service as mod

    stored: dict[tuple[str, str], str] = {}

    async def set_value(namespace: str, key: str, payload: str, ttl_seconds: int) -> None:
        assert ttl_seconds > 0
        stored[namespace, key] = payload

    async def get_value(namespace: str, key: str) -> str | None:
        return stored.get((namespace, key))

    async def delete_value(namespace: str, key: str) -> None:
        stored.pop((namespace, key), None)

    monkeypatch.setattr(mod.AuthStateStore, "set", staticmethod(set_value))
    monkeypatch.setattr(mod.AuthStateStore, "get", staticmethod(get_value))
    monkeypatch.setattr(mod.AuthStateStore, "delete", staticmethod(delete_value))
    monkeypatch.setattr("app.modules.system.auth.service.get_client_fingerprint", lambda request: "other")
    await CaptchaService._write_state("k", "pending", "f", 1, 2)
    assert ("captcha", "k") in stored
    assert json.loads(stored["captcha", "k"])["target_x"] == 2
    assert CaptchaService._matches({"fingerprint": ""}, object()) is True
    assert CaptchaService._matches({"fingerprint": "f"}, object()) is False
    await CaptchaService._write_state("v", "verified", "f", 1)

    # 来源不一致时先消费再拒绝
    with pytest.raises(CustomException):
        await CaptchaService.check_captcha(object(), "v")
    assert ("captcha", "v") not in stored
