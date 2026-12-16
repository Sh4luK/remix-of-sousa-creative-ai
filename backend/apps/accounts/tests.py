import re
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase
from rest_framework.throttling import SimpleRateThrottle

User = get_user_model()

REGISTER = "/api/auth/registration/"
LOGIN = "/api/auth/login/"
USER = "/api/auth/user/"
REFRESH = "/api/auth/token/refresh/"


def _register(client, email="user@example.com", password="Str0ng!Pass"):
    with patch("apps.accounts.serializers.verify_turnstile", return_value=True):
        return client.post(REGISTER, {
            "email": email,
            "password1": password,
            "password2": password,
            "turnstileToken": "test",
        })


class RegistrationTests(APITestCase):
    def test_returns_jwt(self):
        resp = _register(self.client)
        self.assertEqual(resp.status_code, 201)
        self.assertIn("access", resp.data)
        self.assertIn("refresh", resp.data)

    def test_creates_user(self):
        _register(self.client, email="new@example.com")
        self.assertTrue(User.objects.filter(email="new@example.com").exists())

    def test_duplicate_email_fails(self):
        _register(self.client, email="dup@example.com")
        resp = _register(self.client, email="dup@example.com")
        self.assertEqual(resp.status_code, 400)

    def test_turnstile_failure_blocks_registration(self):
        with patch("apps.accounts.serializers.verify_turnstile", return_value=False):
            resp = self.client.post(REGISTER, {
                "email": "bad@example.com",
                "password1": "Str0ng!Pass",
                "password2": "Str0ng!Pass",
                "turnstileToken": "bad",
            })
        self.assertEqual(resp.status_code, 400)

    def test_password_mismatch_fails(self):
        with patch("apps.accounts.services.verify_turnstile", return_value=True):
            resp = self.client.post(REGISTER, {
                "email": "mismatch@example.com",
                "password1": "Str0ng!Pass",
                "password2": "Different!Pass",
                "turnstileToken": "test",
            })
        self.assertEqual(resp.status_code, 400)


class LoginTests(APITestCase):
    def setUp(self):
        _register(self.client, email="login@example.com", password="Str0ng!Pass")

    def test_returns_jwt_and_user(self):
        resp = self.client.post(LOGIN, {"email": "login@example.com", "password": "Str0ng!Pass"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("access", resp.data)
        self.assertIn("refresh", resp.data)
        self.assertIn("user", resp.data)

    def test_wrong_password_fails(self):
        resp = self.client.post(LOGIN, {"email": "login@example.com", "password": "wrong"})
        self.assertEqual(resp.status_code, 400)

    def test_token_refresh(self):
        resp = self.client.post(LOGIN, {"email": "login@example.com", "password": "Str0ng!Pass"})
        refresh = resp.data["refresh"]
        resp2 = self.client.post(REFRESH, {"refresh": refresh})
        self.assertEqual(resp2.status_code, 200)
        self.assertIn("access", resp2.data)


class UserEndpointTests(APITestCase):
    def test_requires_auth(self):
        resp = self.client.get(USER)
        self.assertEqual(resp.status_code, 401)

    def test_returns_id_and_email(self):
        resp_reg = _register(self.client, email="me@example.com")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp_reg.data['access']}")
        resp = self.client.get(USER)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("id", resp.data)
        self.assertIn("email", resp.data)
        self.assertEqual(resp.data["email"], "me@example.com")


LOGOUT = "/api/auth/logout/"
VERIFY = "/api/auth/registration/verify-email/"


class RefreshRotationAndLogoutTests(APITestCase):
    def setUp(self):
        _register(self.client, email="rot@example.com")
        resp = self.client.post(LOGIN, {"email": "rot@example.com", "password": "Str0ng!Pass"})
        self.refresh = resp.data["refresh"]

    def test_refresh_rotates_and_blacklists_old(self):
        resp = self.client.post(REFRESH, {"refresh": self.refresh})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("refresh", resp.data)
        self.assertNotEqual(resp.data["refresh"], self.refresh)
        self.assertEqual(self.client.post(REFRESH, {"refresh": self.refresh}).status_code, 401)

    def test_logout_blacklists_refresh(self):
        resp = self.client.post(LOGOUT, {"refresh": self.refresh})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.client.post(REFRESH, {"refresh": self.refresh}).status_code, 401)


@override_settings(ACCOUNT_EMAIL_VERIFICATION="mandatory", FRONTEND_URL="https://app.example.com")
class MandatoryEmailVerificationTests(APITestCase):
    def test_full_flow(self):
        resp = _register(self.client, email="verify@example.com")
        self.assertEqual(resp.status_code, 201)
        self.assertNotIn("access", resp.data)

        self.assertEqual(len(mail.outbox), 1)
        match = re.search(r"https://app\.example\.com/verificar-email/([-:\w]+)", mail.outbox[0].body)
        self.assertIsNotNone(match)

        login = {"email": "verify@example.com", "password": "Str0ng!Pass"}
        self.assertEqual(self.client.post(LOGIN, login).status_code, 400)

        self.assertEqual(self.client.post(VERIFY, {"key": match.group(1)}).status_code, 200)
        resp = self.client.post(LOGIN, login)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("access", resp.data)

    def test_invalid_key_rejected(self):
        self.assertEqual(self.client.post(VERIFY, {"key": "bogus"}).status_code, 404)


_LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


@override_settings(CACHES=_LOCMEM)
class AuthThrottleTests(APITestCase):
    def setUp(self):
        cache.clear()

    def _login(self, email, ip):
        return self.client.post(LOGIN, {"email": email, "password": "wrong"}, REMOTE_ADDR=ip)

    def test_login_throttled_per_ip(self):
        rates = {"auth": "3/min", "login_email": "100/min", "token_refresh": "100/min"}
        with patch.object(SimpleRateThrottle, "THROTTLE_RATES", rates):
            codes = [self._login(f"u{i}@example.com", "10.0.0.1").status_code for i in range(4)]
            self.assertEqual(codes[:3], [400, 400, 400])
            self.assertEqual(codes[3], 429)
            self.assertEqual(self._login("u9@example.com", "10.0.0.2").status_code, 400)

    def test_login_throttled_per_email_across_ips(self):
        rates = {"auth": "100/min", "login_email": "2/min", "token_refresh": "100/min"}
        with patch.object(SimpleRateThrottle, "THROTTLE_RATES", rates):
            codes = [self._login("Target@Example.com", f"10.0.1.{i}").status_code for i in range(3)]
            self.assertEqual(codes, [400, 400, 429])
