# MindBasic 接口清单

本文件由服务端 OpenAPI 描述生成，与运行中的应用保持一致。共 **175** 个 HTTP 操作。

## 约定

- 基础路径：`/api/v1`（AI 通话与语音实验接口除外，见文末「其他」）。
- 认证：`Authorization: Bearer <access_token>`；刷新令牌写入 `refresh_token` HttpOnly Cookie。
- 响应信封：`{"code": 0, "message": "success", "data": ..., "traceId": "..."}`；分页数据额外含 `page`、`pageSize`、`total`、`totalPages`、`hasMore`。
- 错误码：`0` 成功；`400xx` 参数/业务校验；`401xx` 未认证或令牌失效；`403xx` 权限不足；`404xx` 资源不存在；`429xx` 触发限流；`500xx` 服务端异常。HTTP 状态码与 code 前三位一致。
- 时间：请求与响应中的业务时间均为东八区，序列化为带 `+08:00` 的 ISO 8601 字符串；数据库存储为 UTC。

## 认证（7）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/auth/email-code` | Request Email Code |
| POST | `/api/v1/auth/email-login` | Login By Email |
| POST | `/api/v1/auth/login` | Login |
| POST | `/api/v1/auth/logout` | Logout |
| POST | `/api/v1/auth/refresh` | Refresh |
| POST | `/api/v1/auth/register` | Register |
| POST | `/api/v1/auth/reset-password` | Reset Password Endpoint |

## 用户资料（11）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/users/me` | Get Me |
| PATCH | `/api/v1/users/me` | Patch Me |
| GET | `/api/v1/users/me/badges` | My Badges Endpoint |
| POST | `/api/v1/users/me/data-export` | Create My Data Export |
| GET | `/api/v1/users/me/data-exports` | My Data Exports |
| GET | `/api/v1/users/me/data-exports/{export_id}/download` | Download My Data Export |
| POST | `/api/v1/users/me/deactivate` | Deactivate Me |
| POST | `/api/v1/users/me/delete` | Delete Me |
| POST | `/api/v1/users/me/email` | Bind My Email |
| GET | `/api/v1/users/me/favorites` | My Favorites |
| POST | `/api/v1/users/me/password` | Change My Password |

## 自我教练记录（6）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/self-coaching/records` | List Records |
| POST | `/api/v1/self-coaching/records` | Create Record |
| GET | `/api/v1/self-coaching/records/{record_id}` | Get Record |
| PATCH | `/api/v1/self-coaching/records/{record_id}` | Patch Record |
| GET | `/api/v1/self-coaching/templates` | Get Templates |
| GET | `/api/v1/self-coaching/templates/{template_id}` | Get Template |

## 情绪日记（6）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/emotion-journals` | List Journals |
| POST | `/api/v1/emotion-journals` | Create Journal |
| GET | `/api/v1/emotion-journals/calendar` | Journal Calendar |
| GET | `/api/v1/emotion-journals/trend` | Journal Trend |
| DELETE | `/api/v1/emotion-journals/{journal_id}` | Delete Journal |
| GET | `/api/v1/emotion-journals/{journal_id}` | Get Journal |

## 首页（2）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/home` | Get Home |
| GET | `/api/v1/home/banners` | Get Banners Endpoint |

## 教练工作台（28）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/coach/appointments` | Coach Appointments |
| POST | `/api/v1/coach/appointments/{appointment_id}/cancel` | Coach Cancel |
| POST | `/api/v1/coach/appointments/{appointment_id}/complete` | Coach Complete |
| POST | `/api/v1/coach/appointments/{appointment_id}/confirm` | Coach Confirm |
| GET | `/api/v1/coach/cases` | Coach Cases |
| POST | `/api/v1/coach/cases` | Coach Create Case |
| GET | `/api/v1/coach/cases/export` | Coach Cases Export |
| GET | `/api/v1/coach/cases/stats` | Coach Case Stats |
| DELETE | `/api/v1/coach/cases/{case_id}` | Coach Delete Case |
| GET | `/api/v1/coach/cases/{case_id}` | Coach Case Detail |
| PATCH | `/api/v1/coach/cases/{case_id}` | Coach Update Case |
| GET | `/api/v1/coach/clients` | Coach Clients |
| PATCH | `/api/v1/coach/clients/{relation_id}` | Coach Update Client |
| GET | `/api/v1/coach/phrases` | Coach Phrases Endpoint |
| POST | `/api/v1/coach/phrases` | Coach Create Phrase Endpoint |
| POST | `/api/v1/coach/phrases/save` | Coach Save Phrase |
| DELETE | `/api/v1/coach/phrases/{phrase_id}` | Coach Delete Phrase Endpoint |
| PATCH | `/api/v1/coach/phrases/{phrase_id}` | Coach Update Phrase Endpoint |
| GET | `/api/v1/coach/profile` | Get Profile |
| PATCH | `/api/v1/coach/profile` | Patch Profile |
| POST | `/api/v1/coach/profile` | Submit Profile |
| POST | `/api/v1/coach/profile/submit-audit` | Resubmit Audit |
| GET | `/api/v1/coach/reviews` | Coach Reviews Endpoint |
| GET | `/api/v1/coach/services` | Coach Services |
| POST | `/api/v1/coach/services` | Coach Create Service |
| PATCH | `/api/v1/coach/services/{service_id}` | Coach Update Service |
| GET | `/api/v1/coach/slots` | Coach Slots |
| PUT | `/api/v1/coach/slots` | Coach Replace Slots |

