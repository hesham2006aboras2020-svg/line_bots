"""Authorization helpers for group commands and web-panel access."""
from __future__ import annotations

from typing import Any


ROLE_PERMISSIONS = {
    "owner": frozenset({"view_panel", "moderate", "manage_settings", "manage_roles"}),
    "admin": frozenset({"view_panel", "moderate", "manage_settings"}),
    "moderator": frozenset({"view_panel", "moderate"}),
    "member": frozenset(),
}


class PermissionService:
    def __init__(self, group_store: Any) -> None:
        self.group_store = group_store

    def role(self, tenant_id: str, group_id: str, user_id: str) -> str | None:
        return self.group_store.get_role(tenant_id, group_id, user_id)

    def has(self, tenant_id: str, group_id: str, user_id: str,
            permission: str) -> bool:
        if permission not in {
            "view_panel", "moderate", "manage_settings", "manage_roles"
        }:
            return False
        role = self.role(tenant_id, group_id, user_id)
        return permission in ROLE_PERMISSIONS.get(role, ())

    def require(self, tenant_id: str, group_id: str, user_id: str,
                permission: str) -> None:
        if not self.has(tenant_id, group_id, user_id, permission):
            raise PermissionError("You are not authorized to perform this action.")

    def require_panel_access(self, tenant_id: str, group_id: str,
                             user_id: str, card_id: str | None = None) -> None:
        if not self.group_store.can_open_panel(
            tenant_id, group_id, user_id, card_id
        ):
            raise PermissionError("This card isn't yours or you don't have access.")

    def is_protected_identity(self, tenant_id: str, group_id: str,
                              target_user_id: str, bot_mids: set[str] | frozenset[str]) -> bool:
        if target_user_id in bot_mids:
            return True
        return self.group_store.is_protected_bot(
            tenant_id, group_id, target_user_id
        )

    def require_unprotected_target(self, tenant_id: str, group_id: str,
                                   target_user_id: str,
                                   bot_mids: set[str] | frozenset[str]) -> None:
        if self.is_protected_identity(
            tenant_id, group_id, target_user_id, bot_mids
        ):
            raise PermissionError("Protected bot accounts are exempt from moderation.")
