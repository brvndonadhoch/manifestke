import csv
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from events.models import FormVersion

from .export_format import build_columns, format_answer, safe_cell
from .models import ExportJob
from .participants import filtered_registrations

BASE_HEADERS = ["Ticket code", "Status", "Checked in", "Registered at", "Order", "Buyer email"]


def _local(dt, tz):
    return dt.astimezone(tz).replace(tzinfo=None, microsecond=0) if dt else None


def write_export(job, path):
    """Write the job's file to `path` and return the number of rows. Streams in chunks, so memory stays flat."""
    event = job.event
    tz = ZoneInfo(event.timezone)
    qs = filtered_registrations(event, {**job.filters, "ordering": "created_at"})

    version_ids = list(qs.order_by().values_list("form_version_id", flat=True).distinct())
    versions = list(FormVersion.objects.filter(pk__in=version_ids).order_by("-pk"))  # newest first
    pcols = build_columns([v.schema["participant"] for v in versions])
    bcols = build_columns([v.schema["buyer"] for v in versions])
    header = BASE_HEADERS + [c["label"] for c in pcols] + [f"Buyer: {c['label']}" for c in bcols]
    xlsx = job.format == ExportJob.Format.XLSX

    def rows():
        for r in qs.iterator(chunk_size=500):
            created = _local(r.created_at, tz)
            checked = _local(r.checked_in_at, tz)
            fmt = (lambda d: d) if xlsx else (lambda d: d.strftime("%Y-%m-%d %H:%M") if d else "")
            yield (
                [r.ticket_code, r.status, fmt(checked) if checked else "", fmt(created), r.order_id, r.order.buyer_email]
                + [format_answer(c, r.answers.get(c["key"])) for c in pcols]
                + [format_answer(c, r.order.buyer_answers.get(c["key"])) for c in bcols]
            )

    count = 0
    if xlsx:
        from openpyxl import Workbook

        wb = Workbook(write_only=True)
        ws = wb.create_sheet("Participants")
        ws.append([safe_cell(h) for h in header])
        for row in rows():
            ws.append([safe_cell(c) for c in row])
            count += 1
        wb.save(path)
    else:
        with open(path, "w", encoding="utf-8-sig", newline="") as f:  # BOM so Excel reads accents correctly
            writer = csv.writer(f)
            writer.writerow([safe_cell(h) for h in header])
            for row in rows():
                writer.writerow([safe_cell(c) for c in row])
                count += 1
    return count


def local_path(key):
    return os.path.join(settings.EXPORT_LOCAL_DIR, *key.split("/"))


def export_filename(job):
    stamp = datetime.now(ZoneInfo(job.event.timezone)).strftime("%Y%m%d-%H%M")
    return f"participants-{job.event.slug}-{stamp}.{job.format}"
