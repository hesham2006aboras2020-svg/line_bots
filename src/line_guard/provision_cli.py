"""Local CLI for securely provisioning an OkLine session to hosted storage.

Run this on the machine that holds the local OkLine session file. Credentials
are read only from environment variables and are never accepted as CLI args.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from .config import AppConfig
from .session_provisioning import provision_okline_account
from .session_storage import SupabaseSessionObjectStore
from .store_factory import create_platform_store


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m line_guard.provision_cli",
        description="Upload a local OkLine session to private Supabase Storage and register it.",
    )
    parser.add_argument("--actor-id", required=True, help="Registered platform owner ID")
    parser.add_argument("--account-id", required=True, help="Unique account identifier")
    parser.add_argument("--tenant-id", required=True, help="Tenant identifier")
    parser.add_argument("--display-name", required=True, help="Human-readable account name")
    parser.add_argument("--session-file", required=True, help="Path to the local OkLine JSON session")
    parser.add_argument("--external-account-ref", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    config = AppConfig.from_env()
    if not config.database_url:
        print("LINE_GUARD_DATABASE_URL is required.", file=sys.stderr)
        return 2

    project_url = os.getenv("SUPABASE_URL", "").strip()
    secret_key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    bucket = os.getenv("SUPABASE_SESSION_BUCKET", "line-account-sessions").strip()
    if not project_url or not secret_key:
        print("SUPABASE_URL and SUPABASE_SECRET_KEY are required.", file=sys.stderr)
        return 2

    try:
        store = create_platform_store(config.database_path, config.database_url)
        session_store = SupabaseSessionObjectStore(project_url, secret_key, bucket)
        storage_key = provision_okline_account(
            store=store,
            session_store=session_store,
            actor_id=args.actor_id,
            account_id=args.account_id,
            tenant_id=args.tenant_id,
            display_name=args.display_name,
            session_path=args.session_file,
            external_account_ref=args.external_account_ref,
        )
    except Exception as exc:
        print(f"Account provisioning failed ({type(exc).__name__}). Check the local configuration and logs.", file=sys.stderr)
        return 1

    print(json.dumps(
        {"status": "registered", "account_id": args.account_id, "session_storage_key": storage_key},
        ensure_ascii=False,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
