"""Secure dashboard session issuance and revocation."""

import secrets
from datetime import datetime, timedelta, timezone


DEFAULT_SESSION_LIFETIME = timedelta(hours=12)
MAX_SESSION_LIFETIME = timedelta(hours=24)


def issue_dashboard_session(
    store,
    verified_user_id: str,
    lifetime: timedelta = DEFAULT_SESSION_LIFETIME,
) -> dict:
    """Issue a session only for an already verified LINE user."""
    if (
        not isinstance(verified_user_id, str)
        or not verified_user_id
        or verified_user_id != verified_user_id.strip()
    ):
        raise ValueError("Verified user ID is required.")

    if (
        not isinstance(lifetime, timedelta)
        or lifetime.total_seconds() <= 0
        or lifetime > MAX_SESSION_LIFETIME
    ):
        raise ValueError("Session lifetime must be between 0 and 24 hours.")

    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + lifetime

    store.create_dashboard_session(
        verified_user_id,
        token,
        expires_at,
    )

    return {
        "token": token,
        "user_id": verified_user_id,
        "expires_at": expires_at,
    }


def get_active_dashboard_session(store, token: str) -> dict | None:
    """Resolve an active session without exposing its token hash."""
    if not isinstance(token, str) or not token:
        return None

    return store.get_dashboard_session(token)


def revoke_dashboard_session(store, token: str) -> bool:
    """Revoke a dashboard session."""
    if not isinstance(token, str) or not token:
        return False

    return store.revoke_dashboard_session(token)
