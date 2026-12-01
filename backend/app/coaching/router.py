from collections import defaultdict
from datetime import datetime, timedelta
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.coaching.appointments import (
    cancel_coach_appointment,
    cancel_my_appointment,
    case_stats,
    case_to_out,
    cases_to_markdown,
    coach_appointments_to_out,
    coach_reviews,
    coach_reviews_with_service,
    complete_appointment,
    confirm_appointment,
    create_appointment,
    create_case,
    create_review,
    delete_case,
    get_appointment_ctx,
    get_my_review,
    get_own_case_or_404,
    list_all_cases,
    list_cases,
    list_coach_appointments,
    list_my_appointments,
    mark_no_show_appointment,
    my_appointments_to_out,
    reschedule_appointment,
    review_to_out,
    update_case,
)
from app.coaching.service import (
    create_phrase,
    create_profile,
    create_service,
    delete_phrase,
    get_profile_or_404,
    list_clients,
    list_coach_slots,
    list_platform_phrases,
    my_phrases,
    profile_to_out,
    replace_coach_slots,
    save_platform_phrase,
    service_to_out,
    submit_audit,
    update_client_remark,
    update_phrase,
    update_profile,
    update_service,
)
from app.coaching.models import CoachProfile, CoachSlot, CoachTag, Service, Tag
from app.coaching.schemas import (
    AppointmentCreateIn,
    AppointmentOut,
    AppointmentStatusOut,
    CancelAppointmentIn,
    CaseRecordIn,
    CaseRecordOut,
    CaseRecordPatchIn,
    CaseStatsOut,
    ClientOut,
    ClientPatchIn,
    CoachAppointmentOut,
    CoachProfileIn,
    CoachProfileOut,
    CoachProfilePatchIn,
    CoachReviewOut,
    PhraseIn,
    PhraseOut,
    PhrasePatchIn,
    RescheduleAppointmentIn,
    ReviewIn,
    ReviewOut,
    SavePhraseIn,
    ServiceIn,
    ServiceOut,
    ServicePatchIn,
    SlotBatchIn,
    SlotOut,
)
from app.identity.deps import get_current_coach, get_current_user
from app.identity.models import User
from app.platform.api import ok, paginated
from app.platform.clock import BUSINESS_TIMEZONE, business_now, business_today, to_iso
from app.platform.deps import get_async_db
from app.platform.errors import AppError
from app.platform.text import mask_phone


coach_router = APIRouter(prefix="/coach", tags=["coach"])


@coach_router.post("/profile", status_code=201)
async def submit_profile(
    body: CoachProfileIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    profile = await create_profile(db, user, body)
    return ok(
        CoachProfileOut(**await profile_to_out(db, profile)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@coach_router.get("/profile")
async def get_profile(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    profile = await get_profile_or_404(db, user.id)
    return ok(
        CoachProfileOut(**await profile_to_out(db, profile)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@coach_router.patch("/profile")
async def patch_profile(
    body: CoachProfilePatchIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    profile = await update_profile(db, user, body)
    return ok(
        CoachProfileOut(**await profile_to_out(db, profile)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@coach_router.post("/profile/submit-audit")
async def resubmit_audit(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    profile = await submit_audit(db, user)
    return ok(
        CoachProfileOut(**await profile_to_out(db, profile)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


# ---------- 服务项目 ----------


@coach_router.get("/services")
async def coach_services(
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    from app.coaching.service import get_coach_services

    items = [
        ServiceOut(**service_to_out(s)).model_dump(by_alias=True)
        for s in await get_coach_services(db, coach.id)
    ]
    return ok({"items": items}, trace_id=request.state.trace_id)


@coach_router.post("/services", status_code=201)
async def coach_create_service(
    body: ServiceIn,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    service = await create_service(db, coach.id, body)
    return ok(
        ServiceOut(**service_to_out(service)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@coach_router.patch("/services/{service_id}")
async def coach_update_service(
    service_id: int,
    body: ServicePatchIn,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    service = await update_service(db, coach.id, service_id, body)
    return ok(
        ServiceOut(**service_to_out(service)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


# ---------- 时段设置 ----------


@coach_router.get("/slots")
async def coach_slots(
    request: Request,
    startDate: str = Query(default="", alias="startDate"),
    endDate: str = Query(default="", alias="endDate"),
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    from datetime import timedelta

    today = business_today()
    start = startDate or today.isoformat()
    end = endDate or (today + timedelta(days=14)).isoformat()
    slots = await list_coach_slots(db, coach.id, start, end)
    items = [
        SlotOut(
            id=s.id,
            coach_id=s.coach_id,
            date=s.date.isoformat(),
            start_time=s.start_time.strftime("%H:%M"),
            end_time=s.end_time.strftime("%H:%M"),
            status=s.status,
        ).model_dump(by_alias=True)
        for s in slots
    ]
    return ok({"items": items}, trace_id=request.state.trace_id)


@coach_router.put("/slots")
async def coach_replace_slots(
    body: SlotBatchIn,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    slots = await replace_coach_slots(db, coach.id, body)
    items = [
        SlotOut(
            id=s.id,
            coach_id=s.coach_id,
            date=s.date.isoformat(),
            start_time=s.start_time.strftime("%H:%M"),
            end_time=s.end_time.strftime("%H:%M"),
            status=s.status,
        ).model_dump(by_alias=True)
        for s in slots
    ]
    return ok({"items": items}, trace_id=request.state.trace_id)


# ---------- 客户管理 ----------


@coach_router.get("/clients")
async def coach_clients(
    request: Request,
    keyword: str | None = Query(default=None, max_length=32),
    followupDays: int | None = Query(default=None, ge=1, le=90, alias="followupDays"),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await list_clients(db, coach.id, keyword, followupDays, page, pageSize)
    items = [
        ClientOut(
            id=relation.id,
            user_id=user.id,
            nickname=user.nickname,
            phone=mask_phone(user.phone),
            last_appointment_at=to_iso(relation.last_appointment_at),
            remark=relation.remark,
        ).model_dump(by_alias=True)
        for relation, user in rows
    ]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@coach_router.patch("/clients/{relation_id}")
async def coach_update_client(
    relation_id: int,
    body: ClientPatchIn,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    relation = await update_client_remark(db, coach.id, relation_id, body.remark)
    return ok({"id": relation.id, "remark": relation.remark}, trace_id=request.state.trace_id)


# ---------- 话术库 ----------


@coach_router.get("/phrases")
async def coach_phrases_endpoint(
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    items = [
        PhraseOut(
            id=p.id,
            category=p.category,
            content=p.content,
            source=p.source,
            created_at=to_iso(p.created_at),
        ).model_dump(by_alias=True)
        for p in await my_phrases(db, coach.id)
    ]
    return ok({"items": items}, trace_id=request.state.trace_id)


@coach_router.post("/phrases", status_code=201)
async def coach_create_phrase_endpoint(
    body: PhraseIn,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    phrase = await create_phrase(db, coach.id, body.category, body.content)
    return ok(
        PhraseOut(
            id=phrase.id,
            category=phrase.category,
            content=phrase.content,
            source=phrase.source,
            created_at=to_iso(phrase.created_at),
        ).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@coach_router.post("/phrases/save", status_code=201)
async def coach_save_phrase(
    body: SavePhraseIn,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    phrase = await save_platform_phrase(db, coach.id, body.phrase_id)
    return ok(
        PhraseOut(
            id=phrase.id,
            category=phrase.category,
            content=phrase.content,
            source=phrase.source,
            created_at=to_iso(phrase.created_at),
        ).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@coach_router.patch("/phrases/{phrase_id}")
async def coach_update_phrase_endpoint(
    phrase_id: int,
    body: PhrasePatchIn,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    phrase = await update_phrase(db, coach.id, phrase_id, body.category, body.content)
    return ok(
        PhraseOut(
            id=phrase.id,
            category=phrase.category,
            content=phrase.content,
            source=phrase.source,
            created_at=to_iso(phrase.created_at),
        ).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@coach_router.delete("/phrases/{phrase_id}", status_code=204)
async def coach_delete_phrase_endpoint(
    phrase_id: int,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> None:
    await delete_phrase(db, coach.id, phrase_id)


phrase_library_router = APIRouter(prefix="/phrase-library", tags=["phrase-library"])


@phrase_library_router.get("")
async def platform_phrases_endpoint(
    request: Request,
    category: str | None = Query(default=None, pattern="^(OPENING|RESOURCE|FUTURE|ACTION|OTHER)$"),
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    items = [
        {"id": p.id, "category": p.category, "content": p.content}
        for p in await list_platform_phrases(db, category)
    ]
    return ok({"items": items}, trace_id=request.state.trace_id)


# ---------- 预约管理 ----------


@coach_router.get("/appointments")
async def coach_appointments(
    request: Request,
    status: str | None = Query(
        default=None,
        pattern="^(PENDING|CONFIRMED|COMPLETED|CANCELLED|NO_SHOW|RESCHEDULED)$",
    ),
    date: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await list_coach_appointments(db, coach.id, status, date, page, pageSize)
    items = [CoachAppointmentOut(**item).model_dump(by_alias=True) for item in await coach_appointments_to_out(db, rows)]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@coach_router.get("/reviews")
async def coach_reviews_endpoint(
    request: Request,
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await coach_reviews_with_service(db, coach.id, page, pageSize)
    items = [CoachReviewOut(**item).model_dump(by_alias=True) for item in rows]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@coach_router.post("/appointments/{appointment_id}/confirm")
async def coach_confirm(
    appointment_id: int,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    appointment = await confirm_appointment(db, coach.id, appointment_id)
    return ok(
        AppointmentStatusOut(id=appointment.id, status=appointment.status).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@coach_router.post("/appointments/{appointment_id}/cancel")
async def coach_cancel(
    appointment_id: int,
    body: CancelAppointmentIn,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    appointment = await cancel_coach_appointment(db, coach.id, appointment_id, body.cancel_reason, coach.user_id)
    return ok(
        AppointmentStatusOut(
            id=appointment.id,
            status=appointment.status,
            cancel_reason=appointment.cancel_reason,
        ).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@coach_router.post("/appointments/{appointment_id}/complete")
async def coach_complete(
    appointment_id: int,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    appointment = await complete_appointment(db, coach.id, appointment_id)
    return ok(
        AppointmentStatusOut(
            id=appointment.id,
            status=appointment.status,
            completed_at=appointment.completed_at.isoformat() if appointment.completed_at else None,
        ).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


# ---------- 个案记录 ----------


@coach_router.get("/cases/stats")
async def coach_case_stats(
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    return ok(
        CaseStatsOut(**await case_stats(db, coach.id)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@coach_router.get("/cases/export")
async def coach_cases_export(
    request: Request,
    ids: str | None = Query(default=None, max_length=2000, description="逗号分隔的个案编号，缺省导出全部"),
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> Response:
    parsed_ids: list[int] | None = None
    if ids:
        parts = [part.strip() for part in ids.split(",") if part.strip()]
        if not parts:
            raise AppError(400, "VALIDATION_ERROR", "个案编号不能为空")
        try:
            parsed_ids = [int(part) for part in parts]
        except ValueError:
            raise AppError(400, "VALIDATION_ERROR", "个案编号格式错误") from None
    records = await list_all_cases(db, coach.id, ids=parsed_ids)
    if parsed_ids is not None and len(records) != len(set(parsed_ids)):
        raise AppError(400, "VALIDATION_ERROR", "包含不存在的个案编号")
    filename = f"个案记录_{datetime.now().strftime('%Y%m%d')}.md"
    return Response(
        content=cases_to_markdown(records),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@coach_router.get("/cases")
async def coach_cases(
    request: Request,
    keyword: str | None = Query(default=None, max_length=32),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await list_cases(db, coach.id, keyword, page, pageSize)
    items = [CaseRecordOut(**case_to_out(r)).model_dump(by_alias=True) for r in rows]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@coach_router.post("/cases", status_code=201)
async def coach_create_case(
    body: CaseRecordIn,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    record = await create_case(db, coach.id, body)
    return ok(CaseRecordOut(**case_to_out(record)).model_dump(by_alias=True), trace_id=request.state.trace_id)


@coach_router.get("/cases/{case_id}")
async def coach_case_detail(
    case_id: int,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    record = await get_own_case_or_404(db, coach.id, case_id)
    return ok(CaseRecordOut(**case_to_out(record)).model_dump(by_alias=True), trace_id=request.state.trace_id)


@coach_router.patch("/cases/{case_id}")
async def coach_update_case(
    case_id: int,
    body: CaseRecordPatchIn,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    record = await update_case(db, coach.id, case_id, body)
    return ok(CaseRecordOut(**case_to_out(record)).model_dump(by_alias=True), trace_id=request.state.trace_id)


@coach_router.delete("/cases/{case_id}", status_code=204)
async def coach_delete_case(
    case_id: int,
    request: Request,
    coach: CoachProfile = Depends(get_current_coach),
    db: AsyncSession = Depends(get_async_db),
) -> None:
    await delete_case(db, coach.id, case_id)


"""公开教练目录：列表、详情、可预约时段。"""

coaches_router = APIRouter(prefix="/coaches", tags=["coaches"])


async def get_approved_coach_or_404(db: AsyncSession, coach_id: int) -> CoachProfile:
    coach = await db.scalar(
        select(CoachProfile).where(
            CoachProfile.id == coach_id,
            CoachProfile.audit_status == "APPROVED",
            CoachProfile.deleted_at.is_(None),
        )
    )
    if coach is None:
        raise AppError(404, "COACH_NOT_FOUND", "教练不存在或暂未上架")
    return coach


async def coach_tags(db: AsyncSession, coach_id: int) -> list[str]:
    return list(
        await db.scalars(
            select(Tag.name)
            .join(CoachTag, CoachTag.tag_id == Tag.id)
            .where(CoachTag.coach_id == coach_id)
            .order_by(Tag.sort_order)
        )
    )


async def coach_brief(db: AsyncSession, coach: CoachProfile) -> dict:
    user = await db.get(User, coach.user_id)
    return {
        "id": coach.id,
        "nickname": user.nickname if user else "",
        "avatarUrl": user.avatar_url if user else None,
        "tagNames": await coach_tags(db, coach.id),
        "yearsOfExperience": coach.years_of_experience,
        "rating": float(coach.rating),
        "reviewCount": coach.review_count,
        "serviceConcept": coach.service_concept,
    }


async def coach_briefs(db: AsyncSession, coaches: list[CoachProfile]) -> list[dict]:
    """批量构造教练摘要（避免列表接口 N+1）。"""
    if not coaches:
        return []
    coach_ids = [c.id for c in coaches]
    user_ids = [c.user_id for c in coaches]

    tag_rows = (await db.execute(
        select(CoachTag.coach_id, Tag.name)
        .join(Tag, Tag.id == CoachTag.tag_id)
        .where(CoachTag.coach_id.in_(coach_ids))
        .order_by(Tag.sort_order)
    )).all()
    tags_map: dict[int, list[str]] = defaultdict(list)
    for coach_id, name in tag_rows:
        tags_map[coach_id].append(name)

    users = {u.id: u for u in await db.scalars(select(User).where(User.id.in_(user_ids)))}
    return [
        {
            "id": c.id,
            "nickname": users[c.user_id].nickname if c.user_id in users else "",
            "avatarUrl": users[c.user_id].avatar_url if c.user_id in users else None,
            "tagNames": tags_map.get(c.id, []),
            "yearsOfExperience": c.years_of_experience,
            "rating": float(c.rating),
            "reviewCount": c.review_count,
            "serviceConcept": c.service_concept,
        }
        for c in coaches
    ]


@coaches_router.get("")
async def list_coaches(
    request: Request,
    keyword: str | None = Query(default=None, max_length=32),
    tagId: int | None = Query(default=None, alias="tagId"),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    stmt = (
        select(CoachProfile)
        .where(
            CoachProfile.audit_status == "APPROVED",
            CoachProfile.deleted_at.is_(None),
        )
    )
    if keyword:
        stmt = stmt.join(User, User.id == CoachProfile.user_id).where(User.nickname.like(f"%{keyword}%"))
    if tagId:
        stmt = stmt.where(
            CoachProfile.id.in_(
                select(CoachTag.coach_id).where(CoachTag.tag_id == tagId)
            )
        )
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    coaches = list(
        await db.scalars(
            stmt.order_by(CoachProfile.rating.desc(), CoachProfile.id.desc())
            .offset((page - 1) * pageSize)
            .limit(pageSize)
        )
    )
    items = await coach_briefs(db, coaches)
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@coaches_router.get("/{coach_id}")
async def coach_detail(coach_id: int, request: Request, db: AsyncSession = Depends(get_async_db)) -> dict:
    coach = await get_approved_coach_or_404(db, coach_id)
    data = await coach_brief(db, coach)
    data["bio"] = coach.bio
    data["trainingExp"] = coach.training_exp
    data["services"] = [
        {
            "id": s.id,
            "name": s.name,
            "serviceType": s.service_type,
            "durationMin": s.duration_min,
            "priceInCents": s.price_in_cents,
            "description": s.description,
        }
        for s in await db.scalars(
            select(Service).where(Service.coach_id == coach.id, Service.is_enabled.is_(True))
        )
    ]
    return ok(data, trace_id=request.state.trace_id)


@coaches_router.get("/{coach_id}/slots")
async def coach_slots(coach_id: int, request: Request, db: AsyncSession = Depends(get_async_db)) -> dict:  # noqa: F811
    await get_approved_coach_or_404(db, coach_id)
    start = business_today()
    end = start + timedelta(days=14)
    slots = list(
        await db.scalars(
            select(CoachSlot)
            .where(
                CoachSlot.coach_id == coach_id,
                CoachSlot.status == "AVAILABLE",
                CoachSlot.date >= start,
                CoachSlot.date <= end,
            )
            .order_by(CoachSlot.date, CoachSlot.start_time)
        )
    )
    items = [
        {
            "id": s.id,
            "coachId": s.coach_id,
            "date": s.date.isoformat(),
            "startTime": s.start_time.strftime("%H:%M"),
            "endTime": s.end_time.strftime("%H:%M"),
            "status": s.status,
        }
        for s in slots
        if datetime.combine(s.date, s.start_time, tzinfo=BUSINESS_TIMEZONE) > business_now()
    ]
    return ok({"items": items}, trace_id=request.state.trace_id)


@coaches_router.get("/{coach_id}/reviews")
async def coach_reviews_endpoint(  # noqa: F811
    coach_id: int,
    request: Request,
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    await get_approved_coach_or_404(db, coach_id)
    rows, total = await coach_reviews(db, coach_id, page, pageSize)
    items = [ReviewOut(**review_to_out(review, user.nickname)).model_dump(by_alias=True) for review, user in rows]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


"""公开标签目录（教练入驻表单与筛选用）。"""

tags_router = APIRouter(prefix="/tags", tags=["tags"])


@tags_router.get("")
async def list_tags(
    request: Request,
    type: str | None = Query(default=None, pattern="^(FIELD|AUDIENCE)$"),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    stmt = (
        select(Tag)
        .where(Tag.is_enabled.is_(True))
        .order_by(Tag.type, Tag.sort_order, Tag.id)
    )
    if type:
        stmt = stmt.where(Tag.type == type)
    tags = await db.scalars(stmt)
    items = [
        {"id": t.id, "name": t.name, "type": t.type}
        for t in tags
    ]
    return ok({"items": items}, trace_id=request.state.trace_id)


appointments_router = APIRouter(prefix="/appointments", tags=["appointments"])


@appointments_router.post("", status_code=201)
async def book_appointment(
    body: AppointmentCreateIn,
    request: Request,
    idempotencyKey: str | None = Header(default=None, max_length=36, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    appointment, created = await create_appointment(db, user, body, idempotencyKey)
    payload = AppointmentOut(**await get_appointment_ctx(db, appointment)).model_dump(by_alias=True)
    if not created:
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=200,
            content={"code": "OK", "message": "success", "data": payload, "traceId": request.state.trace_id},
        )
    return ok(payload, trace_id=request.state.trace_id)


@appointments_router.get("/mine")
async def my_appointments(
    request: Request,
    status: str | None = Query(default=None, pattern="^(PENDING|CONFIRMED|COMPLETED|CANCELLED|NO_SHOW|RESCHEDULED)$"),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await list_my_appointments(db, user.id, status, page, pageSize)
    items = [AppointmentOut(**item).model_dump(by_alias=True) for item in await my_appointments_to_out(db, rows)]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@appointments_router.post("/{appointment_id}/cancel")
async def cancel_appointment(
    appointment_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
    body: CancelAppointmentIn | None = None,
) -> dict:
    appointment = await cancel_my_appointment(
        db, user, appointment_id, reason=body.cancel_reason if body else None
    )
    return ok(
        AppointmentOut(**await get_appointment_ctx(db, appointment)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@appointments_router.post("/{appointment_id}/reschedule")
async def reschedule_appointment_route(
    appointment_id: int,
    body: RescheduleAppointmentIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    old_appointment, new_appointment = await reschedule_appointment(
        db, user, appointment_id, body.slot_id, body.service_id
    )
    return ok({
        "old": AppointmentOut(**await get_appointment_ctx(db, old_appointment)).model_dump(by_alias=True),
        "new": AppointmentOut(**await get_appointment_ctx(db, new_appointment)).model_dump(by_alias=True),
    }, trace_id=request.state.trace_id)


@appointments_router.post("/{appointment_id}/no-show")
async def mark_no_show_route(
    appointment_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    if user.role == "ADMIN":
        appointment = await mark_no_show_appointment(db, user, appointment_id)
    else:
        profile = await db.scalar(select(CoachProfile).where(CoachProfile.user_id == user.id))
        if profile is None or profile.audit_status != "APPROVED":
            raise AppError(403, "COACH_NOT_APPROVED", "仅教练或管理员可标记未赴约")
        appointment = await mark_no_show_appointment(db, user, appointment_id, profile.id)
    return ok(
        AppointmentOut(**await get_appointment_ctx(db, appointment)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@appointments_router.post("/{appointment_id}/review", status_code=201)
async def review_appointment(
    appointment_id: int,
    body: ReviewIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    review = await create_review(db, user, appointment_id, body.rating, body.content)
    return ok(
        ReviewOut(**review_to_out(review, user.nickname)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@appointments_router.get("/{appointment_id}/review")
async def my_appointment_review(
    appointment_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    review = await get_my_review(db, user.id, appointment_id)
    if review is None:
        from app.platform.errors import AppError

        raise AppError(404, "NOT_FOUND", "还没有评价")
    return ok(
        ReviewOut(**review_to_out(review, user.nickname)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )
