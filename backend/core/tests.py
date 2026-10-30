import json
import logging
import re
from unittest.mock import patch

from django.contrib.staticfiles import finders
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import reverse

from accounts.models import User
from core.context_processors import admin_overview
from core.logging import JsonFormatter
from core.testing import make_event
from organizations.models import Organization


class HealthTests(TestCase):
    def test_healthz_and_readyz(self):
        self.assertEqual(self.client.get("/healthz").json(), {"status": "ok"})
        r = self.client.get("/readyz")
        self.assertEqual((r.status_code, r.json()), (200, {"status": "ok", "database": "ok", "cache": "ok"}))

    def test_readyz_reports_a_broken_cache(self):
        with patch("core.views.cache.set", side_effect=ConnectionError("redis down")):
            r = self.client.get("/readyz")
        self.assertEqual(r.status_code, 503)
        self.assertEqual((r.json()["status"], r.json()["cache"], r.json()["database"]), ("error", "error", "ok"))


class RequestIdTests(TestCase):
    def test_a_valid_incoming_id_is_kept(self):
        r = self.client.get("/healthz", HTTP_X_REQUEST_ID="abc12345-trace-id")
        self.assertEqual(r["X-Request-ID"], "abc12345-trace-id")

    def test_missing_or_unsafe_ids_are_replaced(self):
        self.assertRegex(self.client.get("/healthz")["X-Request-ID"], r"^[0-9a-f]{32}$")
        self.assertRegex(self.client.get("/healthz", HTTP_X_REQUEST_ID="bad id\twith spaces")["X-Request-ID"], r"^[0-9a-f]{32}$")


class JsonFormatterTests(SimpleTestCase):
    def test_one_json_object_per_record(self):
        record = logging.LogRecord("app", logging.WARNING, __file__, 1, "hello %s", ("world",), None)
        record.request_id = "rid-123456"
        out = json.loads(JsonFormatter().format(record))
        self.assertEqual((out["level"], out["logger"], out["msg"], out["request_id"]), ("WARNING", "app", "hello world", "rid-123456"))
        self.assertTrue(re.match(r"\d{4}-\d{2}-\d{2}T", out["ts"]))

    def test_exceptions_are_included(self):
        try:
            raise ValueError("boom")
        except ValueError:
            import sys

            record = logging.LogRecord("app", logging.ERROR, __file__, 1, "failed", (), sys.exc_info())
        self.assertIn("ValueError: boom", json.loads(JsonFormatter().format(record))["exc"])


class AdminSkinTests(TestCase):
    CHANGELISTS = [
        "accounts_user", "organizations_organization", "organizations_membership", "events_event", "events_form",
        "events_formversion", "registrations_order", "registrations_registration", "registrations_emaillog",
        "registrations_exportjob", "audit_auditlog",
    ]

    def setUp(self):
        self.root = User.objects.create_superuser("root@example.com", "x")
        self.client.force_login(self.root)

    def test_brand_files_are_found_by_the_static_finders(self):
        for name in ("branding/admin.css", "branding/logo-white.svg", "branding/favicon.svg"):
            self.assertIsNotNone(finders.find(name), name)

    def test_dashboard_has_the_sidebar_and_platform_stats(self):
        org = Organization.objects.create(name="A")
        make_event(org, self.root)
        r = self.client.get(reverse("admin:index"))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn('id="nav-sidebar"', html)
        self.assertIn("branding/admin.css", html)
        self.assertIn("mk-stats", html)
        self.assertEqual(r.context["mk_stats"]["events"], 1)
        self.assertNotIn("dark_mode.css", html)  # the skin is light only

    def test_stats_are_only_computed_on_the_dashboard_for_staff(self):
        r = self.client.get(reverse("admin:events_event_changelist"))
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("mk_stats", r.context)
        request = RequestFactory().get(reverse("admin:index"))
        request.user = User.objects.create_user("plain@example.com", "x")  # not staff
        self.assertEqual(admin_overview(request), {})

    def test_every_list_page_renders(self):
        for name in self.CHANGELISTS:
            r = self.client.get(reverse(f"admin:{name}_changelist"))
            self.assertEqual(r.status_code, 200, name)
            self.assertContains(r, 'id="nav-sidebar"', msg_prefix=name)

    def test_lists_show_useful_columns_and_search_works(self):
        org = Organization.objects.create(name="A")
        make_event(org, self.root, name="Gala Night", slug="gala")
        r = self.client.get(reverse("admin:events_event_changelist"), {"q": "gala"})
        self.assertContains(r, "Gala Night")
        self.assertContains(r, "gala")
        self.assertEqual(self.client.get(reverse("admin:registrations_registration_changelist"), {"q": "ada"}).status_code, 200)

    def test_form_versions_are_read_only(self):
        self.assertEqual(self.client.get(reverse("admin:events_formversion_add")).status_code, 403)

    def test_sign_in_page_and_access_control(self):
        self.client.logout()
        r = self.client.get(reverse("admin:login"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Manifest.KE")
        self.client.force_login(User.objects.create_user("plain2@example.com", "x"))
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)  # not staff: sent to sign in


class BrandedPagesTests(TestCase):
    def test_landing_page(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Manifest.KE")
        self.assertContains(r, "/healthz")

    def test_not_found_page_is_branded(self):
        r = self.client.get("/definitely/not/here/")
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, "Page not found", status_code=404)
        self.assertContains(r, "Manifest.KE", status_code=404)
