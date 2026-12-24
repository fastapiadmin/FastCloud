"""FastCloud 配置。

在 FastapiAdmin 配置基础上精简为：SQLite 与系统管理必需项。
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.common.enums import EnvironmentEnum
from app.config.path_conf import BASE_DIR, ENV_DIR


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file_encoding="utf-8", extra="ignore")

    # 项目环境
    ENVIRONMENT: EnvironmentEnum = EnvironmentEnum.DEV

    # 服务器
    SERVER_HOST: str = "0.0.0.0"
    SERVER_PORT: int = 8001
    WORKERS: int = 1  # SQLite 轻量部署默认单进程
    IP_LOCATION_ENABLE: bool = False
    TRUSTED_PROXY_HOPS: int = 0
    HTTPS_REDIRECT_ENABLED: bool = False
    TRUSTED_HOST_ENABLED: bool = True
    OUTBOUND_HTTP_ALLOWED_HOSTS: list[str] = []

    # 文档
    DEBUG: bool = True
    TITLE: str = "FastCloud"
    VERSION: str = "1.0.0"
    DESCRIPTION: str = "从 FastapiAdmin 抽离的轻量后台管理系统"
    SUMMARY: str = "系统管理 API"
    DOCS_URL: str = "/docs"
    REDOC_URL: str = "/redoc"
    ROOT_PATH: str = "/api/v1"
    LOGGER_LEVEL: str = "INFO"

    # 跨域
    PROD_CORS_ORIGINS: str = ""
    CORS_STRICT_STARTUP: bool = False
    ALLOW_METHODS: list[str] = ["*"]
    ALLOW_HEADERS: list[str] = ["*"]
    ALLOW_CREDENTIALS: bool = True
    CORS_EXPOSE_HEADERS: list[str] = ["X-Request-ID"]

    # JWT / 会话
    SECRET_KEY: str = "fastcloud-dev-secret-change-me"  # 生产务必替换
    ALGORITHM: str = "HS256"
    JWT_ALGORITHM: str = "RS256"
    JWT_KEY_ID: str = "v1"
    JWT_PRIVATE_KEY: str = ""
    JWT_PUBLIC_KEY: str = ""
    JWT_PRIVATE_KEY_PATH: str = ""
    JWT_PUBLIC_KEY_PATH: str = ""
    JWT_PREVIOUS_KEY_ID: str = ""
    JWT_PREVIOUS_PUBLIC_KEY_PATH: str = ""
    JWT_ALLOW_LEGACY_HS256: bool = False
    JWT_REQUIRE_ASYMMETRIC: bool = False
    ACCESS_TOKEN_EXPIRE_SECONDS: int = 60 * 15
    REFRESH_TOKEN_EXPIRE_SECONDS: int = 60 * 60 * 24 * 7
    TOKEN_TYPE: str = "Bearer"
    TOKEN_SLIDING_EXPIRE: bool = True
    SESSION_MAX_LIFETIME_SECONDS: int = 60 * 60 * 24 * 30
    REFRESH_TOKEN_REUSE_GRACE_SECONDS: int = 10
    MAX_SESSIONS_PER_USER: int = 0
    SINGLE_SESSION_BYPASS_DEMO: bool = True
    DEMO_ENABLE: bool = False
    REFRESH_COOKIE_NAME: str = "fa_refresh_token"
    REFRESH_COOKIE_PATH: str = "/api/v1/system/auth"
    REFRESH_COOKIE_SAMESITE: str = "lax"
    REFRESH_COOKIE_DOMAIN: str = ""
    REFRESH_COOKIE_SECURE: bool | None = None
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 60
    LOGIN_RATE_LIMIT_MAX_ATTEMPTS: int = 10

    # 敏感数据加密
    DATA_ENCRYPTION_KEY: str | None = None
    DATA_ENCRYPTION_OLD_KEYS: str = ""

    # 数据库：仅 SQLite
    DATABASE_NAME: str = "data/fastcloud.db"
    DATABASE_ECHO: bool | Literal["debug"] = False
    ECHO_POOL: bool | Literal["debug"] = False
    POOL_PRE_PING: bool = True
    POOL_RECYCLE: int = 1800
    AUTOCOMMIT: bool = False
    AUTOFLUSH: bool = False
    AUTOFETCH: bool | None = None
    EXPIRE_ON_COMMIT: bool = False

    # 验证码
    CAPTCHA_ENABLE: bool = True
    CAPTCHA_EXPIRE_SECONDS: int = 60
    CAPTCHA_MIN_VERIFY_SECONDS: float = 0.2

    TIMEZONE: str = "Asia/Shanghai"

    # 口令策略
    PASSWORD_MIN_LENGTH: int = 6
    PASSWORD_MAX_LENGTH: int = 128
    PASSWORD_IMPORT_DEFAULT: str = "123456"

    # 操作日志 / Gzip / Host 校验
    OPERATION_RECORD_METHOD: list[str] = ["POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
    GZIP_MIN_SIZE: int = 1000
    GZIP_COMPRESS_LEVEL: int = 9
    ALLOWED_HOSTS: list[str] = ["localhost", "127.0.0.1", "[::1]"]
    ALLOW_LOCALHOST_HOSTS: bool = True
    LOCALHOST_HOSTS: list[str] = ["localhost", "127.0.0.1", "[::1]"]
    WHITE_API_LIST_PATH: list[str] = [
        "/api/v1/system/auth/login",
        "/api/v1/system/auth/token/refresh",
        "/api/v1/system/auth/captcha/get",
        "/api/v1/system/auth/captcha/slider/complete",
        "/api/v1/system/auth/logout",
    ]

    # 上传
    STATIC_URL: str = "/static"
    UPLOAD_FILE_PATH: Path = Path("static/upload")
    UPLOAD_MACHINE: str = "A"
    ALLOWED_EXTENSIONS: list[str] = [
        "jpg",
        "jpeg",
        "png",
        "gif",
        "bmp",
        "webp",
        "svg",
        "mp3",
        "mp4",
        "avi",
        "mov",
        "wmv",
        "flv",
        "mkv",
        "doc",
        "docx",
        "xls",
        "xlsx",
        "ppt",
        "pptx",
        "pdf",
        "txt",
        "md",
        "csv",
        "zip",
        "rar",
        "7z",
    ]
    MAX_FILE_SIZE: int = 10 * 1024 * 1024
    MAX_REQUEST_BODY_SIZE: int = 25 * 1024 * 1024
    MAX_FORM_FIELDS: int = 200
    MAX_FORM_FILES: int = 20
    MAX_FORM_PART_SIZE: int = 5 * 1024 * 1024

    # 文档静态资源
    SWAGGER_CSS_URL: str = "static/swagger/swagger-ui/swagger-ui.css"
    SWAGGER_JS_URL: str = "static/swagger/swagger-ui/swagger-ui-bundle.js"
    REDOC_JS_URL: str = "static/swagger/redoc/bundles/redoc.standalone.js"
    FAVICON_URL: str = "static/image/favicon.ico"

    @model_validator(mode="after")
    def _merge_localhost_hosts(self) -> "Settings":
        if self.ALLOW_LOCALHOST_HOSTS:
            for host in self.LOCALHOST_HOSTS:
                if host not in self.ALLOWED_HOSTS:
                    self.ALLOWED_HOSTS.append(host)
        return self

    @property
    def ALLOW_ORIGINS(self) -> list[str]:
        if self.ENVIRONMENT != EnvironmentEnum.PROD:
            return ["*"]
        origins = [origin.strip() for origin in (self.PROD_CORS_ORIGINS or "").split(",") if origin.strip()]
        origins = [origin for origin in origins if origin != "*"]
        if not origins and self.CORS_STRICT_STARTUP:
            raise RuntimeError("生产环境必须显式配置 PROD_CORS_ORIGINS")
        return origins

    @property
    def MIDDLEWARE_LIST(self) -> list[str | None]:
        return [
            "app.core.middlewares.CustomHTTPSRedirectMiddleware" if self.ENVIRONMENT == EnvironmentEnum.PROD and self.HTTPS_REDIRECT_ENABLED else None,
            "app.core.middlewares.CustomTrustedHostMiddleware" if self.ENVIRONMENT == EnvironmentEnum.PROD and self.TRUSTED_HOST_ENABLED else None,
            "app.core.middlewares.CustomCORSMiddleware",
            "app.core.middlewares.CustomGZipMiddleware",
            "app.core.middlewares.CorrelationIdMiddleware",
        ]

    def _sqlite_path(self) -> Path:
        path = Path(self.DATABASE_NAME)
        if not path.is_absolute():
            path = BASE_DIR / path
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def ASYNC_DB_URI(self) -> str:
        return f"sqlite+aiosqlite:///{self._sqlite_path()}"

    @property
    def FASTAPI_CONFIG(self) -> dict[str, Any]:
        return {
            "debug": self.DEBUG,
            "title": self.TITLE,
            "version": self.VERSION,
            "description": self.DESCRIPTION,
            "summary": self.SUMMARY,
            "docs_url": None,
            "redoc_url": None,
            "max_body_size": self.MAX_REQUEST_BODY_SIZE,
            "form_limits": {
                "max_fields": self.MAX_FORM_FIELDS,
                "max_files": self.MAX_FORM_FILES,
                "max_part_size": self.MAX_FORM_PART_SIZE,
            },
            "responses": {
                200: {"description": "成功"},
                400: {"description": "请求参数错误"},
                401: {"description": "未认证"},
                403: {"description": "未授权"},
                404: {"description": "资源不存在"},
                422: {"description": "请求参数验证错误"},
                500: {"description": "服务器内部错误"},
            },
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(_env_file=ENV_DIR / f".env.{os.getenv('ENVIRONMENT', 'dev')}")  # pyright: ignore[reportCallIssue]


settings = get_settings()
