# FastCloud Frontend

FastCloud 的轻量后台管理前端，从 FastapiAdmin 前端抽取并精简。继续使用 Vue 3、Vite、TypeScript、Pinia 和 Element Plus；保留系统管理必要页面、登录认证、首页和个人中心。

项目总览、后端启动和完整测试步骤见 [根目录 README](../README.md)；后端说明见 [backend/README.md](../backend/README.md)。

## 环境要求

- Node.js ≥ 20.19
- pnpm 9（`packageManager` 为 `pnpm@9.15.3`）
- 后端已启动于 `http://127.0.0.1:8001`（开发模式）

## 开发

```bash
cd frontend
pnpm install
pnpm dev
```

访问终端输出的地址（默认 `http://127.0.0.1:5180/`）。

- 页面请求统一带 `VITE_APP_BASE_API=/api/v1`。
- 开发服务器由 Vite 代理转发到后端，并剥离 `/api/v1` 前缀；后端同时保留裸路径兼容入口。
- 默认代理目标为 `http://127.0.0.1:8001`。需要其它地址时，复制 `.env.development.example` 为 `.env.development` 并修改 `VITE_API_BASE_URL`。
- 登录页默认展示种子账号下拉选择（`VITE_APP_SHOW_DEMO_LOGIN=true`）；如需关闭，在 `.env` 中改为 `false`。
- 登录验证码可在后端本地环境设为 `CAPTCHA_ENABLE=false`，详见后端 README。

## 构建并由后端托管

```bash
cd frontend
pnpm build
```

`pnpm build` 先执行 `vue-tsc --noEmit`，再输出到 `frontend/dist/`。后端启动时会检测该目录并通过 `register_frontend` 托管静态资源；构建完成后需重启后端。

- 访问地址：`http://127.0.0.1:8001/`
- 生产构建使用同源 `/api/v1`，不需要额外的前端 API 地址配置。
- 路由使用 Hash 模式，静态资源基址来自 `.env` 的 `VITE_BASE_URL=/`。
- 后端不依赖缓存服务：会话、验证码等状态直接保存在 SQLite，默认单进程启动即可，无需 Redis。

## 保留的功能

| 路由                | 页面 / 能力                                    |
| ------------------- | ---------------------------------------------- |
| `/login`            | 账号登录、验证码、注册、忘记密码                 |
| `/home`             | 首页（日历从登录日志读取、快捷链接、关于信息） |
| `/fastlink/profile` | 个人中心：资料、头像裁剪上传、改密             |
| `/system/user`      | 用户管理                                       |
| `/system/role`      | 角色管理与权限分配                             |
| `/system/menu`      | 菜单管理                                       |
| `/system/dept`      | 部门管理                                       |
| `/system/position`  | 岗位管理                                       |
| `/system/log`       | 登录日志、操作日志                             |

除首页和个人中心等静态路由外，业务菜单与动态路由来自后端 `sys_menu` 种子；权限标识由后端当前用户的菜单权限返回。已移除 AI、代码生成、任务调度、通知消息、字典、参数、版本、工单、在线用户、服务监控、缓存监控、工作台等页面及其依赖，并移除第三方 OAuth、身份绑定、微信小程序、手机验证码及扫码登录入口。

## 常用脚本

| 命令              | 说明                               |
| ----------------- | ---------------------------------- |
| `pnpm dev`        | 开发服务器（Vite）                 |
| `pnpm build`      | 类型检查并生产构建到 `dist/`       |
| `pnpm type-check` | 仅 TypeScript 检查                 |
| `pnpm test`       | Vitest 测试                        |
| `pnpm preview`    | 预览构建产物                       |
| `pnpm lint`       | ESLint、Prettier、Stylelint 等检查 |

## 目录

```text
frontend/
├── .env                         # 共享配置：标题、版本、API 前缀、端口
├── .env.development.example     # 开发代理目标模板
├── .env.production.example      # 生产构建说明模板
├── src/
│   ├── api/module_system/       # auth、user、role、menu、dept、position、log
│   ├── components/              # 抽取后保留的通用组件
│   ├── config/                  # 品牌、主题、布局配置
│   ├── hooks/                   # 组合式 API
│   ├── layouts/                 # 头部、菜单、标签、设置面板
│   ├── router/                  # 静态路由、导航守卫、动态路由
│   ├── store/modules/           # Pinia 状态
│   ├── views/
│   │   ├── dashboard/home/      # 首页
│   │   ├── fastlink/current/    # 个人中心
│   │   ├── module_system/       # 六个系统管理页面
│   │   └── exception/           # 401/403/404/500
│   ├── __tests__/               # 路由、权限、请求、表格等 Vitest 单测
│   └── types/                   # 自动生成的类型声明与业务类型
├── public/                      # 静态资源
└── vite.config.ts               # 构建、代理和压缩配置
```

## 验证

```bash
cd frontend
pnpm type-check
pnpm test
pnpm lint:style-boundary
pnpm build
```

上一次验证结果：类型检查通过，22 个测试文件、116 个用例通过，页面层样式边界检查通过，生产构建成功。前端测试覆盖路由不变量、权限、请求封装、表格、登录、响应式等；未包含真实浏览器端到端测试。端到端验证需同时启动后端并使用实际构建产物。

## 移植说明

- 前端核心实现继续沿用 FastapiAdmin 的布局、主题、路由守卫、请求层与表单表格组件；这里只保留 FastCloud 所需路径和依赖。
- 可见品牌、登录默认标题、异常页名称与包元数据已切换为 FastCloud；部分内部样式 token 和历史组件命名仍可能带 `fa-` 或 `FastapiAdmin` 字样，它们属于抽取公共层的稳定标识，不表示仍包含被移除的业务模块。
- MIT License 保留在 [LICENSE](LICENSE)。
