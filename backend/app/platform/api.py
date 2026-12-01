"""统一响应信封与对外模型基类。"""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


def ok(data=None, message: str = "success", trace_id: str | None = None) -> dict:
    return {"code": "OK", "message": message, "data": data, "traceId": trace_id}


def paginated(items: list, total: int, page: int, page_size: int) -> dict:
    """统一分页结构；total_pages 为 0 时 hasMore 必为 False。"""
    total_pages = (total + page_size - 1) // page_size if total else 0
    return {
        "items": items,
        "pagination": {
            "page": page,
            "pageSize": page_size,
            "totalItems": total,
            "totalPages": total_pages,
            "hasMore": page < total_pages,
        },
    }


class ApiModel(BaseModel):
    """对外模型基类：数据库 snake_case 与接口 camelCase 互转。"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)