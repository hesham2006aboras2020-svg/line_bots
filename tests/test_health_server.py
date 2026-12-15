import json
import unittest
from urllib.request import urlopen
from http.server import ThreadingHTTPServer
from threading import Thread

from line_guard.health_server import HealthHandler


class HealthEndpointTests(unittest.TestCase):
    def test_health_endpoint_returns_process_status(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), HealthHandler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urlopen(f"http://127.0.0.1:{server.server_port}/health") as response:
                payload = json.loads(response.read())
            self.assertEqual(payload["status"], "ok")
            self.assertEqual(payload["mode"], "core-only")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()


class LineLoginStartEndpointTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch

        self.env = patch.dict(
            "os.environ",
            {
                "LINE_LOGIN_CHANNEL_ID": "2013072325",
                "LINE_LOGIN_CHANNEL_SECRET": "test-secret",
                "LINE_LOGIN_REDIRECT_URI": "https://example.com/auth/line/callback",
                "LINE_LOGIN_STATE_SECRET": "x" * 40,
            },
            clear=True,
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_login_endpoint_redirects_to_line_with_secure_state_cookie(self):
        import http.client
        from http.cookies import SimpleCookie
        from urllib.parse import parse_qs, urlparse

        server = ThreadingHTTPServer(("127.0.0.1", 0), HealthHandler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = http.client.HTTPConnection(
                "127.0.0.1", server.server_port
            )
            connection.request("GET", "/auth/line/login")
            response = connection.getresponse()
            location = response.getheader("Location")
            cookie_header = response.getheader("Set-Cookie")

            self.assertEqual(response.status, 302)
            self.assertEqual(urlparse(location).netloc, "access.line.me")
            self.assertIn("Secure", cookie_header)
            self.assertIn("HttpOnly", cookie_header)
            self.assertIn("SameSite=Lax", cookie_header)

            cookie = SimpleCookie()
            cookie.load(cookie_header)
            state_cookie = cookie["line_login_state"].value
            query = parse_qs(urlparse(location).query)
            self.assertEqual(query["state"], [state_cookie])
            self.assertEqual(query["nonce"][0], query["state"][0].split(".")[1])
            connection.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_login_endpoint_does_not_break_health_without_config(self):
        import http.client
        from unittest.mock import patch

        with patch.dict("os.environ", {}, clear=True):
            server = ThreadingHTTPServer(("127.0.0.1", 0), HealthHandler)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                connection = http.client.HTTPConnection(
                    "127.0.0.1", server.server_port
                )
                connection.request("GET", "/auth/line/login")
                response = connection.getresponse()
                self.assertEqual(response.status, 503)
                response.read()

                connection.request("GET", "/health")
                health = connection.getresponse()
                self.assertEqual(health.status, 200)
                connection.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


class SupervisorSharedStoreTests(unittest.TestCase):
    def test_supervisor_uses_the_supplied_store(self):
        from pathlib import Path
        from unittest.mock import MagicMock, patch
        from line_guard.config import AppConfig
        from line_guard.health_server import _build_supervisor

        config = AppConfig(database_path=Path("data/test.sqlite3"))
        store = MagicMock()
        store.is_platform_owner.return_value = True

        with (
            patch("line_guard.health_server.importlib.util.find_spec"),
            patch(
                "line_guard.workers.account_worker.run_account_worker",
                create=True,
            ),
            patch("line_guard.health_server.AccountProcessManager") as manager_cls,
            patch("line_guard.health_server.AccountSupervisor") as supervisor_cls,
            patch("line_guard.health_server.create_platform_store") as store_factory,
        ):
            manager = manager_cls.return_value
            supervisor = supervisor_cls.return_value

            result = _build_supervisor(config, "owner-1", store)

        self.assertIs(result[0], store)
        store_factory.assert_not_called()
        supervisor_cls.assert_called_once_with(
            store, "owner-1", manager
        )


class MainStoreInitializationTests(unittest.TestCase):
    def test_main_creates_platform_store_once(self):
        from unittest.mock import MagicMock, patch
        from line_guard.health_server import main, HealthHandler
        from line_guard.config import AppConfig

        config = AppConfig()
        store = MagicMock()
        server = MagicMock()

        with (
            patch("line_guard.health_server.AppConfig.from_env", return_value=config),
            patch("line_guard.health_server.build_processor"),
            patch("line_guard.health_server.create_platform_store", return_value=store) as factory,
            patch("line_guard.health_server.ThreadingHTTPServer", return_value=server),
            patch("line_guard.health_server.Thread") as thread_cls,
            patch("line_guard.health_server.Event") as event_cls,
            patch("line_guard.health_server.signal.signal"),
            patch.dict("os.environ", {}, clear=True),
        ):
            event_cls.return_value.wait.return_value = None
            thread_cls.return_value.is_alive.return_value = False

            main()

        factory.assert_called_once_with(
            config.database_path, config.database_url
        )
        self.assertIs(HealthHandler.platform_store, store)
