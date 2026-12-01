"""模型注册表：显式导入全部 ORM 模块。

Alembic 与应用启动都以本模块为准。新增模型时**必须**在这里补一行导入，
否则 `alembic revision --autogenerate` 会认为对应表已不存在，生成删表迁移。
"""

from app.admin import models as admin_models  # noqa: F401
from app.ai.analysis import models as analysis_models  # noqa: F401
from app.ai.coach import models as chat_models  # noqa: F401
from app.ai.conversations import models as conversation_models  # noqa: F401
from app.billing import models as billing_models  # noqa: F401
from app.coaching import models as coaching_models  # noqa: F401
from app.community import models as community_models  # noqa: F401
from app.content import models as content_models  # noqa: F401
from app.crisis import models as crisis_models  # noqa: F401
from app.growth import models as growth_models  # noqa: F401
from app.identity import models as identity_models  # noqa: F401
from app.media import models as media_models  # noqa: F401
from app.notifications import models as notification_models  # noqa: F401
from app.platform.db import Base

__all__ = ["Base"]