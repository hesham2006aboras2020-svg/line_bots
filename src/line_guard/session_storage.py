"""Private object storage for durable LINE session files.

Session files are credentials, not ordinary application data. This module keeps
them out of PostgreSQL and supports syncing OkLine's atomically-written JSON
session file to a private Supabase Storage bucket.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from pathlib import Path
import threading
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


logger = logging.getLogger(__name__)


class SessionStorageError(RuntimeError):
    """A safe-to-display storage error that never includes credentials."""


class SessionObjectStore(Protocol):
    def download_bytes(self, key: str) -> bytes: ...
    def upload_bytes(self, key: str, content: bytes) -> None: ...


class SupabaseSessionObjectStore:
    """Small server-side client for a private Supabase Storage bucket."""

    def __init__(
        self,
        project_url: str,
        secret_key: str,
        bucket: str = "line-account-sessions",
        timeout: float = 20.0,
    ) -> None:
        if not project_url.strip() or not secret_key.strip() or not bucket.strip():
            raise ValueError("Supabase URL, secret key, and bucket are required.")
        self.project_url = project_url.rstrip("/")
        self.secret_key = secret_key
        self.bucket = bucket
        self.timeout = timeout

    def _object_url(self, key: str) -> str:
        normalized = key.strip("/")
        if not normalized:
            raise ValueError("Session storage key is required.")
        return (
            f"{self.project_url}/storage/v1/object/"
            f"{quote(self.bucket, safe='')}/{quote(normalized, safe='/')}"
        )

    def _request(self, method: str, key: str, content: bytes | None = None) -> bytes:
        headers = {
            "apikey": self.secret_key,
            "Authorization": f"Bearer {self.secret_key}",
        }
        if content is not None:
            headers["Content-Type"] = "application/octet-stream"
            headers["x-upsert"] = "true"

        request = Request(
            self._object_url(key),
            data=content,
            headers=headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return response.read()
        except HTTPError as exc:
            if method == "GET" and exc.code == 404:
                raise FileNotFoundError("Stored LINE session was not found.") from None
            raise SessionStorageError(
                f"Supabase Storage request failed (HTTP {exc.code})."
            ) from None
        except (URLError, TimeoutError, OSError):
            raise SessionStorageError("Supabase Storage is temporarily unavailable.") from None

    def download_bytes(self, key: str) -> bytes:
        return self._request("GET", key)

    def upload_bytes(self, key: str, content: bytes) -> None:
        self._request("POST", key, content)

    def download(self, key: str, destination: str | Path) -> None:
        path = Path(destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        content = self.download_bytes(key)
        temporary = path.with_name(path.name + ".download")
        try:
            temporary.write_bytes(content)
            os.chmod(temporary, 0o600)
            temporary.replace(path)
            os.chmod(path, 0o600)
        finally:
            if temporary.exists():
                temporary.unlink()

    def upload_file(self, key: str, source: str | Path) -> None:
        """Provision the first durable copy of a local OkLine JSON session."""
        path = Path(source)
        if not path.is_file():
            raise FileNotFoundError("Local LINE session file was not found.")
        try:
            content = path.read_bytes()
            payload = json.loads(content)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            raise SessionStorageError(
                "Local LINE session must be a readable JSON file."
            ) from None
        if not isinstance(payload, dict) or not payload:
            raise SessionStorageError(
                "Local LINE session must contain a non-empty JSON object."
            )
        self.upload_bytes(key, content)


class SessionFileSync:
    """Upload OkLine session-file changes while its account worker is running.

    OkLine writes refreshed credentials by atomically replacing the JSON file.
    Polling its mtime catches those replacements without reading or logging
    credential values.
    """

    def __init__(
        self,
        store: SessionObjectStore,
        key: str,
        session_path: str | Path,
        poll_interval: float = 3.0,
    ) -> None:
        if poll_interval <= 0:
            raise ValueError("Session sync poll interval must be positive.")
        if not key.strip():
            raise ValueError("Session storage key is required.")
        self.store = store
        self.key = key
        self.session_path = Path(session_path)
        self.poll_interval = poll_interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        initial_snapshot = self._stable_json_snapshot()
        self._last_signature = initial_snapshot[1] if initial_snapshot else None

    def _signature(self) -> tuple[int, int] | None:
        try:
            stat = self.session_path.stat()
        except OSError:
            return None
        return stat.st_mtime_ns, stat.st_size

    def _stable_json_snapshot(self) -> tuple[bytes, tuple[int, int, str]] | None:
        before = self._signature()
        if before is None:
            return None
        try:
            content = self.session_path.read_bytes()
        except OSError:
            return None
        after = self._signature()
        if before != after:
            return None
        try:
            json.loads(content)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        digest = hashlib.sha256(content).hexdigest()
        return content, (after[0], after[1], digest)

    def sync_once(self) -> bool:
        snapshot = self._stable_json_snapshot()
        if snapshot is None:
            return False
        content, signature = snapshot
        if signature == self._last_signature:
            return False
        self.store.upload_bytes(self.key, content)
        self._last_signature = signature
        return True

    def _run(self) -> None:
        while not self._stop.wait(self.poll_interval):
            try:
                self.sync_once()
            except Exception as exc:
                logger.warning(
                    "LINE session backup failed; it will be retried (%s).",
                    type(exc).__name__,
                )

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._run,
            name="line-session-backup",
            daemon=True,
        )
        self._thread.start()

    def stop(self, final_sync: bool = True) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=max(self.poll_interval + 1.0, 2.0))
            self._thread = None
        if final_sync:
            try:
                self.sync_once()
            except Exception as exc:
                logger.error(
                    "Final LINE session backup failed (%s).",
                    type(exc).__name__,
                )
