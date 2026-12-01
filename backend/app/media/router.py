"""通用文件上传（头像、资质证书、身份证等）。"""

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.identity.deps import get_current_user, get_optional_user
from app.identity.models import User
from app.media.models import FileUpload
from app.media.storage import (
    UPLOAD_DIR,
    new_file_id,
    read_validated_upload,
    remove_upload,
    safe_original_name,
    write_upload,
)
from app.platform.api import ok
from app.platform.cache import rate_limit
from app.platform.deps import get_async_db
from app.platform.errors import AppError

router = APIRouter(prefix="/files", tags=["files"])


@router.post("", status_code=201)
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    usage: str = Form(default="general"),
    _limiter: None = Depends(rate_limit("file_upload", 20, 60)),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    content_type, data = await read_validated_upload(file, usage)
    original_name = safe_original_name(file)
    filename = new_file_id(content_type)
    path = write_upload(filename, data)
    is_private = usage in ("idcard", "credential")
    record = FileUpload(
        file_id=filename,
        user_id=user.id,
        usage=usage,
        is_private=is_private,
        original_name=original_name,
        content_type=content_type,
        size=len(data),
    )
    db.add(record)
    try:
        await db.commit()
        await db.refresh(record)
    except Exception:
        # 入库失败时清理已写盘的文件，避免孤儿文件
        remove_upload(path)
        await db.rollback()
        raise
    return ok(
        {
            "fileId": record.file_id,
            "url": f"/api/v1/files/{record.file_id}/content",
            "isPrivate": is_private,
            "originalName": record.original_name,
        },
        trace_id=request.state.trace_id,
    )


@router.get("/{file_id}/content")
async def download_file(
    file_id: str,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_async_db),
) -> FileResponse:
    record = await db.scalar(select(FileUpload).where(FileUpload.file_id == file_id))
    if record is None:
        raise AppError(404, "NOT_FOUND", "文件不存在")
    if record.is_private:
        if user is None:
            raise AppError(401, "UNAUTHORIZED", "请先登录")
        if record.user_id != user.id and user.role != "ADMIN":
            raise AppError(403, "FORBIDDEN", "无权访问该文件")
    path = UPLOAD_DIR / record.file_id
    if path.name != record.file_id or not path.is_file():
        raise AppError(404, "NOT_FOUND", "文件不存在")
    return FileResponse(path, media_type=record.content_type)
