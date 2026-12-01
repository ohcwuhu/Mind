from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.content.schemas import (
    ArticleDetailOut,
    ArticleListOut,
    BannerOut,
    CoachBriefOut,
    HomeOut,
    QuickEntryOut,
)
from app.content.service import (
    QUICK_ENTRIES,
    article_detail_to_out,
    article_to_out,
    get_banners,
    get_favorite_ids,
    get_featured_articles,
    get_public_article_or_404,
    get_public_articles,
    get_recommended_coaches,
    increment_view_count,
    list_categories,
    toggle_favorite,
)
from app.identity.deps import get_current_user, get_optional_user
from app.identity.models import User
from app.platform.api import ok, paginated
from app.platform.cache import get as cache_get, set as cache_set
from app.platform.deps import get_async_db

articles_router = APIRouter(prefix="/articles", tags=["articles"])
categories_router = APIRouter(prefix="/article-categories", tags=["articles"])
home_router = APIRouter(prefix="/home", tags=["home"])


@articles_router.get("")
async def list_articles(
    request: Request,
    categoryId: int | None = Query(default=None, alias="categoryId"),
    keyword: str | None = Query(default=None, max_length=50),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await get_public_articles(db, categoryId, keyword, page, pageSize)
    favorite_ids = await get_favorite_ids(db, user.id, [a.id for a in rows]) if user else set()
    items = [ArticleListOut(**article_to_out(a, favorite_ids)).model_dump(by_alias=True) for a in rows]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@articles_router.get("/{article_id}")
async def article_detail(
    article_id: int,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    article = await get_public_article_or_404(db, article_id)
    favorite_ids = await get_favorite_ids(db, user.id, [article.id]) if user else set()
    await increment_view_count(db, article)
    return ok(
        ArticleDetailOut(**article_detail_to_out(article, favorite_ids)).model_dump(by_alias=True),
        trace_id=request.state.trace_id,
    )


@articles_router.post("/{article_id}/favorite")
async def favorite_article(
    article_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    is_favorite = await toggle_favorite(db, user.id, article_id)
    return ok({"isFavorite": is_favorite}, trace_id=request.state.trace_id)


@categories_router.get("")
async def article_categories(request: Request, db: AsyncSession = Depends(get_async_db)) -> dict:
    items = [
        {"id": c.id, "name": c.name, "sortOrder": c.sort_order}
        for c in await list_categories(db)
    ]
    return ok({"items": items}, trace_id=request.state.trace_id)


def banner_to_out(banner) -> BannerOut:
    return BannerOut(
        id=banner.id,
        title=banner.title,
        image_url=banner.image_url,
        link_type=banner.link_type,
        link_value=banner.link_value,
        sort_order=banner.sort_order,
    )


@home_router.get("")
async def get_home(
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    if user is None:
        cached = cache_get("home:anon")
        if cached is not None:
            return ok(cached, trace_id=request.state.trace_id)
    banners = await get_banners(db)
    articles = await get_featured_articles(db)
    favorite_ids = await get_favorite_ids(db, user.id, [a.id for a in articles]) if user else set()

    home = HomeOut(
        banners=[banner_to_out(b) for b in banners],
        quick_entries=[QuickEntryOut(**entry) for entry in QUICK_ENTRIES],
        featured_articles=[ArticleListOut(**article_to_out(a, favorite_ids)) for a in articles],
        recommended_coaches=[CoachBriefOut(**c) for c in await get_recommended_coaches(db)],
    )
    payload = home.model_dump(by_alias=True)
    if user is None:
        cache_set("home:anon", payload)
    return ok(payload, trace_id=request.state.trace_id)


@home_router.get("/banners")
async def get_banners_endpoint(request: Request, db: AsyncSession = Depends(get_async_db)) -> dict:
    items = [banner_to_out(b) for b in await get_banners(db)]
    return ok({"items": items}, trace_id=request.state.trace_id)
