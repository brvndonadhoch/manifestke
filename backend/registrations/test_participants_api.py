import uuid
from datetime import timedelta

from django.core import mail
from django.core.cache import cache
from django.db.models import F
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from audit.models import AuditLog
from core.testing import make_event
from events.models import Event
from organizations.models import Membership, Organization
from registrations.models import Order, Registration


def make_order(event, emails, buyer_email="buyer@x.com", first="First"):
    fv = event.form.versions.get(version=1)
    order = Order.objects.create(
        event=event, form_version=fv, buyer_answers={"first_name": "Bea", "last_name": "Buyer", "email": buyer_email},
        buyer_email=buyer_email, ticket_count=len(emails), idempotency_key=uuid.uuid4().hex,
    )
    regs = [
        Registration.objects.create(
            order=order, event=event, form_version=fv, email=e,
            answers={"first_name": f"{first}{i}", "last_name": "Person", **({"email": e} if e else {})},
        )
        for i, e in enumerate(emails)
    ]
    Event.objects.filter(pk=event.pk).update(registered_count=F("registered_count") + len(emails))
    return order, regs


class ParticipantBase(TestCase):
    def setUp(self):
        cache.clear()
        self.org = Organization.objects.create(name="A")
        self.other = Organization.objects.create(name="B")
        self.owner = self.member("owner@a.com", self.org, "owner")
        self.editor = self.member("editor@a.com", self.org, "editor")
        self.viewer = self.member("viewer@a.com", self.org, "viewer")
        self.outsider = self.member("owner@b.com", self.other, "owner")
        self.event = make_event(self.org, self.owner, capacity=10)
        Event.objects.filter(pk=self.event.pk).update(status="published")
        self.client = APIClient()
        self.base = f"/api/v1/events/{self.event.pk}"

    def member(self, email, org, role):
        user = User.objects.create_user(email, "x")
        Membership.objects.create(user=user, organization=org, role=role)
        return user

    def as_user(self, user):
        self.client.force_authenticate(user)
        return self.client


class ParticipantListTests(ParticipantBase):
    def test_list_search_filters_and_pagination(self):
        _, ada = make_order(self.event, ["ada@x.com", "ben@x.com"], first="Ada")
        make_order(self.event, ["cy@x.com"], buyer_email="cy-buyer@x.com", first="Cy")
        c = self.as_user(self.viewer)
        data = c.get(f"{self.base}/participants/").json()
        self.assertEqual(data["count"], 3)
        row = data["results"][0]
        self.assertEqual(set(row), {"id", "ticket_code", "status", "name", "email", "checked_in_at", "created_at",
                                    "order_id", "buyer_email"})

        def names(q):
            return sorted(r["name"] for r in c.get(f"{self.base}/participants/?{q}").json()["results"])

        self.assertEqual(names("q=ada0"), ["Ada0 Person"])
        self.assertEqual(names("q=BEN@x"), ["Ada1 Person"])
        self.assertEqual(names(f"q={ada[0].ticket_code.lower()}"), ["Ada0 Person"])
        self.assertEqual(names("q=cy-buyer"), ["Cy0 Person"])
        self.assertEqual(names("q=Ada0%20Person"), ["Ada0 Person"])  # every word matches
        self.assertEqual(names("q=zzz"), [])

        Registration.objects.filter(pk=ada[1].pk).update(status="cancelled")
        Registration.objects.filter(pk=ada[0].pk).update(checked_in_at=timezone.now())
        self.assertEqual(names("status=cancelled"), ["Ada1 Person"])
        self.assertEqual(names("checked_in=yes"), ["Ada0 Person"])
        self.assertEqual(len(names("checked_in=no")), 2)
        self.assertEqual(len(c.get(f"{self.base}/participants/?page_size=2").json()["results"]), 2)

    def test_permissions_and_isolation(self):
        make_order(self.event, ["a@x.com"])
        self.assertIn(APIClient().get(f"{self.base}/participants/").status_code, (401, 403))
        self.assertEqual(self.as_user(self.outsider).get(f"{self.base}/participants/").status_code, 404)
        self.assertEqual(self.as_user(self.viewer).get(f"{self.base}/participants/").status_code, 200)

    def test_detail_includes_answers_schema_and_order(self):
        _, regs = make_order(self.event, ["a@x.com", "b@x.com"])
        d = self.as_user(self.viewer).get(f"{self.base}/participants/{regs[0].pk}/").json()
        self.assertEqual(d["answers"]["first_name"], "First0")
        self.assertEqual(d["buyer_answers"]["first_name"], "Bea")
        self.assertEqual(len(d["schema"]["participant"]), 3)
        self.assertEqual(d["form_version"], 1)
        self.assertEqual([t["ticket_code"] for t in d["order"]["tickets"]], [r.ticket_code for r in regs])
        self.assertEqual(self.as_user(self.outsider).get(f"{self.base}/participants/{regs[0].pk}/").status_code, 404)


