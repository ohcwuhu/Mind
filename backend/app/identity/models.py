"""账号、会话与数据导出。"""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    desc,
    text,
)
from sqlalchemy.dialects.mysql import BIGINT, DATETIME

from app.platform.db import Base


class User(Base):
    """平台账号表"""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("phone", name="uq_users_phone"),
        UniqueConstraint("email", name="uq_users_email"),
        Index("idx_users_role_status", "role", "status"),
        CheckConstraint(
            "role IN ('USER','COACH','ADMIN')",
            name="chk_users_role",
        ),
        CheckConstraint(
            "status IN ('ENABLED','DISABLED')",
            name="chk_users_status",
        ),
        CheckConstraint(
            "gender IN ('boy','girl')",
            name="chk_users_gender",
        ),
    )

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    phone = Column(String(20), nullable=False, comment="手机号，唯一")
    email = Column(String(255), nullable=True, comment="邮箱，唯一（可空）")
    password_hash = Column(String(255), nullable=False, comment="bcrypt 哈希")
    nickname = Column(String(32), nullable=False, comment="昵称")
    gender = Column(
        String(8),
        nullable=False,
        server_default="girl",
        comment="陪伴角色性别：boy=小男孩 / girl=小女孩",
    )
    avatar_url = Column(String(512), nullable=True, comment="头像")
    role = Column(String(16), nullable=False, server_default="USER", comment="USER/COACH/ADMIN")
    status = Column(String(16), nullable=False, server_default="ENABLED", comment="ENABLED/DISABLED")
    privacy_agreed = Column(Boolean, nullable=False, server_default=text("0"), comment="是否同意隐私政策")
    agreement_version = Column(String(16), nullable=True, comment="已同意服务协议版本")
    agreement_accepted_at = Column(DATETIME(fsp=3), nullable=True, comment="同意服务协议时间")
    last_login_at = Column(DATETIME(fsp=3), nullable=True, comment="最后登录(UTC)")
    deleted_at = Column(DATETIME(fsp=3), nullable=True, comment="软删除(UTC)")
    created_at = Column(
        DATETIME(fsp=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(3)"),
    )
    updated_at = Column(
        DATETIME(fsp=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(3)"),
        onupdate=text("CURRENT_TIMESTAMP(3)"),
    )


class RefreshToken(Base):
    """刷新令牌（存储哈希）"""

    __tablename__ = "refresh_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_refresh_tokens_hash"),
        Index("idx_refresh_tokens_user", "user_id"),
        Index("idx_refresh_tokens_expires", "expires_at"),
    )

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    user_id = Column(
        BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="CASCADE", name="fk_refresh_tokens_user"),
        nullable=False,
    )
    token_hash = Column(String(64), nullable=False, comment="SHA-256 hex")
    expires_at = Column(DATETIME(fsp=3), nullable=False, comment="过期时间(UTC)")
    revoked_at = Column(DATETIME(fsp=3), nullable=True, comment="吊销时间(UTC)")
    created_at = Column(
        DATETIME(fsp=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(3)"),
    )


class DataExport(Base):
    """用户数据导出记录（保留 7 天，私有下载）。"""

    __tablename__ = "data_exports"
    __table_args__ = (
        Index("idx_data_exports_user", "user_id", "created_at"),
    )

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    user_id = Column(
        BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="CASCADE", name="fk_data_exports_user"),
        nullable=False,
    )
    status = Column(String(16), nullable=False, server_default="READY", comment="READY/EXPIRED/FAILED")
    format = Column(String(8), nullable=False, server_default="JSON")
    file_id = Column(String(64), nullable=True, comment="导出文件名（uuid.json）")
    size = Column(Integer, nullable=True)
    expires_at = Column(DATETIME(fsp=3), nullable=True, comment="下载截止时间")
    created_at = Column(
        DATETIME(fsp=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(3)"),
    )


class EmailVerificationCode(Base):
    """邮箱验证码记录（哈希存储、一次性消费、防爆破）。"""

    __tablename__ = "email_verification_codes"
    __table_args__ = (
        Index("idx_email_codes_lookup", "email", "purpose", desc("created_at")),
    )

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    email = Column(String(255), nullable=False)
    purpose = Column(String(16), nullable=False, comment="LOGIN/RESET/BIND")
    code_hash = Column(String(64), nullable=False, comment="SHA-256")
    attempts = Column(Integer, nullable=False, server_default=text("0"), comment="错误尝试次数")
    expires_at = Column(DATETIME(fsp=3), nullable=False)
    consumed_at = Column(DATETIME(fsp=3), nullable=True)
    created_at = Column(DATETIME(fsp=3), nullable=False, server_default=text("CURRENT_TIMESTAMP(3)"))