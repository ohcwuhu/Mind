"""通用文件上传的磁盘存储、类型校验与失败清理。"""

import uuid
from pathlib import Path

from fastapi import UploadFile

from app.platform.errors import AppError

UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}
MAX_SIZE = 5 * 1024 * 1024  # 5MB
ALLOWED_USAGES = {"general", "credential", "idcard"}


async def read_validated_upload(file: UploadFile, usage: str) -> tuple[str, bytes]:
    """校验 usage、类型、大小与空内容，返回 content_type 与原始字节。"""
    content_type = file.content_type or ""
    if usage not in ALLOWED_USAGES:
        raise AppError(400, "VALIDATION_ERROR", "usage 仅支持 general/credential/idcard")
    if content_type not in ALLOWED_TYPES:
        raise AppError(400, "FILE_TYPE_INVALID", "仅支持 JPG/PNG/WebP/PDF 文件")
    data = await file.read()
    if len(data) > MAX_SIZE:
        raise AppError(400, "FILE_TOO_LARGE", "文件大小不能超过 5MB")
    if not data:
        raise AppError(400, "FILE_TYPE_INVALID", "文件内容为空")
    return content_type, data


def safe_original_name(file: UploadFile) -> str:
    return (file.filename or "file").replace("\\", "/").split("/")[-1][:255]


def new_file_id(content_type: str) -> str:
    return f"{uuid.uuid4().hex}{ALLOWED_TYPES[content_type]}"


def write_upload(file_id: str, data: bytes) -> Path:
    path = UPLOAD_DIR / file_id
    path.write_bytes(data)
    return path


def remove_upload(path: Path) -> None:
    """删除已写盘但未入库的文件，避免孤儿文件。"""
    path.unlink(missing_ok=True)
