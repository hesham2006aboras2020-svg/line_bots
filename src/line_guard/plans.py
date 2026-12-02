"""Subscription plans and module entitlements."""
from dataclasses import dataclass

from .modules import MODULES


@dataclass(frozen=True, slots=True)
class PlanSpec:
    id: str
    name: str
    module_limit: int
    group_limit: int
    monthly_price_usd: int
    priority_support: bool = False


PLANS: tuple[PlanSpec, ...] = (
    PlanSpec("starter", "Starter", 5, 1, 499),
    PlanSpec("advanced", "Advanced", 10, 3, 1299),
    PlanSpec("professional", "Professional", 15, 10, 2499),
    PlanSpec("ultimate", "Ultimate", 20, 30, 4999, True),
)
PLAN_BY_ID = {plan.id: plan for plan in PLANS}


def get_plan(plan_id: str) -> PlanSpec:
    try:
        return PLAN_BY_ID[plan_id]
    except KeyError as exc:
        raise ValueError(f"Unknown plan: {plan_id}") from exc


def enabled_modules(plan_id: str, selected_module_ids: tuple[str, ...] | None = None) -> tuple[str, ...]:
    """Resolve module entitlements, rejecting unknown IDs and over-limit selections.

    With no explicit selection, the first N catalog modules are enabled as a
    deterministic starter default. Customers can choose any N modules.
    """
    plan = get_plan(plan_id)
    selected = tuple(module.id for module in MODULES[:plan.module_limit]) if selected_module_ids is None else selected_module_ids
    if len(set(selected)) != len(selected):
        raise ValueError("Module selections must be unique.")
    unknown = set(selected).difference(module.id for module in MODULES)
    if unknown:
        raise ValueError(f"Unknown modules: {', '.join(sorted(unknown))}")
    if len(selected) > plan.module_limit:
        raise ValueError(f"{plan.name} allows at most {plan.module_limit} modules.")
    return selected


def can_use_module(plan_id: str, module_id: str, selected_module_ids: tuple[str, ...] | None = None) -> bool:
    return module_id in enabled_modules(plan_id, selected_module_ids)
