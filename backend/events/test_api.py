from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from audit.models import AuditLog
from core.testing import make_event
from events.models import Event
from organizations.models import Membership, Organization
from registrations.models import Order, Registration

BASE = "/api/v1/events/"


class ApiBase(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="A")
        self.other_org = Organization.objects.create(name="B")
        self.owner = self.member("owner@a.com", self.org, "owner")
        self.editor = self.member("editor@a.com", self.org, "editor")
        self.viewer = self.member("viewer@a.com", self.org, "viewer")
        self.outsider = self.member("owner@b.com", self.other_org, "owner")
        self.client = APIClient()

    def member(self, email, org, role):
        user = User.objects.create_user(email, "x")
        Membership.objects.create(user=user, organization=org, role=role)
        return user

    def as_user(self, user):
        self.client.force_authenticate(user)
        return self.client

    def payload(self, **kw):
        now = timezone.now()
        data = {
            "name": "Summit",
            "starts_at": (now + timedelta(days=10)).isoformat(),
            "ends_at": (now + timedelta(days=10, hours=2)).isoformat(),
            "location": "Nairobi",
            "capacity": 50,
            "organization_id": self.org.pk,
        }
        data.update(kw)
        return data


class EventCrudTests(ApiBase):
    def test_create_builds_form_and_audit_entry(self):
        r = self.as_user(self.owner).post(BASE, self.payload(), format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["slug"], "summit")
        self.assertEqual(r.json()["status"], "draft")
        event = Event.objects.get(pk=r.json()["id"])
        self.assertEqual(event.form.current_version, 1)
        self.assertTrue(AuditLog.objects.filter(action="event.create", organization=self.org).exists())

    def test_create_defaults_to_the_single_editable_organization(self):
        data = self.payload()
        del data["organization_id"]
        r = self.as_user(self.owner).post(BASE, data, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["organization"], self.org.pk)

    def test_cannot_create_in_foreign_org_or_as_viewer(self):
        self.assertEqual(self.as_user(self.outsider).post(BASE, self.payload(), format="json").status_code, 403)
        self.assertEqual(self.as_user(self.viewer).post(BASE, self.payload(), format="json").status_code, 403)

    def test_validation_errors(self):
        c = self.as_user(self.owner)
        now = timezone.now()
        bad_dates = self.payload(starts_at=now.isoformat(), ends_at=(now - timedelta(hours=1)).isoformat())
        self.assertEqual(c.post(BASE, bad_dates, format="json").status_code, 400)
        self.assertEqual(c.post(BASE, self.payload(slug="admin"), format="json").status_code, 400)
        self.assertEqual(c.post(BASE, self.payload(timezone="Mars/Base"), format="json").status_code, 400)
        self.assertEqual(c.post(BASE, self.payload(cover_image_key="x"), format="json").status_code, 400)

    def test_duplicate_slug_is_rejected_case_insensitively(self):
        c = self.as_user(self.owner)
        self.assertEqual(c.post(BASE, self.payload(slug="my-event"), format="json").status_code, 201)
        self.assertEqual(c.post(BASE, self.payload(slug="My-Event"), format="json").status_code, 400)

    def test_list_and_detail_are_scoped_to_membership(self):
        mine = make_event(self.org)
        theirs = make_event(self.other_org, name="Theirs", slug="theirs")
        c = self.as_user(self.viewer)
        ids = [e["id"] for e in c.get(BASE).json()["results"]]
        self.assertEqual(ids, [mine.pk])
        self.assertEqual(c.get(f"{BASE}{mine.pk}/").status_code, 200)
        self.assertEqual(c.get(f"{BASE}{theirs.pk}/").status_code, 404)
        self.assertEqual(self.client.patch(f"{BASE}{theirs.pk}/", {"name": "x"}, format="json").status_code, 404)

    def test_list_filters(self):
        make_event(self.org, name="Alpha", slug="alpha")
        b = make_event(self.org, name="Bravo", slug="bravo")
        Event.objects.filter(pk=b.pk).update(status="published")
        c = self.as_user(self.owner)
        self.assertEqual(len(c.get(BASE + "?status=published").json()["results"]), 1)
        self.assertEqual(c.get(BASE + "?q=alp").json()["results"][0]["slug"], "alpha")

    def test_unauthenticated_is_rejected(self):
        self.assertIn(APIClient().get(BASE).status_code, (401, 403))

    def test_update_permissions_and_audit_diff(self):
        event = make_event(self.org)
        url = f"{BASE}{event.pk}/"
        self.assertEqual(self.as_user(self.viewer).patch(url, {"name": "Nope"}, format="json").status_code, 403)
        r = self.as_user(self.editor).patch(url, {"location": "Mombasa"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        log = AuditLog.objects.get(action="event.update")
        self.assertEqual(log.changes["location"], ["London, UK", "Mombasa"])

    def test_update_cannot_move_event_to_another_org(self):
        event = make_event(self.org)
        r = self.as_user(self.owner).patch(
            f"{BASE}{event.pk}/", {"organization_id": self.other_org.pk}, format="json"
        )
        self.assertEqual(r.status_code, 200)
        event.refresh_from_db()
        self.assertEqual(event.organization_id, self.org.pk)

    def test_capacity_cannot_drop_below_registrations(self):
        event = make_event(self.org, capacity=10)
        Event.objects.filter(pk=event.pk).update(registered_count=6)
        c = self.as_user(self.owner)
        self.assertEqual(c.patch(f"{BASE}{event.pk}/", {"capacity": 5}, format="json").status_code, 400)
        self.assertEqual(c.patch(f"{BASE}{event.pk}/", {"capacity": 6}, format="json").status_code, 200)
        self.assertEqual(c.patch(f"{BASE}{event.pk}/", {"capacity": None}, format="json").status_code, 200)

    def test_delete_rules(self):
        event = make_event(self.org)
        url = f"{BASE}{event.pk}/"
        self.assertEqual(self.as_user(self.editor).delete(url).status_code, 403)
        order = Order.objects.create(
            event=event, form_version=event.form.versions.get(version=1), idempotency_key="k"
        )
        Registration.objects.create(order=order, event=event, form_version=order.form_version, email="a@x.com")
        self.assertEqual(self.as_user(self.owner).delete(url).status_code, 409)
        Registration.objects.all().delete()
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertFalse(Event.objects.filter(pk=event.pk).exists())


class LifecycleTests(ApiBase):
    def test_publish_unpublish_and_slug_lock(self):
        event = make_event(self.org)
        c = self.as_user(self.editor)
        r = c.post(f"{BASE}{event.pk}/publish/")
        self.assertEqual(r.json()["status"], "published")
        self.assertEqual(c.post(f"{BASE}{event.pk}/publish/").status_code, 200)  # idempotent
        self.assertEqual(AuditLog.objects.filter(action="event.publish").count(), 1)
        self.assertEqual(c.patch(f"{BASE}{event.pk}/", {"slug": "new-url"}, format="json").status_code, 400)
        self.assertEqual(c.post(f"{BASE}{event.pk}/unpublish/").json()["status"], "draft")
        self.assertEqual(c.patch(f"{BASE}{event.pk}/", {"slug": "new-url"}, format="json").status_code, 200)

    def test_cannot_publish_an_ended_event(self):
        now = timezone.now()
        event = make_event(self.org, starts_at=now - timedelta(days=2), ends_at=now - timedelta(days=1))
        self.assertEqual(self.as_user(self.owner).post(f"{BASE}{event.pk}/publish/").status_code, 400)

    def test_viewer_cannot_publish(self):
        event = make_event(self.org)
        self.assertEqual(self.as_user(self.viewer).post(f"{BASE}{event.pk}/publish/").status_code, 403)

    def test_duplicate_copies_settings_and_form_but_not_registrations(self):
        event = make_event(self.org, capacity=40)
        Event.objects.filter(pk=event.pk).update(status="published", registered_count=12)
        c = self.as_user(self.owner)
        r = c.post(f"{BASE}{event.pk}/duplicate/", {}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual(body["name"], "Copy of Launch Night")
        self.assertEqual(body["status"], "draft")
        self.assertEqual(body["registered_count"], 0)
        self.assertEqual(body["capacity"], 40)
        self.assertNotEqual(body["slug"], event.slug)
        copy = Event.objects.get(pk=body["id"])
        self.assertEqual(copy.form.current_version, 1)
        self.assertEqual(
            copy.form.versions.get(version=1).schema, event.form.versions.get(version=1).schema
        )

    def test_slug_available(self):
        event = make_event(self.org)
        c = self.as_user(self.owner)
        get = lambda q: c.get(f"{BASE}slug-available/?{q}").json()  # noqa: E731
        self.assertFalse(get("slug=launch-night")["available"])
        self.assertTrue(get(f"slug=launch-night&exclude={event.pk}")["available"])
        self.assertTrue(get("slug=free-slug")["available"])
        self.assertEqual(get("slug=admin")["reason"], "reserved")
        self.assertEqual(get("slug=a")["reason"], "invalid")


class FormApiTests(ApiBase):
    def setUp(self):
        super().setUp()
        self.event = make_event(self.org)
        self.url = f"{BASE}{self.event.pk}/form/"

    def current(self, user=None):
        return self.as_user(user or self.owner).get(self.url).json()

    def test_get_returns_default_schema(self):
        body = self.current(self.viewer)
        self.assertEqual(body["current_version"], 1)
        self.assertEqual(body["name"], "Registration form")
        self.assertEqual(len(body["schema"]["participant"]), 3)

    def test_save_creates_new_version_and_normalises(self):
        body = self.current()
        schema = body["schema"]
        schema["participant"].append(
            {"key": "company", "type": "text", "label": "<b>Company</b>", "required": False}
        )
        r = self.client.put(self.url, {"name": "Main form", "base_version": 1, "schema": schema}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        out = r.json()
        self.assertEqual(out["current_version"], 2)
        self.assertEqual(out["name"], "Main form")
        added = out["schema"]["participant"][-1]
        self.assertEqual(added["label"], "Company")
        self.assertEqual(added["options"], [])
        self.assertEqual(added["visible_if"], None)
        # The old version is untouched.
        old = self.client.get(f"{self.url}versions/1/").json()
        self.assertEqual(len(old["schema"]["participant"]), 3)
        self.assertTrue(AuditLog.objects.filter(action="form.save").exists())

    def test_stale_base_version_is_a_conflict(self):
        schema = self.current()["schema"]
        schema["buyer"].pop()
        ok = self.client.put(self.url, {"base_version": 1, "schema": schema}, format="json")
        self.assertEqual(ok.status_code, 200)
        stale = self.client.put(self.url, {"base_version": 1, "schema": schema}, format="json")
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()["current_version"], 2)

    def test_saving_an_unchanged_schema_does_not_bump_the_version(self):
        schema = self.current()["schema"]
        r = self.client.put(self.url, {"base_version": 1, "schema": schema}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["current_version"], 1)
        self.assertEqual(self.event.form.versions.count(), 1)

    def test_rename_only_does_not_bump_the_version(self):
        schema = self.current()["schema"]
        r = self.client.put(self.url, {"name": "Renamed", "base_version": 1, "schema": schema}, format="json")
        self.assertEqual(r.json()["name"], "Renamed")
        self.assertEqual(r.json()["current_version"], 1)

    def test_invalid_schema_is_rejected(self):
        schema = self.current()["schema"]
        schema["participant"][0]["type"] = "hologram"
        r = self.client.put(self.url, {"base_version": 1, "schema": schema}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("schema", r.json())
        self.assertEqual(self.event.form.versions.count(), 1)

    def test_roles_and_isolation(self):
        schema = self.current()["schema"]
        body = {"base_version": 1, "schema": schema}
        self.assertEqual(self.as_user(self.viewer).put(self.url, body, format="json").status_code, 403)
        self.assertEqual(self.as_user(self.editor).put(self.url, body, format="json").status_code, 200)
        self.assertEqual(self.as_user(self.outsider).get(self.url).status_code, 404)

    def test_version_history(self):
        schema = self.current()["schema"]
        schema["buyer"].pop()
        self.client.put(self.url, {"base_version": 1, "schema": schema}, format="json")
        rows = self.client.get(f"{self.url}versions/").json()
        self.assertEqual([r["version"] for r in rows], [2, 1])
        self.assertEqual(rows[0]["created_by"], "owner@a.com")
        self.assertEqual(self.client.get(f"{self.url}versions/99/").status_code, 404)


@override_settings(AWS_STORAGE_BUCKET_NAME="test-bucket")
class CoverImageTests(ApiBase):
    def setUp(self):
        super().setUp()
        self.event = make_event(self.org)
        self.client_mock = MagicMock()
        self.client_mock.generate_presigned_post.return_value = {"url": "https://s3.test/b", "fields": {"k": "v"}}
        self.client_mock.generate_presigned_url.return_value = "https://signed.test/cover"
        patcher = patch("events.storage._client", return_value=self.client_mock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_presign_then_attach(self):
        c = self.as_user(self.editor)
        r = c.post(f"{BASE}{self.event.pk}/cover-upload-url/", {"content_type": "image/png"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        key = r.json()["key"]
        self.assertTrue(key.startswith(f"covers/{self.org.pk}/{self.event.pk}/"))
        self.assertTrue(key.endswith(".png"))
        kwargs = self.client_mock.generate_presigned_post.call_args.kwargs
        self.assertIn(["content-length-range", 1, 5 * 1024 * 1024], kwargs["Conditions"])
        r = c.patch(f"{BASE}{self.event.pk}/", {"cover_image_key": key}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["cover_image_url"], "https://signed.test/cover")

    def test_rejects_other_events_keys_and_bad_types(self):
        other = make_event(self.org, name="Other", slug="other")
        c = self.as_user(self.owner)
        stolen = f"covers/{self.org.pk}/{other.pk}/abc.png"
        self.assertEqual(c.patch(f"{BASE}{self.event.pk}/", {"cover_image_key": stolen}, format="json").status_code, 400)
        bad = c.post(f"{BASE}{self.event.pk}/cover-upload-url/", {"content_type": "image/svg+xml"}, format="json")
        self.assertEqual(bad.status_code, 400)

    def test_viewer_cannot_request_upload_url(self):
        r = self.as_user(self.viewer).post(
            f"{BASE}{self.event.pk}/cover-upload-url/", {"content_type": "image/png"}, format="json"
        )
        self.assertEqual(r.status_code, 403)

    @override_settings(AWS_STORAGE_BUCKET_NAME="")
    def test_uploads_report_unconfigured_storage(self):
        r = self.as_user(self.owner).post(
            f"{BASE}{self.event.pk}/cover-upload-url/", {"content_type": "image/png"}, format="json"
        )
        self.assertEqual(r.status_code, 503)
