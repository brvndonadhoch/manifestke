import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from core.testing import make_event
from events.models import Event
from events.schema import default_schema
from organizations.models import Membership, Organization
from registrations.models import EmailLog, Order, Registration

SLUG = "launch-night"
PUBLIC = f"/api/v1/public/events/{SLUG}/"


def reg_body(n=1, start=0, **buyer_over):
    buyer = {"first_name": "B", "last_name": "Y", "email": "b@x.com", "confirmation_email": "b@x.com"}
    buyer.update(buyer_over)
    return {
        "participants": [
            {"first_name": f"P{start + i}", "last_name": "X", "email": f"p{start + i}@x.com"} for i in range(n)
        ],
        "buyer": buyer,
        "turnstile_token": "tok",
    }


class PublicBase(TestCase):
    def setUp(self):
        cache.clear()
        self.org = Organization.objects.create(name="A")
        self.owner = User.objects.create_user("o@a.com", "x")
        Membership.objects.create(user=self.owner, organization=self.org, role="owner")
        self.event = make_event(self.org, self.owner, capacity=5, max_tickets_per_order=3)
        Event.objects.filter(pk=self.event.pk).update(status="published")
        self.client = APIClient()

    def post(self, body, key=None, slug=SLUG):
        key = key or uuid.uuid4().hex
        return self.client.post(f"/api/v1/public/events/{slug}/register/", body, format="json",
                                HTTP_IDEMPOTENCY_KEY=key)

    def refresh(self):
        self.event.refresh_from_db()
        return self.event


