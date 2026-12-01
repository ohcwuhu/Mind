"""运营后台：管理操作日志、敏感操作审计、系统配置。"""

from sqlalchemy import Column, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.dialects.mysql import BIGINT, DATETIME, JSON

from app.platform.db import Base


class AdminActionLog(Base):
    """管理操作审计日志"""

    __tablename__ = "admin_action_logs"
    __table_args__ = (
        Index("idx_admin_logs_admin", "admin_id", "created_at"),
        Index("idx_admin_logs_target", "target_type", "target_id"),
    )

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    admin_id = Column(
        BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="RESTRICT", name="fk_admin_logs_admin"),
        nullable=False,
    )
    action = Column(String(64), nullable=False, comment="COACH_AUDIT_APPROVE/USER_DISABLE/...")
    target_type = Column(String(32), nullable=False, comment="USER/COACH/AUDIT/ARTICLE/...")
    target_id = Column(BIGINT(unsigned=True), nullable=False)
    detail = Column(JSON, nullable=True, comment="变更前后快照")
    created_at = Column(
        DATETIME(fsp=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(3)"),
    )


class AuditLog(Base):
    """敏感操作审计日志（用户导出/删除、管理员退款/发放等）。"""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("idx_audit_actor", "actor_user_id", "created_at"),
        Index("idx_audit_target", "target_type", "target_id"),
        Index("idx_audit_action", "action", "created_at"),
    )

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    actor_user_id = Column(BIGINT(unsigned=True), nullable=True, comment="操作人用户ID（系统操作为空）")
    actor_role = Column(String(16), nullable=False, comment="USER/COACH/ADMIN/SYSTEM")
    action = Column(String(64), nullable=False, comment="USER_DATA_EXPORT/USER_DELETE/ADMIN_ORDER_REFUND/...")
    target_type = Column(String(32), nullable=False, comment="USER/ORDER/APPOINTMENT/CASE/...")
    target_id = Column(BIGINT(unsigned=True), nullable=True)
    detail = Column(JSON, nullable=True, comment="补充快照")
    ip = Column(String(64), nullable=True)
    created_at = Column(
        DATETIME(fsp=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(3)"),
    )


class SystemConfig(Base):
    """系统配置（键值 + JSON）"""

    __tablename__ = "system_configs"
    __table_args__ = (
        UniqueConstraint("config_key", name="uq_system_configs_key"),
    )

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    config_key = Column(String(64), nullable=False)
    config_value = Column(JSON, nullable=False)
    description = Column(String(255), nullable=True)
    updated_by = Column(
        BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="SET NULL", name="fk_system_configs_admin"),
        nullable=True,
    )
    created_at = Column(DATETIME(fsp=3), nullable=False, server_default=text("CURRENT_TIMESTAMP(3)"))
    updated_at = Column(
        DATETIME(fsp=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(3)"),
        onupdate=text("CURRENT_TIMESTAMP(3)"),
    )