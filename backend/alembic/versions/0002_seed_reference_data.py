"""seed reference data: 种子 / 参考数据合并

把旧库 10 个数据迁移里的种子与参考数据合并成一次迁移，值逐字保留（中文、JSON 字面量、
布尔 / 整型字面量、显式 id）：标签、自我教练模板与步骤、情绪反馈话术、初始管理员、
文章分类、成长测评量表与题目、徽章、平台话术、系统配置、默认社群，以及旧迁移中针对
历史行的回填 UPDATE（全新库上是 no-op）。

来源迁移（旧库 alembic/versions）：
fcc962131e77_seed_initial_data（标签 / 模板 / 步骤 / 话术 / 初始管理员）、
7d66bfa7894f_seed_article_categories、9b4a2c7d1e6f_add_growth_assessments、
9e50587faa5e_add_checkins_badges_phrases、c1d2e3f4a5b6_add_service_agreement、
c3a5d7e9f1b2_add_communities、d2e3f4a5b6c7_add_ai_disclaimer、
f7a3c9e1b2d4_seed_system_configs、d7e8f9a0b1c2_add_ai_evidence_ledgers（support_hint）、
c8d2e4f6a0b1_add_case_content 与 c4e8f1a2b3d6_add_appointment_snapshots（回填 UPDATE）。

本文件只做数据、不建表：表结构见 0001_initial_schema（55 张表）。

幂等：每个插入块先按显式主键（system_configs 用唯一键 config_key）删除本文件负责的行，
再执行 bulk_insert，因此重复 upgrade 不会因主键 / 唯一键冲突中断；downgrade 按相反顺序
删除同一批行，不使用 TRUNCATE、不触碰其他来源的数据。被 RESTRICT 外键引用的参考行
（量表模板 / 模板 / 管理员）在库中已有业务数据时保留，交由外键约束保护。

Revision ID: 0002_seed_reference_data
Revises: 0001_initial_schema
Create Date: 2026-12-01
"""

# ruff: noqa: E501

import json

from alembic import op
import sqlalchemy as sa


revision = "0002_seed_reference_data"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


class _Json(sa.types.TypeDecorator):
    """JSON 列：在线时由 JSON 类型序列化绑定，离线（--sql）时渲染成 MySQL JSON 字面量。

    迁移必须自包含（不能 import 应用模型），而 sa.JSON 在离线模式下没有 literal 渲染器，
    会抛 CompileError: No literal value renderer is available for literal value ... with datatype JSON，
    所以这里补一个最小的 TypeDecorator，只影响字面量渲染，不改动写入的值。

    反斜杠不在本方法里转义：MySQLCompiler.render_literal_value 会对渲染结果统一做
    value.replace("\\", "\\\\")（见 sqlalchemy/dialects/mysql/base.py），这里再转一次
    会把 JSON 的 \\n 变成字面量 \\n，导致入库后不是换行。
    """

    impl = sa.types.JSON
    cache_ok = True

    def literal_processor(self, dialect):
        def process(value):
            text = json.dumps(value, ensure_ascii=False)
            return "'" + text.replace("'", "''") + "'"

        return process


_DELETE_SYSTEM_CONFIGS = (
    "DELETE FROM system_configs WHERE config_key IN ("
    "'platform_name', 'hotline', 'emergency_hint', 'disclaimer', "
    "'ai_disclaimer', 'agreement_version', 'agreement_content', 'support_hint')"
)

_DELETE_SEED_ADMIN = (
    "DELETE FROM users WHERE id = 1 AND phone = '13800138000' "
    "AND NOT EXISTS (SELECT 1 FROM admin_action_logs WHERE admin_id = 1) "
    "AND NOT EXISTS (SELECT 1 FROM coach_audits WHERE admin_id = 1) "
    "AND NOT EXISTS (SELECT 1 FROM appointments WHERE user_id = 1)"
)

_LIKERT_OPTIONS = [
    {"value": 1, "label": "几乎从不"},
    {"value": 2, "label": "偶尔"},
    {"value": 3, "label": "有时"},
    {"value": 4, "label": "经常"},
    {"value": 5, "label": "几乎总是"},
]

