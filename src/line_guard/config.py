"""Environment-based runtime configuration."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from collections.abc import Mapping

from .policy import GuardPolicy


def _csv_set(value: str) -> frozenset[str]:
    return frozenset(item.strip() for item in value.split(",") if item.strip())


def _read_bool(value: str, *, name: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean value.")


@dataclass(frozen=True, slots=True)
class AppConfig:
    database_path: Path = Path("data/line_guard.sqlite3")
    database_url: str | None = None
    policy: GuardPolicy = field(default_factory=GuardPolicy)

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "AppConfig":
        source = os.environ if environ is None else environ
        database_url = source.get("LINE_GUARD_DATABASE_URL", "").strip() or None
        return cls(
            database_path=Path(source.get("LINE_GUARD_DB", "data/line_guard.sqlite3")),
            database_url=database_url,
            policy=GuardPolicy(
                trusted_actor_ids=_csv_set(source.get("LINE_GUARD_TRUSTED_ACTORS", "")),
                protected_group_ids=_csv_set(source.get("LINE_GUARD_GROUPS", "")),
                review_unknown_actors=_read_bool(
                    source.get("LINE_GUARD_REVIEW_UNKNOWN_ACTORS", "true"),
                    name="LINE_GUARD_REVIEW_UNKNOWN_ACTORS",
                ),
                alert_on_untrusted_invite=_read_bool(
                    source.get("LINE_GUARD_ALERT_UNTRUSTED_INVITES", "true"),
                    name="LINE_GUARD_ALERT_UNTRUSTED_INVITES",
                ),
            ),
        )
