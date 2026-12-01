# MindBasic 后端

心理健康陪伴平台的服务端：FastAPI + SQLAlchemy 2.0（async）+ MySQL 8 + Alembic，
并包含一套多模态「AI 实验室」能力（语音识别 / 语音情感 / 面部表情 / 文本情感 / 融合判级 / LLM 对话）。

代码按**业务域**组织（`app/identity`、`app/coaching`、`app/ai/...`），每个域内部再分
`models.py`（ORM）、`schemas.py`（出入参）、`service.py`（业务逻辑）、`router.py`（HTTP）、`deps.py`（依赖）。
旧的 `app/services`、`app/api`、`app/models`、`app/schemas`、`app/core`、`app/db`、`app/utils`
已废止，**不要重建**：新增代码请放进对应业务域，跨域复用的基础设施放 `app/platform`。

## 技术栈

| 层 | 选型 |
| --- | --- |
| Web 框架 | FastAPI（ASGI）+ Uvicorn |
| 实时通道 | python-socketio（与 HTTP 共用同一 ASGI 应用） |
| ORM / 迁移 | SQLAlchemy 2.0（async + sync 双引擎）、Alembic |
| 数据库 | MySQL 8（`utf8mb4`，连接统一 `SET time_zone = '+00:00'`） |
| 鉴权 | PyJWT（HS256）、bcrypt、Refresh Token 轮换 + 黑名单 |
| 校验 / 配置 | Pydantic v2、pydantic-settings |
| 定时任务 | APScheduler（可 `SCHEDULER_ENABLED=false` 关闭） |
| 可观测性 | structlog 风格 JSON 日志、Prometheus `/metrics`、`X-Request-Id` 透传 |
| 测试 | pytest、FastAPI TestClient、ruff |

## 环境要求

- Python 3.12+
- MySQL 8.x（库、表统一 `utf8mb4`）
- 本机开发使用 conda 环境：`D:\APP\Code\Anaconda\envs\relmind-backend`
  （解释器 `D:\APP\Code\Anaconda\envs\relmind-backend\python.exe`，下文 `python` 均指它）

## 快速开始

```bash
# 0) 进入后端目录
cd backend

# 1) 确认解释器（conda 环境）
D:\APP\Code\Anaconda\envs\relmind-backend\python.exe -V
# 已激活环境时等价于：
conda activate D:\APP\Code\Anaconda\envs\relmind-backend

# 2) 安装依赖
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt   # pytest / httpx / ruff

# 3) 配置环境变量
copy .env.example .env     # Windows
# 编辑 .env：DATABASE_URL、JWT_SECRET_KEY 必填（缺失会启动即失败）

# 4) 建库（MySQL 中先创建空库）
mysql -u root -p -e "CREATE DATABASE mindbasic CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"

# 5) 执行迁移（建表 + 索引）
python -m alembic upgrade head

# 6) 可选：写入演示数据（2 个教练、示例文章 / 预约等，可重复执行）
python scripts/demo_seed.py

# 7) 启动开发服务（127.0.0.1:8000，Socket.IO 与 HTTP 同端口）
python scripts/run_dev.py
# 等价写法（必须用 socket_app，否则 Socket.IO 不可用）
uvicorn app.main:socket_app --host 127.0.0.1 --port 8000 --reload

# 8) 自检
#    GET /health        存活探针
#    GET /health/ready  就绪探针（会执行 SELECT 1）
#    GET /metrics       Prometheus 指标
```

首次启动会在后台线程预热 AI 模型（SenseVoice、emotion2vec、文本情感、OpenSMILE、DeepFace、TTS、VLM），
未安装对应依赖的模型会在日志中逐条给出降级原因，不影响其余接口。

## 目录结构

