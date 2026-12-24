"""FastCloud 应用工厂：从 FastapiAdmin 抽取的精简版应用入口。"""

from collections.abc import AsyncGenerator
from typing import Any

from fastapi import FastAPI
from fastapi.concurrency import asynccontextmanager
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html, get_swagger_ui_oauth2_redirect_html
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from .config import path_conf
from .config.setting import settings
from .core.exceptions import handle_exception
from .core.logger import logger
from .utils.common_util import import_module
from .utils.console import console_end, console_start


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[Any, Any]:
    from app.core.database import async_engine
    from app.core.security import validate_jwt_configuration
    from app.modules.system.auth.state_store import AuthStateStore
    from app.scripts.initialize import InitializeData

    validate_jwt_configuration()
    await InitializeData().init_db()
    await AuthStateStore.cleanup_expired()
    logger.info("✅ SQLite 连接初始化完成")

    console_start(
        host=settings.SERVER_HOST,
        port=settings.SERVER_PORT,
        reload=settings.DEBUG,
        database_ready=True,
    )

    yield

    await async_engine.dispose()
    logger.info("✅ SQLite 连接已关闭")
    console_end()


def register_middlewares(app: FastAPI) -> None:
    for middleware in settings.MIDDLEWARE_LIST[::-1]:
        if not middleware:
            continue
        middleware_cls = import_module(middleware, desc="中间件")
        app.add_middleware(middleware_cls)


def register_exceptions(app: FastAPI) -> None:
    handle_exception(app)


def register_routers(app: FastAPI) -> None:
    from app.api.v1.routers import api_v1

    # 对外统一 `/api/v1` 前缀，与前端生产构建、开发代理和接口文档保持一致。
    app.include_router(api_v1, prefix=settings.ROOT_PATH.rstrip("/"))
    # 兼容 Vite 开发代理剥离 `/api/v1` 后的直连路径；不重复写入 OpenAPI。
    app.include_router(api_v1, include_in_schema=False)


def register_static(app: FastAPI) -> None:
    """注册静态文件路由。"""
    path_conf.STATIC_DIR.mkdir(parents=True, exist_ok=True)
    app.mount(path=settings.STATIC_URL, app=StaticFiles(directory=path_conf.STATIC_DIR), name=path_conf.STATIC_DIR.name)


def register_docs(app: FastAPI) -> None:
    """注册文档路由。"""
    swagger_ui_redirect_url = str(app.swagger_ui_oauth2_redirect_url)
    openapi_doc_url = str(app.openapi_url).lstrip("/")

    @app.get(swagger_ui_redirect_url, include_in_schema=False)
    async def swagger_ui_redirect():
        return get_swagger_ui_oauth2_redirect_html()

    @app.get(settings.DOCS_URL, include_in_schema=False)
    async def custom_swagger_ui_html() -> HTMLResponse:
        return get_swagger_ui_html(
            openapi_url=openapi_doc_url,
            title=app.title + " - Swagger UI",
            oauth2_redirect_url=app.swagger_ui_oauth2_redirect_url,
            swagger_js_url=settings.SWAGGER_JS_URL,
            swagger_css_url=settings.SWAGGER_CSS_URL,
            swagger_favicon_url=settings.FAVICON_URL,
        )

    @app.get(settings.REDOC_URL, include_in_schema=False)
    async def custom_redoc_html() -> HTMLResponse:
        return get_redoc_html(
            openapi_url=openapi_doc_url,
            title=app.title + " - ReDoc",
            redoc_js_url=settings.REDOC_JS_URL,
            redoc_favicon_url=settings.FAVICON_URL,
        )


def register_frontend(app: FastAPI) -> None:
    """注册前端静态文件路由。"""
    if path_conf.FRONTEND_DIST_DIR.exists():
        app.frontend("/", directory=str(path_conf.FRONTEND_DIST_DIR), check_dir="auto")


def create_app() -> FastAPI:
    """创建 FastAPI 应用实例。"""
    app = FastAPI(**settings.FASTAPI_CONFIG, lifespan=lifespan)
    register_exceptions(app)
    register_middlewares(app)
    register_routers(app)
    register_static(app)
    register_docs(app)
    register_frontend(app)
    return app
