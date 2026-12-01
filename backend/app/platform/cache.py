"""进程内缓存与频率限制（单实例默认，多实例切换 Redis）。"""

import time
from collections import defaultdict, deque
from threading import Lock
from typing import Protocol

from fastapi import Request

from app.platform.config import settings
from app.platform.errors import AppError

# ---------------------------------------------------------------- TTL 缓存

_cache: dict[str, tuple[float, object]] = {}
_cache_lock = Lock()
DEFAULT_TTL = 60


def get(key: str) -> object | None:
    with _cache_lock:
        item = _cache.get(key)
        if item is None:
            return None
        expires_at, value = item
        if expires_at < time.monotonic():
            _cache.pop(key, None)
            return None
        return value


def set(key: str, value: object, ttl: int = DEFAULT_TTL) -> None:
    with _cache_lock:
        _cache[key] = (time.monotonic() + ttl, value)


def invalidate(key: str) -> None:
    with _cache_lock:
        _cache.pop(key, None)


def invalidate_home() -> None:
    invalidate("home:anon")


def reset_cache() -> None:
    """测试隔离用。"""
    with _cache_lock:
        _cache.clear()


# ---------------------------------------------------------------- 限流


class RateLimitBackend(Protocol):
    def allowed(self, scope: str, key: str, limit: int, window_seconds: int) -> bool: ...

    def reset(self) -> None: ...


class InMemoryRateLimiter:
    """滑动窗口计数，按 ``scope:key`` 分桶。"""

    def __init__(self) -> None:
        self._buckets: dict[str, deque] = defaultdict(deque)

    def allowed(self, scope: str, key: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        bucket = self._buckets[f"{scope}:{key}"]
        while bucket and now - bucket[0] > window_seconds:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True

    def reset(self) -> None:
        self._buckets.clear()


class RedisRateLimiter:
    """固定窗口计数：INCR + 首次 EXPIRE。"""

    def __init__(self, url: str) -> None:
        import redis

        self.client = redis.Redis.from_url(url, decode_responses=True)
        self.prefix = "rl"

    def allowed(self, scope: str, key: str, limit: int, window_seconds: int) -> bool:
        redis_key = f"{self.prefix}:{scope}:{key}"
        pipe = self.client.pipeline()
        pipe.incr(redis_key)
        pipe.expire(redis_key, window_seconds, nx=True)
        count = pipe.execute()[0]
        return int(count) <= limit

    def reset(self) -> None:
        """Redis 后端不提供全量清空，测试隔离请直接换库。"""


_limiter: RateLimitBackend | None = None


def get_rate_limiter() -> RateLimitBackend:
    global _limiter
    if _limiter is None:
        if settings.rate_limit_backend == "redis":
            if not settings.redis_url:
                raise RuntimeError("RATE_LIMIT_BACKEND=redis 但未配置 REDIS_URL")
            _limiter = RedisRateLimiter(settings.redis_url)
        else:
            _limiter = InMemoryRateLimiter()
    return _limiter


def rate_limit(scope: str, limit: int, window_seconds: int):
    """按客户端 IP 限流的依赖工厂，超限抛 429。"""

    def checker(request: Request) -> None:
        client = request.client.host if request.client else "unknown"
        if not get_rate_limiter().allowed(scope, client, limit, window_seconds):
            raise AppError(429, "RATE_LIMITED", "请求过于频繁，请稍后再试")

    return checker


def reset_rate_limits() -> None:
    """测试隔离用；Redis 后端下为 no-op。"""
    get_rate_limiter().reset()