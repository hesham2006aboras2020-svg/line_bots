"""Command handlers for persisted group protection settings.

These commands change policy metadata only. They never perform moderation side
effects; runtime event enforcement is a separate, explicitly tested layer.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .permissions import PermissionService


@dataclass(frozen=True, slots=True)
class GroupControlCommandResult:
    handled: bool
    response: str = ""
    action: str = "ignored"


class GroupControlCommandService:
    """Expose a small, authorization-checked command surface for group controls."""

    LEVELS = frozenset({"none", "basic", "standard", "maximum"})
    TOGGLES = {
        "gspam": "detect_spam",
        "glinks": "detect_links",
        "gflood": "detect_flood",
    }

    def __init__(self, group_store: Any) -> None:
        self.group_store = group_store
        self.permissions = PermissionService(group_store)

    def execute(self, text: str, tenant_id: str, group_id: str,
                sender_id: str) -> GroupControlCommandResult:
        raw = text.strip()
        if not raw.startswith((".", "/")):
            return GroupControlCommandResult(False)
        parts = raw[1:].lower().split()
        if not parts or parts[0] not in {"gstatus", "gprotect", *self.TOGGLES}:
            return GroupControlCommandResult(False)

        group = self.group_store.get_group(tenant_id, group_id)
        if group is None:
            return GroupControlCommandResult(
                True, "لم يتم تهيئة إعدادات الحماية لهذه المجموعة بعد.", "group_not_provisioned"
            )

        try:
            if parts[0] == "gstatus":
                self.permissions.require(tenant_id, group_id, sender_id, "view_panel")
                detector = self.group_store.get_detector(tenant_id, group_id) or {}
                return GroupControlCommandResult(
                    True,
                    "حالة الحماية: "
                    f"{group['protection_level']} | "
                    f"مكافحة السبام: {'مفعلة' if detector.get('detect_spam') else 'متوقفة'} | "
                    f"منع الروابط: {'مفعل' if detector.get('detect_links') else 'متوقف'} | "
                    f"مكافحة التكرار: {'مفعلة' if detector.get('detect_flood') else 'متوقفة'}",
                    "group_status",
                )

            self.permissions.require(
                tenant_id, group_id, sender_id, "manage_settings"
            )
            if parts[0] == "gprotect":
                if len(parts) != 2 or parts[1] not in self.LEVELS:
                    return GroupControlCommandResult(
                        True, "الاستخدام: .gprotect none|basic|standard|maximum", "invalid"
                    )
                self.group_store.set_protection_level(
                    tenant_id, group_id, sender_id, parts[1]
                )
                self.group_store.log_action(
                    tenant_id, group_id, sender_id, "protection_level_changed",
                    details=parts[1],
                )
                return GroupControlCommandResult(
                    True, f"تم ضبط مستوى الحماية إلى: {parts[1]}", "protection_level_changed"
                )

            if len(parts) != 2 or parts[1] not in {"on", "off"}:
                return GroupControlCommandResult(
                    True, f"الاستخدام: .{parts[0]} on|off", "invalid"
                )
            enabled = parts[1] == "on"
            field = self.TOGGLES[parts[0]]
            self.group_store.update_detector(
                tenant_id, group_id, sender_id, **{field: enabled}
            )
            self.group_store.log_action(
                tenant_id, group_id, sender_id, f"{field}_changed",
                details=parts[1],
            )
            return GroupControlCommandResult(
                True, f"تم {'تفعيل' if enabled else 'إيقاف'} {field}.", f"{field}_changed"
            )
        except PermissionError:
            return GroupControlCommandResult(
                True, "ليست لديك صلاحية لتنفيذ هذا الأمر.", "unauthorized"
            )
        except KeyError:
            return GroupControlCommandResult(
                True, "إعدادات الحماية غير مكتملة لهذه المجموعة.", "group_not_ready"
            )
