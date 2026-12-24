import os
from typing import Annotated

import typer
import uvicorn

from app.common.enums import EnvironmentEnum

fastcloud_cli = typer.Typer()


@fastcloud_cli.callback()
def _callback() -> None:
    """FastCloud 命令行入口。"""


@fastcloud_cli.command(
    name="run",
    help="启动 FastCloud 服务, 运行 python(或uv run) main.py run --env=dev 不加参数默认 dev 环境",
)
def run(
    env: Annotated[EnvironmentEnum | None, typer.Option("--env", help="运行环境 (dev, prod)；不传读取 ENVIRONMENT")] = None,
) -> None:
    """按指定环境加载配置并启动 Uvicorn（dev 环境 DEBUG=True 自动开启 reload）。"""
    selected_env = env or EnvironmentEnum(os.getenv("ENVIRONMENT", EnvironmentEnum.DEV.value))
    os.environ["ENVIRONMENT"] = selected_env.value

    from app.config.setting import settings

    typer.secho(f"{settings.TITLE} v{settings.VERSION} 正在启动...", fg=typer.colors.GREEN)

    uvicorn.run(
        app="app:create_app",
        factory=True,
        host=settings.SERVER_HOST,
        port=settings.SERVER_PORT,
        reload=settings.DEBUG,
        workers=settings.WORKERS,
        log_config=None,
        timeout_graceful_shutdown=5,
    )


if __name__ == "__main__":
    fastcloud_cli()
