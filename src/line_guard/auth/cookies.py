"""Secure browser cookie helpers for LINE Login and dashboard sessions."""

from http.cookies import SimpleCookie


STATE_COOKIE_NAME = "line_login_state"
STATE_COOKIE_PATH = "/auth/line"

SESSION_COOKIE_NAME = "line_dashboard_session"
SESSION_COOKIE_PATH = "/"


def _validate_cookie_value(value: str) -> None:
    if not isinstance(value, str) or not value:
        raise ValueError("Invalid cookie value.")
    if any(char in value for char in "\r\n;"):
        raise ValueError("Invalid cookie value.")


def build_state_cookie(state: str, *, max_age: int = 600) -> str:
    _validate_cookie_value(state)
    if max_age <= 0:
        raise ValueError("Cookie lifetime must be positive.")
    return (
        f"{STATE_COOKIE_NAME}={state}; "
        f"Path={STATE_COOKIE_PATH}; Max-Age={max_age}; "
        "HttpOnly; Secure; SameSite=Lax"
    )


def _read_unique_cookie(cookie_header: str, name: str) -> str | None:
    header = cookie_header or ""
    matches = 0

    for part in header.split(";"):
        key, separator, _ = part.strip().partition("=")
        if separator and key.strip() == name:
            matches += 1

    if matches != 1:
        return None

    cookie = SimpleCookie()
    try:
        cookie.load(header)
    except Exception:
        return None

    morsel = cookie.get(name)
    return morsel.value if morsel else None


def read_state_cookie(cookie_header: str) -> str | None:
    return _read_unique_cookie(cookie_header, STATE_COOKIE_NAME)


def clear_state_cookie() -> str:
    return (
        f"{STATE_COOKIE_NAME}=; Path={STATE_COOKIE_PATH}; Max-Age=0; "
        "HttpOnly; Secure; SameSite=Lax"
    )


def build_session_cookie(token: str, *, max_age: int = 43200) -> str:
    _validate_cookie_value(token)
    if max_age <= 0:
        raise ValueError("Cookie lifetime must be positive.")
    return (
        f"{SESSION_COOKIE_NAME}={token}; "
        f"Path={SESSION_COOKIE_PATH}; Max-Age={max_age}; "
        "HttpOnly; Secure; SameSite=Lax"
    )


def read_session_cookie(cookie_header: str) -> str | None:
    return _read_unique_cookie(cookie_header, SESSION_COOKIE_NAME)


def clear_session_cookie() -> str:
    return (
        f"{SESSION_COOKIE_NAME}=; Path={SESSION_COOKIE_PATH}; Max-Age=0; "
        "HttpOnly; Secure; SameSite=Lax"
    )
