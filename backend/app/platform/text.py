"""文本处理：脱敏、富文本白名单清洗、禁用词校验。"""

import bleach

from app.platform.errors import AppError

ALLOWED_TAGS = {
    "p",
    "br",
    "strong",
    "em",
    "ul",
    "ol",
    "li",
    "blockquote",
    "h2",
    "h3",
    "a",
    "img",
}
ALLOWED_ATTRIBUTES = {
    "a": ["href", "title", "target", "rel"],
    "img": ["src", "alt", "title", "width", "height"],
}
ALLOWED_PROTOCOLS = ["http", "https", "mailto"]

# 与产品文案规范一致：心理健康平台不得使用医疗诊断类表述
BANNED_WORDS = [
    "治疗",
    "治愈",
    "病症",
    "心理疾病",
    "精神疾病",
    "诊断",
    "处方",
]


def mask_phone(phone: str) -> str:
    """手机号脱敏：138****8000；非 11 位原样返回。"""
    if len(phone) == 11:
        return phone[:3] + "****" + phone[-4:]
    return phone


def sanitize_html(html: str) -> str:
    """仅保留白名单标签与属性，剥离 script / onerror 等危险内容。"""
    return bleach.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols=ALLOWED_PROTOCOLS,
        strip=True,
    )


def check_banned_words(*texts: str | None) -> None:
    """命中禁用词时抛出校验错误，错误信息列出全部命中词。"""
    found = sorted({word for word in BANNED_WORDS if any(text and word in text for text in texts)})
    if found:
        raise AppError(400, "VALIDATION_ERROR", f"内容包含禁用词：{'、'.join(found)}")