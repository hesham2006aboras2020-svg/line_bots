"""Safe command discovery and entitlement-aware command routing."""
from dataclasses import dataclass

from .modules import CommandSpec, MODULES
from .plans import can_use_module


@dataclass(frozen=True, slots=True)
class RegisteredCommand:
    module_id: str
    spec: CommandSpec


COMMANDS: tuple[RegisteredCommand, ...] = tuple(
    RegisteredCommand(module.id, command)
    for module in MODULES
    for command in module.commands
)


def help_text(plan_id: str, selected_module_ids: tuple[str, ...] | None = None) -> str:
    """Build help from the modules actually enabled for this subscription."""
    lines = ["Available commands:"]
    for entry in COMMANDS:
        if can_use_module(plan_id, entry.module_id, selected_module_ids):
            lines.append(f"{entry.spec.name} — {entry.spec.description}")
    return "\n".join(lines)


def find_command(command_name: str) -> RegisteredCommand | None:
    """Find an exact command declaration; argument parsing belongs to handlers."""
    normalized = command_name.strip().split()
    if not normalized:
        return None
    candidate = " ".join(normalized[:2]) if normalized[0].startswith("/") else normalized[0]
    for entry in COMMANDS:
        declared = entry.spec.name.split()
        key = " ".join(declared[:2]) if len(declared) > 1 else declared[0]
        if key == candidate:
            return entry
    return None


def command_is_enabled(
    command_name: str,
    plan_id: str,
    selected_module_ids: tuple[str, ...] | None = None,
) -> bool:
    entry = find_command(command_name)
    return entry is not None and can_use_module(plan_id, entry.module_id, selected_module_ids)
