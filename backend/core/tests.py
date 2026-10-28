import json
import logging
import re
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from core.logging import JsonFormatter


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
