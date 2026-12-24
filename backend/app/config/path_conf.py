from pathlib import Path

# 项目根目录
BASE_DIR = Path(__file__).parent.parent.parent

# 日志文件路径
LOG_DIR = BASE_DIR / "logs"

# 静态资源目录
STATIC_DIR = BASE_DIR / "static"

# 环境配置目录
ENV_DIR = BASE_DIR / "env"

# 初始化脚本
SCRIPT_DIR: Path = BASE_DIR / "sql"

# 前端构建输出目录
FRONTEND_DIST_DIR: Path = BASE_DIR.parent / "frontend" / "dist"

# IP 归属地离线库（ip2region xdb）
IP2REGION_DIR = BASE_DIR / "data" / "ip2region"
IP2REGION_XDB_V4 = IP2REGION_DIR / "ip2region_v4.xdb"
