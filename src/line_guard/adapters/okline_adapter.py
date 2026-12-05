from typing import Any

from ..accounts import BotRegistry
from ..command_admin import CommandContext, GroupCommandService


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
    ) -> None:
        self.bot = bot
        self.registry = registry
        self.commands = commands
        self.tenant_id = tenant_id
        self.account_id = account_id
        self.module_id = module_id
        self.module_enabled = module_enabled
        self._attached = False

    def attach(self) -> None:
        if self._attached:
            return

        self.registry.get(self.tenant_id, self.account_id)
        self.bot.on_message(self.handle_message)
        self._attached = True

    def handle_message(self, ctx: Any) -> None:
        if not ctx.is_group:
            return

        if not ctx.text or not ctx.sender or not ctx.to:
            return

        if self.module_id is not None:
            if self.module_enabled is False:
                return
            if self.module_id != "master_control":
                return

        groups = self.registry.groups_for_account(
            self.tenant_id,
            self.account_id,
        )

        if ctx.to not in groups:
            return

        command_context = CommandContext(
            tenant_id=self.tenant_id,
            group_id=ctx.to,
            sender_id=ctx.sender,
            module_id=self.module_id,
        )

        result = self.commands.execute(ctx.text, command_context)

        if result.handled and result.response:
            ctx.reply(result.response)