_AGREEMENT_CONTENT = """## 一、平台定位与资质边界

MindBasic 是一个「心理教练 / 成长辅导」自助平台，提供在线教练对话、自我教练工具、情绪记录与成长陪伴服务。

本平台**不提供心理咨询、心理治疗或医疗诊断服务**，不替代执业医师、心理咨询师或精神科医生的专业意见。如你正在接受治疗或存在疑似心理疾病症状，请及时前往正规医疗机构就诊。

## 二、AI 生成内容说明

自我教练等场景由人工智能生成回复。AI 生成内容仅用于自助陪伴与自我探索，不构成专业意见；回复可能存在不准确或不完整的情况，请结合自身情况理性使用。

## 三、危机与紧急情况

如你正处于心理危机或紧急状态（如自伤、自杀念头），请立即拨打全国心理援助热线 **12356**，或前往就近医疗机构/急诊寻求帮助，不要依赖平台回复。

## 四、服务约定

- 正式服务前可免费沟通（额度有限），正式预约需先支付并遵守取消/爽约规则；
- 平台教练为成长辅导方向的心理教练，非医疗机构执业人员；
- 平台提供风险提示与转介指引，但不对用户个人决策的后果承担责任。

## 五、用户责任

- 如实描述需求，不利用平台从事违法违规活动；
- 未成年人应在监护人指导下使用平台服务。

## 六、协议版本与更新

本协议当前版本为 **v1**，自发布之日起生效。平台更新协议时，会提示你重新确认。"""


def _delete_ids(table: str, first: int, last: int) -> None:
    """按显式主键区间删除本文件负责的行（upgrade 幂等与 downgrade 共用）。"""
    op.execute(sa.text(f"DELETE FROM {table} WHERE id BETWEEN {first} AND {last}"))