class ParticipantEditTests(ParticipantBase):
    def setUp(self):
        super().setUp()
        _, self.regs = make_order(self.event, ["a@x.com", "b@x.com"])
        self.url = f"{self.base}/participants/{self.regs[0].pk}/"

    def test_edit_updates_answers_and_email(self):
        r = self.as_user(self.editor).patch(self.url, {"answers": {"first_name": "Ada", "email": "NEW@x.com"}}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        reg = Registration.objects.get(pk=self.regs[0].pk)
        self.assertEqual((reg.answers["first_name"], reg.answers["last_name"], reg.email), ("Ada", "Person", "new@x.com"))
        log = AuditLog.objects.get(action="registration.update")
        self.assertEqual(log.changes, {"fields": ["email", "first_name"]})
        self.assertNotIn("Ada", str(log.changes))  # the audit log records field names, never personal data

    def test_clearing_an_optional_field(self):
        self.as_user(self.editor).patch(self.url, {"answers": {"email": ""}}, format="json")
        reg = Registration.objects.get(pk=self.regs[0].pk)
        self.assertNotIn("email", reg.answers)
        self.assertEqual(reg.email, "")

    def test_validation_and_duplicates(self):
        c = self.as_user(self.editor)
        r = c.patch(self.url, {"answers": {"email": "not-an-email", "first_name": ""}}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["errors"], {"first_name": "This field is required.", "email": "Enter a valid email address."})
        r = c.patch(self.url, {"answers": {"email": "b@x.com"}}, format="json")  # already used by the other ticket
        self.assertEqual((r.status_code, r.json()["code"]), (409, "duplicate_email"))
        self.assertEqual(c.patch(self.url, {"nope": 1}, format="json").status_code, 400)
        self.assertEqual(Registration.objects.get(pk=self.regs[0].pk).email, "a@x.com")

    def test_viewers_cannot_edit(self):
        r = self.as_user(self.viewer).patch(self.url, {"answers": {"first_name": "X"}}, format="json")
        self.assertEqual(r.status_code, 403)


class CancelAndCheckInTests(ParticipantBase):
    def setUp(self):
        super().setUp()
        self.order, self.regs = make_order(self.event, ["a@x.com", "b@x.com"])

    def count(self):
        self.event.refresh_from_db()
        return self.event.registered_count

    def test_cancel_frees_the_place_and_the_email(self):
        url = f"{self.base}/participants/{self.regs[0].pk}/cancel/"
        self.assertEqual(self.as_user(self.viewer).post(url).status_code, 403)
        r = self.as_user(self.editor).post(url)
        self.assertEqual((r.status_code, r.json()["status"]), (200, "cancelled"))
        self.assertEqual(self.count(), 1)
        self.assertEqual(self.client.post(url).status_code, 200)  # repeating changes nothing
        self.assertEqual(self.count(), 1)
        self.assertEqual(AuditLog.objects.filter(action="registration.cancel").count(), 1)
        make_order(self.event, ["a@x.com"], buyer_email="other@x.com")  # same email again: allowed now
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "confirmed")  # one ticket is still active
        self.client.post(f"{self.base}/participants/{self.regs[1].pk}/cancel/")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "cancelled")

    def test_cancelling_makes_the_public_page_show_the_place_again(self):
        Event.objects.filter(pk=self.event.pk).update(capacity=2)
        cache.clear()
        public = f"/api/v1/public/events/{self.event.slug}/"
        self.assertEqual(APIClient().get(public).json()["status"], "sold_out")
        self.as_user(self.editor).post(f"{self.base}/participants/{self.regs[0].pk}/cancel/")
        self.assertEqual(APIClient().get(public).json()["status"], "open")

    def test_check_in_and_undo(self):
        url = f"{self.base}/participants/{self.regs[0].pk}/check-in/"
        self.assertEqual(self.as_user(self.viewer).post(url, {}, format="json").status_code, 403)
        r = self.as_user(self.editor).post(url, {"checked_in": True}, format="json")
        self.assertIsNotNone(r.json()["checked_in_at"])
        again = self.client.post(url, {"checked_in": True}, format="json").json()["checked_in_at"]
        self.assertEqual(again, r.json()["checked_in_at"])  # idempotent: the first time is kept
        self.assertIsNone(self.client.post(url, {"checked_in": False}, format="json").json()["checked_in_at"])
        self.assertEqual(self.client.post(url, {"checked_in": "yes"}, format="json").status_code, 400)

    def test_cancelled_registrations_cannot_be_checked_in(self):
        Registration.objects.filter(pk=self.regs[0].pk).update(status="cancelled")
        r = self.as_user(self.editor).post(f"{self.base}/participants/{self.regs[0].pk}/check-in/", {}, format="json")
        self.assertEqual(r.status_code, 409)


