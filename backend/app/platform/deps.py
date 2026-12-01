"""数据库会话依赖。

同步会话保留给仍以同步方式实现的模块；异步会话是主路径。
"""

from collections.abc import AsyncIterator, Iterator

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.platform.db import AsyncSessionLocal, SessionLocal


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


async def get_async_db() -> AsyncIterator[AsyncSession]:
    """异步会话依赖：给已迁移为 async 的路由使用。"""
    db = AsyncSessionLocal()
    try:
        yield db
    finally:
        await db.close()