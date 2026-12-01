"""密码哈希、JWT 签发与 Access Token 黑名单。"""

import hashlib
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from threading import Lock

import bcrypt
import jwt

from app.platform.config import settings

# 进程内黑名单：jti -> 过期时间戳。多实例部署需替换为 Redis。
_blacklist: dict[str, float] = {}
_blacklist_lock = Lock()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """校验密码；哈希格式非法时返回 False 而不是抛错。"""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: int, role: str) -> tuple[str, int]:
    """签发 Access Token，返回 (token, 有效期秒数)。"""
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": expire,
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, settings.access_token_expire_minutes * 60


def decode_access_token(token: str) -> dict:
    """解码并校验签名与过期时间；失败时透传 PyJWT 异常。"""
    return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """Refresh Token 只落库哈希，明文只返回给客户端一次。"""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def blacklist_token(jti: str, expires_at: float) -> None:
    with _blacklist_lock:
        _blacklist[jti] = expires_at


def is_blacklisted(jti: str) -> bool:
    """查询黑名单，顺带清理已过期条目（避免字典无限增长）。"""
    now = time.time()
    with _blacklist_lock:
        expired = [key for key, value in _blacklist.items() if value < now]
        for key in expired:
            _blacklist.pop(key, None)
        return jti in _blacklist


def blacklist_access_token(token: str) -> None:
    """把已签发的 Access Token 加入黑名单；令牌本身无效时静默忽略。"""
    try:
        payload = decode_access_token(token)
    except jwt.InvalidTokenError:
        return
    jti = payload.get("jti")
    exp = payload.get("exp")
    if jti and exp:
        blacklist_token(jti, float(exp))


def reset_blacklist() -> None:
    """测试隔离用。"""
    with _blacklist_lock:
        _blacklist.clear()