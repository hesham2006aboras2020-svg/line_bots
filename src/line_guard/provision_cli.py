"""Local CLI for provisioning an OkLine session through a protected Supabase Edge Function.

The Supabase service-role key never leaves Supabase. Only a dedicated provisioning
token is used by this local client and is read from the environment.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from okline import OkLine


_MAX_REQUEST_BYTES = 2_000_000


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m line_guard.provision_cli",
        description="Initialize the platform owner or register an OkLine session.",
    )
    parser.add_argument("--actor-id", required=True, help="Stable platform owner ID")
    parser.add_argument("--bootstrap-owner", action="store_true", help="Initialize the owner record only")
    parser.add_argument("--account-id", help="Unique account identifier")
    parser.add_argument("--tenant-id", help="Tenant identifier")
    parser.add_argument("--display-name", help="Human-readable account name")
    parser.add_argument("--session-file", help="Path to the local OkLine JSON session")
    parser.add_argument("--external-account-ref", default=None)
    parser.add_argument(
        "--module-id",
        choices=(
            "guardian", "anti_spam", "link_guard", "flood_control",
            "keyword_guard", "welcome", "rules", "member_report",
            "trusted_members", "admin_assistant", "announcements",
            "scheduler", "faq", "polls", "incident_manager",
            "behavior_analytics", "risk_monitor", "group_analytics",
            "subscriptions", "master_control",
        ),
        help="Assign this LINE account to one specialized module",
    )
    return parser


def _post_request(project_url: str, token: str, payload: dict) -> dict:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > _MAX_REQUEST_BYTES:
        raise ValueError("Request exceeds the 2 MB provisioning limit.")

    request = Request(
        f"{project_url.rstrip('/')}/functions/v1/provision-okline-account",
        data=encoded,
        headers={
            "Content-Type": "application/json",
            "x-provision-token": token,
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=45) as response:
            raw = response.read()
    except HTTPError as exc:
        try:
            details = json.loads(exc.read().decode("utf-8"))
            message = details.get("error", "Provisioning request was rejected.")
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            message = "Provisioning request was rejected."
        raise RuntimeError(f"Provisioning failed (HTTP {exc.code}): {message}") from None
    except (URLError, TimeoutError, OSError):
        raise RuntimeError("Supabase provisioning endpoint is unreachable.") from None

    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError("Supabase returned an invalid provisioning response.") from None
    if not isinstance(result, dict):
        raise RuntimeError("Supabase returned an invalid provisioning response.")
    return result


def _validate_live_line_identity(session_path: Path, expected_mid: str) -> str:
    """Verify the saved session against LINE's live profile before provisioning."""
    api = None
    try:
        api = OkLine.from_tokens_file(str(session_path))
        profile = api.get_profile()
        if not isinstance(profile, dict):
            raise RuntimeError("LINE returned an invalid profile response.")
        live_mid = profile.get("mid")
        if not isinstance(live_mid, str) or not live_mid.strip():
            raise RuntimeError("LINE profile response did not contain an account identity.")
        if live_mid.strip() != expected_mid.strip():
            raise RuntimeError("Live LINE identity does not match the saved session MID.")
        return live_mid.strip()
    except RuntimeError:
        raise
    except Exception:
        raise RuntimeError("Live LINE session validation failed; account was not registered.") from None
    finally:
        if api is not None:
            try:
                api.close()
            except Exception:
                pass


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

    if args.bootstrap_owner:
        if any((args.account_id, args.tenant_id, args.display_name, args.session_file)):
            print("--bootstrap-owner cannot be combined with account registration fields.", file=sys.stderr)
            return 2
        payload = {"action": "bootstrap_owner", "actor_id": args.actor_id}
    else:
        required = {
            "--account-id": args.account_id,
            "--tenant-id": args.tenant_id,
            "--display-name": args.display_name,
            "--session-file": args.session_file,
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            print("Missing required options: " + ", ".join(missing), file=sys.stderr)
            return 2

        session_path = Path(args.session_file).expanduser()
        if not session_path.is_file():
            print("Local LINE session file was not found.", file=sys.stderr)
            return 2
        try:
            session = json.loads(session_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            print("Local LINE session must be a readable JSON file.", file=sys.stderr)
            return 2
        if not isinstance(session, dict) or not session:
            print("Local LINE session must contain a non-empty JSON object.", file=sys.stderr)
            return 2

        required_session_fields = ("accessToken", "refreshToken", "certificate", "mid", "e2ee")
        missing_session_fields = [
            name for name in required_session_fields
            if name not in session or session[name] in (None, "")
        ]
        if missing_session_fields:
            print(
                "Local LINE session is missing required fields: "
                + ", ".join(missing_session_fields),
                file=sys.stderr,
            )
            return 2

        line_mid = session.get("mid")
        if not isinstance(line_mid, str) or not line_mid.strip() or len(line_mid) > 128:
            print("Local LINE session contains an invalid MID.", file=sys.stderr)
            return 2
        if not isinstance(session.get("e2ee"), dict):
            print("Local LINE session contains invalid E2EE metadata.", file=sys.stderr)
            return 2

        if args.external_account_ref and args.external_account_ref != line_mid:
            print("External account reference does not match the MID in the local session.", file=sys.stderr)
            return 2

        try:
            line_mid = _validate_live_line_identity(session_path, line_mid)
        except RuntimeError as exc:
            print(f"Live LINE validation failed: {exc}", file=sys.stderr)
            return 1

        payload = {
            "action": "register_account",
            "actor_id": args.actor_id,
            "account_id": args.account_id,
            "tenant_id": args.tenant_id,
            "display_name": args.display_name,
            "external_account_ref": line_mid,
            "session": session,
        }
        if args.module_id:
            payload["module_id"] = args.module_id

    try:
        result = _post_request(project_url, provision_token, payload)
    except Exception as exc:
        print(f"Account provisioning failed: {exc}", file=sys.stderr)
        return 1

    if args.bootstrap_owner:
        print(json.dumps({"status": result.get("status", "unknown")}, ensure_ascii=False))
    else:
        print(json.dumps(
            {
                "status": result.get("status", "unknown"),
                "account_id": result.get("account_id", args.account_id),
                "session_storage_key": result.get("session_storage_key"),
                "module_id": result.get("module_id"),
            },
            ensure_ascii=False,
        ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
