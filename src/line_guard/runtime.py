"""Application assembly helpers."""

from collections.abc import Callable

from .audit import AuditLog
from .config import AppConfig
from .models import GroupEvent, PolicyDecision
from .processor import EventProcessor


def build_processor(
    config: AppConfig,
    on_alert: Callable[[GroupEvent, PolicyDecision], None] | None = None,
) -> EventProcessor:
    """Build the core processor from validated application configuration."""
    return EventProcessor(
        policy=config.policy,
        audit_log=AuditLog(config.database_path, database_url=config.database_url),
        on_alert=on_alert,
    )