```
backend/
  app/
    main.py                 # FastAPI 应用装配、中间件、异常信封、Socket.IO 挂载
    registry.py             # ORM 模型注册表（新增模型必须在此补一行）
    platform/               # 基础设施（不含业务）
      config.py             #   Settings / settings（pydantic-settings）
      db.py                 #   Base、engine/SessionLocal、async_engine/AsyncSessionLocal、UTC 连接钩子
      errors.py             #   AppError(status, code, message, data)
      api.py                #   ok() / paginated() / ApiModel（camelCase 响应模型）
      cache.py              #   缓存 + 限流（memory / redis）
      security.py           #   密码哈希、JWT、token 黑名单
      tasks.py              #   asyncio 任务托管与排空
      clock.py              #   时间契约：UTC naive 存储 + Asia/Shanghai 业务日
      observability.py      #   结构化日志、Prometheus 指标
      scheduler.py          #   APScheduler 生命周期
      text.py               #   文本清洗 / 脱敏等工具
    identity/               # 用户、注册登录、刷新轮换、导出、注销、deps
    coaching/               # 教练、标签、服务、排班、预约履约、评价、个案
    growth/                 # 自我教练、情绪日记、打卡、徽章、成长测评
    content/                # 文章、分类、Banner、首页聚合
    community/              # 社群、帖子、评论、成员
    billing/                # 订单、支付、钱包、流水、退款
    notifications/          # 站内通知
    crisis/                 # 危机分级规则（rules.py）与处置（service.py）
    media/                  # 文件上传与本地存储（uploads/）
    admin/                  # 管理后台、审计日志、系统配置、维护任务
    ai/
      mirror/               # AI 心理教练对话（HTTP + 话术/阶段）
      conversations/        # 会话留痕、AI 消息、授权同意
      coach/                # 教练端聊天（含 Socket.IO /chat 命名空间）
      analysis/             # 多模态分析记录、统计与聚合
      voice/                # 语音上行 Socket.IO 事件、上传暂存、TTS 播报
      runtime/              # 各模型封装：sensevoice / emotion2vec / opensmile / fusion / vllm …
      knowledge/            # 卡片知识库检索（BM25 + 重排）
  alembic/                  # 迁移脚本（versions/）
  tests/                    # 回归测试（见下）
  scripts/                  # 运维与开发脚本
  experiments/              # 离线评测、标定与消融实验
  knowledge_base/           # 卡片知识库语料（随代码发布）
  docs/                     # 设计说明、Dify 工作流、实验结论等
```

运行时目录 `uploads/`（上传文件）与 `exports/`（数据导出包）由代码在需要时创建，
不随仓库提交，也**不要手工提交**。

## 接口契约

### 统一信封

除 AI 实验室的独立端点外，所有 `/api/v1/*` 响应均为：

```json
{ "code": "OK", "message": "ok", "data": { }, "traceId": "b3f0…" }
```

- 成功：HTTP 200（创建类 201），`code` 为 `"OK"`；
- 业务错误：`AppError(status_code, code, message, data)` → 相同信封，`code` 形如 `AUTH_INVALID_CREDENTIALS`；
- 参数校验失败：HTTP 400，`code="VALIDATION_ERROR"`，`data.errors=[{field, message}]`；
- 未捕获异常：HTTP 500，`code="INTERNAL_ERROR"`，message 为通用文案（详细堆栈只进日志）；
- 每个响应都带 `X-Request-Id`（请求头有则透传），同时写入访问日志的 `traceId` 字段。

### 字段命名

响应/请求模型统一继承 `app.platform.api.ApiModel`，Python 侧 `snake_case`，JSON 侧 `camelCase`
（`alias_generator` + `populate_by_name`）。新增 schema 不要手写 alias。

### 分页

列表接口返回 `{"items": [...], "total": N, "page": p, "pageSize": s}`（`paginated()` 生成），
查询参数统一 `page` / `pageSize`。

### 鉴权

- `Authorization: Bearer <accessToken>`；access token 默认 120 分钟，refresh token 默认 14 天并轮换；
- 依赖注入集中在 `app.identity.deps`：`get_current_user`、`get_optional_user`、`get_current_coach`、`require_role(...)`；
- 改密码/注销后旧 token 进黑名单（`app.platform.security`），刷新时校验并吊销；
- 生产环境（`DEBUG=false`）强制 `COOKIE_SECURE=true`，refresh token 走 httpOnly Cookie。

### 时区契约

- 数据库连接统一 `SET time_zone = '+00:00'`，时间列存 **naive UTC**，输出 ISO 字符串带 `Z`；
- 「今天」「本月」「排班日」等**业务日期**按 `Asia/Shanghai` 解释，换算用 `app.platform.clock`
  （`business_today`、`business_day_range_utc_naive` 等）；
- 不要对 UTC 的 `created_at` 直接取 `DATE()` 当上海日期。

### 路由分组

