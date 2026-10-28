import os
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from events.models import Event
from registrations.test_participants_api import make_order


def run(*args):
    out = StringIO()
    call_command(*args, stdout=out)
    return out.getvalue()


class LoadTestCommandTests(TestCase):
    def test_seed_is_guarded(self):
        with patch.dict(os.environ, {"ALLOW_LOADTEST_SEED": ""}):
            with self.assertRaises(CommandError):
                call_command("seed_loadtest", "--yes")
        with patch.dict(os.environ, {"ALLOW_LOADTEST_SEED": "true"}):
            with self.assertRaises(CommandError):
                call_command("seed_loadtest")  # no --yes

    def test_seed_verify_and_cleanup(self):
        with patch.dict(os.environ, {"ALLOW_LOADTEST_SEED": "true"}):
            out = run("seed_loadtest", "--yes", "--capacity", "50")
            slug = out.split("slug=")[1].split()[0]
            event = Event.objects.get(slug=slug)
            self.assertEqual((event.status, event.capacity, event.max_tickets_per_order), ("published", 50, 1))
            self.assertEqual(event.form.current_version, 1)

            make_order(event, ["a@x.com", "b@x.com"])
            self.assertIn("Consistent", run("verify_loadtest", slug))

            Event.objects.filter(pk=event.pk).update(registered_count=3)
            with self.assertRaises(CommandError) as ctx:
                call_command("verify_loadtest", slug, stdout=StringIO())
            self.assertIn("does not match", str(ctx.exception))

            run("seed_loadtest", "--yes", "--cleanup", slug)
            self.assertFalse(Event.objects.filter(slug=slug).exists())
