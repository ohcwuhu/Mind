"""运营后台接口：教练审核、用户/内容运营、系统配置、审计日志、AI 留痕统计与平台公开信息。"""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin import service as admin_service
from app.admin.schemas import (
    AdminUserOut,
    AgreementOut,
    ArticleAdminIn,
    ArticleAdminOut,
    ArticleAdminPatchIn,
    BannerAdminOut,
    BannerIn,
    BannerPatchIn,
    CategoryIn,
    CategoryOut,
    CategoryPatchIn,
    FeedbackAdminOut,
    FeedbackIn,
    FeedbackPatchIn,
    PublicPlatformConfigOut,
    StatsOut,
    SystemConfigUpdateIn,
    TagAdminOut,
    TagIn,
    TagPatchIn,
    UserStatusIn,
)
from app.admin.service import (
    get_all_configs,
    get_config_value,
    get_public_config,
    list_audit_logs,
    update_configs,
)
from app.ai.analysis.service import multimodal_overview
from app.coaching.schemas import AuditListOut, AuditOut, AuditRejectIn
from app.coaching.service import (
    approve_audit,
    get_audit_or_404,
    list_audits,
    reject_audit,
)
from app.community.schemas import CommunityBriefOut, CommunityStatusIn
from app.community.service import admin_list_communities, admin_set_community_status
from app.identity.deps import require_role
from app.identity.models import User
from app.platform.api import ok, paginated
from app.platform.cache import invalidate_home
from app.platform.clock import to_iso
from app.platform.deps import get_async_db
from app.platform.text import mask_phone

admin_router = APIRouter(prefix="/admin/coach-audits", tags=["admin-coach-audits"])


def audit_list_to_out(audit, user) -> dict:
    return AuditListOut(
        id=audit.id,
        coach_id=audit.coach_id,
        coach_name=user.nickname,
        submit_version=audit.submit_version,
        status=audit.status,
        remark=audit.remark,
        submitted_at=to_iso(audit.submitted_at),
        reviewed_at=to_iso(audit.reviewed_at),
    ).model_dump(by_alias=True)


def audit_detail_to_out(audit, user) -> dict:
    return AuditOut(
        id=audit.id,
        coach_id=audit.coach_id,
        coach_name=user.nickname,
        phone=mask_phone(user.phone),
        submit_version=audit.submit_version,
        status=audit.status,
        remark=audit.remark,
        snapshot=audit.profile_snapshot,
        submitted_at=to_iso(audit.submitted_at),
        reviewed_at=to_iso(audit.reviewed_at),
    ).model_dump(by_alias=True)


