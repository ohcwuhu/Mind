"""成长域业务逻辑：自我教练、情绪日记、打卡、成长测评。"""

import calendar as cal_mod
import random
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.coaching.models import Tag
from app.growth.models import (
    Badge,
    CheckIn,
    CoachingTemplate,
    EmotionFeedbackLib,
    EmotionJournal,
    GrowthAssessmentQuestion,
    GrowthAssessmentResult,
    GrowthAssessmentTemplate,
    SelfCoachingRecord,
    TemplateStep,
    UserBadge,
)
from app.identity.models import User
from app.platform.clock import (
    business_day_range_utc_naive,
    business_month_range_utc_naive,
    business_today,
    to_iso,
)
from app.platform.errors import AppError


async def get_template_or_404(db: AsyncSession, template_id: int) -> CoachingTemplate:
    template = await db.get(CoachingTemplate, template_id)
    if template is None or not template.is_enabled:
        raise AppError(404, "TEMPLATE_NOT_FOUND", "自我教练模板不存在")
    return template


async def list_templates(db: AsyncSession) -> list[CoachingTemplate]:
    stmt = (
        select(CoachingTemplate)
        .where(CoachingTemplate.is_enabled.is_(True))
        .order_by(CoachingTemplate.sort_order)
    )
    return list(await db.scalars(stmt))


async def list_steps(db: AsyncSession, template_id: int) -> list[TemplateStep]:
    stmt = (
        select(TemplateStep)
        .where(TemplateStep.template_id == template_id)
        .order_by(TemplateStep.sort_order)
    )
    return list(await db.scalars(stmt))


def validate_answers(template: CoachingTemplate, steps: list[TemplateStep], answers: dict[str, str]) -> dict[str, str]:
    valid_keys = {step.step_key for step in steps}
    cleaned: dict[str, str] = {}
    for key, value in answers.items():
        if key not in valid_keys:
            raise AppError(400, "VALIDATION_ERROR", f"无效的步骤标识：{key}")
        value = value.strip()
        if not value:
            raise AppError(400, "VALIDATION_ERROR", f"步骤 {key} 的回答不能为空")
        if len(value) > 2000:
            raise AppError(400, "VALIDATION_ERROR", f"步骤 {key} 的回答过长")
        cleaned[key] = value
    return cleaned


def require_all_steps(steps: list[TemplateStep], answers: dict[str, str]) -> None:
    missing = [step.step_name for step in steps if not answers.get(step.step_key)]
    if missing:
        raise AppError(400, "VALIDATION_ERROR", f"请完成以下步骤后再生成行动卡：{'、'.join(missing)}")


def build_action_card(template: CoachingTemplate, steps: list[TemplateStep], answers: dict[str, str]) -> dict:
    labels = {step.step_key: step.step_name for step in steps}
    lines = [f"{labels.get(key, key)}：{value}" for key, value in answers.items() if value]
    return {
        "title": f"{template.name} · 成长行动卡",
        "content": "\n".join(lines),
        "shareImageUrl": None,
    }


async def get_own_record_or_404(db: AsyncSession, user_id: int, record_id: int) -> SelfCoachingRecord:
    record = await db.scalar(
        select(SelfCoachingRecord).where(
            SelfCoachingRecord.id == record_id,
            SelfCoachingRecord.user_id == user_id,
        )
    )
    if record is None:
        raise AppError(404, "NOT_FOUND", "记录不存在")
    return record


def record_to_out(record: SelfCoachingRecord) -> dict:
    return {
        "id": record.id,
        "template_id": record.template_id,
        "answers": record.answers,
        "action_card": record.action_card,
        "status": record.status,
        "created_at": to_iso(record.created_at),
        "updated_at": to_iso(record.updated_at),
    }


async def count_records(db: AsyncSession, user_id: int, status: str | None) -> int:
    stmt = select(func.count()).select_from(SelfCoachingRecord).where(SelfCoachingRecord.user_id == user_id)
    if status:
        stmt = stmt.where(SelfCoachingRecord.status == status)
    return await db.scalar(stmt) or 0


FALLBACK_FEEDBACK = "每一种感受都值得被看见。你愿意记录它，就已经在靠近自己。"

MOOD_ORDER = ("CALM", "HAPPY", "ANXIOUS", "DOWN", "IRRITATED", "OTHER")


async def pick_feedback(db: AsyncSession, mood_type: str) -> str:
    stmt = (
        select(EmotionFeedbackLib.content)
        .where(
            EmotionFeedbackLib.mood_type == mood_type,
            EmotionFeedbackLib.is_enabled.is_(True),
        )
        .order_by(EmotionFeedbackLib.sort_order)
    )
    phrases = list(await db.scalars(stmt))
    return random.choice(phrases) if phrases else FALLBACK_FEEDBACK


async def get_own_journal_or_404(db: AsyncSession, user_id: int, journal_id: int) -> EmotionJournal:
    journal = await db.scalar(
        select(EmotionJournal).where(
            EmotionJournal.id == journal_id,
            EmotionJournal.user_id == user_id,
        )
    )
    if journal is None:
        raise AppError(404, "NOT_FOUND", "日记不存在")
    return journal


def journal_to_out(journal: EmotionJournal) -> dict:
    return {
        "id": journal.id,
        "mood_type": journal.mood_type,
        "content": journal.content,
        "feedback": journal.feedback,
        "source": journal.source,
        "source_conversation_id": journal.source_conversation_id,
        "created_at": to_iso(journal.created_at),
    }


async def count_journals(
    db: AsyncSession,
    user_id: int,
    *,
    start_at=None,
    end_at=None,
) -> int:
    stmt = select(func.count()).select_from(EmotionJournal).where(
        EmotionJournal.user_id == user_id
    )
    if start_at is not None:
        stmt = stmt.where(EmotionJournal.created_at >= start_at)
    if end_at is not None:
        stmt = stmt.where(EmotionJournal.created_at < end_at)
    return await db.scalar(stmt) or 0


async def journals_trend(db: AsyncSession, user_id: int, days: int) -> dict:
    """按上海自然日聚合最近 N 天，并先在 SQL 中限定时间范围。"""
    today = business_today()
    start = today - timedelta(days=days - 1)
    start_at, _ = business_day_range_utc_naive(start)
    _, end_at = business_day_range_utc_naive(today)
    day_col = func.date(
        func.convert_tz(EmotionJournal.created_at, "+00:00", "+08:00")
    ).label("day")
    rows = (
        await db.execute(
            select(day_col, EmotionJournal.mood_type, func.count().label("cnt"))
            .where(
                EmotionJournal.user_id == user_id,
                EmotionJournal.created_at >= start_at,
                EmotionJournal.created_at < end_at,
            )
            .group_by(day_col, EmotionJournal.mood_type)
            .order_by(day_col)
        )
    ).all()

    buckets: dict[str, dict[str, int]] = {}
    for day, mood, count in rows:
        buckets.setdefault(str(day), {})[mood] = int(count)

    items: list[dict] = []
    summary: dict[str, int] = {mood: 0 for mood in MOOD_ORDER}
    cursor = start
    while cursor <= today:
        key = cursor.isoformat()
        day_moods = buckets.get(key, {})
        items.append({"date": key, "moods": day_moods})
        for mood, count in day_moods.items():
            summary[mood] = summary.get(mood, 0) + count
        cursor += timedelta(days=1)
    return {"days": days, "items": items, "summary": summary}


