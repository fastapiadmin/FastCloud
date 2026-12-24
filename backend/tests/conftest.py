"""Shared fixtures for the trimmed FastCloud test suite.

The application is SQLite-only and stores sessions/auth state in the same
database, so tests never need any external service: the database is a
throw-away SQLite file under the system temp directory.
"""

from __future__ import annotations

import os
import sys
import tempfile
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent))

# ============================================================
# Test environment — must be configured BEFORE importing app.config.setting
# ============================================================

_TEST_DB_DIR = tempfile.mkdtemp(prefix="fastcloud-tests-")
_TEST_DB_PATH = str(Path(_TEST_DB_DIR) / "fastcloud_test.db")

os.environ["ENVIRONMENT"] = "dev"
os.environ["DATABASE_NAME"] = _TEST_DB_PATH
os.environ["SECRET_KEY"] = "unit-test-secret-key-not-a-real-secret"
os.environ["CAPTCHA_ENABLE"] = "false"
os.environ["LOGGER_LEVEL"] = "WARNING"

import pytest
from fastapi.testclient import TestClient

from app.config.setting import get_settings, settings

# pydantic-settings reads env vars with priority over `.env.dev`; set the
# attributes explicitly as well so cached/constructed Settings objects agree.
settings.DATABASE_NAME = _TEST_DB_PATH
settings.CAPTCHA_ENABLE = False
settings.LOGGER_LEVEL = "WARNING"
get_settings.cache_clear()

from app import create_app  # noqa: E402

_app = create_app()
_real_lifespan = _app.router.lifespan_context


@asynccontextmanager
async def _test_lifespan(app) -> AsyncGenerator[Any, None]:
    """Run the real lifespan, then pin the seed admin/super passwords to admin123."""
    from sqlalchemy import update

    from app.core.database import async_db_session
    from app.modules.system.user.model import UserModel
    from app.utils.password_util import PwdUtil

    async with _real_lifespan(app) as state:
        async with async_db_session() as db:
            await db.execute(update(UserModel).where(UserModel.username.in_(("admin", "super"))).values(password=PwdUtil.hash_password("admin123")))
            await db.commit()
        yield state


_app.router.lifespan_context = _test_lifespan


# ============================================================
# Fixtures
# ============================================================


@pytest.fixture(scope="session")
def _api_client() -> Generator[TestClient, Any, None]:
    """Session-scoped TestClient backed by a temp SQLite file."""
    with TestClient(_app) as client:
        yield client


@pytest.fixture
def test_client(_api_client: TestClient) -> TestClient:
    """Per-test handle to the shared app client (state is per-session)."""
    return _api_client


@pytest.fixture(scope="session")
def auth_headers(_api_client: TestClient) -> dict[str, str]:
    """Session-scoped admin bearer token (captcha disabled in tests)."""
    resp = _api_client.post(
        "/api/v1/system/auth/login",
        data={"username": "admin", "password": "admin123"},
    )
    assert resp.status_code == 200, f"admin login failed: {resp.text}"
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ============================================================
# Helpers
# ============================================================


def assert_route(
    test_client: TestClient,
    method: str,
    path: str,
    *,
    expected_status: int | None = None,
    auth: dict[str, str] | None = None,
    **kwargs,
) -> None:
    """Assert that a route exists (does not return 404) and optionally has a status."""
    headers: dict[str, str] = {}
    if auth:
        headers.update(auth)
    if "headers" in kwargs:
        headers.update(kwargs.pop("headers"))
    if headers:
        kwargs["headers"] = headers

    response = test_client.request(method, path, **kwargs)
    if expected_status is not None:
        assert response.status_code == expected_status, f"{method} {path}: {response.status_code} != {expected_status}"
    else:
        assert response.status_code != 404, f"{method} {path} returned 404 (route not registered)"
