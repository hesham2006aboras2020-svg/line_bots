"""Logical bot-account registry with strict tenant and group ownership.

This module stores non-secret account metadata only. Authentication sessions,
passwords, cookies, and provider-private credentials are intentionally out of scope.
"""
from dataclasses import dataclass
from enum import StrEnum


class BotStatus(StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"
    DEGRADED = "degraded"
    DISABLED = "disabled"


@dataclass(frozen=True, slots=True)
class BotAccount:
    """One independently managed bot identity within the hosted product."""

    account_id: str
    tenant_id: str
    display_name: str
    integration: str = "simulator"
    status: BotStatus = BotStatus.OFFLINE
    external_account_ref: str | None = None


@dataclass(frozen=True, slots=True)
class GroupBinding:
    tenant_id: str
    group_id: str
    account_id: str
    purpose: str = "protection"


class BotRegistry:
    """In-memory registry; persistence can be added behind this interface later."""

    def __init__(self) -> None:
        self._accounts: dict[str, BotAccount] = {}
        self._bindings: set[GroupBinding] = set()

    def register(self, account: BotAccount) -> None:
        if not account.account_id.strip() or not account.tenant_id.strip():
            raise ValueError("Account and tenant IDs are required.")
        if account.account_id in self._accounts:
            raise ValueError(f"Bot account already exists: {account.account_id}")
        self._accounts[account.account_id] = account

    def get(self, tenant_id: str, account_id: str) -> BotAccount:
        account = self._accounts.get(account_id)
        if account is None or account.tenant_id != tenant_id:
            raise KeyError("Bot account was not found in this tenant.")
        return account

    def set_status(self, tenant_id: str, account_id: str, status: BotStatus) -> BotAccount:
        current = self.get(tenant_id, account_id)
        updated = BotAccount(
            account_id=current.account_id,
            tenant_id=current.tenant_id,
            display_name=current.display_name,
            integration=current.integration,
            status=status,
            external_account_ref=current.external_account_ref,
        )
        self._accounts[account_id] = updated
        return updated

    def bind_group(self, tenant_id: str, group_id: str, account_id: str, purpose: str = "protection") -> GroupBinding:
        if not group_id.strip():
            raise ValueError("Group ID is required.")
        self.get(tenant_id, account_id)
        binding = GroupBinding(tenant_id, group_id, account_id, purpose)
        self._bindings.add(binding)
        return binding

    def accounts_for_group(self, tenant_id: str, group_id: str) -> tuple[BotAccount, ...]:
        account_ids = sorted(
            binding.account_id
            for binding in self._bindings
            if binding.tenant_id == tenant_id and binding.group_id == group_id
        )
        return tuple(self.get(tenant_id, account_id) for account_id in account_ids)

    def groups_for_account(self, tenant_id: str, account_id: str) -> tuple[str, ...]:
        self.get(tenant_id, account_id)
        return tuple(sorted(
            binding.group_id
            for binding in self._bindings
            if binding.tenant_id == tenant_id and binding.account_id == account_id
        ))