`/api/v1` 下按域挂载：`auth`、`users`、`coach`、`coaches`、`appointments`、`tags`、`phrase-library`、
`self-coaching`、`emotion-journals`、`checkins`、`growth-assessments`、`articles`、`categories`、`home`、
`communities`、`notifications`、`orders`、`wallet`、`crisis`、`ai-conversations`、`admin/*`、`platform/*`；
AI 实验室的 `/api/analyze_audio`、`/api/ai_coach/chat` 与 Socket.IO 命名空间 `/`、`/chat` 独立挂载，
返回自有 JSON 结构（便于前端直接消费模型输出），不套统一信封。

## 测试

测试位于 `backend/tests/`，共 46 个文件（45 个 `test_*.py` + `conftest.py`），覆盖接口回归、
单元契约与落库校验。`pyproject.toml` 已配置 `pythonpath = ["."]`，因此在 `backend/` 下
`pytest` 与 `python -m pytest` 都能直接 `import app`。

```bash
cd backend

# 1) 纯单元回归：不加载 conftest、不连数据库（推荐日常使用）
python -m pytest tests -q --noconftest

# 2) 只做收集检查（不执行用例）
python -m pytest tests -q --collect-only

# 3) 数据库集成回归：必须显式指向独立测试库
#    Windows PowerShell 示例
$env:TEST_DATABASE_URL = "mysql+asyncmy://user:pass@127.0.0.1:3306/mindbasic_test"
$env:DATABASE_URL      = "mysql+asyncmy://user:pass@127.0.0.1:3306/mindbasic"
$env:JWT_SECRET_KEY    = "<64 位 hex>"
$env:DEBUG             = "true"
$env:COOKIE_SECURE     = "false"
$env:CORS_ORIGINS      = "http://localhost:5173"
$env:SCHEDULER_ENABLED = "false"
python -m pytest tests -q

# 4) 静态检查
python -m ruff check app tests scripts
```

说明：

- `conftest.py` 在缺少 `TEST_DATABASE_URL` 时会**直接抛错**，防止默认命令误连开发库；
  CI 中若只提供 `DATABASE_URL`，需同时设置 `CI=true`（见 conftest 注释）；
- 测试引擎改用 `NullPool`，避免 `TestClient` 每个模块新建事件循环导致的
  `Event loop is closed`（Windows + Python 3.13 尤甚）；
- 数据库集成用例会写真实表，请务必使用一次性测试库。

## Alembic 用法

```bash
cd backend

python -m alembic upgrade head                     # 应用全部迁移
python -m alembic current                          # 当前版本
python -m alembic history                          # 迁移历史
python -m alembic revision -m "add xxx"            # 手写迁移
python -m alembic revision --autogenerate -m "..."  # 由模型差异生成（生成后必须人工复核）
python -m alembic downgrade -1                     # 回滚一步
python -m alembic upgrade head --sql > schema.sql  # 只导出 SQL（离线）
```

约定：

- 连接串取自 `app.platform.config.settings.database_url`（`alembic/env.py` 不回读 `alembic.ini` 的 `sqlalchemy.url`），
  因此 `.env` 配好即可迁移；
- `target_metadata = Base.metadata`，而模型通过 `app.registry` 显式导入；
  **新增 ORM 模块必须在 `app/registry.py` 补一行 import**，否则 autogenerate 会误判为「表已删除」；
- 迁移脚本用 `op.execute` 执行 MySQL DDL（含 `utf8mb4`、`CHECK` 约束与索引），
  新建表请同时补索引，保持与既有脚本风格一致；
- MySQL DDL 非事务，`upgrade` 中途失败需人工清理已创建对象后重跑；`downgrade` 会 `DROP TABLE`，
  仅用于本地与测试库；
- 当前 `alembic/versions/0001_initial_schema.py` 只包含表结构与索引；需要初始化标签、模板、
  话术库、系统配置、初始管理员等基础数据时，请单独补一个 seed 迁移（不要写进 schema 迁移）。

## 脚本、实验与知识库

### scripts/

| 脚本 | 用途 |
| --- | --- |
| `run_dev.py` | 在任意 cwd 下从后端根目录启动 uvicorn（`app.main:socket_app`） |
| `demo_seed.py` | 写入演示数据（教练、排班、文章、预约），可重复执行 |
| `check_dify.py` | 用 `.env` 的 Dify 配置做端到端自检（不走数据库、不启服务） |
| `sync_kb_cards.py` | 把编辑目录的卡片同步到 `knowledge_base/` 并重建索引 |
| `cleanup_orphan_files.py` | 清理磁盘上未被 `files` 表引用的孤儿文件（`--dry-run` 可预演） |
| `_vc_agent_probe.py` | 视频通话链路探针：登录 → Socket.IO → 上传音频 → 收 ASR/情感/LLM 事件 |
| `backup.sh` | 生产备份示例（mysqldump + 文件目录 + 保留天数） |