## phrase-library（1）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/phrase-library` | Platform Phrases Endpoint |

## 运营后台（41）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/admin/article-categories` | Admin Categories |
| POST | `/api/v1/admin/article-categories` | Admin Create Category |
| DELETE | `/api/v1/admin/article-categories/{category_id}` | Admin Delete Category |
| PATCH | `/api/v1/admin/article-categories/{category_id}` | Admin Update Category |
| GET | `/api/v1/admin/articles` | Admin Articles |
| POST | `/api/v1/admin/articles` | Admin Create Article |
| DELETE | `/api/v1/admin/articles/{article_id}` | Admin Delete Article |
| PATCH | `/api/v1/admin/articles/{article_id}` | Admin Update Article |
| GET | `/api/v1/admin/audit-logs` | Admin Audit Logs |
| GET | `/api/v1/admin/banners` | Admin Banners |
| POST | `/api/v1/admin/banners` | Admin Create Banner |
| DELETE | `/api/v1/admin/banners/{banner_id}` | Admin Delete Banner |
| PATCH | `/api/v1/admin/banners/{banner_id}` | Admin Update Banner |
| GET | `/api/v1/admin/coach-audits` | List Audits Endpoint |
| GET | `/api/v1/admin/coach-audits/{audit_id}` | Audit Detail |
| POST | `/api/v1/admin/coach-audits/{audit_id}/approve` | Approve |
| POST | `/api/v1/admin/coach-audits/{audit_id}/reject` | Reject |
| GET | `/api/v1/admin/communities` | Admin Communities |
| PATCH | `/api/v1/admin/communities/{community_id}/status` | Admin Community Status |
| GET | `/api/v1/admin/crisis-flags` | Admin Crisis List |
| GET | `/api/v1/admin/crisis-flags/{crisis_id}` | Admin Crisis Detail |
| POST | `/api/v1/admin/crisis-flags/{crisis_id}/assign` | Admin Crisis Assign |
| POST | `/api/v1/admin/crisis-flags/{crisis_id}/follow-up` | Admin Crisis Follow Up |
| POST | `/api/v1/admin/crisis-flags/{crisis_id}/resolve` | Admin Crisis Resolve |
| GET | `/api/v1/admin/feedback-lib` | Admin Feedback |
| POST | `/api/v1/admin/feedback-lib` | Admin Create Feedback |
| DELETE | `/api/v1/admin/feedback-lib/{item_id}` | Admin Delete Feedback |
| PATCH | `/api/v1/admin/feedback-lib/{item_id}` | Admin Update Feedback |
| GET | `/api/v1/admin/orders` | Admin List Orders |
| POST | `/api/v1/admin/orders/{order_id}/refund` | Admin Refund Order |
| GET | `/api/v1/admin/stats` | Admin Stats |
| GET | `/api/v1/admin/stats/multimodal` | Multimodal Stats |
| GET | `/api/v1/admin/system-configs` | Admin System Configs |
| PUT | `/api/v1/admin/system-configs` | Admin Update System Configs |
| GET | `/api/v1/admin/tags` | Admin Tags |
| POST | `/api/v1/admin/tags` | Admin Create Tag |
| DELETE | `/api/v1/admin/tags/{tag_id}` | Admin Delete Tag |
| PATCH | `/api/v1/admin/tags/{tag_id}` | Admin Update Tag |
| GET | `/api/v1/admin/users` | Admin Users |
| PATCH | `/api/v1/admin/users/{user_id}/status` | Admin User Status |
| POST | `/api/v1/admin/wallet/grant` | Admin Grant Wallet |

## 预约（7）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/appointments` | Book Appointment |
| GET | `/api/v1/appointments/mine` | My Appointments |
| POST | `/api/v1/appointments/{appointment_id}/cancel` | Cancel Appointment |
| POST | `/api/v1/appointments/{appointment_id}/no-show` | Mark No Show Route |
| POST | `/api/v1/appointments/{appointment_id}/reschedule` | Reschedule Appointment Route |
| GET | `/api/v1/appointments/{appointment_id}/review` | My Appointment Review |
| POST | `/api/v1/appointments/{appointment_id}/review` | Review Appointment |

## 教练（4）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/coaches` | List Coaches |
| GET | `/api/v1/coaches/{coach_id}` | Coach Detail |
| GET | `/api/v1/coaches/{coach_id}/reviews` | Coach Reviews Endpoint |
| GET | `/api/v1/coaches/{coach_id}/slots` | Coach Slots |

## 标签（1）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/tags` | List Tags |

## 文件（2）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/files` | Upload File |
| GET | `/api/v1/files/{file_id}/content` | Download File |