async def journals_calendar(db: AsyncSession, user_id: int, year: int, month: int) -> dict:
    """按上海自然日聚合指定月份，仅扫描该月对应的 UTC 半开区间。"""
    _, start_at, end_at = business_month_range_utc_naive(year, month)
    day_col = func.date(
        func.convert_tz(EmotionJournal.created_at, "+00:00", "+08:00")
    ).label("day")
    rows = (
        await db.execute(
            select(day_col, EmotionJournal.mood_type, func.count().label("cnt"))
            .where(
                EmotionJournal.user_id == user_id,
                EmotionJournal.created_at >= start_at,
                EmotionJournal.created_at < end_at,
            )
            .group_by(day_col, EmotionJournal.mood_type)
        )
    ).all()
    buckets: dict[str, dict[str, int]] = {}
    for day, mood, count in rows:
        buckets.setdefault(str(day), {})[mood] = int(count)

    _, last_day = cal_mod.monthrange(year, month)
    days: list[dict] = []
    summary: dict[str, int] = {mood: 0 for mood in MOOD_ORDER}
    for day in range(1, last_day + 1):
        key = f"{year:04d}-{month:02d}-{day:02d}"
        moods = buckets.get(key, {})
        days.append({"date": key, "moods": moods, "count": sum(moods.values())})
        for mood, count in moods.items():
            summary[mood] = summary.get(mood, 0) + count
    return {"year": year, "month": month, "days": days, "summary": summary}


async def check_in(db: AsyncSession, user: User, content: str | None) -> tuple[CheckIn, list[Badge]]:
    today = business_today()
    if await db.scalar(select(CheckIn.id).where(CheckIn.user_id == user.id, CheckIn.check_date == today)):
        raise AppError(409, "CONFLICT", "今天已经打过卡了")
    record = CheckIn(user_id=user.id, check_date=today, content=content)
    db.add(record)
    await db.flush()
    earned = await award_badges(db, user.id, today)
    await db.commit()
    await db.refresh(record)
    return record, earned


async def streak_days(db: AsyncSession, user_id: int, end: date) -> int:
    days = list(
        await db.scalars(
            select(CheckIn.check_date)
            .where(CheckIn.user_id == user_id, CheckIn.check_date <= end)
            .order_by(CheckIn.check_date.desc())
        )
    )
    expected = end
    for day in days:
        if day != expected:
            break
        expected -= timedelta(days=1)
    return (end - expected).days


async def award_badges(db: AsyncSession, user_id: int, today: date) -> list[Badge]:
    total = await db.scalar(select(func.count()).select_from(CheckIn).where(CheckIn.user_id == user_id)) or 0
    streak = await streak_days(db, user_id, today)
    month_start = today.replace(day=1)
    month_count = (
        await db.scalar(
            select(func.count()).select_from(CheckIn).where(
                CheckIn.user_id == user_id,
                CheckIn.check_date >= month_start,
            )
        )
        or 0
    )
    targets = {
        "FIRST_CHECKIN": total >= 1,
        "STREAK_3": streak >= 3,
        "STREAK_7": streak >= 7,
        "TOTAL_10": total >= 10,
        "MONTH_15": month_count >= 15,
    }
    earned: list[Badge] = []
    for key, ok in targets.items():
        if not ok:
            continue
        badge = await db.scalar(select(Badge).where(Badge.key == key))
        if badge is None:
            continue
        owned = await db.scalar(
            select(UserBadge.id).where(UserBadge.user_id == user_id, UserBadge.badge_id == badge.id)
        )
        if owned is None:
            db.add(UserBadge(user_id=user_id, badge_id=badge.id))
            earned.append(badge)
    return earned


async def my_checkins(db: AsyncSession, user_id: int, month: str) -> list[CheckIn]:
    try:
        year, mon = map(int, month.split("-"))
        start = date(year, mon, 1)
        end = (start + timedelta(days=32)).replace(day=1)
    except ValueError:
        raise AppError(400, "VALIDATION_ERROR", "月份格式应为 YYYY-MM") from None
    return list(
        await db.scalars(
            select(CheckIn)
            .where(CheckIn.user_id == user_id, CheckIn.check_date >= start, CheckIn.check_date < end)
            .order_by(CheckIn.check_date.desc())
        )
    )


async def my_badges(db: AsyncSession, user_id: int) -> list[dict]:
    rows = (
        await db.execute(
            select(Badge, UserBadge.earned_at)
            .join(UserBadge, UserBadge.badge_id == Badge.id)
            .where(UserBadge.user_id == user_id)
            .order_by(Badge.sort_order)
        )
    ).all()
    return [
        {
            "id": badge.id,
            "key": badge.key,
            "name": badge.name,
            "description": badge.description,
            "icon": badge.icon,
            "earned_at": to_iso(earned_at),
        }
        for badge, earned_at in rows
    ]


async def leaderboard(db: AsyncSession, period: str) -> list[dict]:
    today = business_today()
    start = today - timedelta(days=6) if period == "week" else today.replace(day=1)
    rows = (
        await db.execute(
            # 按 user_id 分组：即使昵称相同也分开计数，昵称取自所属行
            select(User.id, User.nickname, func.count(CheckIn.id))
            .join(CheckIn, CheckIn.user_id == User.id)
            .where(CheckIn.check_date >= start, User.deleted_at.is_(None))
            .group_by(User.id, User.nickname)
            .order_by(func.count(CheckIn.id).desc())
            .limit(10)
        )
    ).all()
    return [{"rank": i + 1, "nickname": nickname, "count": count} for i, (_, nickname, count) in enumerate(rows)]


async def my_stats(db: AsyncSession, user_id: int) -> dict:
    today = business_today()
    total = await db.scalar(select(func.count()).select_from(CheckIn).where(CheckIn.user_id == user_id)) or 0
    month_start = today.replace(day=1)
    month_count = (
        await db.scalar(
            select(func.count()).select_from(CheckIn).where(
                CheckIn.user_id == user_id,
                CheckIn.check_date >= month_start,
            )
        )
        or 0
    )
    return {
        "streak_days": await streak_days(db, user_id, today),
        "total_count": total,
        "month_count": month_count,
    }


DIMENSIONS = [
    {"key": "SELF_AWARENESS", "name": "自我觉察", "template_id": 4, "tag_id": 6},
    {"key": "RESOURCE_USE", "name": "资源运用", "template_id": 1, "tag_id": 6},
    {"key": "GOAL_CLARITY", "name": "目标清晰", "template_id": 5, "tag_id": 5},
    {"key": "ACTION", "name": "行动力", "template_id": 2, "tag_id": 2},
    {"key": "EMOTION_REGULATION", "name": "情绪调节", "template_id": 4, "tag_id": 4},
]

LEVELS = [
    {"key": "HAS_STRENGTH", "label": "已有优势", "min": 4.0},
    {"key": "GROWING", "label": "正在生长", "min": 3.0},
    {"key": "GROWTH_SPACE", "label": "成长空间", "min": 0.0},
]

INTERPRETATIONS = {
    "SELF_AWARENESS": {
        "HAS_STRENGTH": "你对自己当下的状态有清晰的觉察，能辨认情绪的来源，这是持续成长的重要基础。",
        "GROWING": "你已经开始留意自己的状态，偶尔还会被它带走。多记录、多停下来看看，觉察会越来越稳。",
        "GROWTH_SPACE": "你正在学习更细致地观察自己。从每天一次的情绪日记开始，就是很好的练习。",
    },
    "RESOURCE_USE": {
        "HAS_STRENGTH": "你善于调用过去的经验与身边的支持，遇到挑战时资源会及时到场。",
        "GROWING": "你已经有不少资源，只是有时候还没想起来用它。困难出现时先问问自己：我过去是怎么走过来的？",
        "GROWTH_SPACE": "你还在学习看见自己的资源。回想一次成功经历，把它写下来，就是盘点资源的第一步。",
    },
    "GOAL_CLARITY": {
        "HAS_STRENGTH": "你的目标清晰且对你重要，方向感会帮你做出更稳的选择。",
        "GROWING": "你大致知道自己要什么，还可以再具体一点。把目标写下来，并描述达成后的画面，会更有力量。",
        "GROWTH_SPACE": "目标还不完全清晰，这很正常。用一次自我教练的目标规划，就能找到第一步。",
    },
    "ACTION": {
        "HAS_STRENGTH": "你习惯把想法落成行动，并且会跟进调整，这是非常难得的能力。",
        "GROWING": "你已经能迈出第一步，偶尔会卡在“等准备好了再做”。试试先完成一小步，再修正。",
        "GROWTH_SPACE": "你还在找启动的方式。把目标拆成 7 天内能完成的一件小事，行动就有了入口。",
    },
    "EMOTION_REGULATION": {
        "HAS_STRENGTH": "你有自己的情绪恢复方式，能接纳低落并及时给自己充电。",
        "GROWING": "你大多数时候能稳住自己，偶尔需要更多照顾。给自己留一段恢复时间，是值得的。",
        "GROWTH_SPACE": "你正在寻找与自己情绪相处的方式。练习接纳、给自己空间，比急着处理更有帮助。",
    },
}


def _level_for(score: float) -> dict:
    for level in LEVELS:
        if score >= level["min"]:
            return level
    return LEVELS[-1]


async def get_enabled_template(db: AsyncSession) -> GrowthAssessmentTemplate:
    template = await db.scalar(
        select(GrowthAssessmentTemplate)
        .where(GrowthAssessmentTemplate.is_enabled.is_(True))
        .order_by(GrowthAssessmentTemplate.version.desc())
        .limit(1)
    )
    if template is None:
        raise AppError(404, "NOT_FOUND", "测评量表尚未发布")
    return template


async def list_template_questions(db: AsyncSession, template_id: int) -> list[GrowthAssessmentQuestion]:
    return list(
        await db.scalars(
            select(GrowthAssessmentQuestion)
            .where(GrowthAssessmentQuestion.template_id == template_id)
            .order_by(GrowthAssessmentQuestion.sort_order)
        )
    )


async def get_template_payload(db: AsyncSession) -> dict:
    template = await get_enabled_template(db)
    questions = await list_template_questions(db, template.id)
    return {
        "id": template.id,
        "name": template.name,
        "description": template.description,
        "version": template.version,
        "questions": [
            {
                "id": q.id,
                "dimension_key": q.dimension_key,
                "dimension_name": q.dimension_name,
                "question": q.question,
                "options": q.options,
                "sort_order": q.sort_order,
            }
            for q in questions
        ],
    }


def _build_report(scores: list[dict]) -> dict:
    strengths = [s["dimension_name"] for s in scores if s["level"] == "HAS_STRENGTH"]
    spaces = [s["dimension_name"] for s in scores if s["level"] != "HAS_STRENGTH"]
    if strengths and spaces:
        summary = (
            f"你在「{'、'.join(strengths)}」方面已经积累了优势，"
            f"在「{'、'.join(spaces)}」方面还有生长的空间。"
        )
    elif strengths:
        summary = f"你在「{'、'.join(strengths)}」方面都已经积累了优势，继续保持自己的节奏就好。"
    else:
        summary = "你正在生长的早期阶段，先做一次自我教练，找到第一个小行动。"
    dimensions = [
        {
            "dimension_key": s["dimension_key"],
            "dimension_name": s["dimension_name"],
            "score": s["score"],
            "level": s["level"],
            "level_label": s["level_label"],
            "interpretation": INTERPRETATIONS[s["dimension_key"]][s["level"]],
        }
        for s in scores
    ]
    return {"summary": summary, "dimensions": dimensions}


async def submit_assessment(db: AsyncSession, user_id: int, answers: dict[str, int]) -> dict:
    template = await get_enabled_template(db)
    questions = await list_template_questions(db, template.id)

    question_ids = {str(q.id) for q in questions}
    provided = set(answers.keys())
    if question_ids != provided:
        raise AppError(400, "VALIDATION_ERROR", "答案不完整或包含无效题目")
    for value in answers.values():
        if not isinstance(value, int) or value < 1 or value > 5:
            raise AppError(400, "VALIDATION_ERROR", "答案分值需在 1-5 之间")

    grouped: dict[str, list[int]] = {}
    for q in questions:
        grouped.setdefault(q.dimension_key, []).append(answers[str(q.id)])
    scores: list[dict] = []
    for dim in DIMENSIONS:
        values = grouped.get(dim["key"], [])
        score = round(sum(values) / len(values), 2) if values else 0.0
        level = _level_for(score)
        scores.append({
            "dimension_key": dim["key"],
            "dimension_name": dim["name"],
            "score": score,
            "level": level["key"],
            "level_label": level["label"],
        })

    report = _build_report(scores)
    template_ids = sorted({
        dim["template_id"]
        for dim in DIMENSIONS
        if next(s for s in scores if s["dimension_key"] == dim["key"])["level"] != "HAS_STRENGTH"
    })
    tag_ids = sorted({
        dim["tag_id"]
        for dim in DIMENSIONS
        if next(s for s in scores if s["dimension_key"] == dim["key"])["level"] == "GROWTH_SPACE"
    })
    coaching: dict[int, str] = {}
    if template_ids:
        for row in await db.scalars(
            select(CoachingTemplate).where(CoachingTemplate.id.in_(template_ids))
        ):
            coaching[row.id] = row.name
    tags: dict[int, str] = {}
    if tag_ids:
        for row in await db.scalars(select(Tag).where(Tag.id.in_(tag_ids))):
            tags[row.id] = row.name
    report["recommendations"] = {
        "selfCoaching": [
            {"id": tid, "name": coaching[tid]} for tid in template_ids if tid in coaching
        ],
        "coachTags": [
            {"id": tag_id, "name": tags[tag_id]} for tag_id in tag_ids if tag_id in tags
        ],
    }

    result = GrowthAssessmentResult(
        user_id=user_id,
        template_id=template.id,
        answers=answers,
        scores=scores,
        report=report,
    )
    db.add(result)
    await db.commit()
    await db.refresh(result)
    return {
        "id": result.id,
        "template_id": result.template_id,
        "template_name": template.name,
        "scores": scores,
        "report": report,
        "created_at": to_iso(result.created_at),
    }


async def list_results(
    db: AsyncSession, user_id: int, page: int, page_size: int
) -> tuple[list[dict], int]:
    base = (
        select(GrowthAssessmentResult, GrowthAssessmentTemplate.name)
        .join(GrowthAssessmentTemplate, GrowthAssessmentTemplate.id == GrowthAssessmentResult.template_id)
        .where(GrowthAssessmentResult.user_id == user_id)
    )
    total = (
        await db.scalar(
            select(func.count()).select_from(GrowthAssessmentResult).where(
                GrowthAssessmentResult.user_id == user_id
            )
        )
        or 0
    )
    rows = (
        await db.execute(
            base.order_by(GrowthAssessmentResult.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = [
        {
            "id": result.id,
            "template_name": template_name,
            "created_at": to_iso(result.created_at),
        }
        for result, template_name in rows
    ]
    return items, total


async def get_result_or_404(db: AsyncSession, user_id: int, result_id: int) -> dict:
    row = (
        await db.execute(
            select(GrowthAssessmentResult, GrowthAssessmentTemplate.name)
            .join(GrowthAssessmentTemplate, GrowthAssessmentTemplate.id == GrowthAssessmentResult.template_id)
            .where(
                GrowthAssessmentResult.id == result_id,
                GrowthAssessmentResult.user_id == user_id,
            )
        )
    ).first()
    if row is None:
        raise AppError(404, "NOT_FOUND", "测评记录不存在")
    result, template_name = row
    return {
        "id": result.id,
        "template_id": result.template_id,
        "template_name": template_name,
        "scores": result.scores,
        "report": result.report,
        "created_at": to_iso(result.created_at),
    }