class PublicEventTests(PublicBase):
    def test_only_published_events_are_visible(self):
        make_event(self.org, name="Draft", slug="draft-event")
        self.assertEqual(self.client.get("/api/v1/public/events/draft-event/").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/public/events/nope/").status_code, 404)

    def test_payload_and_cache_headers(self):
        r = self.client.get(PUBLIC)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["name"], "Launch Night")
        self.assertEqual(body["status"], "open")
        self.assertEqual(body["max_tickets"], 3)
        self.assertEqual(body["form"]["version"], 1)
        self.assertEqual(len(body["form"]["schema"]["participant"]), 3)
        self.assertNotIn("registered_count", body)
        self.assertNotIn("capacity", body)
        self.assertIn("s-maxage=60", r["Cache-Control"])

    def test_availability_status(self):
        Event.objects.filter(pk=self.event.pk).update(registered_count=4)
        cache.clear()
        self.assertEqual(self.client.get(PUBLIC).json()["max_tickets"], 1)
        Event.objects.filter(pk=self.event.pk).update(registered_count=5)
        cache.clear()
        self.assertEqual(self.client.get(PUBLIC).json()["status"], "sold_out")

    def test_admin_changes_refresh_the_public_page(self):
        self.assertEqual(self.client.get(PUBLIC).json()["name"], "Launch Night")  # now cached
        admin = APIClient()
        admin.force_authenticate(self.owner)
        r = admin.patch(f"/api/v1/events/{self.event.pk}/", {"name": "Renamed"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.client.get(PUBLIC).json()["name"], "Renamed")
        admin.post(f"/api/v1/events/{self.event.pk}/unpublish/")
        self.assertEqual(self.client.get(PUBLIC).status_code, 404)


class RegisterTests(PublicBase):
    def test_success_stores_order_and_queues_confirmation(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.post(reg_body(2))
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual(len(body["registrations"]), 2)
        self.assertEqual(body["registrations"][0]["name"], "P0 X")
        self.assertEqual(body["buyer_email"], "b@x.com")
        self.assertEqual(body["event"]["slug"], SLUG)
        self.assertEqual(r["Cache-Control"], "no-store")
        self.assertEqual(self.refresh().registered_count, 2)
        order = Order.objects.get()
        self.assertEqual(order.ticket_count, 2)
        self.assertEqual(order.registrations.count(), 2)
        self.assertEqual(order.buyer_answers["first_name"], "B")
        self.assertEqual(order.form_version.version, 1)
        self.assertEqual(EmailLog.objects.filter(template="order_confirmation", order=order).count(), 1)

    def test_validation_errors_are_reported_per_field_and_participant(self):
        body = reg_body(2)
        body["participants"][1].pop("last_name")
        body["buyer"] = {}
        r = self.post(body)
        self.assertEqual(r.status_code, 400)
        data = r.json()
        self.assertEqual(data["code"], "validation_error")
        self.assertEqual(data["buyer"]["email"], "This field is required.")
        self.assertEqual(data["participants"][0], {})
        self.assertEqual(data["participants"][1]["last_name"], "This field is required.")
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.refresh().registered_count, 0)

    def test_participant_count_limits(self):
        self.assertEqual(self.post({**reg_body(1), "participants": []}).status_code, 400)
        self.assertEqual(self.post(reg_body(4)).status_code, 400)  # max_tickets_per_order is 3

    def test_malformed_requests(self):
        self.assertEqual(self.post({"participants": "x", "buyer": {}}).status_code, 400)
        r = self.client.post(f"/api/v1/public/events/{SLUG}/register/", reg_body(), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["code"], "invalid_idempotency_key")
        self.assertEqual(self.post(reg_body(), slug="nope").status_code, 404)

    def test_confirmation_email_must_match(self):
        r = self.post(reg_body(confirmation_email="other@x.com"))
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["buyer"]["confirmation_email"], "The email addresses do not match.")

    def test_conditional_fields(self):
        schema = default_schema()
        schema["participant"] += [
            {"key": "diet", "type": "select", "label": "Diet", "options": [
                {"value": "veg", "label": "Veg"}, {"value": "other", "label": "Other"}]},
            {"key": "notes", "type": "text", "label": "Notes", "required": True,
             "visible_if": {"field": "diet", "equals": "veg"}},
        ]
        self.event.form.add_version(schema)
        cache.clear()
        ok = reg_body()
        ok["participants"][0].update(diet="other", notes="ignored")
        r = self.post(ok)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertNotIn("notes", Registration.objects.get().answers)  # hidden answers are dropped
        bad = reg_body(start=5)
        bad["participants"][0]["diet"] = "veg"
        r = self.post(bad)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["participants"][0]["notes"], "This field is required.")

    def test_idempotent_retry_returns_the_same_order(self):
        key = uuid.uuid4().hex
        first = self.post(reg_body(2), key=key)
        again = self.post(reg_body(2), key=key)
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(first.json()["registrations"], again.json()["registrations"])
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(self.refresh().registered_count, 2)

    def test_duplicate_email_is_blocked_until_the_registration_is_cancelled(self):
        self.assertEqual(self.post(reg_body(1)).status_code, 201)
        r = self.post(reg_body(1))
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["code"], "duplicate_email")
        self.assertEqual(r.json()["participants"][0]["email"], "This email is already registered for this event.")
        self.assertEqual(self.refresh().registered_count, 1)
        Registration.objects.update(status="cancelled")
        self.assertEqual(self.post(reg_body(1)).status_code, 201)

    def test_duplicate_email_within_one_order(self):
        body = reg_body(2)
        body["participants"][1]["email"] = "P0@X.com"
        r = self.post(body)
        self.assertEqual(r.status_code, 400)
        self.assertIn("another participant", r.json()["participants"][1]["email"])

    def test_capacity_is_enforced_exactly(self):
        self.assertEqual(self.post(reg_body(3, start=0)).status_code, 201)
        r = self.post(reg_body(3, start=10))
        self.assertEqual((r.status_code, r.json()["code"]), (409, "sold_out"))
        self.assertEqual(self.refresh().registered_count, 3)  # the failed order left no trace
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(self.post(reg_body(2, start=20)).status_code, 201)
        self.assertEqual(self.post(reg_body(1, start=30)).status_code, 409)
        self.assertEqual(self.refresh().registered_count, 5)
        self.assertEqual(Registration.objects.count(), 5)

    def test_unlimited_capacity(self):
        Event.objects.filter(pk=self.event.pk).update(capacity=None)
        for i in range(3):
            self.assertEqual(self.post(reg_body(3, start=i * 10)).status_code, 201)
        self.assertEqual(self.refresh().registered_count, 9)

    def test_closed_and_unpublished_events(self):
        now = timezone.now()
        Event.objects.filter(pk=self.event.pk).update(starts_at=now - timedelta(days=2), ends_at=now - timedelta(days=1))
        r = self.post(reg_body())
        self.assertEqual((r.status_code, r.json()["code"]), (409, "registration_closed"))
        Event.objects.filter(pk=self.event.pk).update(status="draft")
        self.assertEqual(self.post(reg_body()).status_code, 404)

    def test_new_form_version_applies_to_new_orders_only(self):
        self.assertEqual(self.post(reg_body(1, start=0)).status_code, 201)
        schema = default_schema()
        schema["participant"][2]["required"] = True  # email becomes required
        self.event.form.add_version(schema)
        body = reg_body(1, start=1)
        body["participants"][0].pop("email")
        self.assertEqual(self.post(body).status_code, 400)
        self.assertEqual(Registration.objects.get().form_version.version, 1)


