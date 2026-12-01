# Faith 前端

心理教练成长服务平台的 Web 前端，基于 Vue 3 + TypeScript + Vite 构建，按业务域组织代码。

## 技术栈

| 类别 | 选型 |
| --- | --- |
| 框架 | Vue 3.5（`<script setup lang="ts">`） |
| 构建 | Vite 6 + `@vitejs/plugin-vue` |
| 语言 | TypeScript 5.7（`strict`） |
| 路由 | Vue Router 4（history 模式，路由级懒加载） |
| 状态 | Pinia 2 |
| 样式 | Tailwind CSS 4（`@tailwindcss/vite`） |
| 请求 | Axios（统一响应信封与令牌刷新） |
| 实时 | socket.io-client |
| 图标 | `@phosphor-icons/vue` |

## 环境要求

- Node.js 20 及以上
- npm 10 及以上（仓库内置 `package-lock.json`，推荐使用 npm）

## 安装

```bash
cd frontend
npm ci
```

`npm ci` 严格按锁文件安装，不会修改 `package-lock.json`；首次安装或需要更新依赖时才使用 `npm install`。

## 开发

```bash
npm run dev
```

开发服务器监听 `0.0.0.0:5173`，并把以下请求代理到本地后端 `http://127.0.0.1:8000`：

- `/api` → REST 接口
- `/socket.io` → WebSocket（实时通话与消息）

后端未启动时页面仍可打开，但接口请求会失败，属预期现象。

## 类型检查与构建

```bash
npx vue-tsc --noEmit   # 仅做类型检查，不产出文件
npm run build          # 先类型检查，再产出 dist/
npm run preview        # 本地预览构建产物
```

## 目录结构

```
frontend/
├── index.html                 # HTML 入口（含主题防闪烁脚本）
├── vite.config.ts             # 别名、开发代理
├── tsconfig.json              # TypeScript 配置
├── Dockerfile                 # 多阶段构建（Node 构建 + Nginx 运行）
├── nginx.conf                 # SPA 回退与 /api、/socket.io 反向代理
└── src/
    ├── main.ts                # 应用入口：Pinia、Router、全局样式
    ├── App.vue                # 布局骨架：顶栏 / 内容区 / 页脚 / 底部导航 / 陪伴坞
    ├── env.d.ts               # Vite 与 .vue 模块类型声明
    ├── styles/main.css        # Tailwind 入口、主题变量与全局样式
    ├── router/index.ts        # 路由表与登录态守卫
    ├── stores/auth.ts         # 登录态与用户信息
    ├── shared/                # 跨业务域复用层
    │   ├── api/               # client.ts（请求封装）、types.ts（接口类型）
    │   ├── ui/                # 通用组件：空状态、错误条、输入框、情绪表情、分页、状态徽标、陪伴坞
    │   ├── lib/               # markdown.ts、useCountdown.ts
    │   └── layout/            # AppHeader.vue、AppFooter.vue
    └── features/              # 按业务域划分的页面与组件
        ├── account/           # 登录、注册、找回密码、个人资料、通知
        ├── home/              # 首页
        ├── ai-call/           # 实时语音 / 视频通话
        ├── ai-coach/          # AI 对话、教练工作台
        ├── growth/            # 我的成长、情绪日记、成长测评、自我教练记录
        ├── coaching/          # 教练列表、教练详情、预约
        ├── community/         # 社群、帖子
        ├── content/           # 科普文章、条款
        ├── billing/           # 钱包
        ├── companion/         # 陪伴角色偏好（composables）
        └── admin/             # 运营后台
```

每个业务域内部约定：

```
features/<domain>/
├── views/        # 路由直接挂载的页面组件
├── components/   # 仅该域使用的组件
└── composables/  # 仅该域使用的组合式函数
```

## 开发约定

1. `@` 指向 `src`，跨目录引用一律使用 `@/...`，同目录内使用相对路径。
2. 路由统一在 `src/router/index.ts` 声明，页面组件按 `features/<domain>/views/Xxx.vue` 懒加载。
3. `shared/` 只放与具体业务无关、可被多个域复用的代码；只被单个域使用的代码留在该域内。
4. 需要登录的页面在路由 `meta` 上标记 `auth: true`，管理后台额外标记 `admin: true`；守卫在 `router.beforeEach` 中统一处理。
5. 源文件使用 UTF-8（无 BOM）、LF 换行、2 空格缩进；Vue 单文件组件统一使用 `<script setup lang="ts">`。

## 容器部署

```bash
docker build -t faith-frontend .
docker run --rm -p 8080:80 faith-frontend
```

镜像分两阶段：Node 阶段执行 `npm ci && npm run build`，Nginx 阶段托管 `dist/` 并把 `/api`、`/socket.io` 代理到同网络内的 `backend:8000`。SPA 路由使用 `try_files ... /index.html` 回退。
