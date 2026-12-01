"""危机工单接口入参模型。"""

from pydantic import Field

from app.platform.api import ApiModel


class CrisisNoteIn(ApiModel):
    note: str = Field(min_length=1, max_length=500)