class TurnstileTests(PublicBase):
    @override_settings(TURNSTILE_SECRET_KEY="secret")
    def test_failed_challenge_blocks_registration(self):
        with patch("core.turnstile._post", return_value={"success": False}):
            r = self.post(reg_body())
        self.assertEqual((r.status_code, r.json()["code"]), (403, "turnstile_failed"))
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.refresh().registered_count, 0)

    @override_settings(TURNSTILE_SECRET_KEY="secret")
    def test_missing_token_is_rejected_without_calling_cloudflare(self):
        body = reg_body()
        del body["turnstile_token"]
        with patch("core.turnstile._post") as post:
            self.assertEqual(self.post(body).status_code, 403)
        post.assert_not_called()

    @override_settings(TURNSTILE_SECRET_KEY="secret")
    def test_token_is_only_spent_on_valid_submissions_and_not_on_replays(self):
        key = uuid.uuid4().hex
        with patch("core.turnstile._post", return_value={"success": True}) as post:
            bad = reg_body()
            bad["buyer"] = {}
            self.assertEqual(self.post(bad, key=key).status_code, 400)
            post.assert_not_called()  # validation runs first, so the token is still unused
            self.assertEqual(self.post(reg_body(), key=key).status_code, 201)
            self.assertEqual(post.call_count, 1)
        with patch("core.turnstile._post", side_effect=AssertionError("must not be called")):
            self.assertEqual(self.post(reg_body(), key=key).status_code, 200)  # replay needs no token

    @override_settings(TURNSTILE_SECRET_KEY="secret")
    def test_network_errors_fail_closed(self):
        with patch("core.turnstile._post", side_effect=OSError("down")):
            self.assertEqual(self.post(reg_body()).status_code, 403)

    @override_settings(TURNSTILE_SECRET_KEY="", DEBUG=False, TESTING=False)
    def test_production_without_a_secret_fails_closed(self):
        self.assertEqual(self.post(reg_body()).status_code, 403)


class LookupTests(PublicBase):
    def test_ticket_lookup(self):
        code = self.post(reg_body()).json()["registrations"][0]["ticket_code"]
        r = self.client.get(f"/api/v1/public/registrations/{code.lower()}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["name"], "P0 X")
        self.assertEqual(r.json()["event"]["name"], "Launch Night")
        self.assertEqual(self.client.get("/api/v1/public/registrations/ZZZZZZZZZZ/").status_code, 404)


@override_settings(AWS_STORAGE_BUCKET_NAME="test-bucket")
class FileUploadTests(PublicBase):
    def setUp(self):
        super().setUp()
        schema = default_schema()
        schema["buyer"].append({"key": "cv", "type": "file", "label": "CV", "validation": {"allowed_extensions": ["pdf"]}})
        self.event.form.add_version(schema)
        cache.clear()
        self.s3 = MagicMock()
        self.s3.generate_presigned_post.return_value = {"url": "https://s3.test/b", "fields": {"k": "v"}}
        patcher = patch("events.storage._client", return_value=self.s3)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.url = f"/api/v1/public/events/{SLUG}/upload-url/"

    def presign(self, **over):
        data = {"section": "buyer", "field": "cv", "filename": "my cv.pdf", "content_type": "application/pdf", "size": 1000}
        data.update(over)
        return self.client.post(self.url, data, format="json")

    def test_upload_then_register(self):
        r = self.presign()
        self.assertEqual(r.status_code, 200, r.content)
        key = r.json()["key"]
        self.assertTrue(key.startswith(f"uploads/{self.event.pk}/"))
        self.assertTrue(key.endswith("/my_cv.pdf"))
        body = reg_body()
        body["buyer"]["cv"] = key
        self.assertEqual(self.post(body).status_code, 201)
        self.assertEqual(Order.objects.get().buyer_answers["cv"], key)

    def test_upload_requests_are_validated(self):
        self.assertEqual(self.presign(filename="cv.exe").status_code, 400)
        self.assertEqual(self.presign(size=50 * 1024 * 1024).status_code, 400)
        self.assertEqual(self.presign(field="nope").status_code, 400)
        self.assertEqual(self.presign(section="admin").status_code, 400)

    def test_registration_rejects_foreign_or_missing_files(self):
        body = reg_body()
        body["buyer"]["cv"] = f"uploads/{self.event.pk + 1}/abc/cv.pdf"
        r = self.post(body)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["buyer"]["cv"], "Upload the file again.")
        self.s3.head_object.side_effect = Exception("404")
        body["buyer"]["cv"] = f"uploads/{self.event.pk}/abc/cv.pdf"
        self.assertEqual(self.post(body).status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    @override_settings(AWS_STORAGE_BUCKET_NAME="")
    def test_uploads_report_missing_storage(self):
        self.assertEqual(self.presign().status_code, 503)


@unittest.skipUnless(connection.vendor == "postgresql", "needs PostgreSQL for real concurrency")
class ConcurrencyTests(TransactionTestCase):
    def test_parallel_orders_never_oversell(self):
        org = Organization.objects.create(name="A")
        event = make_event(org, capacity=5, max_tickets_per_order=1)
        Event.objects.filter(pk=event.pk).update(status="published")

        def attempt(i):
            try:
                r = APIClient().post(
                    f"/api/v1/public/events/{event.slug}/register/", reg_body(1, start=i), format="json",
                    HTTP_IDEMPOTENCY_KEY=uuid.uuid4().hex,
                )
                return r.status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=12) as pool:
            codes = list(pool.map(attempt, range(12)))
        self.assertEqual(sorted(codes), [201] * 5 + [409] * 7)
        event.refresh_from_db()
        self.assertEqual(event.registered_count, 5)
        self.assertEqual(Registration.objects.filter(event=event).count(), 5)
