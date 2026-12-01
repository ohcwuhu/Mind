from typing import Literal

from pydantic import Field

from app.platform.api import ApiModel


class ServiceIn(ApiModel):
    name: str = Field(min_length=1, max_length=64)
    service_type: Literal["SINGLE", "PACKAGE"]
    duration_min: int = Field(ge=15, le=480)
    price_in_cents: int = Field(gt=0)
    description: str | None = Field(default=None, max_length=500)


class ServicePatchIn(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    service_type: Literal["SINGLE", "PACKAGE"] | None = None
    duration_min: int | None = Field(default=None, ge=15, le=480)
    price_in_cents: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=500)
    is_enabled: bool | None = None


class SlotIn(ApiModel):
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(pattern=r"^\d{2}:\d{2}$")


class SlotBatchIn(ApiModel):
    slots: list[SlotIn] = Field(default_factory=list, min_length=1)


class SlotOut(ApiModel):
    id: int
    coach_id: int
    date: str
    start_time: str
    end_time: str
    status: Literal["AVAILABLE", "BOOKED", "OFF"]


class ClientOut(ApiModel):
    id: int
    user_id: int
    nickname: str
    phone: str
    last_appointment_at: str | None = None
    remark: str | None = None


class ClientPatchIn(ApiModel):
    remark: str | None = Field(default=None, max_length=255)


class PhraseIn(ApiModel):
    category: Literal["OPENING", "RESOURCE", "FUTURE", "ACTION", "OTHER"]
    content: str = Field(min_length=1, max_length=500)


class PhrasePatchIn(ApiModel):
    category: Literal["OPENING", "RESOURCE", "FUTURE", "ACTION", "OTHER"] | None = None
    content: str | None = Field(default=None, min_length=1, max_length=500)


class PhraseOut(ApiModel):
    id: int
    category: str
    content: str
    source: str
    created_at: str


class SavePhraseIn(ApiModel):
    phrase_id: int


class CoachProfileIn(ApiModel):
    real_name: str = Field(min_length=1, max_length=32)
    bio: str | None = Field(default=None, max_length=2000)
    training_exp: str | None = Field(default=None, max_length=4000)
    service_concept: str | None = Field(default=None, max_length=255)
    years_of_experience: int = Field(default=0, ge=0, le=60)
    credential_urls: list[str] = Field(default_factory=list)
    id_card_url: str | None = Field(default=None, max_length=512)
    tag_ids: list[int] = Field(default_factory=list)
    services: list[ServiceIn] = Field(default_factory=list)


class CoachProfilePatchIn(ApiModel):
    real_name: str | None = Field(default=None, min_length=1, max_length=32)
    bio: str | None = Field(default=None, max_length=2000)
    training_exp: str | None = Field(default=None, max_length=4000)
    service_concept: str | None = Field(default=None, max_length=255)
    years_of_experience: int | None = Field(default=None, ge=0, le=60)
    credential_urls: list[str] | None = None
    id_card_url: str | None = Field(default=None, max_length=512)
    tag_ids: list[int] | None = None
    services: list[ServiceIn] | None = None


class TagOut(ApiModel):
    id: int
    name: str
    type: str


class ServiceOut(ApiModel):
    id: int
    name: str
    service_type: Literal["SINGLE", "PACKAGE"]
    duration_min: int
    price_in_cents: int
    description: str | None = None
    is_enabled: bool


class CoachProfileOut(ApiModel):
    id: int
    user_id: int
    real_name: str
    bio: str | None = None
    training_exp: str | None = None
    service_concept: str | None = None
    years_of_experience: int
    tags: list[TagOut] = []
    services: list[ServiceOut] = []
    credential_urls: list[str] = []
    id_card_url: str | None = None
    audit_status: Literal["PENDING", "APPROVED", "REJECTED"]
    audit_remark: str | None = None
    rating: float = 0.0
    review_count: int = 0
    created_at: str


class AuditListOut(ApiModel):
    id: int
    coach_id: int
    coach_name: str
    submit_version: int
    status: Literal["PENDING", "APPROVED", "REJECTED"]
    remark: str | None = None
    submitted_at: str
    reviewed_at: str | None = None


class AuditOut(ApiModel):
    id: int
    coach_id: int
    coach_name: str
    phone: str
    submit_version: int
    status: Literal["PENDING", "APPROVED", "REJECTED"]
    remark: str | None = None
    snapshot: dict
    submitted_at: str
    reviewed_at: str | None = None


class AuditRejectIn(ApiModel):
    reason: str = Field(min_length=1, max_length=500)


class AppointmentCreateIn(ApiModel):
    coach_id: int
    service_id: int
    slot_id: int
    need_desc: str = Field(min_length=1, max_length=500)


class SlotBriefOut(ApiModel):
    id: int
    date: str
    start_time: str
    end_time: str


class ServiceBriefOut(ApiModel):
    id: int
    name: str
    service_type: Literal["SINGLE", "PACKAGE"]
    duration_min: int | None = None
    price_in_cents: int


class UserBriefOut(ApiModel):
    id: int
    nickname: str
    phone: str


class CoachBriefOut(ApiModel):
    id: int
    nickname: str
    avatar_url: str | None = None


class AppointmentOut(ApiModel):
    id: int
    appointment_no: str
    coach: CoachBriefOut
    service: ServiceBriefOut
    slot: SlotBriefOut
    need_desc: str
    status: Literal["PENDING", "CONFIRMED", "COMPLETED", "CANCELLED", "NO_SHOW", "RESCHEDULED"]
    cancel_reason: str | None = None
    cancel_deadline_at: str | None = None
    no_show_at: str | None = None
    cancel_window: Literal["free", "near", "closed"]
    can_cancel: bool
    reviewed: bool
    payment_status: Literal["NONE", "CREATED", "PAID", "REFUNDED", "CLOSED"] = "NONE"
    order_no: str | None = None
    amount_in_cents: int | None = None
    pay_expire_at: str | None = None
    created_at: str


class CoachAppointmentOut(ApiModel):
    id: int
    appointment_no: str
    user: UserBriefOut
    service: ServiceBriefOut
    slot: SlotBriefOut
    need_desc: str
    status: Literal["PENDING", "CONFIRMED", "COMPLETED", "CANCELLED", "NO_SHOW", "RESCHEDULED"]
    cancel_reason: str | None = None
    cancel_deadline_at: str | None = None
    no_show_at: str | None = None
    cancel_window: Literal["free", "near", "closed"]
    payment_status: Literal["NONE", "CREATED", "PAID", "REFUNDED", "CLOSED"] = "NONE"
    created_at: str
    completed_at: str | None = None


class AppointmentStatusOut(ApiModel):
    id: int
    status: Literal["PENDING", "CONFIRMED", "COMPLETED", "CANCELLED", "NO_SHOW", "RESCHEDULED"]
    cancel_reason: str | None = None
    completed_at: str | None = None


class CancelAppointmentIn(ApiModel):
    cancel_reason: str | None = Field(default=None, max_length=255)


class RescheduleAppointmentIn(ApiModel):
    slot_id: int
    service_id: int | None = None


class CaseRecordIn(ApiModel):
    appointment_id: int | None = None
    client_nickname: str | None = Field(default=None, max_length=32)
    content: str = Field(min_length=1, max_length=20000)
    duration_min: int = Field(default=0, ge=0, le=24 * 60)


class CaseRecordPatchIn(ApiModel):
    client_nickname: str | None = Field(default=None, max_length=32)
    content: str | None = Field(default=None, min_length=1, max_length=20000)
    duration_min: int | None = Field(default=None, ge=0, le=24 * 60)


class CaseRecordOut(ApiModel):
    id: int
    appointment_id: int | None = None
    client_nickname: str | None = None
    content: str | None = None
    duration_min: int
    created_at: str
    updated_at: str


class CaseStatsOut(ApiModel):
    total_cases: int
    service_minutes: int
    client_count: int


class ReviewIn(ApiModel):
    rating: int = Field(ge=1, le=5)
    content: str | None = Field(default=None, max_length=500)


class ReviewOut(ApiModel):
    id: int
    appointment_id: int
    coach_id: int
    nickname: str
    rating: int
    content: str | None = None
    created_at: str


class CoachReviewOut(ApiModel):
    id: int
    appointment_id: int | None = None
    nickname: str
    rating: int
    content: str | None = None
    service_name: str | None = None
    service_date: str | None = None
    created_at: str
