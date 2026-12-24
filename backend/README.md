# FastCloud Backend

FastCloud 后端是从 FastapiAdmin 抽取的轻量系统管理 API。项目总览和前后端联合启动见 [根目录 README](../README.md)。

## 技术栈

| 组件 | 说明 |
| --- | --- |
| FastAPI 0.168 | HTTP API 与 Swagger/ReDoc |
| SQLAlchemy 2.0 + aiosqlite | 异步访问 SQLite（只支持 SQLite） |
| Pydantic 2 / pydantic-settings | 参数校验与配置 |
| SQLite 状态存储 | 登录会话、认证验证码直接落库，无 Redis、无进程内缓存 |
| Typer / Uvicorn | 命令行与 ASGI 服务 |
| pytest / ruff | 测试与静态检查 |

## 目录

```text
backend/
├── app/
│   ├── api/v1/                 # 保留模块的路由聚合
│   ├── common/                 # 常量、枚举、响应封装
│   ├── config/                 # setting.py / path_conf.py
│   ├── core/                   # 数据库、认证、中间件、异常
│   ├── modules/
│   │   ├── common/file/        # 上传、下载
│   │   ├── monitor/health/     # 健康检查
│   │   └── system/             # auth、user、role、menu、dept、position、log
│   ├── scripts/initialize.py   # 建表与种子数据初始化
│   └── utils/                  # 密码、Excel、上传、SSRF 防护等工具
├── env/.env.example            # 本地配置模板（复制为 .env.dev）
├── sql/                        # 精简后的 JSON 种子
├── static/                     # 静态资源、Swagger 资源、上传文件
├── tests/                      # 基于隔离 SQLite 文件的自动化测试
├── main.py                     # `run` 启动命令
├── pyproject.toml              # 依赖与 pytest/ruff 配置
└── requirements.txt            # 与 pyproject 对应的运行依赖
```

## 启动

```bash
cd backend
cp env/.env.example env/.env.dev
# 修改 env/.env.dev 中的 SECRET_KEY
uv sync
uv run python main.py run --env=dev
```

`main.py run` 只负责启动服务。`--env` 未传时读取 `ENVIRONMENT`（默认 `dev`），并加载 `backend/env/.env.{ENVIRONMENT}`。服务地址默认为 `http://127.0.0.1:8001`。

开发时常用配置：

- `DATABASE_NAME=data/fastcloud.db`：SQLite 路径，相对路径基于 `backend/`。
- `CAPTCHA_ENABLE=false`：本地调试时可关闭登录滑块验证码。
- `DEBUG=False`：关闭热重载。
- `WORKERS`：默认 `1`，SQLite 轻量部署建议保持单进程。
- `SECRET_KEY`：生产必须替换。

## 数据库与会话状态

- **仅 SQLite**：`app/core/database.py` 只创建 SQLite 异步引擎，连接时设置 WAL 和 `busy_timeout=30000`。
- **自动初始化**：首次 `lifespan` 执行 `create_all`，表为空时按 `sql/sys_{menu,dept,role,user,user_roles}.json` 写入种子。初始化代码在 `app/scripts/initialize.py`。
- **无 Alembic**：项目是自动建表的轻量版本。需要重建本地库时，停止服务并删除 `backend/data/fastcloud.db`、`fastcloud.db-wal`、`fastcloud.db-shm`，重启即可；不要对生产库直接这样做。
- **不使用缓存层**：不依赖 Redis、fakeredis 或进程内 `MemoryCache`。登录会话保存在 `sys_user_session`，认证验证码保存在 `sys_auth_state`；过期状态会按需清理，启动时会清一次过期数据。会话在服务重启后仍有效，退出登录、改密或停用账号会直接撤销会话；用户权限每次从数据库当前的角色与菜单计算。
- **种子账号**：`super` / `admin` / `user`，本地初始密码均为 `123456`（测试夹具会另设为 `admin123`）。种子仅用于开发体验，登录后请修改密码。

## API 与模块

- 规范前缀：`/api/v1`（例如 `POST /api/v1/system/auth/login`）。
- 兼容入口：不带前缀的 `/system/...`、`/monitor/...`、`/common/...` 仍可用于 Vite 开发代理剥离前缀后的请求；OpenAPI 只展示 `/api/v1`。
- 文档：`/docs`、`/redoc`、`/openapi.json`。健康检查：`GET /api/v1/monitor/health/check`。

| 模块 | 路径 | 主要能力 |
| --- | --- | --- |
| auth | `/system/auth` | 账号登录、刷新令牌、注销、滑块验证码、注册、找回/修改密码 |
| user | `/system/user` | 分页、详情、新增/修改/删除、状态、改密/重置密码、导入导出、当前用户资料 |
| role | `/system/role` | 分页、增删改、状态、权限分配、选项、导出 |
| menu | `/system/menu` | 树、详情、增删改、状态 |
| dept | `/system/dept` | 树、详情、增删改、状态 |
| position | `/system/position` | 分页、详情、增删改、状态、选项、导出 |
| log | `/system/log` | 登录/操作日志的分页、详情、删除、操作日志导出 |
| file | `/common/file` | 上传、下载 |
| health | `/monitor/health` | 健康检查、SSE 状态流 |

已移除 AI、代码生成、任务调度、工单、通知公告、字典、参数、版本、在线用户、服务/缓存监控等模块，以及第三方 OAuth、身份绑定和微信小程序登录；业务实现沿用 FastapiAdmin 抽取版本，仅做必要精简。

## 开发检查

```bash
cd backend
uv run pytest
uv run ruff check app tests main.py
```

测试不需要外部服务：`tests/conftest.py` 在导入应用前把 `DATABASE_NAME` 指向临时 SQLite，关闭验证码，并让真实 `lifespan` 建表、写入种子并清理过期认证状态。详细说明见 [tests/README.md](tests/README.md)。

## 排查

- 登录后立刻掉线：确认刷新 Cookie 的 `REFRESH_COOKIE_SECURE` 与访问协议一致，并检查服务时间；会话持久化在 SQLite，服务重启不会删除，但退出登录、修改密码或账号停用会使其失效。
- 看不到种子数据：检查 `DATABASE_NAME` 是否指向已有非空数据库，或按上面的方法删除本地数据库后重启。
- 上传后访问 404：确认 `backend/static/upload/` 可写，且静态路径使用 `/static`。
- 前端提示网络错误：开发模式先确认后端在 `127.0.0.1:8001`；构建模式确认先构建 `frontend/dist` 再启动/重启后端。
