"""Safe coordination and monitoring failover for a fleet of logical bot accounts.

Failover changes which healthy observer is designated as primary. It does not
rejoin removed accounts or perform moderation actions against a chat platform.
"""
from dataclasses import dataclass

from .accounts import BotRegistry, BotStatus


@dataclass(frozen=True, slots=True)
class FailoverPlan:
    tenant_id: str
    group_id: str
    unavailable_account_id: str
    replacement_account_id: str | None
    action: str
    reason: str


class BotFleetCoordinator:
    def __init__(self, registry: BotRegistry) -> None:
        self.registry = registry

    def healthy_accounts(self, tenant_id: str, group_id: str) -> tuple[str, ...]:
        return tuple(
            account.account_id
            for account in self.registry.accounts_for_group(tenant_id, group_id)
            if account.status == BotStatus.ONLINE
        )

    def plan_failover(
        self,
        tenant_id: str,
        group_id: str,
        unavailable_account_id: str,
    ) -> FailoverPlan:
        assigned = {
            account.account_id
            for account in self.registry.accounts_for_group(tenant_id, group_id)
        }
        if unavailable_account_id not in assigned:
            raise ValueError("Unavailable account is not assigned to this tenant group.")

        candidates = tuple(
            account_id
            for account_id in self.healthy_accounts(tenant_id, group_id)
            if account_id != unavailable_account_id
        )
        replacement = candidates[0] if candidates else None
        if replacement is None:
            return FailoverPlan(
                tenant_id, group_id, unavailable_account_id, None,
                "notify_owner", "No other online bot is assigned to this group.",
            )
        return FailoverPlan(
            tenant_id, group_id, unavailable_account_id, replacement,
            "switch_monitoring", "Another assigned bot is online and can take over monitoring.",
        )
