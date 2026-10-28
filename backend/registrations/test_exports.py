import csv
import os
import tempfile
import unittest
from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from events.schema import default_schema
from registrations.models import ExportJob, Registration
from registrations.tasks import purge_old_exports
from registrations.test_participants_api import ParticipantBase, make_order

try:
    import openpyxl
except ImportError:  # pragma: no cover
    openpyxl = None


class ExportBase(ParticipantBase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = override_settings(EXPORT_LOCAL_DIR=self.tmp.name, AWS_STORAGE_BUCKET_NAME="")
        patcher.enable()
        self.addCleanup(patcher.disable)

    def export(self, user=None, **body):
        return self.as_user(user or self.editor).post(f"{self.base}/exports/", {"format": "csv", **body}, format="json")

    def read_csv(self, job_id):
        url = self.client.get(f"{self.base}/exports/{job_id}/download/").json()["url"]
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("attachment", resp["Content-Disposition"])
        text = b"".join(resp.streaming_content).decode("utf-8-sig")
        return list(csv.reader(text.splitlines()))


class CsvExportTests(ExportBase):
    def test_export_contents(self):
        _, regs = make_order(self.event, ["ada@x.com", "ben@x.com"], first="Ada")
        r = self.export()
        self.assertEqual(r.status_code, 202, r.content)
        job = r.json()
        self.assertEqual((job["status"], job["row_count"], job["available"]), ("done", 2, True))
        rows = self.read_csv(job["id"])
        header = rows[0]
        self.assertEqual(header[:6], ["Ticket code", "Status", "Checked in", "Registered at", "Order", "Buyer email"])
        self.assertIn("First name", header)
        self.assertIn("Buyer: First name", header)
        self.assertEqual(len(rows), 3)
        by_code = {row[0]: dict(zip(header, row)) for row in rows[1:]}
        first = by_code[regs[0].ticket_code]
        self.assertEqual((first["First name"], first["Email"], first["Buyer: First name"]), ("Ada0", "ada@x.com", "Bea"))
        self.assertEqual(first["Status"], "confirmed")

    def test_formula_injection_is_neutralised(self):
        _, regs = make_order(self.event, ["a@x.com"])
        Registration.objects.filter(pk=regs[0].pk).update(answers={"first_name": "=HYPERLINK(\"http://evil\")", "last_name": "P"})
        rows = self.read_csv(self.export().json()["id"])
        cell = dict(zip(rows[0], rows[1]))["First name"]
        self.assertTrue(cell.startswith("'="))

    def test_filters_are_applied(self):
        _, regs = make_order(self.event, ["ada@x.com", "ben@x.com"], first="Ada")
        Registration.objects.filter(pk=regs[1].pk).update(status="cancelled")
        self.assertEqual(self.export(status="cancelled").json()["row_count"], 1)
        job = self.export(q="ada0")
        self.assertEqual(job.json()["row_count"], 1)

    def test_old_form_versions_keep_their_columns(self):
        make_order(self.event, ["a@x.com"])
        schema = default_schema()
        schema["participant"] = [f for f in schema["participant"] if f["key"] != "email"]  # email dropped in v2
        self.event.form.add_version(schema)
        rows = self.read_csv(self.export().json()["id"])
        self.assertIn("Email", rows[0])
        self.assertEqual(dict(zip(rows[0], rows[1]))["Email"], "a@x.com")

    def test_permissions_and_rules(self):
        make_order(self.event, ["a@x.com"])
        self.assertEqual(self.export(self.viewer).status_code, 403)
        self.assertEqual(self.export(self.outsider).status_code, 404)
        self.assertEqual(self.as_user(self.editor).post(f"{self.base}/exports/", {"format": "pdf"}, format="json").status_code, 400)
        job = self.export().json()
        self.assertEqual(self.as_user(self.outsider).get(f"{self.base}/exports/{job['id']}/").status_code, 404)
        self.assertEqual(self.as_user(self.viewer).get(f"{self.base}/exports/{job['id']}/download/").status_code, 403)
        ExportJob.objects.create(event=self.event, format="csv", status="running")
        self.assertEqual(self.export(self.editor).status_code, 409)  # one at a time

    def test_failed_jobs_report_the_error(self):
        make_order(self.event, ["a@x.com"])
        with patch("registrations.exports.write_export", side_effect=RuntimeError("disk full")):
            job = self.export().json()
        self.assertEqual(job["status"], "failed")
        self.assertIn("disk full", job["error"])
        self.assertEqual(self.client.get(f"{self.base}/exports/{job['id']}/download/").status_code, 409)

    def test_worker_unavailable(self):
        with patch("registrations.admin_views.generate_export.delay", side_effect=OSError("no broker")):
            job = self.export().json()
        self.assertEqual(job["status"], "failed")
        self.assertIn("not available", job["error"])

    def test_expired_exports_and_cleanup(self):
        make_order(self.event, ["a@x.com"])
        job = ExportJob.objects.get(pk=self.export().json()["id"])
        path = os.path.join(self.tmp.name, *job.file_key.split("/"))
        self.assertTrue(os.path.exists(path))
        ExportJob.objects.filter(pk=job.pk).update(created_at=timezone.now() - timedelta(days=30))
        purge_old_exports()
        self.assertFalse(os.path.exists(path))
        self.assertEqual(self.client.get(f"{self.base}/exports/{job.pk}/download/").status_code, 410)

    def test_s3_download_uses_a_signed_url(self):
        make_order(self.event, ["a@x.com"])
        job = self.export().json()
        with override_settings(AWS_STORAGE_BUCKET_NAME="bucket"), \
                patch("events.storage.presign_download", return_value="https://signed.example/x") as presign:
            url = self.client.get(f"{self.base}/exports/{job['id']}/download/").json()["url"]
        self.assertEqual(url, "https://signed.example/x")
        self.assertIn("participants-", presign.call_args.args[1])


@unittest.skipUnless(openpyxl, "openpyxl is not installed")
class XlsxExportTests(ExportBase):
    def test_xlsx(self):
        make_order(self.event, ["ada@x.com"], first="Ada")
        job = self.export(format="xlsx").json()
        self.assertEqual((job["status"], job["row_count"]), ("done", 1))
        url = self.client.get(f"{self.base}/exports/{job['id']}/download/").json()["url"]
        data = b"".join(self.client.get(url).streaming_content)
        path = os.path.join(self.tmp.name, "check.xlsx")
        with open(path, "wb") as f:
            f.write(data)
        rows = list(openpyxl.load_workbook(path).active.iter_rows(values_only=True))
        header = rows[0]
        self.assertEqual(header[0], "Ticket code")
        self.assertEqual(dict(zip(header, rows[1]))["First name"], "Ada0")
