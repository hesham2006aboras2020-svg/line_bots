"""HTTP health endpoint and optional account-worker supervisor service."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
import signal
from threading import Event, Thread
from urllib.parse import urlsplit

from .auth.config import LineLoginConfig
from .auth.cookies import build_state_cookie
from .auth.oauth import build_login_url
from .auth.state import create_state

from .config import AppConfig
from .runtime import build_processor
from .store_factory import create_platform_store
from .workers.process_manager import AccountProcessManager
from .workers.supervisor import AccountSupervisor


class HealthHandler(BaseHTTPRequestHandler):
    processor = None
    platform_store = None
    mode = "core-only"

    def do_GET(self):
        request_path = urlsplit(self.path).path

        if request_path == "/auth/line/login":
            self._start_line_login()
            return

        if request_path != "/health":
            self.send_error(404)
            return

        payload = {
            "status": "ok",
            "service": "line-group-guard",
            "mode": self.mode,
        }
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _start_line_login(self):
        try:
            config = LineLoginConfig.from_env()
            state = create_state(config.state_secret)
            login_url = build_login_url(config, state)
            state_cookie = build_state_cookie(state)
        except (ValueError, RuntimeError):
            body = b'{"error":"LINE Login is not configured."}'
            self.send_response(503)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_response(302)
        self.send_header("Location", login_url)
        self.send_header("Set-Cookie", state_cookie)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format, *args):
        return


def _build_supervisor(config: AppConfig, owner_id: str, store):
    if importlib.util.find_spec("okline") is None:
        raise RuntimeError(
            "Account workers are enabled, but the 'okline' package is not installed."
        )

    from .workers.account_worker import run_account_worker

    if not store.is_platform_owner(owner_id):
        raise RuntimeError(
            "LINE_GUARD_OWNER_ID is not registered as the platform owner in the database."
        )

    manager = AccountProcessManager(
        run_account_worker,
        lock_directory=config.database_path.parent / "worker-locks",
    )
    supervisor = AccountSupervisor(store, owner_id, manager)

    try:
        supervisor.start_all()
    except Exception:
        manager.stop_all()
        raise

    return store, manager, supervisor


def main():
    config = AppConfig.from_env()
    HealthHandler.processor = build_processor(config)
    HealthHandler.platform_store = create_platform_store(
        config.database_path, config.database_url
    )
    HealthHandler.mode = "core-only"

    host = os.getenv("LINE_GUARD_HEALTH_HOST", "0.0.0.0")
    port = int(os.getenv("PORT") or os.getenv("LINE_GUARD_HEALTH_PORT", "8080"))
    server = ThreadingHTTPServer((host, port), HealthHandler)

    owner_id = os.getenv("LINE_GUARD_OWNER_ID", "").strip()
    store = HealthHandler.platform_store
    manager = supervisor = None
    supervisor_stop = Event()
    supervisor_thread = None

    shutdown_requested = Event()

    def request_shutdown(signum, frame):
        shutdown_requested.set()

    previous_sigterm = signal.signal(signal.SIGTERM, request_shutdown)
    previous_sigint = signal.signal(signal.SIGINT, request_shutdown)

    server_thread = Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.5},
        name="line-health-server",
        daemon=True,
    )

    try:
        if owner_id:
            store, manager, supervisor = _build_supervisor(
                config, owner_id, store
            )
            HealthHandler.mode = "account-supervisor"

            supervisor_thread = Thread(
                target=supervisor.run_forever,
                args=(supervisor_stop,),
                name="line-account-supervisor",
                daemon=True,
            )
            supervisor_thread.start()

        server_thread.start()
        shutdown_requested.wait()

    finally:
        if server_thread.is_alive():
            server.shutdown()
        server.server_close()
        server_thread.join(timeout=3)

        if supervisor is not None:
            supervisor_stop.set()
            supervisor_thread.join(timeout=5)

            for account in store.list_accounts(owner_id):
                try:
                    supervisor.stop_account(account["account_id"])
                except Exception:
                    pass

        signal.signal(signal.SIGTERM, previous_sigterm)
        signal.signal(signal.SIGINT, previous_sigint)


if __name__ == "__main__":
    main()
