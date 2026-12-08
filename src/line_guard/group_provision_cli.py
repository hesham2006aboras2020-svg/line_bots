"""Platform-owner CLI for registering a LINE group and binding its bot account.

The service-role key remains inside Supabase. This client uses only the
dedicated provisioning token and the protected provision-line-group function.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_MAX_REQUEST_BYTES = 16_384


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m line_guard.group_provision_cli",
        description="Register a LINE group under the platform owner.",
    )
    parser.add_argument("--actor-id", required=True, help="Stable platform owner ID")
    parser.add_argument("--tenant-id", required=True, help="Tenant that owns the bot account")
    parser.add_argument("--group-id", required=True, help="LINE group MID (C...)")
    parser.add_argument("--owner-user-id", required=True, help="LINE Login user ID of the group owner")
    parser.add_argument("--account-id", required=True, help="Registered bot account assigned to this group")
    parser.add_argument("--group-name", default="", help="Optional display name for the LINE group")
    return parser


def _post_request(project_url: str, token: str, payload: dict) -> dict:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > _MAX_REQUEST_BYTES:
        raise ValueError("Request exceeds the 16 KB group provisioning limit.")

    request = Request(
        f"{project_url.rstrip('/')}/functions/v1/provision-line-group",
        data=encoded,
        headers={
            "Content-Type": "application/json",
            "x-provision-token": token,
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            raw = response.read()
    except HTTPError as exc:
        try:
            details = json.loads(exc.read().decode("utf-8"))
            message = details.get("error", "Group registration was rejected.")
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            message = "Group registration was rejected."
        raise RuntimeError(f"Group registration failed (HTTP {exc.code}): {message}") from None
    except (URLError, TimeoutError, OSError):
        raise RuntimeError("Supabase group provisioning endpoint is unreachable.") from None

    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError("Supabase returned an invalid group provisioning response.") from None
    if not isinstance(result, dict):
        raise RuntimeError("Supabase returned an invalid group provisioning response.")
    return result


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    project_url = os.getenv("SUPABASE_URL", "").strip()
    provision_token = os.getenv("LINE_GUARD_PROVISION_TOKEN", "").strip()
    if not project_url or not provision_token:
        print(
            "SUPABASE_URL and LINE_GUARD_PROVISION_TOKEN are required.",
            file=sys.stderr,
        )
        return 2

    fields = {
        "--actor-id": args.actor_id,
        "--tenant-id": args.tenant_id,
        "--group-id": args.group_id,
        "--owner-user-id": args.owner_user_id,
        "--account-id": args.account_id,
    }
    invalid = [name for name, value in fields.items() if not _IDENTIFIER.fullmatch(value.strip())]
    if invalid:
        print("Invalid identifier(s): " + ", ".join(invalid), file=sys.stderr)
        return 2
    if len(args.group_name) > 120:
        print("--group-name must be 120 characters or fewer.", file=sys.stderr)
        return 2

    payload = {
        "action": "register_group",
        "actor_id": args.actor_id.strip(),
        "tenant_id": args.tenant_id.strip(),
        "group_id": args.group_id.strip(),
        "owner_user_id": args.owner_user_id.strip(),
        "account_id": args.account_id.strip(),
        "group_name": args.group_name.strip(),
    }
    try:
        result = _post_request(project_url, provision_token, payload)
    except Exception as exc:
        print(f"Group registration failed: {exc}", file=sys.stderr)
        return 1

    print(json.dumps({
        "status": result.get("status", "unknown"),
        "tenant_id": result.get("tenant_id", args.tenant_id),
        "group_id": result.get("group_id", args.group_id),
        "account_id": result.get("account_id", args.account_id),
        "owner_user_id": result.get("owner_user_id", args.owner_user_id),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
