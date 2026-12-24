from pydantic import BaseModel, Field


class ServiceInfoOut(BaseModel):
    """健康状态：应用进程元信息与 SQLite 连通状态。"""

    name: str = Field(..., description="服务名称")
    version: str = Field(..., description="版本号")
    environment: str = Field(..., description="运行环境")
    db_status: int = Field(..., description="数据库状态(0:异常 1:正常)")
    cors_origins_configured: bool = Field(
        default=True,
        description="生产环境是否已显式配置 PROD_CORS_ORIGINS；false 表示生产已按安全默认拒绝全部跨域请求",
    )