@admin_router.get("")
async def list_audits_endpoint(
    request: Request,
    status: str | None = Query(default=None, pattern="^(PENDING|APPROVED|REJECTED)$"),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await list_audits(db, status, page, pageSize)
    items = [audit_list_to_out(audit, user) for audit, user in rows]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@admin_router.get("/{audit_id}")
async def audit_detail(
    audit_id: int,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    audit, user = await get_audit_or_404(db, audit_id)
    return ok(audit_detail_to_out(audit, user), trace_id=request.state.trace_id)


@admin_router.post("/{audit_id}/approve")
async def approve(
    audit_id: int,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    audit = await approve_audit(db, admin, audit_id)
    invalidate_home()
    return ok({"id": audit.id, "status": audit.status}, trace_id=request.state.trace_id)


@admin_router.post("/{audit_id}/reject")
async def reject(
    audit_id: int,
    body: AuditRejectIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    audit = await reject_audit(db, admin, audit_id, body.reason)
    invalidate_home()
    return ok({"id": audit.id, "status": audit.status, "remark": audit.remark}, trace_id=request.state.trace_id)


admin_users_router = APIRouter(prefix="/admin/users", tags=["admin-users"])
admin_articles_router = APIRouter(prefix="/admin/articles", tags=["admin-articles"])
admin_categories_router = APIRouter(prefix="/admin/article-categories", tags=["admin-categories"])
admin_banners_router = APIRouter(prefix="/admin/banners", tags=["admin-banners"])
admin_tags_router = APIRouter(prefix="/admin/tags", tags=["admin-tags"])
admin_feedback_router = APIRouter(prefix="/admin/feedback-lib", tags=["admin-feedback"])
admin_stats_router = APIRouter(prefix="/admin/stats", tags=["admin-stats"])


@admin_users_router.get("")
async def admin_users(
    request: Request,
    keyword: str | None = Query(default=None, max_length=50),
    role: str | None = Query(default=None, pattern="^(USER|COACH|ADMIN)$"),
    status: str | None = Query(default=None, pattern="^(ENABLED|DISABLED)$"),
    createdFrom: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$", alias="createdFrom"),
    createdTo: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$", alias="createdTo"),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await admin_service.list_users(
        db, keyword, role, status, createdFrom, createdTo, page, pageSize
    )
    items = [AdminUserOut(**admin_service.user_to_admin_out(u)).model_dump(by_alias=True) for u in rows]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@admin_users_router.patch("/{user_id}/status")
async def admin_user_status(
    user_id: int,
    body: UserStatusIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    user = await admin_service.set_user_status(db, admin, user_id, body.status)
    return ok(
        {"id": user.id, "isDisabled": user.status != "ENABLED"},
        trace_id=request.state.trace_id,
    )


@admin_articles_router.get("")
async def admin_articles(
    request: Request,
    status: str | None = Query(default=None, pattern="^(PUBLISHED|DRAFT|OFFLINE)$"),
    categoryId: int | None = Query(default=None, alias="categoryId"),
    keyword: str | None = Query(default=None, max_length=50),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await admin_service.list_admin_articles(db, status, categoryId, keyword, page, pageSize)
    items = [ArticleAdminOut(**admin_service.article_to_admin_out(a)).model_dump(by_alias=True) for a in rows]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@admin_articles_router.post("", status_code=201)
async def admin_create_article(
    body: ArticleAdminIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    article = await admin_service.create_article(db, body)
    invalidate_home()
    return ok(
        ArticleAdminOut(**admin_service.article_to_admin_out(article)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@admin_articles_router.patch("/{article_id}")
async def admin_update_article(
    article_id: int,
    body: ArticleAdminPatchIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    article = await admin_service.update_article(db, article_id, body)
    invalidate_home()
    return ok(
        ArticleAdminOut(**admin_service.article_to_admin_out(article)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@admin_articles_router.delete("/{article_id}", status_code=204)
async def admin_delete_article(
    article_id: int,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> None:
    await admin_service.delete_article(db, article_id)
    invalidate_home()


@admin_categories_router.get("")
async def admin_categories(
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    items = [CategoryOut(**admin_service.category_to_out(c)).model_dump(by_alias=True)
             for c in await admin_service.list_admin_categories(db)]
    return ok({"items": items}, trace_id=request.state.trace_id)


@admin_categories_router.post("", status_code=201)
async def admin_create_category(
    body: CategoryIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    category = await admin_service.create_category(db, body)
    return ok(
        CategoryOut(**admin_service.category_to_out(category)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@admin_categories_router.patch("/{category_id}")
async def admin_update_category(
    category_id: int,
    body: CategoryPatchIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    category = await admin_service.update_category(db, category_id, body)
    return ok(
        CategoryOut(**admin_service.category_to_out(category)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@admin_categories_router.delete("/{category_id}", status_code=204)
async def admin_delete_category(
    category_id: int,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> None:
    await admin_service.delete_category(db, category_id)


@admin_banners_router.get("")
async def admin_banners(
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    items = [BannerAdminOut(**admin_service.banner_to_admin_out(b)).model_dump(by_alias=True)
             for b in await admin_service.list_admin_banners(db)]
    return ok({"items": items}, trace_id=request.state.trace_id)


@admin_banners_router.post("", status_code=201)
async def admin_create_banner(
    body: BannerIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    banner = await admin_service.create_banner(db, body)
    invalidate_home()
    return ok(
        BannerAdminOut(**admin_service.banner_to_admin_out(banner)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@admin_banners_router.patch("/{banner_id}")
async def admin_update_banner(
    banner_id: int,
    body: BannerPatchIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    banner = await admin_service.update_banner(db, banner_id, body)
    invalidate_home()
    return ok(
        BannerAdminOut(**admin_service.banner_to_admin_out(banner)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@admin_banners_router.delete("/{banner_id}", status_code=204)
async def admin_delete_banner(
    banner_id: int,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> None:
    await admin_service.delete_banner(db, banner_id)
    invalidate_home()


@admin_tags_router.get("")
async def admin_tags(
    request: Request,
    type: str | None = Query(default=None, pattern="^(FIELD|AUDIENCE)$"),
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    items = [TagAdminOut(**admin_service.tag_to_admin_out(t)).model_dump(by_alias=True)
             for t in await admin_service.list_admin_tags(db, type)]
    return ok({"items": items}, trace_id=request.state.trace_id)


@admin_tags_router.post("", status_code=201)
async def admin_create_tag(
    body: TagIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    tag = await admin_service.create_tag(db, body)
    invalidate_home()
    return ok(
        TagAdminOut(**admin_service.tag_to_admin_out(tag)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@admin_tags_router.patch("/{tag_id}")
async def admin_update_tag(
    tag_id: int,
    body: TagPatchIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    tag = await admin_service.update_tag(db, tag_id, body)
    invalidate_home()
    return ok(
        TagAdminOut(**admin_service.tag_to_admin_out(tag)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@admin_tags_router.delete("/{tag_id}", status_code=204)
async def admin_delete_tag(
    tag_id: int,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> None:
    await admin_service.delete_tag(db, tag_id)
    invalidate_home()


@admin_feedback_router.get("")
async def admin_feedback(
    request: Request,
    moodType: str | None = Query(default=None, alias="moodType"),
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    items = [FeedbackAdminOut(**admin_service.feedback_to_out(f)).model_dump(by_alias=True)
             for f in await admin_service.list_admin_feedback(db, moodType)]
    return ok({"items": items}, trace_id=request.state.trace_id)


@admin_feedback_router.post("", status_code=201)
async def admin_create_feedback(
    body: FeedbackIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    item = await admin_service.create_feedback(db, body)
    return ok(
        FeedbackAdminOut(**admin_service.feedback_to_out(item)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@admin_feedback_router.patch("/{item_id}")
async def admin_update_feedback(
    item_id: int,
    body: FeedbackPatchIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    item = await admin_service.update_feedback(db, item_id, body)
    return ok(
        FeedbackAdminOut(**admin_service.feedback_to_out(item)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@admin_feedback_router.delete("/{item_id}", status_code=204)
async def admin_delete_feedback(
    item_id: int,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> None:
    await admin_service.delete_feedback(db, item_id)


@admin_stats_router.get("")
async def admin_stats(
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    return ok(
        StatsOut(**await admin_service.admin_stats(db)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


admin_config_router = APIRouter(prefix="/admin/system-configs", tags=["admin-config"])


@admin_config_router.get("")
async def admin_system_configs(
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    return ok({"items": await get_all_configs(db)}, trace_id=request.state.trace_id)


@admin_config_router.put("")
async def admin_update_system_configs(
    body: SystemConfigUpdateIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    items = [{"key": item.key, "value": item.value} for item in body.items]
    return ok(
        {"items": await update_configs(db, admin, items)},
        trace_id=request.state.trace_id,
    )


admin_communities_router = APIRouter(prefix="/admin/communities", tags=["admin-communities"])


@admin_communities_router.get("")
async def admin_communities(
    request: Request,
    keyword: str | None = Query(default=None, max_length=32),
    status: str | None = Query(default=None, pattern="^(ACTIVE|DISABLED)$"),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await admin_list_communities(db, keyword, status, page, pageSize)
    items = [CommunityBriefOut(**item).model_dump(by_alias=True) for item in rows]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@admin_communities_router.patch("/{community_id}/status")
async def admin_community_status(
    community_id: int,
    body: CommunityStatusIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    community = await admin_set_community_status(db, community_id, body.status)
    return ok({"id": community.id, "status": community.status}, trace_id=request.state.trace_id)


# ---------- 审计日志：管理端查询 ----------

admin_audit_router = APIRouter(prefix="/admin/audit-logs", tags=["admin-audit-logs"])


@admin_audit_router.get("")
async def admin_audit_logs(
    request: Request,
    actorUserId: int | None = Query(default=None, alias="actorUserId"),
    action: str | None = Query(default=None),
    targetType: str | None = Query(default=None, alias="targetType"),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await list_audit_logs(
        db,
        actor_user_id=actorUserId,
        action=action,
        target_type=targetType,
        page=page,
        page_size=pageSize,
    )
    actor_ids = {r.actor_user_id for r in rows if r.actor_user_id is not None}
    actors = {
        u.id: u
        for u in await db.scalars(select(User).where(User.id.in_(actor_ids)))
    } if actor_ids else {}
    items = [
        {
            "id": r.id,
            "actorUserId": r.actor_user_id,
            "actorRole": r.actor_role,
            "actorNickname": actors[r.actor_user_id].nickname if r.actor_user_id in actors else "",
            "action": r.action,
            "targetType": r.target_type,
            "targetId": r.target_id,
            "detail": r.detail,
            "ip": r.ip,
            "createdAt": to_iso(r.created_at),
        }
        for r in rows
    ]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


# ---------- AI 留痕统计 ----------
# 为技术报告"应用成效"与"系统性能"两节提供直接可引用的数据出口。
# 仅管理员可访问；返回口径中的 ``sampled`` 说明分位数基于多少条明细样本。

admin_ai_router = APIRouter(prefix="/admin/stats", tags=["admin-ai-stats"])


@admin_ai_router.get("/multimodal")
async def multimodal_stats(
    request: Request,
    days: int = Query(default=30, ge=1, le=365, description="统计窗口（天）"),
    source: str | None = Query(
        default=None,
        pattern="^(HTTP_ANALYZE|VIDEO_CALL)$",
        description="留痕来源，缺省为全部",
    ),
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    """多模态留痕与 AI 教练会话的统计概览。

    返回内容：

    - ``totals``      分析总数、抽样条数、状态分布与成功率
    - ``degradation`` 触发降级的分析与原因分布（动态融合降级机制的运行证据）
    - ``modalities``  各模态缺失率
    - ``latency``     分段耗时分位数（P50 / P95）
    - ``risk``        平台与 Dify 风险分布及两侧一致性
    - ``stages``      五阶段分布
    - ``coaching``    会话数、消息数、去重用户数
    - ``daily``       逐日分析量趋势
    """
    overview = await multimodal_overview(db, days=days, source=source)
    return ok(overview, trace_id=request.state.trace_id)


# ---------- 平台公开信息（合规：心理援助热线 / 免责声明等） ----------

platform_router = APIRouter(prefix="/platform", tags=["platform"])


@platform_router.get("/config")
async def platform_config(
    request: Request,
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    return ok(
        PublicPlatformConfigOut(**await get_public_config(db)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@platform_router.get("/agreement")
async def platform_agreement(
    request: Request,
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    version = await get_config_value(db, "agreement_version")
    content = await get_config_value(db, "agreement_content")
    return ok(
        AgreementOut(version=version, content=content).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )
