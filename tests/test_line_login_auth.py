import unittest
from urllib.parse import parse_qs, urlparse

from line_guard.auth.config import LineLoginConfig
from line_guard.auth.oauth import build_login_url
from line_guard.auth.state import create_state, validate_state


class LineLoginAuthTests(unittest.TestCase):
    def setUp(self):
        self.config = LineLoginConfig(
            channel_id="2013072325",
            channel_secret="test-secret",
            redirect_uri="https://example.com/auth/line/callback",
            state_secret="x" * 40,
        )

    def test_login_url_contains_required_parameters(self):
        state = create_state(self.config.state_secret)
        parsed = urlparse(build_login_url(self.config, state))
        params = parse_qs(parsed.query)

        self.assertEqual(parsed.netloc, "access.line.me")
        self.assertEqual(params["client_id"], ["2013072325"])
        self.assertEqual(params["redirect_uri"], [self.config.redirect_uri])
        self.assertEqual(params["state"], [state])
        self.assertIn("openid", params["scope"][0])

    def test_state_is_valid(self):
        state = create_state(self.config.state_secret, timestamp=1000)
        self.assertTrue(
            validate_state(state, self.config.state_secret, now=1100)
        )

    def test_state_rejects_wrong_secret(self):
        state = create_state(self.config.state_secret, timestamp=1000)
        self.assertFalse(validate_state(state, "wrong-secret", now=1100))

    def test_state_rejects_expired_value(self):
        state = create_state(self.config.state_secret, timestamp=1000)
        self.assertFalse(
            validate_state(state, self.config.state_secret, now=1700)
        )

    def test_state_rejects_modified_value(self):
        state = create_state(self.config.state_secret, timestamp=1000)
        modified = state[:-1] + ("0" if state[-1] != "0" else "1")
        self.assertFalse(
            validate_state(modified, self.config.state_secret, now=1100)
        )


if __name__ == "__main__":
    unittest.main()


class LineLoginCookieTests(unittest.TestCase):
    def test_state_cookie_security_attributes(self):
        from line_guard.auth.cookies import build_state_cookie

        cookie = build_state_cookie("test-state")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Secure", cookie)
        self.assertIn("SameSite=Lax", cookie)
        self.assertIn("Max-Age=600", cookie)

    def test_state_cookie_can_be_read(self):
        from line_guard.auth.cookies import (
            build_state_cookie,
            read_state_cookie,
        )

        cookie = build_state_cookie("test-state")
        self.assertEqual(read_state_cookie(cookie), "test-state")

    def test_state_cookie_can_be_cleared(self):
        from line_guard.auth.cookies import clear_state_cookie

        cookie = clear_state_cookie()
        self.assertIn("Max-Age=0", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Secure", cookie)


class LineLoginNonceTests(unittest.TestCase):
    def test_extract_nonce_from_signed_state(self):
        from line_guard.auth.state import create_state, extract_state_nonce

        state = create_state("x" * 40, timestamp=1000)
        nonce = extract_state_nonce(state)

        self.assertIsNotNone(nonce)
        self.assertTrue(
            validate_state(state, "x" * 40, now=1100)
        )

    def test_invalid_state_has_no_nonce(self):
        from line_guard.auth.state import extract_state_nonce

        self.assertIsNone(extract_state_nonce("invalid"))


class LineIDTokenVerificationTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch

        self.config = LineLoginConfig(
            channel_id="2013072325",
            channel_secret="test-secret",
            redirect_uri="https://example.com/auth/line/callback",
            state_secret="x" * 40,
        )
        self.patch_post = patch("line_guard.auth.oauth._post_form")
        self.mock_post = self.patch_post.start()
        self.addCleanup(self.patch_post.stop)

    def test_accepts_valid_identity(self):
        from line_guard.auth.oauth import verify_id_token

        self.mock_post.return_value = {
            "iss": "https://access.line.me",
            "sub": "verified-user-123",
            "aud": "2013072325",
            "nonce": "expected-nonce",
        }
        result = verify_id_token(
            self.config, "test-token", "expected-nonce"
        )
        self.assertEqual(result["sub"], "verified-user-123")

    def test_rejects_wrong_issuer(self):
        from line_guard.auth.oauth import verify_id_token

        self.mock_post.return_value = {
            "iss": "https://wrong-issuer.example",
            "sub": "verified-user-123",
            "aud": "2013072325",
            "nonce": "expected-nonce",
        }
        with self.assertRaises(RuntimeError):
            verify_id_token(self.config, "test-token", "expected-nonce")

    def test_rejects_wrong_nonce(self):
        from line_guard.auth.oauth import verify_id_token

        self.mock_post.return_value = {
            "iss": "https://access.line.me",
            "sub": "verified-user-123",
            "aud": "2013072325",
            "nonce": "wrong-nonce",
        }
        with self.assertRaises(RuntimeError):
            verify_id_token(self.config, "test-token", "expected-nonce")

    def test_rejects_wrong_audience(self):
        from line_guard.auth.oauth import verify_id_token

        self.mock_post.return_value = {
            "sub": "verified-user-123",
            "aud": "another-channel",
            "nonce": "expected-nonce",
        }
        with self.assertRaises(RuntimeError):
            verify_id_token(self.config, "test-token", "expected-nonce")

    def test_rejects_missing_or_invalid_subject(self):
        from line_guard.auth.oauth import verify_id_token

        for subject in ("", None, 123, []):
            with self.subTest(subject=repr(subject)):
                self.mock_post.return_value = {
                    "iss": "https://access.line.me",
                    "sub": subject,
                    "aud": "2013072325",
                    "nonce": "expected-nonce",
                }
                with self.assertRaises(RuntimeError):
                    verify_id_token(
                        self.config, "test-token", "expected-nonce"
                    )

    def test_rejects_non_string_id_token(self):
        from line_guard.auth.oauth import verify_id_token

        for token in (None, 123, []):
            with self.subTest(token=repr(token)):
                with self.assertRaises(ValueError):
                    verify_id_token(
                        self.config, token, "expected-nonce"
                    )

        self.mock_post.assert_not_called()

    def test_rejects_non_string_expected_nonce(self):
        from line_guard.auth.oauth import verify_id_token

        for nonce in (None, 123, []):
            with self.subTest(nonce=repr(nonce)):
                with self.assertRaises(ValueError):
                    verify_id_token(
                        self.config, "test-token", nonce
                    )

        self.mock_post.assert_not_called()


class DashboardSessionCookieTests(unittest.TestCase):
    def test_session_cookie_security_attributes(self):
        from line_guard.auth.cookies import build_session_cookie

        cookie = build_session_cookie("x" * 43)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Secure", cookie)
        self.assertIn("SameSite=Lax", cookie)
        self.assertIn("Path=/", cookie)
        self.assertIn("Max-Age=43200", cookie)

    def test_session_cookie_can_be_read(self):
        from line_guard.auth.cookies import (
            build_session_cookie,
            read_session_cookie,
        )

        cookie = build_session_cookie("x" * 43)
        self.assertEqual(read_session_cookie(cookie), "x" * 43)

    def test_session_cookie_can_be_cleared(self):
        from line_guard.auth.cookies import clear_session_cookie

        cookie = clear_session_cookie()
        self.assertIn("Max-Age=0", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Secure", cookie)

    def test_session_cookie_rejects_invalid_values(self):
        from line_guard.auth.cookies import build_session_cookie

        for value in ("", "bad;value", "bad\r\nvalue"):
            with self.subTest(value=repr(value)):
                with self.assertRaises(ValueError):
                    build_session_cookie(value)


class LineLoginConfigEnvironmentTests(unittest.TestCase):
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

    def test_loads_valid_environment(self):
        config = LineLoginConfig.from_env()
        self.assertEqual(config.channel_id, "2013072325")
        self.assertEqual(
            config.redirect_uri,
            "https://example.com/auth/line/callback",
        )

    def test_rejects_missing_configuration(self):
        import os

        os.environ.pop("LINE_LOGIN_CHANNEL_SECRET")
        with self.assertRaisesRegex(ValueError, "Missing LINE Login"):
            LineLoginConfig.from_env()

    def test_rejects_http_callback(self):
        import os

        os.environ["LINE_LOGIN_REDIRECT_URI"] = "http://example.com/callback"
        with self.assertRaisesRegex(ValueError, "valid HTTPS"):
            LineLoginConfig.from_env()

    def test_rejects_https_without_hostname(self):
        import os

        os.environ["LINE_LOGIN_REDIRECT_URI"] = "https://"
        with self.assertRaisesRegex(ValueError, "valid HTTPS"):
            LineLoginConfig.from_env()

    def test_rejects_callback_with_credentials(self):
        import os

        os.environ["LINE_LOGIN_REDIRECT_URI"] = (
            "https://user:pass@example.com/callback"
        )
        with self.assertRaisesRegex(ValueError, "valid HTTPS"):
            LineLoginConfig.from_env()

    def test_rejects_short_state_secret(self):
        import os

        os.environ["LINE_LOGIN_STATE_SECRET"] = "short"
        with self.assertRaisesRegex(ValueError, "at least 32"):
            LineLoginConfig.from_env()


class LineLoginCodeExchangeTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch

        self.config = LineLoginConfig(
            channel_id="2013072325",
            channel_secret="test-secret",
            redirect_uri="https://example.com/auth/line/callback",
            state_secret="x" * 40,
        )
        self.patch_post = patch("line_guard.auth.oauth._post_form")
        self.mock_post = self.patch_post.start()
        self.addCleanup(self.patch_post.stop)

    def test_exchange_sends_required_oauth_fields(self):
        from line_guard.auth.oauth import exchange_code, TOKEN_URL

        self.mock_post.return_value = {"id_token": "test-id-token"}
        result = exchange_code(self.config, "valid-code")

        self.assertEqual(result["id_token"], "test-id-token")
        self.mock_post.assert_called_once_with(
            TOKEN_URL,
            {
                "grant_type": "authorization_code",
                "code": "valid-code",
                "redirect_uri": self.config.redirect_uri,
                "client_id": self.config.channel_id,
                "client_secret": self.config.channel_secret,
            },
        )

    def test_rejects_empty_code(self):
        from line_guard.auth.oauth import exchange_code

        with self.assertRaises(ValueError):
            exchange_code(self.config, "")

        self.mock_post.assert_not_called()

    def test_rejects_oversized_code(self):
        from line_guard.auth.oauth import exchange_code

        with self.assertRaises(ValueError):
            exchange_code(self.config, "x" * 4097)

        self.mock_post.assert_not_called()


class DuplicateStateCookieTests(unittest.TestCase):
    def test_rejects_duplicate_state_cookies(self):
        from line_guard.auth.cookies import read_state_cookie

        result = read_state_cookie(
            "line_login_state=first; line_login_state=second"
        )
        self.assertIsNone(result)


class LineLoginTokenResponseTests(unittest.TestCase):
    def test_rejects_missing_id_token(self):
        from unittest.mock import patch
        from line_guard.auth.oauth import exchange_code

        config = LineLoginConfig(
            channel_id="2013072325",
            channel_secret="test-secret",
            redirect_uri="https://example.com/auth/line/callback",
            state_secret="x" * 40,
        )

        with patch(
            "line_guard.auth.oauth._post_form",
            return_value={"access_token": "access-only"},
        ):
            with self.assertRaises(RuntimeError):
                exchange_code(config, "valid-code")

    def test_rejects_invalid_id_token_values(self):
        from unittest.mock import patch
        from line_guard.auth.oauth import exchange_code

        config = LineLoginConfig(
            channel_id="2013072325",
            channel_secret="test-secret",
            redirect_uri="https://example.com/auth/line/callback",
            state_secret="x" * 40,
        )

        for invalid in ("", None, 123, "x" * 16385):
            with self.subTest(value=repr(invalid)[:30]):
                with patch(
                    "line_guard.auth.oauth._post_form",
                    return_value={"id_token": invalid},
                ):
                    with self.assertRaises(RuntimeError):
                        exchange_code(config, "valid-code")


class DuplicateSessionCookieTests(unittest.TestCase):
    def test_rejects_duplicate_session_cookies(self):
        from line_guard.auth.cookies import read_session_cookie

        result = read_session_cookie(
            "line_dashboard_session=first; line_dashboard_session=second"
        )
        self.assertIsNone(result)
