"""Configuration for LINE Login OAuth."""

from dataclasses import dataclass
import os
from urllib.parse import urlsplit


@dataclass(frozen=True, slots=True)
class LineLoginConfig:
    channel_id: str
    channel_secret: str
    redirect_uri: str
    state_secret: str

    @classmethod
    def from_env(cls) -> "LineLoginConfig":
        values = {
            "LINE_LOGIN_CHANNEL_ID": os.getenv("LINE_LOGIN_CHANNEL_ID", "").strip(),
            "LINE_LOGIN_CHANNEL_SECRET": os.getenv("LINE_LOGIN_CHANNEL_SECRET", "").strip(),
            "LINE_LOGIN_REDIRECT_URI": os.getenv("LINE_LOGIN_REDIRECT_URI", "").strip(),
            "LINE_LOGIN_STATE_SECRET": os.getenv("LINE_LOGIN_STATE_SECRET", "").strip(),
        }

        missing = [name for name, value in values.items() if not value]
        if missing:
            raise ValueError(
                "Missing LINE Login configuration: " + ", ".join(missing)
            )

        try:
            parsed = urlsplit(values["LINE_LOGIN_REDIRECT_URI"])
            valid_url = (
                parsed.scheme == "https"
                and bool(parsed.hostname)
                and parsed.username is None
                and parsed.password is None
                and not parsed.fragment
            )
            parsed.port
        except ValueError:
            valid_url = False

        if not valid_url:
            raise ValueError(
                "LINE_LOGIN_REDIRECT_URI must be a valid HTTPS URL."
            )

        if len(values["LINE_LOGIN_STATE_SECRET"]) < 32:
            raise ValueError(
                "LINE_LOGIN_STATE_SECRET must be at least 32 characters."
            )

        return cls(
            channel_id=values["LINE_LOGIN_CHANNEL_ID"],
            channel_secret=values["LINE_LOGIN_CHANNEL_SECRET"],
            redirect_uri=values["LINE_LOGIN_REDIRECT_URI"],
            state_secret=values["LINE_LOGIN_STATE_SECRET"],
        )
