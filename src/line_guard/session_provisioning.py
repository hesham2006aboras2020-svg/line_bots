"""Provision an initial OkLine session into private durable object storage."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Protocol


_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


class SessionUploader(Protocol):
    def upload_file(self, key: str, source: str | Path) -> None: ...


class AccountRegistrar(Protocol):
    def register_account(
        self,
        actor_id: str,
        account_id: str,
        tenant_id: str,
        display_name: str,
        session_path: str | None = None,
        integration: str = "okline",
        external_account_ref: str | None = None,
        session_storage_key: str | None = None,
    ) -> None: ...


def provision_okline_account(
    *,
    store: AccountRegistrar,
    session_store: SessionUploader,
    actor_id: str,
    account_id: str,
    tenant_id: str,
    display_name: str,
    session_path: str | Path,
    external_account_ref: str | None = None,
) -> str:
    """Upload and register an account; return its private Storage object key.

    The database row is written only after the initial session upload succeeds.
    Session contents and credentials are never returned or logged.
    """
    for value, label in (
        (actor_id, "Actor ID"),
        (account_id, "Account ID"),
        (tenant_id, "Tenant ID"),
        (display_name, "Display name"),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{label} is required.")

    if not _IDENTIFIER.fullmatch(account_id):
        raise ValueError("Account ID contains unsupported characters.")
    if not _IDENTIFIER.fullmatch(tenant_id):
        raise ValueError("Tenant ID contains unsupported characters.")

    local_path = Path(session_path).expanduser().resolve()
    if not local_path.is_file():
        raise FileNotFoundError("Local LINE session file was not found.")

    storage_key = f"{tenant_id}/{account_id}/session.json"
    session_store.upload_file(storage_key, local_path)

    store.register_account(
        actor_id=actor_id,
        account_id=account_id,
        tenant_id=tenant_id,
        display_name=display_name,
        session_path=str(local_path),
        integration="okline",
        external_account_ref=external_account_ref,
        session_storage_key=storage_key,
    )
    return storage_key
