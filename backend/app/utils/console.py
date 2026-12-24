from datetime import datetime

from rich import box, get_console
from rich.console import Group
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from app.config.setting import settings

console = get_console()


def console_start(host: str, port: int, reload: bool, *, database_ready: bool | None = None) -> None:
    """在终端输出 Rich 面板：服务信息、SQLite 就绪状态与文档链接。"""
    env_label = settings.ENVIRONMENT.value if hasattr(settings.ENVIRONMENT, "value") else settings.ENVIRONMENT
    url = f"http://{host}:{port}"
    docs_url = url + settings.DOCS_URL

    title_text = Text(f"\n{settings.TITLE} v{settings.VERSION}", style="bold green")

    info_grid = Table.grid(padding=(0, 1))
    info_grid.add_column(justify="right")
    info_grid.add_column()
    info_grid.add_row("服务地址", url, style="bold blue")
    info_grid.add_row("运行环境", env_label, style="bold yellow")
    info_grid.add_row("重载配置", "✅ 启动" if reload else "❌ 关闭")

    status_grid = Table.grid(padding=(0, 1))
    status_grid.add_column(justify="right")
    status_grid.add_column()
    status_grid.add_row("SQLite", "✅ 就绪" if database_ready else "❌ 失败")

    docs_grid = Table.grid(padding=(0, 1))
    docs_grid.add_column(justify="right")
    docs_grid.add_column()
    docs_grid.add_row("Swagger", Text(docs_url, style=f"blue link {docs_url}"))

    final_content = Group(
        title_text,
        info_grid,
        Rule(style="dim"),
        status_grid,
        Rule(style="dim"),
        docs_grid,
    )

    result = Panel(
        renderable=final_content,
        title=f"[bold purple]🚀 {settings.TITLE} v{settings.VERSION}[/]",
        border_style="green",
        box=box.HEAVY,
        padding=(0, 2),
    )

    console.print(result)


def console_end() -> None:
    """在终端输出服务关闭提示面板。"""
    shutdown_content = Text()
    shutdown_content.append("🛑 ", style="bold red")
    shutdown_content.append(f"{settings.TITLE} 服务关闭")
    shutdown_content.append(f"\n⏰ {datetime.now().strftime('%H:%M:%S')}")
    shutdown_content.append("\n👋 感谢使用！", style="dim")

    result = Panel(
        shutdown_content,
        title="[bold red]服务关闭[/]",
        border_style="red",
        padding=(1, 2),
    )

    console.print(result)
