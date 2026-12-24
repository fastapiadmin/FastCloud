"""相关性 ID 中间件。"""

from __future__ import annotations

from types import SimpleNamespace

from fastapi import Response

import app.core.middlewares as M


class Req:
    def __init__(self, path="/api/x", method="POST", ip="1.2.3.4", cache=None):
        self.url = SimpleNamespace(path=path)
        self.method = method
        self.headers = {"user-agent": "pytest"}
        self.client = SimpleNamespace(host=ip)
        self.app = SimpleNamespace(state=SimpleNamespace(cache=cache))


async def _next(req):
    return Response(status_code=200)


async def test_correlation_id() -> None:
    mw = M.CorrelationIdMiddleware(app=lambda *a: None)
    resp = await mw.dispatch(Req(), _next)
    assert resp.headers.get("X-Correlation-ID")
