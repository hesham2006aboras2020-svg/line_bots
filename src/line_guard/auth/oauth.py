"""LINE Login OAuth URL and token exchange helpers."""

import hmac
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import LineLoginConfig
from .state import extract_state_nonce


AUTHORIZE_URL = "https://access.line.me/oauth2/v2.1/authorize"
TOKEN_URL = "https://api.line.me/oauth2/v2.1/token"
VERIFY_URL = "https://api.line.me/oauth2/v2.1/verify"
EXPECTED_ISSUER = "https://access.line.me"


def build_login_url(config: LineLoginConfig, state: str) -> str:
    nonce = extract_state_nonce(state)
    if not nonce:
        raise ValueError("Invalid OAuth state.")

    params = {
        "response_type": "code",
        "client_id": config.channel_id,
        "redirect_uri": config.redirect_uri,
        "state": state,
        "scope": "openid profile",
        "nonce": nonce,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def _post_form(url: str, values: dict[str, str]) -> dict:
    body = urlencode(values).encode("utf-8")
    request = Request(
        url,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=15) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise RuntimeError("LINE authentication request failed.") from exc

    if not isinstance(result, dict):
        raise RuntimeError("LINE returned an invalid authentication response.")
    return result


def exchange_code(config: LineLoginConfig, code: str) -> dict:
    if not code or len(code) > 4096:
        raise ValueError("Invalid authorization code.")

    result = _post_form(
        TOKEN_URL,
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": config.redirect_uri,
            "client_id": config.channel_id,
            "client_secret": config.channel_secret,
        },
    )

    id_token = result.get("id_token")
    if not isinstance(id_token, str) or not id_token or len(id_token) > 16384:
        raise RuntimeError("LINE token response has no valid ID token.")

    return result


def verify_id_token(
    config: LineLoginConfig,
    id_token: str,
    expected_nonce: str,
) -> dict:
    if (
        not isinstance(id_token, str)
        or not id_token
        or len(id_token) > 16384
    ):
        raise ValueError("Invalid ID token.")
    if not isinstance(expected_nonce, str) or not expected_nonce:
        raise ValueError("Expected OIDC nonce is required.")

    result = _post_form(
        VERIFY_URL,
        {
            "id_token": id_token,
            "client_id": config.channel_id,
        },
    )

    if result.get("iss") != EXPECTED_ISSUER:
        raise RuntimeError("LINE ID token issuer is invalid.")
    if result.get("aud") != config.channel_id:
        raise RuntimeError("LINE ID token audience does not match the channel.")

    subject = result.get("sub")
    if not isinstance(subject, str) or not subject:
        raise RuntimeError("LINE ID token has no valid subject.")

    nonce = result.get("nonce")
    if not isinstance(nonce, str) or not hmac.compare_digest(
        nonce, expected_nonce
    ):
        raise RuntimeError("LINE ID token nonce does not match the login request.")

    return result
