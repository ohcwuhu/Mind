"""应用配置：环境变量与 backend/.env 合并，导入时校验关键项。

不提供数据库与密钥的默认值：缺失即启动失败，避免带着占位值上线。
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """运行期配置。字段名即环境变量名（大小写不敏感）。"""

    app_name: str = "MindBasic"
    debug: bool = False

    database_url: str = ""
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120
    refresh_token_expire_days: int = 14

    cookie_secure: bool = False
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # 限流后端：memory 单实例；redis 多实例共享
    rate_limit_backend: str = "memory"
    redis_url: str = ""

    # 邮箱验证码（短信的替代方案），默认关闭
    email_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    email_code_ttl_minutes: int = 10

    tts_voice: str = "zh-CN-XiaoxiaoNeural"
    tts_rate: str = "+0%"

    deepseek_api_key: str = ""
    dify_api_base: str = "https://api.dify.ai/v1"
    dify_api_key: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

_WEAK_SECRETS = {"change-me-in-production", "changeme", "secret"}
_DEFAULT_CORS = "http://localhost:5173,http://127.0.0.1:5173"


def validate_settings() -> None:
    """启动前校验：生产环境不允许弱密钥、关闭安全 Cookie 或使用默认 CORS。"""
    problems: list[str] = []
    if not settings.database_url:
        problems.append("DATABASE_URL 未配置")
    if not settings.jwt_secret_key or settings.jwt_secret_key.lower() in _WEAK_SECRETS:
        problems.append("JWT_SECRET_KEY 未配置或仍为占位值")
    if not settings.debug:
        if not settings.cookie_secure:
            problems.append("生产环境（DEBUG=false）必须设置 COOKIE_SECURE=true")
        if settings.cors_origins == _DEFAULT_CORS:
            problems.append("生产环境请显式配置 CORS_ORIGINS")
    if problems:
        raise RuntimeError("配置校验失败：\n- " + "\n- ".join(problems))


validate_settings()


def cors_origin_list() -> list[str]:
    """把逗号分隔的 CORS_ORIGINS 解析为列表。"""
    return [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]