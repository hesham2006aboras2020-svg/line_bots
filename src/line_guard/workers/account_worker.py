"""Isolated runtime for one LINE account."""

import os
from pathlib import Path
from typing import Any, Callable

from ..accounts import BotAccount, BotRegistry, BotStatus
from ..adapters.okline_adapter import OkLineCommandAdapter
from ..command_admin import GroupCommandService
from ..store_factory import create_platform_store
from ..session_storage import SessionFileSync, SupabaseSessionObjectStore


def build_account_runtime(
    account: dict,
    groups: tuple[str, ...],
    database_path: str,
    api_factory: Callable[[str], Any],
    bot_factory: Callable[[Any], Any],
    database_url: str | None = None,
):
    """Build one account's API, bot, registry, and command adapter."""

    if account["integration"] != "okline":
        raise ValueError("Unsupported account integration.")

    registry = BotRegistry()
    registry.register(
        BotAccount(
            account_id=account["account_id"],
            tenant_id=account["tenant_id"],
            display_name=account["display_name"],
            integration=account["integration"],
            status=BotStatus.OFFLINE,
            external_account_ref=account["external_account_ref"],
        )
    )

    for group_id in groups:
        registry.bind_group(
            account["tenant_id"],
            group_id,
            account["account_id"],
        )

    api = api_factory(account["session_path"])
    bot = bot_factory(api)

    commands = GroupCommandService(database_path, database_url=database_url)
    adapter = OkLineCommandAdapter(
        bot=bot,
        registry=registry,
        commands=commands,
        tenant_id=account["tenant_id"],
        account_id=account["account_id"],
    )
    adapter.attach()

    return api, bot, adapter


def run_account_worker(
    account_id: str,
    session_path: str,
    stop_event: Any,
) -> None:
    """Load and run one account in its own operating-system process."""

    if stop_event.is_set():
        return

    database_path = os.environ.get(
        "LINE_GUARD_DB",
        "data/line_guard.sqlite3",
    )
    database_url = os.environ.get("LINE_GUARD_DATABASE_URL", "").strip() or None

    store = create_platform_store(database_path, database_url)
    account = store.get_worker_account(account_id)

    stored_path = Path(account["session_path"]).expanduser().resolve()
    supplied_path = Path(session_path).expanduser().resolve()

    if stored_path != supplied_path:
        raise ValueError("Worker session path does not match registered account.")

    if stop_event.is_set():
        return

    from okline import Bot, OkLine

    session_sync = None
    api = None
    try:
        if database_url:
            storage_key = account.get("session_storage_key")
            project_url = os.environ.get("SUPABASE_URL", "").strip()
            secret_key = os.environ.get("SUPABASE_SECRET_KEY", "").strip()
            bucket = os.environ.get(
                "SUPABASE_SESSION_BUCKET", "line-account-sessions"
            ).strip()
            if not storage_key:
                raise ValueError("Account session storage key is not configured.")
            if not project_url or not secret_key:
                raise RuntimeError("Supabase session storage is not configured.")

            session_store = SupabaseSessionObjectStore(
                project_url=project_url,
                secret_key=secret_key,
                bucket=bucket,
            )
            session_store.download(storage_key, stored_path)
            session_sync = SessionFileSync(
                session_store,
                storage_key,
                stored_path,
            )
            session_sync.start()

        api, bot, _adapter = build_account_runtime(
            account=account,
            groups=store.worker_groups(
                account["tenant_id"],
                account_id,
            ),
            database_path=database_path,
            api_factory=OkLine.from_tokens_file,
            bot_factory=Bot,
            database_url=database_url,
        )
        bot.run(reconnect=False)
    finally:
        if session_sync is not None:
            session_sync.stop(final_sync=True)
        if api is not None:
            api.close()
