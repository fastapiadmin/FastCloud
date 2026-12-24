"""应用 lifespan 启停：校验真实启动顺序（数据库与外部依赖以 fake 替代）。"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import app as app_module
from app import lifespan


async def test_lifespan_start_stop(monkeypatch) -> None:
    calls: list[str] = []

    async def init_db(_self) -> None:
        calls.append("init")

    async def cleanup_expired() -> int:
        calls.append("cleanup")
        return 0

    dispose = AsyncMock()
    monkeypatch.setattr("app.scripts.initialize.InitializeData.init_db", init_db)
    monkeypatch.setattr("app.core.security.validate_jwt_configuration", lambda: calls.append("validate"))
    monkeypatch.setattr("app.modules.system.auth.state_store.AuthStateStore.cleanup_expired", cleanup_expired)
    monkeypatch.setattr("app.core.database.async_engine", SimpleNamespace(dispose=dispose))
    monkeypatch.setattr(app_module, "console_start", lambda **kwargs: calls.append("start"))
    monkeypatch.setattr(app_module, "console_end", lambda **kwargs: calls.append("end"))

    async with lifespan(SimpleNamespace()):
        assert calls == ["validate", "init", "cleanup", "start"]

    assert dispose.await_count == 1
    assert calls[-1] == "end"
