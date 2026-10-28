from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.test import override_settings
from django.utils import timezone

from registrations.models import EmailLog, Order, Registration
from registrations.tasks import send_order_confirmation, sweep_unsent_emails
from registrations.test_public_api import PublicBase, reg_body


class ConfirmationEmailTests(PublicBase):
    def register(self, body=None):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.post(body or reg_body(2))
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def test_buyer_and_participants_get_emails_with_qr_codes(self):
        data = self.register()
        codes = [t["ticket_code"] for t in data["registrations"]]
        self.assertEqual(len(mail.outbox), 3)  # one for the buyer, one per participant address

        buyer_mail = next(m for m in mail.outbox if m.to == ["b@x.com"])
        self.assertEqual(buyer_mail.subject, "Your tickets for Launch Night")
        for code in codes:
            self.assertIn(code, buyer_mail.body)
        html = buyer_mail.alternatives[0][0]
        for code in codes:
            self.assertIn(f"cid:qr-{code}", html)
        images = [a for a in buyer_mail.attachments if hasattr(a, "get_content_type")]
        self.assertEqual(len(images), 2)
        for img in images:
            self.assertEqual(img.get_content_type(), "image/png")
            self.assertTrue(img.get_payload(decode=True).startswith(b"\x89PNG"))
            self.assertTrue(img["Content-ID"].startswith("<qr-"))

        personal = [m for m in mail.outbox if m.to != ["b@x.com"]]
        self.assertEqual(sorted(m.to[0] for m in personal), ["p0@x.com", "p1@x.com"])
        self.assertTrue(all(m.subject == "Your ticket for Launch Night" for m in personal))
        self.assertEqual(EmailLog.objects.filter(status="sent").count(), 3)

    @override_settings(EMAIL_TICKETS_TO_PARTICIPANTS=False)
    def test_participant_emails_can_be_switched_off(self):
        self.register()
        self.assertEqual([m.to for m in mail.outbox], [["b@x.com"]])

    def test_a_buyer_who_is_also_the_participant_gets_one_email(self):
        body = reg_body(1)
        body["participants"][0]["email"] = "B@X.com"
        self.register(body)
        self.assertEqual(len(mail.outbox), 1)

    def test_sending_twice_never_duplicates_emails(self):
        self.register()
        order = Order.objects.get()
        send_order_confirmation(order.pk)
        send_order_confirmation(order.pk)
        self.assertEqual(len(mail.outbox), 3)
        self.assertEqual(EmailLog.objects.count(), 3)

    def test_cancelled_orders_send_nothing(self):
        self.register(reg_body(1))
        mail.outbox.clear()
        EmailLog.objects.all().delete()
        Order.objects.update(status="cancelled")
        send_order_confirmation(Order.objects.get().pk)
        self.assertEqual(len(mail.outbox), 0)


class RetryTests(PublicBase):
    def test_failures_are_recorded_then_retried_by_the_sweeper(self):
        with patch("django.core.mail.EmailMultiAlternatives.send", side_effect=Exception("smtp down")):
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.post(reg_body(1)).status_code, 201)
        logs = EmailLog.objects.all()
        self.assertTrue(logs.exists())
        self.assertTrue(all(x.status == "failed" and x.attempts == 1 and "smtp down" in x.error for x in logs))
        self.assertEqual(len(mail.outbox), 0)

        sweep_unsent_emails()  # attempted a moment ago: backoff says wait
        self.assertEqual(len(mail.outbox), 0)

        EmailLog.objects.update(last_attempt_at=timezone.now() - timedelta(minutes=10))
        sweep_unsent_emails()
        self.assertEqual(EmailLog.objects.filter(status="sent").count(), logs.count())
        self.assertEqual(len(mail.outbox), logs.count())

    def test_gives_up_after_the_maximum_attempts(self):
        with patch("django.core.mail.EmailMultiAlternatives.send", side_effect=Exception("bad address")):
            with self.captureOnCommitCallbacks(execute=True):
                self.post(reg_body(1))
        EmailLog.objects.update(attempts=5, last_attempt_at=timezone.now() - timedelta(days=1))
        sweep_unsent_emails()
        self.assertEqual(len(mail.outbox), 0)

    def test_sweeper_queues_confirmations_that_were_never_queued(self):
        self.assertEqual(self.post(reg_body(1)).status_code, 201)  # on-commit hook not run: the broker was "down"
        self.assertEqual(EmailLog.objects.count(), 0)
        sweep_unsent_emails()  # too fresh: still within the grace period
        self.assertEqual(len(mail.outbox), 0)
        Order.objects.update(created_at=timezone.now() - timedelta(minutes=5))
        sweep_unsent_emails()
        self.assertEqual(len(mail.outbox), 2)  # buyer + participant


class QrEndpointTests(PublicBase):
    def test_qr_png(self):
        code = self.post(reg_body(1)).json()["registrations"][0]["ticket_code"]
        r = self.client.get(f"/api/v1/public/registrations/{code.lower()}/qr.png")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "image/png")
        self.assertTrue(r.content.startswith(b"\x89PNG"))
        self.assertIn("immutable", r["Cache-Control"])
        self.assertEqual(self.client.get("/api/v1/public/registrations/ZZZZZZZZZZ/qr.png").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/public/registrations/not-a-code/qr.png").status_code, 404)
        self.assertEqual(Registration.objects.count(), 1)
