# backend/tests

The suite covers the trimmed FastCloud backend only: system auth/user/role/menu/dept/position/log,
monitor health, common file, SQLite database and the SQLite-backed session/auth-state stores.

## Running

From `backend/`:

```bash
.venv/bin/python -m pytest -q
```

The whole suite is expected to finish in a couple of seconds and needs **no external services or network**.

## Isolation

`tests/conftest.py`:

- points `DATABASE_NAME` at a throw-away SQLite file in the system temp directory (never `data/fastcloud.db`)
  and sets `CAPTCHA_ENABLE=false`, a deterministic `SECRET_KEY` and `LOGGER_LEVEL=WARNING`
  **before** `app.config.setting` is imported;
- uses the real application lifespan, which creates the tables, imports the seed data and clears expired
  authentication state. Sessions and verification state are stored directly in SQLite;
- pins the seeded `admin` / `super` passwords to `admin123` after the seed import so API tests can log in.

Shared fixtures:

| Fixture | Scope | Purpose |
| --- | --- | --- |
| `test_client` | function | `TestClient` for the shared app (state is per session) |
| `auth_headers` | session | bearer token for the seeded `admin` user |

## Layout

Tests mirror `app/`: `core/`, `system/<feature>/`, `monitor/health/`, `common/file/`, `scripts/`,
`utils/`, plus a few cross-cutting files at the root (`test_main.py`, `test_app_lifespan_unit.py`).

There are intentionally no PostgreSQL / Redis / AI / generator / task / notice / dict / params /
version / monitor-online tests: those domains and services were removed from this backend.
The application is SQLite-only, keeps required auth state in SQLite, and has no cache layer or
external cache service.
