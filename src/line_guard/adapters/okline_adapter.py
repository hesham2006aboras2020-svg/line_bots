from typing import Any

from ..accounts import BotRegistry
from ..command_admin import CommandContext, GroupCommandService
from ..group_control_commands import GroupControlCommandService


class OkLineCommandAdapter:
    def __init__(
        self,
        bot: Any,
        registry: BotRegistry,
        commands: GroupCommandService,
        tenant_id: str,
        account_id: str,
        module_id: str | None = None,
        module_enabled: bool | None = None,
        group_controls: Any | None = None,
    ) -> None:
        self.bot = bot
        self.registry = registry
        self.commands = commands
        self.tenant_id = tenant_id
        self.account_id = account_id
        self.module_id = module_id
        self.module_enabled = module_enabled
        self.group_control_commands = (
            GroupControlCommandService(group_controls) if group_controls is not None else None
        )
        self._attached = False

    def attach(self) -> None:
        if self._attached:
            return

        self.registry.get(self.tenant_id, self.account_id)
        self.bot.on_message(self.handle_message)
        self._attached = True

    def handle_message(self, ctx: Any) -> None:
        print(
            "LINE_GUARD_EVENT stage=message_handler_invoked "
            f"is_group={str(bool(ctx.is_group)).lower()} "
            f"has_text={str(bool(ctx.text)).lower()} "
            f"has_sender={str(bool(ctx.sender)).lower()} "
            f"has_destination={str(bool(ctx.to)).lower()}",
            flush=True,
        )
        if not ctx.is_group:
            print(
                "LINE_GUARD_EVENT stage=message_ignored reason=not_group",
                flush=True,
            )
            return

        if not ctx.text or not ctx.sender or not ctx.to:
            print(
                "LINE_GUARD_EVENT stage=message_ignored reason=missing_context_field",
                flush=True,
            )
            return

        if self.module_id is not None:
            if self.module_enabled is False:
                print(
                    "LINE_GUARD_EVENT stage=message_ignored reason=module_disabled",
                    flush=True,
                )
                return
            if self.module_id != "master_control":
                print(
                    "LINE_GUARD_EVENT stage=message_ignored reason=non_master_module",
                    flush=True,
                )
                return

        groups = self.registry.groups_for_account(
            self.tenant_id,
            self.account_id,
        )

        if ctx.to not in groups:
            print(
                "LINE_GUARD_EVENT stage=message_ignored reason=unbound_group",
                flush=True,
            )
            return

        print(
            "LINE_GUARD_EVENT stage=message_accepted",
            flush=True,
        )

        command_context = CommandContext(
            tenant_id=self.tenant_id,
            group_id=ctx.to,
            sender_id=ctx.sender,
            module_id=self.module_id,
        )

        if self.group_control_commands is not None:
            control_result = self.group_control_commands.execute(
                ctx.text, self.tenant_id, ctx.to, ctx.sender
            )
            if control_result.handled:
                if control_result.response:
                    ctx.reply(control_result.response)
                return

        result = self.commands.execute(ctx.text, command_context)

        if result.handled and result.response:
            ctx.reply(result.response)
