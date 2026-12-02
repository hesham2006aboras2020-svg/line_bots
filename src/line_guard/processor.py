"""Coordinates policy evaluation, audit logging, and optional notifications."""

from collections.abc import Callable

from .audit import AuditLog
from .models import DecisionAction, GroupEvent, PolicyDecision
from .policy import GuardPolicy, evaluate_event


DecisionHandler = Callable[[GroupEvent, PolicyDecision], None]


class EventProcessor:
    def __init__(
        self,
        policy: GuardPolicy,
        audit_log: AuditLog,
        on_alert: DecisionHandler | None = None,
    ) -> None:
        self.policy = policy
        self.audit_log = audit_log
        self.on_alert = on_alert

    def process(self, event: GroupEvent) -> PolicyDecision:
        decision = evaluate_event(event, self.policy)
        self.audit_log.record(event, decision)

        if decision.action == DecisionAction.ALERT and self.on_alert is not None:
            self.on_alert(event, decision)

        return decision
