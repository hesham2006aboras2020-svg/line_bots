"""Product catalog for the 20 LINE group-management modules.

The catalog describes product capabilities, not undocumented LINE permissions.
A module can only execute actions supported by the configured official adapter.
"""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CommandSpec:
    name: str
    description: str


@dataclass(frozen=True, slots=True)
class ModuleSpec:
    id: str
    name: str
    category: str
    description: str
    commands: tuple[CommandSpec, ...]
    settings: tuple[str, ...]
    required_events: tuple[str, ...] = ()


MODULES: tuple[ModuleSpec, ...] = (
    ModuleSpec("guardian", "Guardian", "security", "Monitors group membership events and raises policy alerts.", (CommandSpec("/guard status", "Show protection status"), CommandSpec("/guard check", "Show the latest membership checks")), ("enabled", "protected_groups", "alert_on_join", "alert_on_leave"), ("member_joined", "member_left")),
    ModuleSpec("anti_spam", "Anti-Spam", "security", "Detects repeated or unwanted message patterns.", (CommandSpec("/spam status", "Show anti-spam settings"), CommandSpec("/spam report", "Show recent spam detections")), ("enabled", "duplicate_window_seconds", "duplicate_threshold", "ignore_admins"), ("message",)),
    ModuleSpec("link_guard", "Link Guard", "security", "Applies allow/block-list rules to URLs found in messages.", (CommandSpec("/links status", "Show link policy"), CommandSpec("/links allow <domain>", "Add an allowed domain"), CommandSpec("/links block <domain>", "Add a blocked domain")), ("enabled", "allowed_domains", "blocked_domains", "review_unknown_domains"), ("message",)),
    ModuleSpec("flood_control", "Flood Control", "security", "Detects bursts of messages and alerts moderators.", (CommandSpec("/flood status", "Show flood thresholds"), CommandSpec("/flood limits", "Show current rate limits")), ("enabled", "message_limit", "window_seconds", "cooldown_seconds"), ("message",)),
    ModuleSpec("keyword_guard", "Keyword Guard", "security", "Flags configured words and phrases for moderator review.", (CommandSpec("/keywords list", "List configured terms"), CommandSpec("/keywords add <term>", "Add a monitored term"), CommandSpec("/keywords remove <term>", "Remove a monitored term")), ("enabled", "terms", "match_case", "review_only"), ("message",)),
    ModuleSpec("welcome", "Welcome", "members", "Sends a configurable welcome when a member joins.", (CommandSpec("/welcome preview", "Preview the welcome text"), CommandSpec("/welcome set <text>", "Set the welcome text")), ("enabled", "message_template", "mention_new_member"), ("member_joined",)),
    ModuleSpec("rules", "Rules", "members", "Publishes group rules and provides an acknowledgement workflow.", (CommandSpec("/rules", "Display group rules"), CommandSpec("/rules set <text>", "Set group rules")), ("enabled", "rules_text", "require_acknowledgement"), ("message",)),
    ModuleSpec("member_report", "Member Reports", "members", "Collects member reports and routes them to moderators.", (CommandSpec("/report <details>", "Submit a report"), CommandSpec("/reports", "Show open report count")), ("enabled", "moderator_targets", "anonymous_reports"), ("message",)),
    ModuleSpec("trusted_members", "Trusted Members", "members", "Maintains a tenant-managed trusted member list.", (CommandSpec("/trusted list", "List trusted members"), CommandSpec("/trusted add <user_id>", "Trust a member"), CommandSpec("/trusted remove <user_id>", "Remove trusted status")), ("enabled", "trusted_member_ids"), ()),
    ModuleSpec("admin_assistant", "Admin Assistant", "members", "Provides help, status, and moderator-only administrative shortcuts.", (CommandSpec("/admin help", "Show moderator commands"), CommandSpec("/admin status", "Show group configuration status")), ("enabled", "moderator_ids", "command_prefix"), ("message",)),
    ModuleSpec("announcements", "Announcements", "management", "Sends moderator-authored group announcements.", (CommandSpec("/announce <text>", "Publish an announcement"),), ("enabled", "moderator_ids", "allow_member_replies"), ()),
    ModuleSpec("scheduler", "Scheduler", "management", "Schedules reminders and announcements.", (CommandSpec("/schedule list", "List scheduled messages"), CommandSpec("/schedule create <time> <text>", "Create a scheduled message"), CommandSpec("/schedule cancel <id>", "Cancel a scheduled message")), ("enabled", "timezone", "max_scheduled_messages"), ()),
    ModuleSpec("faq", "FAQ", "management", "Answers configured frequently asked questions.", (CommandSpec("/faq", "List FAQ topics"), CommandSpec("/faq add <question> | <answer>", "Add an FAQ entry")), ("enabled", "entries", "fallback_message"), ("message",)),
    ModuleSpec("polls", "Polls", "management", "Creates polls and summarizes received votes.", (CommandSpec("/poll create <question>", "Create a poll"), CommandSpec("/poll results <id>", "Show poll results")), ("enabled", "max_options", "poll_duration_minutes"), ("message",)),
    ModuleSpec("incident_manager", "Incident Manager", "management", "Tracks incidents, severity, notes, and resolution status.", (CommandSpec("/incident open <title>", "Open an incident"), CommandSpec("/incident list", "List active incidents"), CommandSpec("/incident close <id>", "Close an incident")), ("enabled", "default_severity", "notify_moderators"), ()),
    ModuleSpec("behavior_analytics", "Behavior Analytics", "intelligence", "Summarizes aggregate activity and moderation patterns.", (CommandSpec("/behavior summary", "Show behavior summary"),), ("enabled", "retention_days", "minimum_group_size"), ("message", "member_joined", "member_left")),
    ModuleSpec("risk_monitor", "Risk Monitor", "intelligence", "Scores configured risk signals and creates review alerts.", (CommandSpec("/risk status", "Show risk-monitor status"), CommandSpec("/risk explain <event_id>", "Explain a risk score")), ("enabled", "risk_threshold", "signal_weights"), ("message", "member_joined", "member_left")),
    ModuleSpec("group_analytics", "Group Analytics", "intelligence", "Shows group growth and activity metrics from available events.", (CommandSpec("/analytics overview", "Show group overview"), CommandSpec("/analytics growth", "Show membership trend")), ("enabled", "reporting_period_days", "timezone"), ("member_joined", "member_left")),
    ModuleSpec("subscriptions", "Subscription Manager", "intelligence", "Enforces product entitlements and displays plan status.", (CommandSpec("/plan", "Show current subscription"), CommandSpec("/modules", "Show enabled modules")), ("enabled", "plan_id", "expires_at", "group_limit"), ()),
    ModuleSpec("master_control", "Master Control", "intelligence", "Central control surface for module status and group configuration.", (CommandSpec("/master", "Show master-control overview"), CommandSpec("/master enable <module>", "Enable an entitled module"), CommandSpec("/master disable <module>", "Disable a module")), ("enabled", "owner_ids", "audit_all_changes"), ()),
)

MODULE_BY_ID = {module.id: module for module in MODULES}
if len(MODULE_BY_ID) != 20:
    raise RuntimeError("The product catalog must contain exactly 20 unique modules.")


def get_module(module_id: str) -> ModuleSpec:
    """Return a module by stable ID."""
    try:
        return MODULE_BY_ID[module_id]
    except KeyError as exc:
        raise ValueError(f"Unknown module: {module_id}") from exc


def commands_for_module(module_id: str) -> tuple[CommandSpec, ...]:
    return get_module(module_id).commands
