from unittest.mock import patch

from django.test import override_settings

from audit.models import AuditLog
from core.testing import make_event
from events.models import Event
from registrations.models import EmailLog, Order, Registration
from registrations.test_participants_api import ParticipantBase, make_order


class PrivacyTests(ParticipantBase):
    def setUp(self):
        super().setUp()
        self.order, self.regs = make_order(self.event, ["ada@x.com", "ben@x.com"], buyer_email="ada@x.com", first="Ada")
        self.other_event = make_event(self.org, self.owner, name="Other", slug="other-event", capacity=5)
        make_order(self.other_event, ["ada@x.com"], buyer_email="zed@x.com", first="Adaa")
        self.base_url = f"/api/v1/organizations/{self.org.pk}/privacy"

    def post(self, user, action, **body):
        return self.as_user(user).post(f"{self.base_url}/{action}/", body, format="json")

    def test_export_collects_everything_for_one_address(self):
        r = self.post(self.editor, "export", email=" ADA@x.com ")
        self.assertEqual(r.status_code, 200, r.content)
        data = r.json()
        self.assertEqual(len(data["registrations"]), 2)  # this event and the other event
        self.assertEqual(len(data["orders_as_buyer"]), 1)
        first = next(x for x in data["registrations"] if x["event"]["slug"] == self.event.slug)
        self.assertEqual(first["answers"]["email"], "ada@x.com")
        self.assertIn({"label": "First name", "value": "Ada0"}, first["answers_labelled"])
        self.assertNotIn("ben@x.com", str(data))
        one = self.post(self.editor, "export", email="ada@x.com", event_id=self.event.pk).json()
        self.assertEqual(len(one["registrations"]), 1)
        log = AuditLog.objects.filter(action="privacy.export").latest("pk")
        self.assertNotIn("ada", str(log.changes))

    def test_permissions_and_input_checks(self):
        self.assertEqual(self.post(self.viewer, "export", email="ada@x.com").status_code, 403)
        self.assertEqual(self.post(self.outsider, "export", email="ada@x.com").status_code, 404)
        self.assertEqual(self.post(self.editor, "export", email="nope").status_code, 400)
        self.assertEqual(self.post(self.editor, "erase", email="ada@x.com", confirm=True).status_code, 403)  # owners only
        self.assertEqual(self.post(self.owner, "erase", email="ada@x.com").status_code, 400)  # needs confirm
        self.assertEqual(self.post(self.owner, "export", email="ada@x.com", event_id=99999).status_code, 404)

    def test_erase_anonymises_and_releases_places(self):
        EmailLog.objects.create(order=self.order, template="order_confirmation", to_email="ada@x.com",
                                error="smtp refused ada@x.com")
        r = self.post(self.owner, "erase", email="ADA@x.com", confirm=True)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json(), {"registrations": 2, "orders": 1, "email_logs": 1, "files_deleted": 0})

        erased = Registration.objects.filter(pk=self.regs[0].pk).get()
        self.assertEqual((erased.answers, erased.email, erased.status), ({}, "", "cancelled"))
        order = Order.objects.get(pk=self.order.pk)
        self.assertEqual((order.buyer_email, order.buyer_answers), ("", {}))
        log = EmailLog.objects.get()
        self.assertEqual((log.to_email, log.error), ("erased@invalid.example", ""))
        # Ben, in the same order, is untouched, and counts stay consistent.
        self.assertEqual(Registration.objects.get(pk=self.regs[1].pk).email, "ben@x.com")
        self.event.refresh_from_db()
        self.other_event.refresh_from_db()
        self.assertEqual((self.event.registered_count, self.other_event.registered_count), (1, 0))
        self.assertEqual(Order.objects.get(pk=self.order.pk).status, "confirmed")

        again = self.post(self.owner, "erase", email="ada@x.com", confirm=True).json()
        self.assertEqual(again, {"registrations": 0, "orders": 0, "email_logs": 0, "files_deleted": 0})
        log = AuditLog.objects.filter(action="privacy.erase").first()
        self.assertNotIn("ada", str(log.changes))
        self.assertEqual(Event.objects.get(pk=self.event.pk).registered_count, 1)

    def test_scope_can_be_limited_to_one_event(self):
        self.post(self.owner, "erase", email="ada@x.com", event_id=self.other_event.pk, confirm=True)
        self.assertEqual(Registration.objects.filter(email="ada@x.com").count(), 1)  # the first event's ticket remains

    @override_settings(AWS_STORAGE_BUCKET_NAME="bucket")
    def test_uploaded_files_are_deleted(self):
        Registration.objects.filter(pk=self.regs[0].pk).update(
            answers={"email": "ada@x.com", "cv": f"uploads/{self.event.pk}/abc/cv.pdf"}
        )
        with patch("events.storage.delete_key") as delete:
            r = self.post(self.owner, "erase", email="ada@x.com", confirm=True)
        delete.assert_called_once_with(f"uploads/{self.event.pk}/abc/cv.pdf")
        self.assertEqual(r.json()["files_deleted"], 1)