class ResendTests(ParticipantBase):
    def test_resend_sends_the_ticket(self):
        _, regs = make_order(self.event, ["a@x.com", ""])
        c = self.as_user(self.editor)
        r = c.post(f"{self.base}/participants/{regs[0].pk}/resend/")
        self.assertEqual((r.status_code, r.json()["to"]), (202, "a@x.com"))
        self.assertEqual([m.to for m in mail.outbox], [["a@x.com"]])
        self.assertIn(regs[0].ticket_code, mail.outbox[0].body)
        r = c.post(f"{self.base}/participants/{regs[1].pk}/resend/")  # no own address: goes to the buyer
        self.assertEqual(r.json()["to"], "buyer@x.com")
        c.post(f"{self.base}/participants/{regs[0].pk}/resend/")
        self.assertEqual(len(mail.outbox), 3)  # resending is allowed as often as needed

    def test_rules(self):
        _, regs = make_order(self.event, ["a@x.com"])
        url = f"{self.base}/participants/{regs[0].pk}/resend/"
        self.assertEqual(self.as_user(self.viewer).post(url).status_code, 403)
        Registration.objects.filter(pk=regs[0].pk).update(status="cancelled")
        self.assertEqual(self.as_user(self.editor).post(url).status_code, 409)


class DashboardTests(ParticipantBase):
    def test_numbers_and_series(self):
        _, regs = make_order(self.event, ["a@x.com", "b@x.com", "c@x.com"])
        Registration.objects.filter(pk=regs[0].pk).update(checked_in_at=timezone.now())
        Registration.objects.filter(pk=regs[2].pk).update(status="cancelled")
        Registration.objects.filter(pk=regs[1].pk).update(created_at=timezone.now() - timedelta(days=2))
        d = self.as_user(self.viewer).get(f"{self.base}/dashboard/").json()
        self.assertEqual((d["registrations"], d["cancelled"], d["checked_in"], d["orders"]), (2, 1, 1, 1))
        self.assertEqual((d["capacity"], d["capacity_used"], d["remaining"]), (10, 30.0, 7))
        self.assertEqual(sum(p["count"] for p in d["per_day"]), 2)
        self.assertEqual(len(d["per_day"]), 3)  # two days ago, yesterday (empty), today
        self.assertEqual(d["per_day"][1]["count"], 0)
        self.assertEqual(self.as_user(self.outsider).get(f"{self.base}/dashboard/").status_code, 404)

    def test_empty_event_and_unlimited_capacity(self):
        Event.objects.filter(pk=self.event.pk).update(capacity=None)
        d = self.as_user(self.owner).get(f"{self.base}/dashboard/").json()
        self.assertEqual((d["registrations"], d["capacity_used"], d["remaining"], d["per_day"]), (0, None, None, []))
