"""Transport-independent event and policy models."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum


class EventType(StrEnum):
    MEMBER_JOINED = "member_joined"
    MEMBER_LEFT = "member_left"
    MEMBER_INVITED = "member_invited"
    UNKNOWN = "unknown"


class ActorRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    UNKNOWN = "unknown"


class DecisionAction(StrEnum):
    IGNORE = "ignore"
    ALLOW = "allow"
    REVIEW = "review"
    ALERT = "alert"


@dataclass(frozen=True, slots=True)
class GroupEvent:
    event_id: str
    group_id: str
    event_type: EventType
    actor_id: str | None = None
    target_id: str | None = None
    actor_role: ActorRole = ActorRole.UNKNOWN
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    action: DecisionAction
    reason: str
    event_id: str
