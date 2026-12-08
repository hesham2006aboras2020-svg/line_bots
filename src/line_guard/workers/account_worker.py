"""Isolated runtime for one LINE account."""

import os
from pathlib import Path
from typing import Any, Callable

from ..accounts import BotAccount, BotRegistry, BotStatus
from ..adapters.okline_adapter import OkLineCommandAdapter
from ..command_admin import GroupCommandService
from ..group_control import GroupControlStore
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
    platform_store = create_platform_store(database_path, database_url)
    group_controls = GroupControlStore(platform_store)
    adapter = OkLineCommandAdapter(
        bot=bot,
        registry=registry,
        commands=commands,
        tenant_id=account["tenant_id"],
        account_id=account["account_id"],
        module_id=account.get("module_id"),
        module_enabled=account.get("module_enabled"),
        group_controls=group_controls,
    )
    adapter.attach()

    return api, bot, adapter


def apply_sse_timeout(kwargs: dict) -> None:
    """Enforce bounded connection and read timeouts for SSE requests."""
    kwargs["timeout"] = (15, 35)


def run_bot_forever(bot: Any) -> None:
    """Keep the LINE event stream alive and reconnect after transport drops."""
    bot.run()


def run_account_worker(
    account_id: str,
    session_path: str,
    stop_event: Any,
) -> None:
    """Load and run one account in its own operating-system process."""

    current_stage = "worker_entered"
    print(f"LINE_GUARD_WORKER stage={current_stage}", flush=True)
    if stop_event.is_set():
        return

    current_stage = "opening_platform_store"
    print(f"LINE_GUARD_WORKER stage={current_stage}", flush=True)
    database_path = os.environ.get(
        "LINE_GUARD_DB",
        "data/line_guard.sqlite3",
    )
    database_url = os.environ.get("LINE_GUARD_DATABASE_URL", "").strip() or None

    store = create_platform_store(database_path, database_url)
    current_stage = "loading_account_record"
    print(f"LINE_GUARD_WORKER stage={current_stage}", flush=True)
    account = store.get_worker_account(account_id)
    current_stage = "account_record_loaded"
    print(f"LINE_GUARD_WORKER stage={current_stage}", flush=True)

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
            current_stage = "downloading_session_from_supabase"
            print(f"LINE_GUARD_WORKER stage={current_stage}", flush=True)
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
            current_stage = "session_downloaded"
            print(f"LINE_GUARD_WORKER stage={current_stage}", flush=True)
            session_sync = SessionFileSync(
                session_store,
                storage_key,
                stored_path,
            )
            session_sync.start()
            current_stage = "session_sync_started"
            print(f"LINE_GUARD_WORKER stage={current_stage}", flush=True)

        owner_id = os.environ.get("LINE_GUARD_OWNER_ID", "").strip()
        if owner_id:
            store.set_status(owner_id, account_id, "degraded")

        current_stage = "building_okline_runtime"
        print(f"LINE_GUARD_WORKER stage={current_stage}", flush=True)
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

        current_stage = "requesting_line_profile"
        print(f"LINE_GUARD_WORKER stage={current_stage}", flush=True)
        profile = api.get_profile()
        current_stage = "line_profile_received"
        print(f"LINE_GUARD_WORKER stage={current_stage}", flush=True)
        expected_mid = account.get("external_account_ref")
        live_mid = profile.get("mid") if isinstance(profile, dict) else None
        if (
            not isinstance(expected_mid, str)
            or not expected_mid.strip()
            or not isinstance(live_mid, str)
            or live_mid.strip() != expected_mid.strip()
        ):
            raise RuntimeError(
                "Live LINE identity does not match the registered account."
            )

        # Observe parsed operations without logging message contents or identifiers.
        operation_receiver = getattr(api, "ops", None)
        original_iter_operations = getattr(
            operation_receiver, "iter_operations", None
        )
        original_stream = getattr(operation_receiver, "stream", None)
        if callable(original_stream):
            def observe_stream(*, reconnect=True):
                for event in original_stream(reconnect=reconnect):
                    payload = getattr(event, "data", None)
                    payload_type = type(payload).__name__
                    payload_keys = (
                        ",".join(sorted(str(key) for key in payload.keys())[:20])
                        if isinstance(payload, dict)
                        else "none"
                    )
                    operations = (
                        payload.get("operations")
                        if isinstance(payload, dict)
                        else None
                    )
                    operations_count = (
                        len(operations) if isinstance(operations, list) else -1
                    )
                    print(
                        "LINE_GUARD_EVENT stage=sse_event_received "
                        f"event_name={getattr(event, 'event', 'unknown')} "
                        f"payload_type={payload_type} "
                        f"payload_keys={payload_keys or 'empty'} "
                        f"operations_count={operations_count} "
                        f"has_top_level_type={str(isinstance(payload, dict) and payload.get('type') is not None).lower()}",
                        flush=True,
                    )
                    yield event

            try:
                operation_receiver.stream = observe_stream
            except (AttributeError, TypeError):
                print(
                    "LINE_GUARD_EVENT stage=sse_stream_observer_unavailable",
                    flush=True,
                )

        if callable(original_iter_operations):
            def observe_operations(*, reconnect=True):
                for operation in original_iter_operations(reconnect=reconnect):
                    operation_type = getattr(operation, "type", None)
                    has_message = getattr(operation, "message", None) is not None
                    print(
                        "LINE_GUARD_EVENT stage=operation_parsed "
                        f"operation_type={operation_type!s} "
                        f"has_message={str(has_message).lower()}",
                        flush=True,
                    )
                    yield operation

            operation_receiver.iter_operations = observe_operations

        original_dispatch = getattr(bot, "dispatch", None)
        if callable(original_dispatch):
            def observe_dispatch(operation):
                operation_type = getattr(operation, "type", None)
                has_message = getattr(operation, "message", None) is not None
                print(
                    "LINE_GUARD_EVENT stage=dispatch_enter "
                    f"operation_type={operation_type!s} "
                    f"has_message={str(has_message).lower()}",
                    flush=True,
                )
                try:
                    return original_dispatch(operation)
                finally:
                    print(
                        "LINE_GUARD_EVENT stage=dispatch_exit "
                        f"operation_type={operation_type!s}",
                        flush=True,
                    )

            bot.dispatch = observe_dispatch

        if owner_id:
            from okline import endpoints as ep

            original_send = api.transport._send
            sse_path = "/" + ep.SPECIAL_ENDPOINTS["operation.receive"]

            def mark_sse_readiness(method, url, **kwargs):
                is_sse_request = (
                    method.upper() == "GET"
                    and kwargs.get("stream")
                    and url.split("?", 1)[0].endswith(sse_path)
                )
                if is_sse_request:
                    # Bound both connection establishment and idle stream reads.
                    # The stream reconnect loop can recover after a read timeout.
                    apply_sse_timeout(kwargs)
                    print(
                        "LINE_GUARD_WORKER stage=sse_request_started "
                        "connect_timeout=15 read_timeout=35",
                        flush=True,
                    )
                try:
                    response = original_send(method, url, **kwargs)
                except Exception as exc:
                    if is_sse_request:
                        print(
                            "LINE_GUARD_WORKER stage=sse_open_error "
                            f"exception_type={type(exc).__name__}",
                            flush=True,
                        )
                    raise
                if is_sse_request:
                    headers = getattr(response, "headers", {}) or {}
                    content_type = str(headers.get("content-type", "unknown"))
                    content_length = str(headers.get("content-length", "unknown"))
                    print(
                        "LINE_GUARD_WORKER stage=sse_response_open "
                        f"status={response.status_code} "
                        f"content_type={content_type} "
                        f"content_length={content_length}",
                        flush=True,
                    )
                    original_iter_lines = getattr(response, "iter_lines", None)
                    if callable(original_iter_lines):
                        def observe_response_lines(*args, **line_kwargs):
                            counts = {
                                "total": 0,
                                "event": 0,
                                "data": 0,
                                "comment": 0,
                                "blank": 0,
                                "other": 0,
                            }
                            try:
                                for raw_line in original_iter_lines(*args, **line_kwargs):
                                    counts["total"] += 1
                                    if isinstance(raw_line, bytes):
                                        line_text = raw_line.decode("utf-8", "replace")
                                    else:
                                        line_text = str(raw_line or "")
                                    if not line_text:
                                        kind = "blank"
                                    elif line_text.startswith("event:"):
                                        kind = "event"
                                    elif line_text.startswith("data:"):
                                        kind = "data"
                                    elif line_text.startswith(":"):
                                        kind = "comment"
                                    else:
                                        kind = "other"
                                    counts[kind] += 1
                                    if kind in ("event", "data", "other"):
                                        print(
                                            "LINE_GUARD_EVENT stage=sse_raw_line "
                                            f"kind={kind} length={len(line_text)}",
                                            flush=True,
                                        )
                                    yield raw_line
                            except Exception as exc:
                                print(
                                    "LINE_GUARD_EVENT stage=sse_body_error "
                                    f"exception_type={type(exc).__name__} "
                                    f"lines={counts['total']}",
                                    flush=True,
                                )
                                raise
                            finally:
                                print(
                                    "LINE_GUARD_EVENT stage=sse_body_ended "
                                    f"lines={counts['total']} "
                                    f"event_lines={counts['event']} "
                                    f"data_lines={counts['data']} "
                                    f"comment_lines={counts['comment']} "
                                    f"blank_lines={counts['blank']} "
                                    f"other_lines={counts['other']}",
                                    flush=True,
                                )

                        try:
                            response.iter_lines = observe_response_lines
                        except (AttributeError, TypeError):
                            print(
                                "LINE_GUARD_EVENT stage=sse_raw_line_observer_unavailable",
                                flush=True,
                            )
                if is_sse_request and response.status_code == 200:
                    print("LINE_GUARD_WORKER stage=sse_http_200", flush=True)
                    store.set_status(owner_id, account_id, "online")
                return response

            api.transport._send = mark_sse_readiness

        current_stage = "entering_bot_run"
        print(f"LINE_GUARD_WORKER stage={current_stage}", flush=True)
        run_bot_forever(bot)
    except Exception as exc:
        print(
            f"LINE_GUARD_WORKER failure_stage={current_stage} "
            f"exception_type={type(exc).__name__}",
            flush=True,
        )
        owner_id = os.environ.get("LINE_GUARD_OWNER_ID", "").strip()
        if owner_id:
            try:
                store.set_status(owner_id, account_id, "degraded")
            except Exception:
                pass
        raise
    finally:
        if session_sync is not None:
            session_sync.stop(final_sync=True)
        if api is not None:
            api.close()
