"""Deterministic, side-effect-free policy evaluation."""

from dataclasses import dataclass, field

from .models import ActorRole, DecisionAction, EventType, GroupEvent, PolicyDecision


@dataclass(frozen=True, slots=True)
class GuardPolicy:
    trusted_actor_ids: frozenset[str] = field(default_factory=frozenset)
    protected_group_ids: frozenset[str] = field(default_factory=frozenset)
    review_unknown_actors: bool = True
    alert_on_untrusted_invite: bool = True


def evaluate_event(event: GroupEvent, policy: GuardPolicy) -> PolicyDecision:
    """Evaluate an event without performing external actions."""
    if policy.protected_group_ids and event.group_id not in policy.protected_group_ids:
        return PolicyDecision(DecisionAction.IGNORE, "Group is not protected.", event.event_id)

    if event.event_type == EventType.UNKNOWN:
        return PolicyDecision(
            DecisionAction.REVIEW,
            "Event type is not recognized; manual review is required.",
            event.event_id,
        )

    if event.actor_id and event.actor_id in policy.trusted_actor_ids:
        return PolicyDecision(DecisionAction.ALLOW, "Event actor is trusted.", event.event_id)

    if event.event_type == EventType.MEMBER_INVITED and policy.alert_on_untrusted_invite:
        if event.actor_role in {ActorRole.OWNER, ActorRole.ADMIN}:
            return PolicyDecision(
                DecisionAction.REVIEW,
                "Invite was issued by a group administrator; verify group policy.",
                event.event_id,
            )
        return PolicyDecision(
            DecisionAction.ALERT,
            "Invite was issued by an actor who is not on the trusted list.",
            event.event_id,
        )

    if event.actor_role == ActorRole.UNKNOWN and policy.review_unknown_actors:
        return PolicyDecision(
            DecisionAction.REVIEW,
            "Actor role is unknown; manual review is required.",
            event.event_id,
        )

    return PolicyDecision(
        DecisionAction.ALLOW,
        "No configured policy rule was triggered.",
        event.event_id,
    )
