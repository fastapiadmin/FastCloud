"""健康检查服务：仅探测 SQLite 连通性。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.modules.monitor.health.service import HealthService


class Ctx:
    def __init__(self, fail=False):
        self.fail = fail

    async def __aenter__(self):
        if self.fail:
            raise RuntimeError()
        return SimpleNamespace(execute=self.execute)

    async def execute(self, stmt):
        return 1

    async def __aexit__(self, *a):
        return False


async def test_check_database(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.modules.monitor.health.service as mod

    monkeypatch.setattr(mod, "async_db_session", lambda: Ctx())
    assert await HealthService.check_database() == 1
    monkeypatch.setattr(mod, "async_db_session", lambda: Ctx(fail=True))
    assert await HealthService.check_database() == 0


async def test_collect(monkeypatch: pytest.MonkeyPatch) -> None:
    async def db():
        return 1

    monkeypatch.setattr(HealthService, "check_database", db)
    out = await HealthService.collect()
    assert out.db_status == 1
    assert out.environment in {"dev", "prod", "test"}
