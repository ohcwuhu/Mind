# 架构设计

## 1. 分层

```
HTTP / Socket.IO
      │
   routes        参数校验、鉴权依赖、HTTP 语义（状态码、响应信封）
      │
   service       业务规则、事务边界、跨域编排
      │
   models        SQLAlchemy 映射，只描述持久化结构
      │
  platform       配置、数据库会话、安全、错误、限流、缓存、日志、任务
```

约束：

1. `routes` 不写业务判断，只做参数解析、调用 service、组装响应。
2. `service` 不感知 HTTP，不直接读 `Request`，错误统一抛 `AppError` 子类。
3. 跨域调用只允许「服务级接口」，禁止跨域直接操作对方的 ORM 查询集。
4. `platform` 不得反向依赖任何业务域。
5. 所有建表语句只来自 `models`，表结构由 Alembic 迁移维护。

## 2. 业务域

| 域 | 职责 | 关键表 |
| --- | --- | --- |
| `identity` | 注册登录、令牌、邮箱验证码、注销与数据导出 | users、refresh_tokens、email_verification_codes、data_exports |
| `coaching` | 教练档案、服务、时段、预约、履约、评价、案例 | coach_profiles、services、coach_slots、appointments、reviews、case_records |
| `growth` | 情绪日记、打卡、成长测评、自我教练 | emotion_journals、checkins、growth_assessments、self_coaching_sessions |
| `community` | 社区板块、帖子、评论、点赞 | communities、posts、comments、post_likes |
| `content` | 文章、分类、收藏、首页运营位 | articles、article_categories、banners |
| `billing` | 钱包、订单、支付、退款、客户关系 | wallets、orders、payments、refunds |
| `crisis` | 危机词表与分级、工单、跟进 | crisis_flags、crisis_follow_ups |
| `notifications` | 站内通知 | notifications |
| `media` | 上传文件元数据与磁盘存储 | file_uploads |
| `ai.coach` | 文本对话教练、会话与消息 | chat_conversations、chat_messages |
| `ai.conversations` | 通话留痕与知情同意 | ai_conversations、ai_messages、consent_records |
| `ai.voice` | 语音识别、情绪识别、融合、TTS、实时通话 | —（内存会话，落库走 ai.conversations） |
| `ai.knowledge` | 知识库卡片检索与提示词兜底 | —（读取 knowledge_base 语料） |
| `ai.runtime` | 供应商选择、熔断、风险研判、置信度校准 | —（配置驱动） |
| `ai.analysis` | 多模态分析记录与质量统计 | multimodal_analysis_records |
| `admin` | 后台账号、内容治理、审计、系统配置 | admin_action_logs、audit_logs、system_configs |

## 3. 请求管线

1. `TraceIdMiddleware` 为每个请求生成 `traceId`，写入响应头与日志上下文。
2. `CORSMiddleware` 按 `CORS_ORIGINS` 放行。
3. 限流依赖按「用户 + 路由」维度计数，超限返回 429。
4. 路由依赖 `get_current_user` 解析 Bearer 令牌，校验黑名单与过期时间。
5. 业务异常由统一异常处理器转换为 `{code, message, data, traceId}`。
6. 未捕获异常记录堆栈并返回 500，响应体不暴露内部细节。

## 4. 实时通话

```
浏览器 ──Socket.IO──▶ vc_start / vc_audio_chunk / vc_audio_end
                          │
                     会话状态机（ai.voice.session）
                          │
      ASR ─▶ 文本情绪 ─┐
     声学情绪 ─────────┼─▶ 融合（带置信度校准）─▶ 风险分级 ─▶ LLM 回复
     面部表情 ─────────┘                                   │
                                                     TTS 音频帧 ─▶ 浏览器
```

- 会话保存在进程内字典，键为 `conversation_id`；进程重启即失效，属预期行为。
- 每轮结束写入 `ai_conversations` / `ai_messages`，用于留痕与质量分析。
- 前端 75 秒无语音主动结束；服务端另有兜底超时，覆盖标签页被挂起的情况。

## 5. 数据一致性

- 写操作以 service 方法为事务边界，跨表写入在同一 `AsyncSession` 内完成。
- 金额使用 `Decimal`，禁止浮点参与结算。
- 删除账号为软删除 + 异步清理：先标记，再由定时任务清理关联数据与文件。
- 所有时间以 UTC 存储，展示时按前端时区转换。

## 6. 可观测性

- 结构化 JSON 日志，字段：`ts`、`level`、`logger`、`message`、`trace_id`、`user_id`。
- `/metrics` 暴露 Prometheus 指标：请求数、时延直方图、限流命中、LLM 调用结果。
- 健康检查 `/health` 返回进程状态与数据库连通性。