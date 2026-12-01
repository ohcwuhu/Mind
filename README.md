# MindBasic 心理健康陪伴平台

MindBasic 是面向高校与职场人群的心理健康陪伴平台，提供 AI 对话教练、真人教练预约、情绪记录与自助成长工具。系统由服务端（FastAPI + MySQL）与前端（Vue 3 + TypeScript）两部分组成，支持文本对话与实时语音/视频通话两种咨询形态。

- 软件全称：MindBasic 心理健康陪伴平台
- 版本：V1.0.0
- 运行形态：前后端分离，服务端单体应用，Socket.IO 与 HTTP 共用同一 ASGI 进程

## 功能概览

| 模块 | 能力 |
| --- | --- |
| 账号与隐私 | 手机号/邮箱注册登录、短信验证码替代方案（邮件验证码）、JWT 会话、账号注销、个人数据导出 |
| 真人教练 | 教练检索与详情、服务与时段、预约下单、排班、履约记录、评价与案例沉淀 |
| AI 对话教练 | 多轮对话、阶段化引导、危机词表分级、知识库卡片检索、Dify/DeepSeek 供应商回退 |
| 实时语音通话 | 语音识别、文本与声学情绪识别、面部表情采样、多模态融合、TTS 播报、通话留痕 |
| 自助成长 | 情绪日记、习惯打卡、成长测评、自我教练工作台 |
| 社区与内容 | 社区发帖与互动、文章与首页运营位、标签体系 |
| 交易 | 钱包、订单、支付回调、退款 |
| 运营后台 | 用户与内容治理、危机工单、审计日志、系统配置、AI 质量分析 |

## 技术栈

**服务端**：Python 3.12、FastAPI、SQLAlchemy 2.0（asyncmy 异步驱动）、Alembic、MySQL 8、Pydantic v2、python-socketio、APScheduler、Redis（可选，用于多实例限流）

**前端**：Vue 3.5、TypeScript 5.7、Vite 6、Pinia、Vue Router 4、Tailwind CSS 4、socket.io-client

## 目录结构

```
.
├── backend/                 # 服务端
│   ├── app/
│   │   ├── main.py          # 应用装配：中间件、路由、Socket.IO
│   │   ├── platform/        # 基础设施：配置、数据库、鉴权、错误、限流、可观测性
│   │   ├── identity/        # 账号、会话、隐私
│   │   ├── coaching/        # 教练、预约、评价、案例
│   │   ├── growth/          # 情绪日记、打卡、测评、自我教练
│   │   ├── community/       # 社区
│   │   ├── content/         # 文章与首页运营
│   │   ├── billing/         # 钱包、订单、支付、退款
│   │   ├── crisis/          # 危机识别规则与工单
│   │   ├── notifications/   # 站内通知
│   │   ├── media/           # 文件上传与存储
│   │   ├── ai/              # 对话、通话留痕、语音、知识库、供应商运行时、质量分析
│   │   └── admin/           # 运营后台
│   ├── alembic/             # 数据库迁移
│   ├── tests/               # 测试
│   ├── scripts/             # 运维与数据脚本
│   ├── experiments/         # 算法实验（离线，不参与线上运行）
│   └── knowledge_base/      # 教练知识库原始语料
├── frontend/                # 前端
│   └── src/
│       ├── shared/          # 请求封装、通用组件、工具函数
│       ├── features/        # 按业务域组织的页面与组件
│       └── router/          # 路由表
└── docs/                    # 设计文档与使用手册
```

## 本地运行

### 1. 数据库

```sql
CREATE DATABASE mindbasic DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE mindbasic_test DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 2. 服务端

```bash
cd backend
conda create -n mindbasic python=3.12 -y
conda activate mindbasic
pip install -r requirements-dev.txt

cp .env.example .env          # 填写 DATABASE_URL 与 JWT_SECRET_KEY
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

接口文档：`http://127.0.0.1:8000/docs`，健康检查：`GET /health`。

### 3. 前端

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173，代理 /api 到 8000
```

## 测试

```bash
cd backend
export TEST_DATABASE_URL="mysql+asyncmy://<user>:<pass>@127.0.0.1:3306/mindbasic_test?charset=utf8mb4"
pytest -q
```

集成测试必须显式提供独立测试库，避免误连开发库；未提供时测试会在收集阶段直接失败并提示原因。`pytest --collect-only` 可在无数据库时检查用例是否可导入。

## 配置说明

所有配置通过环境变量或 `backend/.env` 注入，完整清单见 [backend/.env.example](backend/.env.example)。生产环境启动时会校验关键项（数据库地址、JWT 密钥、Cookie 安全标志、CORS 白名单），缺失即拒绝启动。

## 文档

- [架构设计](docs/architecture.md)
- [使用手册](docs/manual.md)
- [接口清单](docs/api.md)

## 版权

Copyright © 2026 MindBasic. 保留所有权利。