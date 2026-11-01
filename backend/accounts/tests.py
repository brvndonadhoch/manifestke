import re

import pyotp
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from audit.models import AuditLog
from organizations.models import Membership

PW = "S3cure-pass-phrase!"


class AuthFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def register(self, email="Org@Example.com"):
        return self.client.post(
            "/api/v1/auth/register/",
            {"email": email, "password": PW, "full_name": "Ola Organizer", "organization_name": "Acme Events"},
            format="json",
        )

    def test_register_creates_user_org_and_owner_membership(self):
        r = self.register()
        self.assertEqual(r.status_code, 201)
        user = User.objects.get(email="org@example.com")
        membership = Membership.objects.get(user=user)
        self.assertEqual(membership.role, "owner")
        self.assertEqual(membership.organization.name, "Acme Events")
        self.assertEqual(self.client.get("/api/v1/auth/me/").status_code, 200)

    def test_duplicate_email_is_case_insensitive(self):
        self.register("a@example.com")
        self.assertEqual(self.register("A@EXAMPLE.COM").status_code, 400)

    def test_weak_password_rejected(self):
        r = self.client.post(
            "/api/v1/auth/register/",
            {"email": "x@example.com", "password": "12345", "organization_name": "X"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_login_and_logout(self):
        User.objects.create_user("u@example.com", PW)
        bad = self.client.post("/api/v1/auth/login/", {"email": "u@example.com", "password": "nope"}, format="json")
        self.assertEqual(bad.status_code, 401)
        ok = self.client.post("/api/v1/auth/login/", {"email": "U@example.com", "password": PW}, format="json")
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.client.post("/api/v1/auth/logout/").status_code, 204)
        self.assertIn(self.client.get("/api/v1/auth/me/").status_code, (401, 403))
        self.assertTrue(AuditLog.objects.filter(action="auth.login_failed").exists())
        self.assertTrue(AuditLog.objects.filter(action="auth.login").exists())

    def test_me_requires_authentication(self):
        self.assertIn(self.client.get("/api/v1/auth/me/").status_code, (401, 403))

    def test_password_reset_flow(self):
        user = User.objects.create_user("r@example.com", PW)
        # Unknown address: same response, no email.
        r = self.client.post("/api/v1/auth/password-reset/", {"email": "ghost@example.com"}, format="json")
        self.assertEqual(r.status_code, 204)
        self.assertEqual(len(mail.outbox), 0)

        self.client.post("/api/v1/auth/password-reset/", {"email": "r@example.com"}, format="json")
        self.assertEqual(len(mail.outbox), 1)
        uid, token = re.search(r"uid=([^&\s]+)&token=(\S+)", mail.outbox[0].body).groups()

        new_pw = "Brand-new-passphrase-9"
        r = self.client.post(
            "/api/v1/auth/password-reset/confirm/", {"uid": uid, "token": token, "password": new_pw}, format="json"
        )
        self.assertEqual(r.status_code, 204)
        user.refresh_from_db()
        self.assertTrue(user.check_password(new_pw))
        # Token cannot be reused.
        r = self.client.post(
            "/api/v1/auth/password-reset/confirm/", {"uid": uid, "token": token, "password": "Another-pass-phrase-1"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_two_factor_flow(self):
        User.objects.create_user("t@example.com", PW)
        self.client.post("/api/v1/auth/login/", {"email": "t@example.com", "password": PW}, format="json")
        setup = self.client.post("/api/v1/auth/2fa/setup/")
        self.assertEqual(setup.status_code, 200)
        secret = setup.json()["secret"]

        bad = self.client.post("/api/v1/auth/2fa/enable/", {"code": "000000"}, format="json")
        self.assertEqual(bad.status_code, 400)
        good = self.client.post("/api/v1/auth/2fa/enable/", {"code": pyotp.TOTP(secret).now()}, format="json")
        self.assertEqual(good.status_code, 200)
        self.assertTrue(User.objects.get(email="t@example.com").otp_enabled)

        # Secret is encrypted at rest.
        from django.db import connection

        with connection.cursor() as cur:
            cur.execute("SELECT otp_secret FROM accounts_user WHERE email = %s", ["t@example.com"])
            self.assertNotEqual(cur.fetchone()[0], secret)

        self.client.post("/api/v1/auth/logout/")
        creds = {"email": "t@example.com", "password": PW}
        r = self.client.post("/api/v1/auth/login/", creds, format="json")
        self.assertEqual(r.status_code, 401)
        self.assertTrue(r.json()["otp_required"])
        r = self.client.post("/api/v1/auth/login/", {**creds, "otp": "000000"}, format="json")
        self.assertEqual(r.status_code, 401)
        r = self.client.post("/api/v1/auth/login/", {**creds, "otp": pyotp.TOTP(secret).now()}, format="json")
        self.assertEqual(r.status_code, 200)


class HealthTests(TestCase):
    def test_healthz(self):
        r = self.client.get("/healthz")
        self.assertEqual(r.status_code, 200)