def upgrade() -> None:
    """写入全部种子 / 参考数据。"""
    # ---------- 1) 标签体系：擅长领域 FIELD（1-6）+ 服务人群 AUDIENCE（7-12） ----------
    _delete_ids("tags", 1, 12)
    tags = sa.table(
        "tags",
        sa.column("id", sa.BigInteger),
        sa.column("name", sa.String),
        sa.column("type", sa.String),
        sa.column("sort_order", sa.Integer),
        sa.column("is_enabled", sa.Boolean),
    )
    op.bulk_insert(tags, [
        # 擅长领域 FIELD
        {"id": 1, "name": "考前焦虑", "type": "FIELD", "sort_order": 1, "is_enabled": True},
        {"id": 2, "name": "职场压力", "type": "FIELD", "sort_order": 2, "is_enabled": True},
        {"id": 3, "name": "亲子沟通", "type": "FIELD", "sort_order": 3, "is_enabled": True},
        {"id": 4, "name": "情绪低落", "type": "FIELD", "sort_order": 4, "is_enabled": True},
        {"id": 5, "name": "目标规划", "type": "FIELD", "sort_order": 5, "is_enabled": True},
        {"id": 6, "name": "个人成长", "type": "FIELD", "sort_order": 6, "is_enabled": True},
        # 服务人群 AUDIENCE
        {"id": 7, "name": "青少年", "type": "AUDIENCE", "sort_order": 1, "is_enabled": True},
        {"id": 8, "name": "高考考研学生", "type": "AUDIENCE", "sort_order": 2, "is_enabled": True},
        {"id": 9, "name": "家长", "type": "AUDIENCE", "sort_order": 3, "is_enabled": True},
        {"id": 10, "name": "职场人士", "type": "AUDIENCE", "sort_order": 4, "is_enabled": True},
        {"id": 11, "name": "产后女性", "type": "AUDIENCE", "sort_order": 5, "is_enabled": True},
        {"id": 12, "name": "中老年", "type": "AUDIENCE", "sort_order": 6, "is_enabled": True},
    ])

    # ---------- 2) 自我教练模板（5 套） ----------
    _delete_ids("coaching_templates", 1, 5)
    coaching_templates = sa.table(
        "coaching_templates",
        sa.column("id", sa.BigInteger),
        sa.column("name", sa.String),
        sa.column("scene", sa.String),
        sa.column("description", sa.String),
        sa.column("is_enabled", sa.Boolean),
        sa.column("sort_order", sa.Integer),
    )
    op.bulk_insert(coaching_templates, [
        {"id": 1, "name": "考前焦虑调节", "scene": "考前焦虑", "description": "面对考试前的紧张与压力，梳理状态、找回资源", "is_enabled": True, "sort_order": 1},
        {"id": 2, "name": "职场压力缓解", "scene": "职场压力", "description": "应对职场中的压力情境，重建从容与掌控感", "is_enabled": True, "sort_order": 2},
        {"id": 3, "name": "亲子沟通探索", "scene": "亲子沟通", "description": "改善与孩子的沟通方式，看见彼此的需要", "is_enabled": True, "sort_order": 3},
        {"id": 4, "name": "情绪低落调整", "scene": "情绪低落", "description": "接纳当下的低落，找回属于自己的力量", "is_enabled": True, "sort_order": 4},
        {"id": 5, "name": "目标规划梳理", "scene": "目标规划", "description": "把想法落成行动，找到第一步的方向", "is_enabled": True, "sort_order": 5},
    ])

    # ---------- 3) 模板步骤（四步：现状 → 理想 → 资源 → 行动，5 × 4 = 20 行） ----------
    _delete_ids("template_steps", 1, 20)
    template_steps = sa.table(
        "template_steps",
        sa.column("id", sa.BigInteger),
        sa.column("template_id", sa.BigInteger),
        sa.column("step_key", sa.String),
        sa.column("step_name", sa.String),
        sa.column("question", sa.Text),
        sa.column("placeholder", sa.String),
        sa.column("sort_order", sa.Integer),
    )
    op.bulk_insert(template_steps, [
        # 模板1 考前焦虑调节
        {"id": 1, "template_id": 1, "step_key": "STATUS", "step_name": "现状描述", "question": "如果为现在的状态起个名字，你会怎么称呼它？它最影响你的是哪一部分？", "placeholder": "写下此刻的状态...", "sort_order": 1},
        {"id": 2, "template_id": 1, "step_key": "IDEAL", "step_name": "理想状态", "question": "想象考前自己状态平稳的画面，那会是一种什么感觉？你理想中的状态是什么样的？", "placeholder": "描述你理想中的状态...", "sort_order": 2},
        {"id": 3, "template_id": 1, "step_key": "RESOURCES", "step_name": "资源盘点", "question": "回顾过去，你曾经有哪些应对紧张、顺利坚持下来的经验？身边有哪些人可以支持你？", "placeholder": "列出你的资源与经验...", "sort_order": 3},
        {"id": 4, "template_id": 1, "step_key": "ACTION", "step_name": "小行动制定", "question": "从明天开始，哪一件小事能让你离理想状态更近一步？它会在什么时候发生？", "placeholder": "写下一件可执行的小行动...", "sort_order": 4},
        # 模板2 职场压力缓解
        {"id": 5, "template_id": 2, "step_key": "STATUS", "step_name": "现状描述", "question": "最近哪件事最让你感到压力？如果把它放进一个画面，你会怎么描述？", "placeholder": "写下此刻的状态...", "sort_order": 1},
        {"id": 6, "template_id": 2, "step_key": "IDEAL", "step_name": "理想状态", "question": "如果工作状态更从容，那会是什么样子？你希望自己在那里面扮演什么角色？", "placeholder": "描述你理想中的状态...", "sort_order": 2},
        {"id": 7, "template_id": 2, "step_key": "RESOURCES", "step_name": "资源盘点", "question": "过去你渡过类似压力时，靠的是什么优势或方法？同事或团队中谁是你的支持资源？", "placeholder": "列出你的资源与经验...", "sort_order": 3},
        {"id": 8, "template_id": 2, "step_key": "ACTION", "step_name": "小行动制定", "question": "本周你能做的最小的一个调整是什么？你怎么判断它有效？", "placeholder": "写下一件可执行的小行动...", "sort_order": 4},
        # 模板3 亲子沟通探索
        {"id": 9, "template_id": 3, "step_key": "STATUS", "step_name": "现状描述", "question": "最近一次和孩子的沟通中，你最在意的是什么？那一刻你感受到的是什么？", "placeholder": "写下此刻的状态...", "sort_order": 1},
        {"id": 10, "template_id": 3, "step_key": "IDEAL", "step_name": "理想状态", "question": "你理想中的亲子相处画面是什么样的？那时的你会是什么状态？", "placeholder": "描述你理想中的状态...", "sort_order": 2},
        {"id": 11, "template_id": 3, "step_key": "RESOURCES", "step_name": "资源盘点", "question": "你和孩子之间有过哪些顺畅的时刻？当时你做了什么，让孩子愿意靠近你？", "placeholder": "列出你的资源与经验...", "sort_order": 3},
        {"id": 12, "template_id": 3, "step_key": "ACTION", "step_name": "小行动制定", "question": "这周为你们安排一个\u201c不赶时间\u201d的相处时刻，你会选什么方式？", "placeholder": "写下一件可执行的小行动...", "sort_order": 4},
        # 模板4 情绪低落调整
        {"id": 13, "template_id": 4, "step_key": "STATUS", "step_name": "现状描述", "question": "如果用一幅画面形容现在的状态，它会是什么样子？你注意到了什么？", "placeholder": "写下此刻的状态...", "sort_order": 1},
        {"id": 14, "template_id": 4, "step_key": "IDEAL", "step_name": "理想状态", "question": "当你走出这段低落，你希望自己首先恢复的是什么？那时的生活会有什么不同？", "placeholder": "描述你理想中的状态...", "sort_order": 2},
        {"id": 15, "template_id": 4, "step_key": "RESOURCES", "step_name": "资源盘点", "question": "过去让你感觉好一些的事情有哪些？哪些人、哪些地方曾给过你力量？", "placeholder": "列出你的资源与经验...", "sort_order": 3},
        {"id": 16, "template_id": 4, "step_key": "ACTION", "step_name": "小行动制定", "question": "今天或明天，做一件能让自己感到\u201c我还可以\u201d的小事，你会选哪一件？", "placeholder": "写下一件可执行的小行动...", "sort_order": 4},
        # 模板5 目标规划梳理
        {"id": 17, "template_id": 5, "step_key": "STATUS", "step_name": "现状描述", "question": "你现在最想推进的目标是什么？它对你为什么重要？", "placeholder": "写下此刻的状态...", "sort_order": 1},
        {"id": 18, "template_id": 5, "step_key": "IDEAL", "step_name": "理想状态", "question": "如果三个月后这个目标有了进展，那时的你会是什么样？你会看到什么变化？", "placeholder": "描述你理想中的状态...", "sort_order": 2},
        {"id": 19, "template_id": 5, "step_key": "RESOURCES", "step_name": "资源盘点", "question": "你已经具备哪些条件、能力或人脉能帮你实现它？过去完成类似目标时你靠的是什么？", "placeholder": "列出你的资源与经验...", "sort_order": 3},
        {"id": 20, "template_id": 5, "step_key": "ACTION", "step_name": "小行动制定", "question": "把目标拆成一个 7 天内能完成的第一步，它会是什么？完成后你用什么标准判断\u201c做到了\u201d？", "placeholder": "写下一件可执行的小行动...", "sort_order": 4},
    ])

    # ---------- 4) 情绪反馈话术库（6 类情绪 × 3 条 = 18 行） ----------
    _delete_ids("emotion_feedback_lib", 1, 18)
    emotion_feedback_lib = sa.table(
        "emotion_feedback_lib",
        sa.column("id", sa.BigInteger),
        sa.column("mood_type", sa.String),
        sa.column("content", sa.String),
        sa.column("is_enabled", sa.Boolean),
        sa.column("sort_order", sa.Integer),
    )
    op.bulk_insert(emotion_feedback_lib, [
        {"id": 1, "mood_type": "CALM", "content": "平静本身就是一种力量，愿你把这份安定带到接下来的事情里。", "is_enabled": True, "sort_order": 1},
        {"id": 2, "mood_type": "CALM", "content": "你此刻的平稳，是你在一次次经历中积累下来的能力。", "is_enabled": True, "sort_order": 2},
        {"id": 3, "mood_type": "CALM", "content": "能在纷扰中保持平静，说明你内心自有秩序。", "is_enabled": True, "sort_order": 3},
        {"id": 4, "mood_type": "HAPPY", "content": "这份开心值得被好好收藏，你值得拥有这些明亮时刻。", "is_enabled": True, "sort_order": 1},
        {"id": 5, "mood_type": "HAPPY", "content": "看见你今天的喜悦，也提醒自己：快乐是你生活的一部分。", "is_enabled": True, "sort_order": 2},
        {"id": 6, "mood_type": "HAPPY", "content": "把这份好心情记下来，它是你内心的资源之一。", "is_enabled": True, "sort_order": 3},
        {"id": 7, "mood_type": "ANXIOUS", "content": "你愿意把这份不安写下来，本身就很有勇气。想想看，过去哪次挑战前你也紧张过，最后是怎么顺利度过的？", "is_enabled": True, "sort_order": 1},
        {"id": 8, "mood_type": "ANXIOUS", "content": "焦虑常常说明你在乎。如果把\u201c在乎\u201d的力量用来做一件小事，你会做什么？", "is_enabled": True, "sort_order": 2},
        {"id": 9, "mood_type": "ANXIOUS", "content": "此刻的紧张是身体在为你准备能量。深呼吸，慢一点，你的节奏由你决定。", "is_enabled": True, "sort_order": 3},
        {"id": 10, "mood_type": "DOWN", "content": "低落的时候，你依然选择记录自己，这已经是一种照顾自己的方式。", "is_enabled": True, "sort_order": 1},
        {"id": 11, "mood_type": "DOWN", "content": "情绪有起有落，现在的低谷不会定义你。过去你是怎么慢慢走出来的？", "is_enabled": True, "sort_order": 2},
        {"id": 12, "mood_type": "DOWN", "content": "今天不需要做得很好，只做一点点就足够。你愿意为自己做哪件小事？", "is_enabled": True, "sort_order": 3},
        {"id": 13, "mood_type": "IRRITATED", "content": "感到烦躁是正常的信号，它在告诉你有些边界或需要被看见了。", "is_enabled": True, "sort_order": 1},
        {"id": 14, "mood_type": "IRRITATED", "content": "你注意到了自己的情绪，这很重要。退后一步，什么才是你真正在意的？", "is_enabled": True, "sort_order": 2},
        {"id": 15, "mood_type": "IRRITATED", "content": "先让自己舒服一点，再决定怎么回应。你有权利暂时不处理。", "is_enabled": True, "sort_order": 3},
        {"id": 16, "mood_type": "OTHER", "content": "每一种感受都值得被看见。你愿意记录它，就已经在靠近自己。", "is_enabled": True, "sort_order": 1},
        {"id": 17, "mood_type": "OTHER", "content": "你的感受是真实的，也一直在变化。此刻它想告诉你什么？", "is_enabled": True, "sort_order": 2},
        {"id": 18, "mood_type": "OTHER", "content": "给自己一点时间，也给自己一点空间。你已经在这里照顾好自己了。", "is_enabled": True, "sort_order": 3},
    ])

    # ---------- 5) 初始管理员（默认密码 Admin@123456，首次登录后必须修改） ----------
    op.execute(sa.text(_DELETE_SEED_ADMIN))
    users = sa.table(
        "users",
        sa.column("id", sa.BigInteger),
        sa.column("phone", sa.String),
        sa.column("password_hash", sa.String),
        sa.column("nickname", sa.String),
        sa.column("role", sa.String),
        sa.column("status", sa.String),
        sa.column("privacy_agreed", sa.Boolean),
    )
    op.bulk_insert(users, [{
        "id": 1,
        "phone": "13800138000",
        "password_hash": "$2b$12$34dfln7AtZ8tQqaMlK.aM.HqTLMq4vqMQlHrmUTL1gNFV2dh0Uwb.",
        "nickname": "平台管理员",
        "role": "ADMIN",
        "status": "ENABLED",
        "privacy_agreed": True,
    }])

    # ---------- 6) 文章分类（3 个） ----------
    _delete_ids("article_categories", 1, 3)
    categories = sa.table(
        "article_categories",
        sa.column("id", sa.BigInteger),
        sa.column("name", sa.String),
        sa.column("sort_order", sa.Integer),
        sa.column("is_enabled", sa.Boolean),
    )
    op.bulk_insert(categories, [
        {"id": 1, "name": "成长技巧", "sort_order": 1, "is_enabled": True},
        {"id": 2, "name": "教练真实故事", "sort_order": 2, "is_enabled": True},
        {"id": 3, "name": "常见成长困惑", "sort_order": 3, "is_enabled": True},
    ])

    # ---------- 7) 成长测评分值量表模板（1 套 / v1） ----------
    _delete_ids("growth_assessment_templates", 1, 1)
    templates = sa.table(
        "growth_assessment_templates",
        sa.column("id", sa.BigInteger),
        sa.column("name", sa.String),
        sa.column("description", sa.String),
        sa.column("version", sa.Integer),
        sa.column("is_enabled", sa.Boolean),
    )
    op.bulk_insert(templates, [{
        "id": 1,
        "name": "成长状态自评",
        "description": "从觉察、资源、目标、行动与情绪五个方向，看见自己当下的成长状态（资源导向，非诊断）。",
        "version": 1,
        "is_enabled": True,
    }])

    # ---------- 8) 测评题目（5 维度 × 3 题 = 15 行，5 点 Likert） ----------
    _delete_ids("growth_assessment_questions", 1, 15)
    questions = sa.table(
        "growth_assessment_questions",
        sa.column("id", sa.BigInteger),
        sa.column("template_id", sa.BigInteger),
        sa.column("dimension_key", sa.String),
        sa.column("dimension_name", sa.String),
        sa.column("question", sa.Text),
        sa.column("options", _Json()),
        sa.column("sort_order", sa.Integer),
    )
    op.bulk_insert(questions, [
        {"id": 1, "template_id": 1, "dimension_key": "SELF_AWARENESS", "dimension_name": "自我觉察", "question": "我能察觉到自己的情绪变化，并知道它从哪来。", "options": _LIKERT_OPTIONS, "sort_order": 1},
        {"id": 2, "template_id": 1, "dimension_key": "SELF_AWARENESS", "dimension_name": "自我觉察", "question": "我清楚自己在压力下的反应模式。", "options": _LIKERT_OPTIONS, "sort_order": 2},
        {"id": 3, "template_id": 1, "dimension_key": "SELF_AWARENESS", "dimension_name": "自我觉察", "question": "我会留意自己的状态变化，并主动调整节奏。", "options": _LIKERT_OPTIONS, "sort_order": 3},
        {"id": 4, "template_id": 1, "dimension_key": "RESOURCE_USE", "dimension_name": "资源运用", "question": "遇到困难时，我能想起过去成功应对的经验。", "options": _LIKERT_OPTIONS, "sort_order": 4},
        {"id": 5, "template_id": 1, "dimension_key": "RESOURCE_USE", "dimension_name": "资源运用", "question": "我知道身边有哪些人可以支持我，并愿意开口求助。", "options": _LIKERT_OPTIONS, "sort_order": 5},
        {"id": 6, "template_id": 1, "dimension_key": "RESOURCE_USE", "dimension_name": "资源运用", "question": "我会把已有的优势用在新挑战上。", "options": _LIKERT_OPTIONS, "sort_order": 6},
        {"id": 7, "template_id": 1, "dimension_key": "GOAL_CLARITY", "dimension_name": "目标清晰", "question": "我清楚自己现阶段最想推进的目标。", "options": _LIKERT_OPTIONS, "sort_order": 7},
        {"id": 8, "template_id": 1, "dimension_key": "GOAL_CLARITY", "dimension_name": "目标清晰", "question": "我能说出目标为什么对我重要。", "options": _LIKERT_OPTIONS, "sort_order": 8},
        {"id": 9, "template_id": 1, "dimension_key": "GOAL_CLARITY", "dimension_name": "目标清晰", "question": "我知道目标达成后会是怎样的状态。", "options": _LIKERT_OPTIONS, "sort_order": 9},
        {"id": 10, "template_id": 1, "dimension_key": "ACTION", "dimension_name": "行动力", "question": "我会把大目标拆成可以执行的小步骤。", "options": _LIKERT_OPTIONS, "sort_order": 10},
        {"id": 11, "template_id": 1, "dimension_key": "ACTION", "dimension_name": "行动力", "question": "即使不完美，我也会先迈出第一步。", "options": _LIKERT_OPTIONS, "sort_order": 11},
        {"id": 12, "template_id": 1, "dimension_key": "ACTION", "dimension_name": "行动力", "question": "我会定期回顾自己的进展并做出调整。", "options": _LIKERT_OPTIONS, "sort_order": 12},
        {"id": 13, "template_id": 1, "dimension_key": "EMOTION_REGULATION", "dimension_name": "情绪调节", "question": "情绪波动时，我能用适合自己的方式让自己平静下来。", "options": _LIKERT_OPTIONS, "sort_order": 13},
        {"id": 14, "template_id": 1, "dimension_key": "EMOTION_REGULATION", "dimension_name": "情绪调节", "question": "我能接纳暂时的低落，不急着否定自己。", "options": _LIKERT_OPTIONS, "sort_order": 14},
        {"id": 15, "template_id": 1, "dimension_key": "EMOTION_REGULATION", "dimension_name": "情绪调节", "question": "我会给自己安排恢复能量的时间。", "options": _LIKERT_OPTIONS, "sort_order": 15},
    ])

    # ---------- 9) 徽章定义（5 个） ----------
    _delete_ids("badges", 1, 5)
    badges = sa.table(
        "badges",
        sa.column("id", sa.BigInteger),
        sa.column("key", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.String),
        sa.column("icon", sa.String),
        sa.column("sort_order", sa.Integer),
    )
    op.bulk_insert(badges, [
        {"id": 1, "key": "FIRST_CHECKIN", "name": "迈出第一步", "description": "完成第一次每日打卡", "icon": "seedling", "sort_order": 1},
        {"id": 2, "key": "STREAK_3", "name": "连续三天", "description": "连续打卡 3 天", "icon": "three", "sort_order": 2},
        {"id": 3, "key": "STREAK_7", "name": "坚持一周", "description": "连续打卡 7 天", "icon": "seven", "sort_order": 3},
        {"id": 4, "key": "TOTAL_10", "name": "积累十次", "description": "累计打卡 10 次", "icon": "ten", "sort_order": 4},
        {"id": 5, "key": "MONTH_15", "name": "月度满勤", "description": "单月打卡 15 天", "icon": "month", "sort_order": 5},
    ])

    # ---------- 10) 平台话术（5 类，9 条） ----------
    _delete_ids("platform_phrases", 1, 9)
    phrases = sa.table(
        "platform_phrases",
        sa.column("id", sa.BigInteger),
        sa.column("category", sa.String),
        sa.column("content", sa.String),
        sa.column("sort_order", sa.Integer),
        sa.column("is_enabled", sa.Boolean),
    )
    op.bulk_insert(phrases, [
        {"id": 1, "category": "OPENING", "content": "今天想从哪件事聊起？", "sort_order": 1, "is_enabled": True},
        {"id": 2, "category": "OPENING", "content": "谢谢你愿意和我分享此刻。", "sort_order": 2, "is_enabled": True},
        {"id": 3, "category": "RESOURCE", "content": "过去哪次你成功渡过类似的时刻？当时靠的是什么？", "sort_order": 1, "is_enabled": True},
        {"id": 4, "category": "RESOURCE", "content": "身边有哪些人可以支持你？", "sort_order": 2, "is_enabled": True},
        {"id": 5, "category": "FUTURE", "content": "如果三个月后回看今天，你希望那时的自己是什么状态？", "sort_order": 1, "is_enabled": True},
        {"id": 6, "category": "FUTURE", "content": "理想的状态里，你会有什么不同？", "sort_order": 2, "is_enabled": True},
        {"id": 7, "category": "ACTION", "content": "接下来 7 天里，哪件小事可以让你往前一步？", "sort_order": 1, "is_enabled": True},
        {"id": 8, "category": "ACTION", "content": "你怎么知道这件事真的做到了？", "sort_order": 2, "is_enabled": True},
        {"id": 9, "category": "OTHER", "content": "你此刻最在意的是什么？", "sort_order": 1, "is_enabled": True},
    ])

    # ---------- 11) 默认社群（自由加入，带队教练可后续创建） ----------
    _delete_ids("communities", 1, 2)
    communities = sa.table(
        "communities",
        sa.column("id", sa.BigInteger),
        sa.column("name", sa.String),
        sa.column("description", sa.String),
        sa.column("member_count", sa.Integer),
        sa.column("max_members", sa.Integer),
        sa.column("status", sa.String),
    )
    op.bulk_insert(communities, [
        {
            "id": 1,
            "name": "高考家长互助群",
            "description": "备考路上，家长也需要被支持。在这里分享经验、互相陪伴，用资源视角看待考前阶段。",
            "member_count": 0,
            "max_members": 500,
            "status": "ACTIVE",
        },
        {
            "id": 2,
            "name": "职场成长群",
            "description": "职场压力、职业方向、行动复盘，一起聊聊怎么把困惑变成下一步。",
            "member_count": 0,
            "max_members": 500,
            "status": "ACTIVE",
        },
    ])

    # ---------- 12) 系统配置（合规信息 / 协议 / AI 标识 / 关怀提示，8 条） ----------
    op.execute(sa.text(_DELETE_SYSTEM_CONFIGS))
    system_configs = sa.table(
        "system_configs",
        sa.column("config_key", sa.String),
        sa.column("config_value", _Json()),
        sa.column("description", sa.String),
    )
    op.bulk_insert(system_configs, [
        {"config_key": "platform_name", "config_value": "MindBasic", "description": "平台名称（前台展示）"},
        {"config_key": "hotline", "config_value": "12356", "description": "心理援助热线号码"},
        {
            "config_key": "emergency_hint",
            "config_value": "如你正处于心理危机或紧急状态，请立即拨打全国心理援助热线 12356，或前往就近医疗机构寻求帮助。",
            "description": "紧急求助说明（危机时展示）",
        },
        {
            "config_key": "disclaimer",
            "config_value": "本平台提供成长陪伴与自助工具，不提供心理疾病诊断或治疗服务；如有医疗需求，请前往正规医疗机构就诊。",
            "description": "免责声明",
        },
        {
            "config_key": "agreement_version",
            "config_value": "1",
            "description": "服务协议版本号",
        },
        {
            "config_key": "agreement_content",
            "config_value": _AGREEMENT_CONTENT,
            "description": "服务协议与免责声明（Markdown）",
        },
        {
            "config_key": "ai_disclaimer",
            "config_value": "AI 生成内容，非人工心理服务，仅供参考；不提供诊断或治疗，如处于危机请拨打 12356。",
            "description": "AI 生成内容标识与免责说明",
        },
        {
            "config_key": "support_hint",
            "config_value": (
                "我们注意到你最近可能不太轻松。如果你愿意，可以随时和教练聊聊，"
                "或联系学校的心理支持中心；如情况变得紧急，请拨打 12356。"
            ),
            "description": "关怀提示（中风险时展示）",
        },
    ])

    # ---------- 13) 历史行回填（旧迁移里的数据迁移语句；全新库为空表，no-op） ----------
    # c8d2e4f6a0b1_add_case_content：把原三个字段合并为 Markdown 模板
    op.execute(
        sa.text(
            "UPDATE case_records SET content = CONCAT("
            "'## 对话核心要点\n', COALESCE(key_points, ''), "
            "'\n\n## 用户收获\n', COALESCE(user_gains, ''), "
            "'\n\n## 后续跟进建议\n', COALESCE(followup_advice, '')"
            ") WHERE content IS NULL"
        )
    )
    # c4e8f1a2b3d6_add_appointment_snapshots：排班 / 服务 / 成交价快照回填
    # 历史排班仍由外键关联，可准确回填；服务成交价优先从订单取得。
    op.execute(
        sa.text(
            """
        UPDATE appointments a
        JOIN coach_slots s ON s.id = a.slot_id
        SET a.slot_date = s.date,
            a.slot_start_time = s.start_time,
            a.slot_end_time = s.end_time
        """
        )
    )
    op.execute(
        sa.text(
            """
        UPDATE appointments a
        JOIN services s ON s.id = a.service_id
        SET a.service_name = s.name,
            a.service_type = s.service_type,
            a.service_duration_min = s.duration_min
        """
        )
    )
    op.execute(
        sa.text(
            """
        UPDATE appointments a
        LEFT JOIN orders o ON o.id = a.order_id
        LEFT JOIN services s ON s.id = a.service_id
        SET a.service_price_in_cents = COALESCE(o.amount_in_cents, s.price_in_cents)
        """
        )
    )
    # 旧实现把取消截止按上海墙上时间写入；该字段来源单一，可安全统一为 UTC。
    op.execute(
        sa.text(
            """
        UPDATE appointments
        SET cancel_deadline_at = CONVERT_TZ(cancel_deadline_at, '+08:00', '+00:00')
        WHERE cancel_deadline_at IS NOT NULL
        """
        )
    )


