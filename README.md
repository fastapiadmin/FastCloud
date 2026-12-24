# FastCloud

FastCloud 是从 [FastapiAdmin](https://github.com/fastapiadmin/FastapiAdmin) 抽离出来的轻量后台管理系统。系统管理保留的接口、数据模型、业务逻辑与前端页面均以 FastapiAdmin 源码为基础做减法，不是另起一套实现。

- **保留**：登录认证（账号密码、滑块验证码、Token 刷新、注册、找回密码）、首页、个人中心、用户、角色、菜单、部门、岗位、登录日志、操作日志、头像/文件上传下载、健康检查。登录页默认提供种子账号下拉选择。
- **去掉**：代码生成、AI 助手、任务调度、工作流/工单、通知公告、字典/参数/版本管理、在线用户、服务/缓存监控等非必要模块。
- **数据库**：只支持 SQLite（SQLAlchemy 2 异步 + aiosqlite，开启 WAL 与 busy_timeout）。
- **状态存储**：后端不设缓存层，不使用 Redis、fakeredis 或进程内 `MemoryCache`。登录会话和认证验证码直接存入 SQLite；权限按请求从用户当前角色和菜单计算，服务重启后登录状态仍然有效。
- **前端**：保留 FastapiAdmin 的 Vue 3 + TypeScript + Vite + Element Plus 技术栈和交互方式，只保留上述页面对应的路由、组件、API 和依赖。

## 快速开始

环境要求：Python 3.12、[uv](https://docs.astral.sh/uv/)、Node.js 20+、pnpm 9（`corepack enable` 后使用仓库声明的版本）。

### 1. 启动后端

```bash
cd backend
cp env/.env.example env/.env.dev
# 编辑 env/.env.dev：至少把 SECRET_KEY 换成随机长密钥
uv sync
uv run python main.py run --env=dev
```

首次启动会自动建表并写入 SQLite 种子数据（`backend/data/fastcloud.db`）。默认文档地址：

- Swagger UI：<http://127.0.0.1:8001/docs>
- ReDoc：<http://127.0.0.1:8001/redoc>
- 健康检查：<http://127.0.0.1:8001/api/v1/monitor/health/check>

本地种子账号（**仅用于开发体验，首次登录后请修改密码**）：

| 用户名 | 密码 |
| --- | --- |
| `super` | `123456` |
| `admin` | `123456` |
| `user` | `123456` |

登录页默认显示这三个种子账号的下拉选项；不需要时可在 `frontend/.env` 设置 `VITE_APP_SHOW_DEMO_LOGIN=false`。

如要修改初始账号/口令，可调整 `backend/sql/sys_user.json` 后清空本地 SQLite 文件重新初始化。

### 2. 启动前端（开发）

```bash
cd frontend
pnpm install
pnpm dev
```

打开 <http://127.0.0.1:5180/>。Vite 会把 `/api/v1` 请求代理到后端，所以需要先让后端运行在 `127.0.0.1:8001`。

### 3. 单进程运行（构建前端后由后端托管）

```bash
cd frontend
pnpm build            # 产物在 frontend/dist

cd ../backend
uv run python main.py run --env=dev
```

然后直接打开 <http://127.0.0.1:8001/>。后端会托管 `frontend/dist` 的静态页面，API 统一使用 `/api/v1` 前缀。

> SQLite 轻量部署默认单进程运行（`WORKERS=1`）。会话和认证一次性状态保存在 SQLite 中，服务重启不会丢失；默认配置无需额外安装任何缓存服务。

## 配置说明

后端配置位于 `backend/app/config/setting.py`，通过 `ENVIRONMENT` 选择 `backend/env/.env.{ENVIRONMENT}`。常用项：

| 变量 | 说明 | 默认/示例 |
| --- | --- | --- |
| `ENVIRONMENT` | 运行环境，决定读取哪个 env 文件 | `dev` |
| `SECRET_KEY` | JWT 等使用的密钥，生产必须替换 | 示例值不可用于生产 |
| `DATABASE_NAME` | SQLite 文件，相对路径基于 `backend` 目录 | `data/fastcloud.db` |
| `CAPTCHA_ENABLE` | 登录图形验证码开关 | `True` |
| `DEBUG` | 调试/重载开关 | `True`（dev） |
| `SERVER_HOST` / `SERVER_PORT` | 监听地址与端口 | `127.0.0.1` / `8001` |
| `WORKERS` | 进程数，SQLite 轻量部署默认 1 | `1` |
| `REFRESH_TOKEN_EXPIRE_SECONDS` / `ACCESS_TOKEN_EXPIRE_SECONDS` | 刷新/访问令牌有效期 | 7 天 / 15 分钟 |

- 前端开发环境配置在 `frontend/.env`：`VITE_APP_TITLE`、`VITE_PORT`、`VITE_BASE_URL`、`VITE_APP_BASE_API` 等。
- 前端开发代理默认指向 `http://127.0.0.1:8001`；需要更改地址时复制 `frontend/.env.development.example` 为 `frontend/.env.development`，再设置 `VITE_API_BASE_URL`。
- 登录认证仅保留账号密码、滑块验证码、注册和找回/修改密码；短信验证码登录、第三方 OAuth、身份绑定及微信小程序登录的入口、接口与配置均已移除。
- 生产部署请修改 `SECRET_KEY`、关闭 `DEBUG`，并配置真实 HTTPS 与 `REFRESH_COOKIE_SECURE` 等安全项。

## 项目结构

```text
FastCloud/
├── backend/
│   ├── app/
│   │   ├── api/v1/                 # 路由聚合与依赖
│   │   ├── common/                 # 公共常量、枚举、响应模型
│   │   ├── config/                 # 配置与路径
│   │   ├── core/                   # 数据库、认证、中间件、异常等
│   │   ├── modules/
│   │   │   ├── common/file/        # 文件上传/下载
│   │   │   ├── monitor/health/     # 健康检查
│   │   │   └── system/
│   │   │       ├── auth/           # 登录认证、滑块验证码
│   │   │       ├── user/ role/ menu/ dept/ position/
│   │   │       └── log/            # 登录日志、操作日志
│   │   ├── scripts/                # 初始化数据库、写入种子数据
│   │   └── utils/                  # 密码、上传、Excel 等工具
│   ├── env/.env.example            # 环境配置示例
│   ├── sql/                        # 用户/角色/菜单/部门/岗位种子 JSON
│   ├── static/                     # 静态文件与上传目录
│   ├── tests/                      # pytest 测试
│   └── main.py                     # 命令行入口（run）
└── frontend/                       # Vue 3 前端
```

## 与 FastapiAdmin 的对应关系

- **后端入口与公共层**：`app/core/database.py` 改为 SQLite-only，移除 PostgreSQL/同步引擎分支及 Alembic；不引入缓存层，会话与验证码等必需状态直接落入 SQLite 的 `sys_user_session`、`sys_auth_state` 表；应用工厂只加载保留模块的路由。
- **系统管理**：`auth/user/role/menu/dept/position/log` 的 controller、service、crud、model、schema 沿用 FastapiAdmin（以当前抽取版本为准），只清理对已移除模块的依赖。
- **菜单种子**：`backend/sql/sys_menu.json` 只保留可访问保留页面的菜单/按钮权限树。
- **前端**：保留的页面仍走 FastapiAdmin 的菜单、权限、布局和通用组件；未保留模块及其 API、组件、静态资源和依赖已删除。旧的 FastCloud 页面没有继续沿用。
- 加密兼容标识、作者注释等少量 FastapiAdmin 来源信息按原样保留，以维持与上游实现/历史数据的兼容。

## 测试与检查

```bash
cd backend
uv run pytest
uv run ruff check app tests main.py

cd ../frontend
pnpm type-check
pnpm test
pnpm lint:style-boundary
pnpm build
```

更多细节见 [backend/README.md](backend/README.md) 与 [frontend/README.md](frontend/README.md)。
