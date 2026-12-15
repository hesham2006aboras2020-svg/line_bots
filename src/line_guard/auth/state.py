"""Secure OAuth state generation and validation."""

import hashlib
import hmac
import secrets
import time


def create_state(secret: str, *, timestamp: int | None = None) -> str:
    issued_at = int(time.time()) if timestamp is None else timestamp
    nonce = secrets.token_urlsafe(32)
    payload = f"{issued_at}.{nonce}"
    signature = hmac.new(
        secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}.{signature}"


def validate_state(
    state: str,
    secret: str,
    *,
    max_age: int = 600,
    now: int | None = None,
) -> bool:
    if not isinstance(state, str) or len(state) > 512:
        return False

    try:
        issued_at_text, nonce, supplied_signature = state.split(".", 2)
        issued_at = int(issued_at_text)
    except (AttributeError, TypeError, ValueError):
        return False

    if len(supplied_signature) != 64:
        return False

    current_time = int(time.time()) if now is None else now
    age = current_time - issued_at
    if not nonce or age < 0 or age > max_age:
        return False

    payload = f"{issued_at}.{nonce}"
    expected_signature = hmac.new(
        secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(supplied_signature, expected_signature)


def extract_state_nonce(state: str) -> str | None:
    """Extract the nonce after the caller has validated the signed state."""
    try:
        issued_at, nonce, signature = state.split(".", 2)
        int(issued_at)
        if not nonce or not signature:
            return None
        return nonce
    except (AttributeError, TypeError, ValueError):
        return None
