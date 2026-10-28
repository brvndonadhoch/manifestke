from datetime import timedelta

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from events.models import Event, Form
from events.services import duplicate_event
from organizations.models import Membership, Organization


def raw_event(org, **kw):
    """An event saved the way the Django admin saves it: no form, no first version."""
    start = timezone.now() + timedelta(days=10)
    fields = dict(organization=org, name="Admin Made", slug="admin-made", status="published", starts_at=start,
                  ends_at=start + timedelta(hours=2), capacity=10)
    fields.update(kw)
    return Event.objects.create(**fields)


class FormlessEventTests(TestCase):
    def setUp(self):
        cache.clear()
        self.org = Organization.objects.create(name="A")
        self.owner = User.objects.create_user("o@a.com", "x")
        Membership.objects.create(user=self.owner, organization=self.org, role="owner")

    def test_public_page_heals_a_missing_form(self):
        event = raw_event(self.org)
        self.assertFalse(Form.objects.filter(event=event).exists())
        r = APIClient().get("/api/v1/public/events/admin-made/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(len(r.json()["form"]["schema"]["participant"]), 3)
        self.assertEqual(event.form.current_version, 1)

    def test_registration_works_on_a_formless_event(self):
        raw_event(self.org)
        body = {"participants": [{"first_name": "A", "last_name": "B"}],
                "buyer": {"first_name": "C", "last_name": "D", "email": "c@d.co", "confirmation_email": "c@d.co"}}
        r = APIClient().post("/api/v1/public/events/admin-made/register/", body, format="json",
                             HTTP_IDEMPOTENCY_KEY="k" * 12)
        self.assertEqual(r.status_code, 201, r.content)

    def test_admin_api_form_endpoints_and_duplicate_heal_too(self):
        event = raw_event(self.org)
        admin = APIClient()
        admin.force_authenticate(self.owner)
        r = admin.get(f"/api/v1/events/{event.pk}/form/")
        self.assertEqual((r.status_code, r.json()["current_version"]), (200, 1))
        other = raw_event(self.org, name="Second", slug="second")
        copy = duplicate_event(other, self.owner)
        self.assertEqual(copy.form.current_version, 1)

    def test_django_admin_created_events_get_a_form(self):
        from django.contrib import admin as dj_admin
        from django.test import RequestFactory
        model_admin = dj_admin.site._registry[Event]
        request = RequestFactory().post("/")
        request.user = self.owner
        event = raw_event(self.org, name="Via admin", slug="via-admin")
        Form.objects.filter(event=event).delete()
        model_admin.save_model(request, event, form=None, change=False)
        self.assertEqual(event.form.current_version, 1)


class SlugCaseTests(TestCase):
    def setUp(self):
        cache.clear()
        self.org = Organization.objects.create(name="A")

    def test_slugs_are_stored_lowercase_and_urls_are_case_insensitive(self):
        event = raw_event(self.org, slug="FIDIC-Maanzoni")
        self.assertEqual(event.slug, "fidic-maanzoni")
        self.assertEqual(APIClient().get("/api/v1/public/events/FIDIC-Maanzoni/").status_code, 200)
        self.assertEqual(APIClient().get("/api/v1/public/events/fidic-maanzoni/").status_code, 200)

    def test_repair_command_fixes_forms_and_old_mixed_case_slugs(self):
        event = raw_event(self.org, slug="ok-slug")
        Event.objects.filter(pk=event.pk).update(slug="Mixed-Case")  # bypasses save(), like old rows
        call_command("repair_events")
        event.refresh_from_db()
        self.assertEqual(event.slug, "mixed-case")
        self.assertEqual(event.form.current_version, 1)
        call_command("repair_events")  # idempotent
        self.assertEqual(Form.objects.filter(event=event).count(), 1)