## 成长测评（4）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/growth-assessments` | History |
| POST | `/api/v1/growth-assessments` | Submit |
| GET | `/api/v1/growth-assessments/template` | Assessment Template |
| GET | `/api/v1/growth-assessments/{result_id}` | Detail |

## check-ins（5）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/check-ins` | My Checkins Endpoint |
| POST | `/api/v1/check-ins` | Daily Check In |
| GET | `/api/v1/check-ins/action` | Latest Action Adjustment |
| GET | `/api/v1/check-ins/leaderboard` | Leaderboard Endpoint |
| GET | `/api/v1/check-ins/stats` | Stats Endpoint |

## 社区（15）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/communities` | Community List |
| POST | `/api/v1/communities` | Community Create |
| GET | `/api/v1/communities/mine` | My Communities |
| GET | `/api/v1/communities/{community_id}` | Community Detail |
| PATCH | `/api/v1/communities/{community_id}` | Community Update |
| POST | `/api/v1/communities/{community_id}/join` | Community Join |
| POST | `/api/v1/communities/{community_id}/leave` | Community Leave |
| GET | `/api/v1/communities/{community_id}/posts` | Post List |
| POST | `/api/v1/communities/{community_id}/posts` | Post Create |
| DELETE | `/api/v1/communities/{community_id}/posts/{post_id}` | Post Delete |
| GET | `/api/v1/communities/{community_id}/posts/{post_id}` | Post Detail |
| POST | `/api/v1/communities/{community_id}/posts/{post_id}/comments` | Comment Create |
| DELETE | `/api/v1/communities/{community_id}/posts/{post_id}/comments/{comment_id}` | Comment Delete |
| POST | `/api/v1/communities/{community_id}/posts/{post_id}/like` | Post Like |
| PATCH | `/api/v1/communities/{community_id}/posts/{post_id}/pin` | Post Pin |

## 通知（4）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/notifications` | My Notifications |
| POST | `/api/v1/notifications/read-all` | Read All |
| GET | `/api/v1/notifications/unread-count` | Unread |
| POST | `/api/v1/notifications/{notification_id}/read` | Read One |

## 平台配置（2）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/platform/agreement` | Platform Agreement |
| GET | `/api/v1/platform/config` | Platform Config |

## 文章（3）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/articles` | List Articles |
| GET | `/api/v1/articles/{article_id}` | Article Detail |
| POST | `/api/v1/articles/{article_id}/favorite` | Favorite Article |

## 文章分类（1）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/article-categories` | Article Categories |

## 订单（4）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/orders` | My Orders |
| POST | `/api/v1/orders/expire-sweep` | Expire Sweep Route |
| GET | `/api/v1/orders/{order_no}` | Order Detail |
| POST | `/api/v1/orders/{order_no}/pay` | Pay Order Route |

## 钱包（3）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/wallet` | My Wallet |
| POST | `/api/v1/wallet/topup` | Topup Wallet |
| GET | `/api/v1/wallet/transactions` | Wallet Transactions |

## AI 会话与证据（5）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/ai-conversations` | My Ai Conversations |
| DELETE | `/api/v1/ai-conversations/{conversation_id}` | Ai Conversation Delete |
| GET | `/api/v1/ai-conversations/{conversation_id}` | Ai Conversation Detail |
| POST | `/api/v1/ai-conversations/{conversation_id}/summary` | Ai Conversation Summary |
| POST | `/api/v1/ai-conversations/{conversation_id}/summary/confirm` | Ai Conversation Summary Confirm |

## analyze_audio（3）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/analyze_audio` | Analyze Audio |
| GET | `/api/analyze_audio/config_check` | Config Check |
| POST | `/api/analyze_audio/warmup` | Warmup |

## vc_audio_upload（1）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/vc_audio_upload` | Vc Audio Upload |

## AI 自我教练（1）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/ai_coach/chat` | Chat |

## AI 教练对话（6）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/chat/conversations` | My Conversations |
| POST | `/api/v1/chat/conversations` | Start Conversation |
| GET | `/api/v1/chat/conversations/{conversation_id}/messages` | Conversation Messages |
| POST | `/api/v1/chat/conversations/{conversation_id}/messages` | Create Message |
| POST | `/api/v1/chat/conversations/{conversation_id}/read` | Read Conversation |
| GET | `/api/v1/chat/unread-count` | Chat Unread |

## 系统（2）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | Health |
| GET | `/health/ready` | Health Ready |

## 实时通话事件（Socket.IO）

命名空间 `/`，握手时通过 `auth.token` 传递访问令牌。事件：
`connect`、`disconnect`、`upload_frame`、`upload_audio`、`vc_start`、`vc_consent`、`vc_stop`、
`vc_audio_chunk`、`vc_audio_end`、`vc_interrupt`、`vc_update_frame`、`vc_update_emotion`、`vc_clear_history`。
服务端下行事件包括 `vc_ready`、`vc_llm_token`、`vc_tts_chunk`、`vc_emotion`、`vc_risk`、`vc_consent_updated` 等，详见 `backend/app/ai/voice/socket_events.py`。
