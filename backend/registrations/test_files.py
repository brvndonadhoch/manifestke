from unittest.mock import patch

from django.test import override_settings

from audit.models import AuditLog
from events.schema import default_schema
from registrations.models import Order, Registration
from registrations.test_participants_api import ParticipantBase


@override_settings(AWS_STORAGE_BUCKET_NAME="bucket")
class DownloadUploadedFileTests(ParticipantBase):
    def setUp(self):
        super().setUp()
        schema = default_schema()
        schema["participant"].append({"key": "cv", "type": "file", "label": "CV"})
        schema["buyer"].append({"key": "id_doc", "type": "file", "label": "ID document"})
        self.event.form.add_version(schema)
        fv = self.event.form.versions.get(version=2)
        pk = self.event.pk
        order = Order.objects.create(
            event=self.event, form_version=fv, buyer_email="b@x.com", idempotency_key="k" * 12,
            buyer_answers={"id_doc": f"uploads/{pk}/b/id.pdf"},
        )
        self.reg = Registration.objects.create(
            order=order, event=self.event, form_version=fv, email="a@x.com",
            answers={"first_name": "A", "cv": f"uploads/{pk}/a/my cv.pdf"},
        )
        self.url = f"{self.base}/participants/{self.reg.pk}/file/"

    def test_editor_gets_a_signed_link_and_the_download_is_audited(self):
        with patch("events.storage.presign_download", return_value="https://signed.example/f") as presign:
            r = self.as_user(self.editor).get(self.url + "?field=cv")
        self.assertEqual((r.status_code, r.json()), (200, {"url": "https://signed.example/f"}))
        key, filename = presign.call_args.args[:2]
        self.assertEqual((key, filename), (f"uploads/{self.event.pk}/a/my cv.pdf", "my_cv.pdf"))
        self.assertEqual(AuditLog.objects.get(action="registration.download_file").changes, {"field": "cv"})

    def test_buyer_files(self):
        with patch("events.storage.presign_download", return_value="https://signed.example/b"):
            r = self.as_user(self.owner).get(self.url + "?section=buyer&field=id_doc")
        self.assertEqual(r.status_code, 200)

    def test_rules(self):
        self.assertEqual(self.as_user(self.viewer).get(self.url + "?field=cv").status_code, 403)
        self.assertEqual(self.as_user(self.outsider).get(self.url + "?field=cv").status_code, 404)
        c = self.as_user(self.editor)
        self.assertEqual(c.get(self.url + "?field=first_name").status_code, 404)  # not a file field
        self.assertEqual(c.get(self.url + "?field=nope").status_code, 404)
        self.assertEqual(c.get(self.url + "?section=admin&field=cv").status_code, 400)

    def test_never_signs_a_key_from_another_event(self):
        Registration.objects.filter(pk=self.reg.pk).update(answers={"cv": f"uploads/{self.event.pk + 1}/a/x.pdf"})
        self.assertEqual(self.as_user(self.editor).get(self.url + "?field=cv").status_code, 404)

    @override_settings(AWS_STORAGE_BUCKET_NAME="")
    def test_storage_not_configured(self):
        self.assertEqual(self.as_user(self.editor).get(self.url + "?field=cv").status_code, 503)
