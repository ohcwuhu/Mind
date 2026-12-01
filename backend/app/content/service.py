"""科普文章与首页聚合业务逻辑。"""

from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.coaching.models import CoachProfile, CoachTag, Tag
from app.content.models import Article, ArticleCategory, ArticleFavorite, Banner
from app.identity.models import User
from app.platform.clock import to_iso
from app.platform.errors import AppError
from app.platform.text import sanitize_html


async def get_public_articles(
    db: AsyncSession,
    category_id: int | None,
    keyword: str | None,
    page: int,
    page_size: int,
) -> tuple[list[Article], int]:
    stmt = select(Article).where(
        Article.status == "PUBLISHED",
        Article.deleted_at.is_(None),
    )
    if category_id:
        stmt = stmt.where(Article.category_id == category_id)
    if keyword:
        stmt = stmt.where(Article.title.like(f"%{keyword}%"))
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        await db.scalars(
            stmt.order_by(Article.is_pinned.desc(), Article.published_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return rows, total


async def get_public_article_or_404(db: AsyncSession, article_id: int) -> Article:
    article = await db.scalar(
        select(Article).where(
            Article.id == article_id,
            Article.status == "PUBLISHED",
            Article.deleted_at.is_(None),
        )
    )
    if article is None:
        raise AppError(404, "ARTICLE_NOT_FOUND", "文章不存在或已下架")
    return article


async def increment_view_count(db: AsyncSession, article: Article) -> None:
    article.view_count += 1
    await db.commit()
    await db.refresh(article)


async def list_categories(db: AsyncSession) -> list[ArticleCategory]:
    stmt = (
        select(ArticleCategory)
        .where(ArticleCategory.is_enabled.is_(True))
        .order_by(ArticleCategory.sort_order)
    )
    return list(await db.scalars(stmt))


async def get_favorite_ids(db: AsyncSession, user_id: int, article_ids: list[int]) -> set[int]:
    if not article_ids:
        return set()
    rows = await db.scalars(
        select(ArticleFavorite.article_id).where(
            ArticleFavorite.user_id == user_id,
            ArticleFavorite.article_id.in_(article_ids),
        )
    )
    return set(rows)


async def toggle_favorite(db: AsyncSession, user_id: int, article_id: int) -> bool:
    await get_public_article_or_404(db, article_id)
    favorite = await db.scalar(
        select(ArticleFavorite).where(
            ArticleFavorite.user_id == user_id,
            ArticleFavorite.article_id == article_id,
        )
    )
    if favorite is not None:
        await db.delete(favorite)
        await db.commit()
        return False
    db.add(ArticleFavorite(user_id=user_id, article_id=article_id))
    await db.commit()
    return True


async def list_my_favorites(
    db: AsyncSession, user_id: int, page: int, page_size: int
) -> tuple[list[Article], int]:
    base = (
        select(Article)
        .join(ArticleFavorite, ArticleFavorite.article_id == Article.id)
        .where(
            ArticleFavorite.user_id == user_id,
            Article.status == "PUBLISHED",
            Article.deleted_at.is_(None),
        )
    )
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = list(
        await db.scalars(
            base.order_by(ArticleFavorite.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return rows, total


def article_to_out(article: Article, favorite_ids: set[int] | None = None) -> dict:
    return {
        "id": article.id,
        "title": article.title,
        "summary": article.summary,
        "cover_url": article.cover_url,
        "category_id": article.category_id,
        "is_pinned": bool(article.is_pinned),
        "is_favorite": article.id in (favorite_ids or set()),
        "published_at": to_iso(article.published_at),
    }


def article_detail_to_out(article: Article, favorite_ids: set[int] | None = None) -> dict:
    data = article_to_out(article, favorite_ids)
    data["content"] = sanitize_html(article.content)
    data["view_count"] = article.view_count
    return data


# ---------- 首页聚合 ----------

# 首页路由通过本模块取用文章转换函数（历史调用约定），保留为再导出
QUICK_ENTRIES = [
    {"key": "self_coaching", "title": "自我教练", "icon": "self-coaching", "path": "/self-coaching"},
    {"key": "emotion_journal", "title": "情绪日记", "icon": "emotion-journal", "path": "/emotion-journals"},
    {"key": "coaches", "title": "找教练", "icon": "coaches", "path": "/coaches"},
    {"key": "science", "title": "科普中心", "icon": "science", "path": "/articles"},
]


async def get_banners(db: AsyncSession) -> list[Banner]:
    stmt = (
        select(Banner)
        .where(Banner.is_enabled.is_(True))
        .order_by(Banner.sort_order.asc(), Banner.id.asc())
    )
    return list(await db.scalars(stmt))


async def get_featured_articles(db: AsyncSession, limit: int = 5) -> list[Article]:
    stmt = (
        select(Article)
        .where(
            Article.status == "PUBLISHED",
            Article.deleted_at.is_(None),
        )
        .order_by(Article.is_pinned.desc(), Article.published_at.desc())
        .limit(limit)
    )
    return list(await db.scalars(stmt))


async def get_recommended_coaches(db: AsyncSession, limit: int = 3) -> list[dict]:
    coaches = list(
        await db.scalars(
            select(CoachProfile)
            .where(
                CoachProfile.audit_status == "APPROVED",
                CoachProfile.deleted_at.is_(None),
            )
            .order_by(CoachProfile.rating.desc(), CoachProfile.review_count.desc())
            .limit(limit)
        )
    )
    if not coaches:
        return []

    coach_ids = [c.id for c in coaches]
    user_ids = [c.user_id for c in coaches]

    tag_rows = (await db.execute(
        select(CoachTag.coach_id, Tag.name)
        .join(Tag, Tag.id == CoachTag.tag_id)
        .where(CoachTag.coach_id.in_(coach_ids))
    )).all()
    tags_map: dict[int, list[str]] = defaultdict(list)
    for coach_id, name in tag_rows:
        tags_map[coach_id].append(name)

    users = {u.id: u for u in await db.scalars(select(User).where(User.id.in_(user_ids)))}

    return [
        {
            "id": c.id,
            "nickname": users[c.user_id].nickname if c.user_id in users else "",
            "avatar_url": users[c.user_id].avatar_url if c.user_id in users else None,
            "tag_names": tags_map.get(c.id, []),
            "years_of_experience": c.years_of_experience,
            "rating": float(c.rating),
            "review_count": c.review_count,
            "service_concept": c.service_concept,
        }
        for c in coaches
    ]