```bash
python scripts/check_dify.py --query "我最近总睡不着" --stage goal_setting
python -m app.ai.knowledge.cards query "考前焦虑"      # 卡片检索自检（不套门限）
python -m app.ai.knowledge.cards build                # 强制重建索引
```

### experiments/

离线评测与参数标定，读取 `experiments/data/*.jsonl`，输出 `experiments/results/*`：

- `run_calibration.py`：融合置信度温度标定；
- `run_coach_ab.py`：话术 A/B；
- `run_crisis_eval.py`：危机分级评测（对标注语料跑线上同一份规则）；
- `run_fusion_ablation.py` / `run_weight_tuning.py`：模态融合消融与权重调参；
- `run_runtime_stats.py`：线上留痕的分位数统计（读库）；
- `run_stage_agreement.py`：阶段判定一致性。

结论与证据边界见 `docs/实验结论与证据边界.md`；模型清单与许可证见 `docs/模型清单与许可证.md`。

### knowledge_base/

卡片知识库语料，随代码发布，首次检索时自动建索引：

```
knowledge_base/
  01-安全与边界/    02-技法卡/    03-阶段映射/    04-主题索引/    05-场景入口/    _规范/
```

`docs/卡片知识库接入说明.md` 说明了卡片格式与接入方式；检索实现见 `app/ai/knowledge/cards.py`。

### docs/

| 文档 | 内容 |
| --- | --- |
| `dify-工作流改动说明.md` | 视频通话 Dify 工作流所需的输入/输出契约 |
| `卡片知识库接入说明.md` | 卡片目录结构、字段与索引重建 |
| `实验结论与证据边界.md` | 评测口径、结论与不可外推的边界 |
| `心理教练对话.yml` | 教练对话提示词 / 工作流导出 |
| `模型清单与许可证.md` | 各模型的来源、体积与许可证 |

仓库根目录的 `docs/` 另放产品与架构级文档。

## 环境变量

`.env` 由 `pydantic-settings` 读取（`app/platform/config.py`），AI 相关项另有
`app/ai/config.py`（同样读环境变量，进程启动时求值，改后需重启）。

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | 是 | `mysql+pymysql://用户:密码@主机:3306/mindbasic?charset=utf8mb4`，密码含特殊字符需 URL 编码 |
| `TEST_DATABASE_URL` | 测试必需 | 集成测试专用库，必须与开发库分离；缺失时 `conftest.py` 直接报错 |
| `JWT_SECRET_KEY` | 是 | 随机 64 位 hex（`python -c "import secrets;print(secrets.token_hex(32))"`） |
| `JWT_ALGORITHM` | 否 | 默认 `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 否 | access token 有效期，默认 120 |
| `REFRESH_TOKEN_EXPIRE_DAYS` | 否 | refresh token 有效期，默认 14 |
| `DEBUG` | 否 | 本地 `true`；生产 `false`（同时强制 HTTPS Cookie、输出 HSTS） |
| `COOKIE_SECURE` | 否 | 本地 `false`；生产必须 `true` |
| `CORS_ORIGINS` | 否 | 逗号分隔；生产需显式配置前端域名（Socket.IO 共用此白名单） |
| `LOG_LEVEL` | 否 | 默认 `INFO` |
| `RATE_LIMIT_BACKEND` | 否 | `memory`（单实例，默认）/ `redis`（多实例） |
| `REDIS_URL` | 否 | 限流 / 黑名单 / 缓存切 Redis 时使用 |
| `SCHEDULER_ENABLED` | 否 | 默认 `true`；测试与多实例部署置 `false` |
| `EMAIL_ENABLED` | 否 | `false`（默认）时验证码打印在后端日志，便于联调 |
| `SMTP_HOST/PORT/USER/PASSWORD/FROM` | 否 | 邮箱发送；QQ/163 用 465（SSL），STARTTLS 服务用 587 |
| `EMAIL_CODE_TTL_MINUTES` | 否 | 验证码有效期，默认 10 |
| `DEEPSEEK_API_KEY` | 否 | AI 心理教练；未配置时相关接口返回 503 |
| `DEEPSEEK_BASE_URL/MODEL/TIMEOUT` | 否 | 覆盖项（默认 `api.deepseek.com` / `deepseek-v4-flash` / 90s） |
| `DEEPSEEK_DISABLE_REASONING` | 否 | 默认 `true`；`deepseek-v4-flash` 不关会先输出推理，语音链路首 token 变慢 |
| `DEEPSEEK_MAX_TOKENS` | 否 | 单轮最大生成 token，默认 500 |
| `LLM_RETRIES` | 否 | LLM 连接失败重试次数，默认 3 |
| `FALLBACK_RISK_JUDGE` | 否 | 兜底轮次是否补一次同口径风险自判，默认 `true` |
| `DIFY_API_BASE` / `DIFY_API_KEY` | 否 | Dify 智能体（视频通话 LLM）；Key 必须是 `app-` 开头的**应用密钥**；配置后优先走 Dify，失败按「单轮回退 + 熔断」降级到 DeepSeek |
| `DIFY_TIMEOUT` | 否 | Dify 单轮超时，默认 90s |
| `TTS_VOICE` / `TTS_RATE` | 否 | 语音合成（edge-tts），默认 `zh-CN-XiaoxiaoNeural` / `+0%` |
| `VLM_API_KEY/BASE_URL/MODEL` | 否 | 视频通话视觉理解（OpenAI 兼容 Vision API）；未配置时跳过 |
| `SENSEVOICE_DEVICE` | 否 | `cuda` / `cpu`，留空自动检测 |
| `RELMIND_SENSEVOICE_TIMEOUT` / `RELMIND_OPENSMILE_TIMEOUT` | 否 | 单次推理超时（秒），默认 600 / 300 |
| `PAYMENT_MODE` | 否 | `mock`（余额/模拟支付，默认）/ `disabled` |
| `ORDER_PAY_TIMEOUT_MIN` | 否 | 预约订单支付时限（分钟），默认 15，超时释放时段 |
| `APPT_REFUND_NEAR_PERCENT` | 否 | 临近取消按比例退款，默认 50 |
| `APPT_FREE_CANCEL_HOURS` / `APPT_NEAR_CANCEL_HOURS` / `APPT_NO_SHOW_GRACE_MIN` | 否 | 履约规则窗口（免费取消 / 临近 / 未赴约判定） |
| `CRISIS_KEYWORDS` | 否 | 危机检测关键词（逗号分隔），默认内置列表 |

## 常见问题

- **启动报「配置校验失败」**：检查 `DATABASE_URL`、`JWT_SECRET_KEY`；生产再检查 `COOKIE_SECURE`、`CORS_ORIGINS`。
- **迁移报 `Duplicate column` / `Table already exists`**：MySQL DDL 非事务，清理已创建对象后重跑 `upgrade`。
- **`ModuleNotFoundError: No module named 'app'`**：确认在 `backend/` 目录下执行，且用 `python -m pytest`
  （或保留 `pyproject.toml` 中的 `pythonpath = ["."]`）。
- **`conftest.py` 报「数据库集成测试需要 TEST_DATABASE_URL」**：设置 `TEST_DATABASE_URL`，
  或改用 `--noconftest` 跑纯单元回归。
- **验证码收不到**：`EMAIL_ENABLED=false` 时看后端日志；`true` 时检查授权码与端口（QQ 465 SSL）。
- **语音转文字失败**：先看启动日志与 `/api/analyze_audio/config_check` 中的 `sensevoice.loaded`；
  未加载通常是内存不足或首次下载未完成，释放内存后调 `/api/analyze_audio/warmup`。
- **AI 教练返回 503**：`.env` 未配置 `DEEPSEEK_API_KEY` 或 Key 失效。
- **`[llm] Insufficient Balance`**：DeepSeek 账号余额不足，充值或换 Key，不是程序问题。
- **回复里没有卡片内容 / 知识库 0 命中**：确认 `knowledge_base/` 目录存在且启动日志有「索引已重建」；
  自检 `python -m app.ai.knowledge.cards query "..."`，强制重建用 `python scripts/sync_kb_cards.py`。
- **时区对不上**：见上文「时区契约」；应用连接统一 `SET time_zone = '+00:00'`，业务日按 `Asia/Shanghai` 换算。
- **服务进程被系统杀掉**：多为内存耗尽（模型常驻 + 系统占用），关闭大内存程序或加内存；
  生产只用单 worker + HTTPS 反代（模型常驻，勿多 worker）。
- **测试退出时 torch 日志报错**：确认 `app.main` 导入期不加载 torch/tensorflow（懒加载）。