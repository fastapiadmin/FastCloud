"""健康检查服务：仅探测 SQLite 连通性。"""

from sqlalchemy import text

from app.config.setting import settings
from app.core.database import async_db_session
from app.core.logger import logger

from .schema import ServiceInfoOut


class HealthService:
    """健康检查服务：探测数据库并组装状态。"""

    @classmethod
    async def check_database(cls) -> int:
        """数据库连通：SELECT 1 成功返回 1，失败返回 0。"""
        try:
            async with async_db_session() as session:
                await session.execute(text("SELECT 1"))
            return 1
        except Exception as e:
            logger.warning(f"数据库连通检查失败: {e}")
            return 0

    @classmethod
    async def collect(cls) -> ServiceInfoOut:
        """探测 SQLite，返回健康状态。"""
        db_status = await cls.check_database()
        return ServiceInfoOut(
            name=settings.TITLE,
            version=settings.VERSION,
            environment=settings.ENVIRONMENT.value,
            db_status=db_status,
            cors_origins_configured=bool(settings.PROD_CORS_ORIGINS) if settings.ENVIRONMENT.value == "prod" else True,
        )
