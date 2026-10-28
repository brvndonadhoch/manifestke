from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from core.testing import make_event
from events.models import Event
from organizations.models import Membership, Organization
from organizations.services import has_role


class RoleTests(TestCase):
    def setUp(self):
        self.org_a = Organization.objects.create(name="A")
        self.org_b = Organization.objects.create(name="B")
        self.owner = User.objects.create_user("owner@a.com", "x")
        self.viewer = User.objects.create_user("viewer@a.com", "x")
        Membership.objects.create(user=self.owner, organization=self.org_a, role="owner")
        Membership.objects.create(user=self.viewer, organization=self.org_a, role="viewer")

    def test_role_hierarchy(self):
        self.assertTrue(has_role(self.owner, self.org_a.pk, "editor"))
        self.assertTrue(has_role(self.viewer, self.org_a.pk, "viewer"))
        self.assertFalse(has_role(self.viewer, self.org_a.pk, "editor"))
        self.assertFalse(has_role(self.owner, self.org_b.pk, "viewer"))

    def test_events_are_scoped_to_user_organizations(self):
        ev_a = make_event(self.org_a, self.owner)
        ev_b = make_event(self.org_b, name="Other", slug="other")
        visible = Event.objects.for_user(self.owner)
        self.assertIn(ev_a, visible)
        self.assertNotIn(ev_b, visible)
        self.assertEqual(Event.objects.for_user(self.viewer, "editor").count(), 0)

    def test_my_organizations_endpoint(self):
        c = APIClient()
        c.force_authenticate(self.owner)
        data = c.get("/api/v1/organizations/").json()
        self.assertEqual([o["name"] for o in data], ["A"])
        self.assertEqual(data[0]["role"], "owner")
