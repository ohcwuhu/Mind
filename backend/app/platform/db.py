"""数据库层：声明基类、同步/异步引擎与会话、连接级时区统一。

同步会话供 Alembic、运维脚本与测试清理使用；异步会话供应用运行时使用。
两者共享同一份 ``DATABASE_URL``，并以同一套规则把连接时区固定为 UTC。
"""

from sqlalchemy import MetaData, create_engine, event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.platform.config import settings

# 约束命名约定必须保持稳定：迁移脚本按名字 DROP/ALTER，改名会影响已有库
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "chk_%(table_name)s_%(column_0_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
}


class Base(DeclarativeBase):
    """全部 ORM 模型的声明基类。"""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def to_async_url(url: str) -> str:
    """把同步驱动连接串转换为异步驱动连接串。

    只替换驱动前缀，其余参数（字符集、时区、超时）原样保留。
    """
    return url.replace("mysql+pymysql://", "mysql+asyncmy://", 1)


async_engine = create_async_engine(
    to_async_url(settings.database_url),
    pool_pre_ping=True,
    pool_recycle=3600,
)
AsyncSessionLocal = async_sessionmaker(async_engine, expire_on_commit=False, autoflush=False)

engine = create_engine(settings.database_url, pool_pre_ping=True, pool_recycle=3600)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _set_utc_session(dbapi_connection, _connection_record) -> None:
    """连接建立后把会话时区固定为 UTC。

    ``NOW()`` / ``CURDATE()`` 等函数随会话时区变化；只在序列化层补 ``Z``
    无法修正数据库侧默认值，因此必须从连接层统一。
    """
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("SET time_zone = '+00:00'")
    finally:
        cursor.close()


event.listen(async_engine.sync_engine, "connect", _set_utc_session)
event.listen(engine, "connect", _set_utc_session)