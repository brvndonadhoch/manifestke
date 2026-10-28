import pyotp
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User

PW = "S3cure-pass-phrase!"
LOGIN = "/api/v1/auth/login/"


class LockoutTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        User.objects.create_user("u@example.com", PW)
        User.objects.create_user("other@example.com", PW)

    def login(self, pw, email="U@example.com", **extra):
        return self.client.post(LOGIN, {"email": email, "password": pw, **extra}, format="json")

    def test_five_failures_lock_the_account_even_for_the_right_password(self):
        for _ in range(5):
            self.assertEqual(self.login("wrong").status_code, 401)
        self.assertEqual(self.login(PW).status_code, 429)
        self.assertEqual(self.login(PW, email="other@example.com").status_code, 200)  # other accounts unaffected

    def test_a_successful_login_resets_the_counter(self):
        for _ in range(4):
            self.login("wrong")
        self.assertEqual(self.login(PW).status_code, 200)
        self.client.post("/api/v1/auth/logout/")
        for _ in range(4):
            self.assertEqual(self.login("wrong").status_code, 401)  # would be 429 if the counter had survived


class OtpHardeningTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.secret = pyotp.random_base32()
        user = User.objects.create_user("t@example.com", PW)
        user.otp_secret, user.otp_enabled = self.secret, True
        user.save()

    def login(self, otp=None):
        body = {"email": "t@example.com", "password": PW}
        if otp:
            body["otp"] = otp
        return self.client.post(LOGIN, body, format="json")

    def test_a_code_works_once(self):
        code = pyotp.TOTP(self.secret).now()
        self.assertEqual(self.login(code).status_code, 200)
        self.client.post("/api/v1/auth/logout/")
        replay = self.login(code)
        self.assertEqual(replay.status_code, 401)
        self.assertTrue(replay.json()["otp_required"])

    def test_wrong_codes_count_towards_the_lockout(self):
        for _ in range(5):
            self.assertEqual(self.login("000000").status_code, 401)
        self.assertEqual(self.login(pyotp.TOTP(self.secret).now()).status_code, 429)

    def test_asking_for_the_code_is_not_a_failure(self):
        for _ in range(8):
            self.assertEqual(self.login().status_code, 401)  # "code required", password was right
        self.assertEqual(self.login(pyotp.TOTP(self.secret).now()).status_code, 200)