def downgrade() -> None:
    """按相反顺序删除本文件写入的行（只删本文件的数据，不 TRUNCATE）。"""
    # 13) 回填 UPDATE 只作用于已存在的历史行（全新库上零行受累），内容回填本身不可逆；
    #     旧迁移 downgrade 里的时区反向换算照搬，保持 upgrade/downgrade 对称。
    op.execute(
        sa.text(
            """
        UPDATE appointments
        SET cancel_deadline_at = CONVERT_TZ(cancel_deadline_at, '+00:00', '+08:00')
        WHERE cancel_deadline_at IS NOT NULL
        """
        )
    )

    # 12) 系统配置：按 config_key 删除
    op.execute(sa.text(_DELETE_SYSTEM_CONFIGS))

    # 11) 默认社群
    _delete_ids("communities", 1, 2)

    # 10) 平台话术
    _delete_ids("platform_phrases", 1, 9)

    # 9) 徽章（user_badges 由外键级联）
    _delete_ids("badges", 1, 5)

    # 8) 测题 → 量表模板；growth_assessment_results.template_id 为 RESTRICT，
    #    已有测评结果时保留量表，避免 downgrade 触发外键错误。
    _delete_ids("growth_assessment_questions", 1, 15)
    op.execute(
        sa.text(
            "DELETE FROM growth_assessment_templates "
            "WHERE id = 1 AND NOT EXISTS (SELECT 1 FROM growth_assessment_results WHERE template_id = 1)"
        )
    )

    # 7) 文章分类
    _delete_ids("article_categories", 1, 3)

    # 6) 初始管理员；admin_action_logs / coach_audits / appointments 为 RESTRICT，
    #    库中已有业务行时保留账号。
    op.execute(sa.text(_DELETE_SEED_ADMIN))

    # 5) 情绪反馈话术
    _delete_ids("emotion_feedback_lib", 1, 18)

    # 4) 模板步骤 → 模板；self_coaching_records.template_id 为 RESTRICT。
    _delete_ids("template_steps", 1, 20)
    op.execute(
        sa.text(
            "DELETE FROM coaching_templates WHERE id BETWEEN 1 AND 5 "
            "AND NOT EXISTS (SELECT 1 FROM self_coaching_records WHERE template_id = coaching_templates.id)"
        )
    )

    # 3) 标签（coach_tags 由外键级联）
    _delete_ids("tags", 1, 12)