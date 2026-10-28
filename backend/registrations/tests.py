
from django.db import IntegrityError, transaction
from django.test import TestCase

from core.testing import make_event
from organizations.models import Organization
from registrations.models import Order, Registration


class RegistrationModelTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme")
        self.event = make_event(self.org)
        self.fv = self.event.form.versions.get(version=1)

    def order(self, key="k1"):
        return Order.objects.create(
            event=self.event, form_version=self.fv, buyer_email="Buyer@X.com", idempotency_key=key
        )

    def reg(self, order, email, **kw):
        return Registration.objects.create(order=order, event=self.event, form_version=self.fv, email=email, **kw)

    def test_email_normalised_and_ticket_code_format(self):
        r = self.reg(self.order(), " Jane@Example.COM ")
        self.assertEqual(r.email, "jane@example.com")
        self.assertEqual(r.order.buyer_email, "buyer@x.com")
        self.assertRegex(r.ticket_code, r"^[A-HJ-NP-Z2-9]{10}$")

    def test_duplicate_active_email_blocked_per_event(self):
        o = self.order()
        self.reg(o, "a@x.com")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.reg(o, "A@x.com")

    def test_cancelled_registration_does_not_block_reregistration(self):
        o = self.order()
        first = self.reg(o, "a@x.com")
        first.status = Registration.Status.CANCELLED
        first.save()
        self.reg(o, "a@x.com")

    def test_blank_emails_are_allowed_many_times(self):
        o = self.order()
        self.reg(o, "")
        self.reg(o, "")

    def test_same_email_allowed_in_different_events(self):
        other = make_event(self.org, name="Second")
        o = self.order()
        self.reg(o, "a@x.com")
        o2 = Order.objects.create(
            event=other, form_version=other.form.versions.get(version=1), idempotency_key="k9"
        )
        Registration.objects.create(
            order=o2, event=other, form_version=o2.form_version, email="a@x.com"
        )

    def test_idempotency_key_unique_per_event(self):
        self.order("same")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.order("same")

    def test_ticket_codes_unique(self):
        o = self.order()
        codes = {self.reg(o, f"p{i}@x.com").ticket_code for i in range(30)}
        self.assertEqual(len(codes), 30)
