"""成长域对外模型：自我教练、情绪日记、打卡、成长测评。"""

from typing import Literal

from pydantic import Field

from app.platform.api import ApiModel


class TemplateStepOut(ApiModel):
    step_key: Literal["STATUS", "IDEAL", "RESOURCES", "ACTION"]
    step_name: str
    question: str
    placeholder: str | None = None


class TemplateOut(ApiModel):
    id: int
    name: str
    scene: str
    description: str | None = None
    steps: list[TemplateStepOut] = []


class SelfCoachingRecordIn(ApiModel):
    template_id: int
    answers: dict[str, str] = Field(default_factory=dict)
    status: Literal["DRAFT", "COMPLETED"] = "DRAFT"


class SelfCoachingRecordPatchIn(ApiModel):
    answers: dict[str, str] | None = None
    status: Literal["DRAFT", "COMPLETED"] | None = None


class ActionCardOut(ApiModel):
    title: str
    content: str
    shareImageUrl: str | None = None


class SelfCoachingRecordOut(ApiModel):
    id: int
    template_id: int
    answers: dict[str, str]
    action_card: ActionCardOut | None = None
    status: Literal["DRAFT", "COMPLETED"]
    created_at: str
    updated_at: str


class SelfCoachingRecordListOut(ApiModel):
    id: int
    template_id: int
    template_name: str
    status: Literal["DRAFT", "COMPLETED"]
    created_at: str
    updated_at: str


MOOD_TYPES = Literal["CALM", "HAPPY", "ANXIOUS", "DOWN", "IRRITATED", "OTHER"]


class EmotionJournalIn(ApiModel):
    mood_type: MOOD_TYPES
    content: str = Field(min_length=1, max_length=500)
    source: Literal["MANUAL", "SELF_COACHING"] = "MANUAL"
    source_conversation_id: int | None = None


class EmotionJournalOut(ApiModel):
    id: int
    mood_type: MOOD_TYPES
    content: str
    feedback: str | None = None
    source: Literal["MANUAL", "SELF_COACHING"]
    source_conversation_id: int | None = None
    created_at: str


class EmotionTrendDayOut(ApiModel):
    date: str
    moods: dict[str, int]


class EmotionTrendOut(ApiModel):
    days: int
    items: list[EmotionTrendDayOut]
    summary: dict[str, int]


class EmotionCalendarDayOut(ApiModel):
    date: str
    moods: dict[str, int]
    count: int


class EmotionCalendarOut(ApiModel):
    year: int
    month: int
    days: list[EmotionCalendarDayOut]
    summary: dict[str, int]


class CheckInIn(ApiModel):
    content: str | None = Field(default=None, max_length=200)


class CheckInOut(ApiModel):
    id: int
    check_date: str
    content: str | None = None
    created_at: str


class BadgeOut(ApiModel):
    id: int
    key: str
    name: str
    description: str
    icon: str | None = None
    earned_at: str


class LeaderboardItemOut(ApiModel):
    rank: int
    nickname: str
    count: int


class CheckInStatsOut(ApiModel):
    streak_days: int
    total_count: int
    month_count: int


class QuestionOptionOut(ApiModel):
    value: int
    label: str


class GrowthQuestionOut(ApiModel):
    id: int
    dimension_key: str
    dimension_name: str
    question: str
    options: list[QuestionOptionOut]
    sort_order: int


class GrowthTemplateOut(ApiModel):
    id: int
    name: str
    description: str | None = None
    version: int
    questions: list[GrowthQuestionOut]


class AssessmentSubmitIn(ApiModel):
    answers: dict[str, int] = Field(min_length=1)


class DimensionScoreOut(ApiModel):
    dimension_key: str
    dimension_name: str
    score: float
    level: str
    level_label: str


class AssessmentResultOut(ApiModel):
    id: int
    template_id: int
    template_name: str
    scores: list[DimensionScoreOut]
    report: dict
    created_at: str


class AssessmentHistoryItemOut(ApiModel):
    id: int
    template_name: str
    created_at: str
