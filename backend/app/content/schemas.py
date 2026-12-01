"""科普文章与首页聚合的对外模型。"""

from typing import Literal

from app.platform.api import ApiModel


class ArticleListOut(ApiModel):
    """文章列表摘要（首页/列表通用）。"""

    id: int
    title: str
    summary: str | None = None
    cover_url: str | None = None
    category_id: int | None = None
    is_pinned: bool = False
    is_favorite: bool = False
    published_at: str | None = None


class ArticleDetailOut(ArticleListOut):
    content: str
    view_count: int


class BannerOut(ApiModel):
    id: int
    title: str
    image_url: str
    link_type: Literal["NONE", "ARTICLE", "ACTIVITY", "URL"]
    link_value: str | None = None
    sort_order: int


class QuickEntryOut(ApiModel):
    key: str
    title: str
    icon: str
    path: str


class CoachBriefOut(ApiModel):
    id: int
    nickname: str
    avatar_url: str | None = None
    tag_names: list[str] = []
    years_of_experience: int
    rating: float
    review_count: int
    service_concept: str | None = None


class HomeOut(ApiModel):
    banners: list[BannerOut] = []
    quick_entries: list[QuickEntryOut] = []
    featured_articles: list[ArticleListOut] = []
    recommended_coaches: list[CoachBriefOut] = []
