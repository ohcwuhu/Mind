"""成长域路由：自我教练、情绪日记、打卡、成长测评。"""

from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.conversations.models import AiConversation
from app.crisis.service import maybe_flag_crisis
from app.growth.models import CoachingTemplate, EmotionJournal, SelfCoachingRecord
from app.growth.schemas import (
    AssessmentHistoryItemOut,
    AssessmentResultOut,
    AssessmentSubmitIn,
    BadgeOut,
    CheckInIn,
    CheckInOut,
    CheckInStatsOut,
    EmotionCalendarOut,
    EmotionJournalIn,
    EmotionJournalOut,
    EmotionTrendOut,
    GrowthTemplateOut,
    LeaderboardItemOut,
    SelfCoachingRecordIn,
    SelfCoachingRecordListOut,
    SelfCoachingRecordOut,
    SelfCoachingRecordPatchIn,
    TemplateOut,
    TemplateStepOut,
)
from app.growth.service import (
    build_action_card,
    check_in,
    count_journals,
    count_records,
    get_own_journal_or_404,
    get_own_record_or_404,
    get_result_or_404,
    get_template_or_404,
    get_template_payload,
    journal_to_out,
    journals_calendar,
    journals_trend,
    leaderboard,
    list_results,
    list_steps,
    list_templates,
    my_checkins,
    my_stats,
    pick_feedback,
    record_to_out,
    require_all_steps,
    submit_assessment,
    validate_answers,
)
from app.identity.deps import get_current_user
from app.identity.models import User
from app.platform.api import ok, paginated
from app.platform.clock import business_day_range_utc_naive, business_today, to_iso, utcnow_naive
from app.platform.deps import get_async_db
from app.platform.errors import AppError

self_coaching_router = APIRouter(prefix="/self-coaching", tags=["self-coaching"])


def template_to_out(template: CoachingTemplate, steps) -> dict:
    return TemplateOut(
        id=template.id,
        name=template.name,
        scene=template.scene,
        description=template.description,
        steps=[TemplateStepOut(**{
            "step_key": step.step_key,
            "step_name": step.step_name,
            "question": step.question,
            "placeholder": step.placeholder,
        }) for step in steps],
    ).model_dump(by_alias=True)


@self_coaching_router.get("/templates")
async def get_templates(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    templates = await list_templates(db)
    items = [template_to_out(t, await list_steps(db, t.id)) for t in templates]
    return ok({"items": items}, trace_id=request.state.trace_id)


@self_coaching_router.get("/templates/{template_id}")
async def get_template(
    template_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    template = await get_template_or_404(db, template_id)
    return ok(template_to_out(template, await list_steps(db, template.id)), trace_id=request.state.trace_id)


@self_coaching_router.post("/records", status_code=201)
async def create_record(
    body: SelfCoachingRecordIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    template = await get_template_or_404(db, body.template_id)
    steps = await list_steps(db, template.id)
    answers = validate_answers(template, steps, body.answers)
    action_card = None
    if body.status == "COMPLETED":
        require_all_steps(steps, answers)
        action_card = build_action_card(template, steps, answers)
    record = SelfCoachingRecord(
        user_id=user.id,
        template_id=template.id,
        answers=answers,
        action_card=action_card,
        status=body.status,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return ok(
        SelfCoachingRecordOut(**record_to_out(record)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@self_coaching_router.patch("/records/{record_id}")
async def patch_record(
    record_id: int,
    body: SelfCoachingRecordPatchIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    record = await get_own_record_or_404(db, user.id, record_id)
    template = await get_template_or_404(db, record.template_id)
    steps = await list_steps(db, template.id)

    answers = dict(record.answers)
    if body.answers is not None:
        answers.update(validate_answers(template, steps, body.answers))

    new_status = body.status or record.status
    if record.status == "COMPLETED" and new_status == "DRAFT":
        raise AppError(409, "INVALID_STATE_TRANSITION", "已完成记录不可退回草稿")

    if new_status == "COMPLETED":
        require_all_steps(steps, answers)
        record.action_card = build_action_card(template, steps, answers)
    else:
        record.action_card = None

    record.answers = answers
    record.status = new_status
    await db.commit()
    await db.refresh(record)
    return ok(
        SelfCoachingRecordOut(**record_to_out(record)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@self_coaching_router.get("/records")
async def list_records(
    request: Request,
    status: str | None = Query(default=None, pattern="^(DRAFT|COMPLETED)$"),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    stmt = (
        select(SelfCoachingRecord, CoachingTemplate.name)
        .join(CoachingTemplate, CoachingTemplate.id == SelfCoachingRecord.template_id)
        .where(SelfCoachingRecord.user_id == user.id)
    )
    if status:
        stmt = stmt.where(SelfCoachingRecord.status == status)
    stmt = (
        stmt.order_by(SelfCoachingRecord.created_at.desc())
        .offset((page - 1) * pageSize)
        .limit(pageSize)
    )
    rows = (await db.execute(stmt)).all()
    items = [
        SelfCoachingRecordListOut(
            id=record.id,
            template_id=record.template_id,
            template_name=template_name,
            status=record.status,
            created_at=to_iso(record.created_at),
            updated_at=to_iso(record.updated_at),
        ).model_dump(by_alias=True)
        for record, template_name in rows
    ]
    total = await count_records(db, user.id, status)
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@self_coaching_router.get("/records/{record_id}")
async def get_record(
    record_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    record = await get_own_record_or_404(db, user.id, record_id)
    return ok(
        SelfCoachingRecordOut(**record_to_out(record)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


emotion_journals_router = APIRouter(prefix="/emotion-journals", tags=["emotion-journals"])


@emotion_journals_router.post("", status_code=201)
async def create_journal(
    body: EmotionJournalIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    feedback = await pick_feedback(db, body.mood_type)
    source = body.source
    source_conversation_id = body.source_conversation_id
    if source_conversation_id is not None:
        conv = await db.scalar(
            select(AiConversation).where(
                AiConversation.id == source_conversation_id,
                AiConversation.user_id == user.id,
            )
        )
        if conv is None:
            raise AppError(404, "NOT_FOUND", "对话记录不存在")
        if conv.journal_id is not None:
            raise AppError(409, "JOURNAL_EXISTS", "该对话已生成情绪日记")
        source = "SELF_COACHING"
    journal = EmotionJournal(
        user_id=user.id,
        mood_type=body.mood_type,
        content=body.content.strip(),
        feedback=feedback,
        source=source,
        source_conversation_id=source_conversation_id,
    )
    db.add(journal)
    if source_conversation_id is not None:
        await db.flush()
        conv = await db.get(AiConversation, source_conversation_id)
        if conv is not None:
            conv.journal_id = journal.id
            # 记录"总结已确认"：对话详情据此展示总结与确认时间
            conv.summary = journal.content
            conv.summary_confirmed_at = utcnow_naive()
    await maybe_flag_crisis(db, user.id, "EMOTION_JOURNAL", body.content)
    await db.commit()
    await db.refresh(journal)
    return ok(
        EmotionJournalOut(**journal_to_out(journal)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@emotion_journals_router.get("")
async def list_journals(
    request: Request,
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    journalDate: date | None = Query(default=None, alias="date"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    start_at = end_at = None
    if journalDate is not None:
        start_at, end_at = business_day_range_utc_naive(journalDate)
    stmt = (
        select(EmotionJournal)
        .where(EmotionJournal.user_id == user.id)
        .order_by(EmotionJournal.created_at.desc())
        .offset((page - 1) * pageSize)
        .limit(pageSize)
    )
    if start_at is not None:
        stmt = stmt.where(
            EmotionJournal.created_at >= start_at,
            EmotionJournal.created_at < end_at,
        )
    journals = list(await db.scalars(stmt))
    items = [EmotionJournalOut(**journal_to_out(j)).model_dump(by_alias=True) for j in journals]
    total = await count_journals(db, user.id, start_at=start_at, end_at=end_at)
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@emotion_journals_router.get("/trend")
async def journal_trend(
    request: Request,
    days: int = Query(default=30, ge=7, le=90),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    return ok(
        EmotionTrendOut(**await journals_trend(db, user.id, days)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@emotion_journals_router.get("/calendar")
async def journal_calendar(
    request: Request,
    month: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    if month:
        year, mon = (int(part) for part in month.split("-"))
    else:
        now = business_today()
        year, mon = now.year, now.month
    return ok(
        EmotionCalendarOut(**await journals_calendar(db, user.id, year, mon)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@emotion_journals_router.get("/{journal_id}")
async def get_journal(
    journal_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    journal = await get_own_journal_or_404(db, user.id, journal_id)
    return ok(
        EmotionJournalOut(**journal_to_out(journal)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@emotion_journals_router.delete("/{journal_id}", status_code=204)
async def delete_journal(
    journal_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> None:
    journal = await get_own_journal_or_404(db, user.id, journal_id)
    await db.delete(journal)
    await db.commit()


checkins_router = APIRouter(prefix="/check-ins", tags=["check-ins"])


def checkin_to_out(record) -> dict:
    return {
        "id": record.id,
        "check_date": record.check_date.isoformat(),
        "content": record.content,
        "created_at": to_iso(record.created_at),
    }


@checkins_router.post("", status_code=201)
async def daily_check_in(
    body: CheckInIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    record, earned = await check_in(db, user, body.content)
    return ok(
        {
            "record": CheckInOut(**checkin_to_out(record)).model_dump(by_alias=True),
            "earnedBadges": [
                BadgeOut(
                    id=b.id,
                    key=b.key,
                    name=b.name,
                    description=b.description,
                    icon=b.icon,
                    earned_at=to_iso(utcnow_naive()),
                ).model_dump(by_alias=True)
                for b in earned
            ],
        },
        trace_id=request.state.trace_id,
    )


@checkins_router.get("")
async def my_checkins_endpoint(
    request: Request,
    month: str = Query(default=""),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    month = month or business_today().strftime("%Y-%m")
    rows = await my_checkins(db, user.id, month)
    items = [CheckInOut(**checkin_to_out(r)).model_dump(by_alias=True) for r in rows]
    return ok({"items": items}, trace_id=request.state.trace_id)


@checkins_router.get("/action")
async def latest_action_adjustment(
    request: Request,
    journalId: int = Query(ge=1),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    from sqlalchemy import select
    from app.growth.models import CheckIn
    from app.growth.service import get_own_journal_or_404

    await get_own_journal_or_404(db, user.id, journalId)
    suffix = f"（来源日记：{journalId}）"
    content = await db.scalar(select(CheckIn.content).where(
        CheckIn.user_id == user.id,
        CheckIn.content.startswith("行动调小："),
        CheckIn.content.endswith(suffix),
    ).order_by(CheckIn.check_date.desc()).limit(1))
    action = content[len("行动调小："):-len(suffix)] if content else None
    return ok({"action": action}, trace_id=request.state.trace_id)


@checkins_router.get("/leaderboard")
async def leaderboard_endpoint(
    request: Request,
    period: str = Query(default="month", pattern="^(week|month)$"),
    db: AsyncSession = Depends(get_async_db),
    user: User = Depends(get_current_user),
) -> dict:
    items = [LeaderboardItemOut(**item).model_dump(by_alias=True) for item in await leaderboard(db, period)]
    return ok({"items": items}, trace_id=request.state.trace_id)


@checkins_router.get("/stats")
async def stats_endpoint(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    return ok(
        CheckInStatsOut(**await my_stats(db, user.id)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


growth_assessments_router = APIRouter(prefix="/growth-assessments", tags=["growth-assessments"])


@growth_assessments_router.get("/template")
async def assessment_template(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    return ok(
        GrowthTemplateOut(**await get_template_payload(db)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@growth_assessments_router.post("", status_code=201)
async def submit(
    body: AssessmentSubmitIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    return ok(
        AssessmentResultOut(**await submit_assessment(db, user.id, body.answers)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@growth_assessments_router.get("")
async def history(
    request: Request,
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await list_results(db, user.id, page, pageSize)
    items = [AssessmentHistoryItemOut(**item).model_dump(by_alias=True) for item in rows]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@growth_assessments_router.get("/{result_id}")
async def detail(
    result_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    return ok(
        AssessmentResultOut(**await get_result_or_404(db, user.id, result_id)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )
