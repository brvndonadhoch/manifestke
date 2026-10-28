import os
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from events.models import Event
from events.public import invalidate_public_event
from events.services import create_event
from organizations.models import Membership, Organization

ORG_NAME = "Load Test Org"


class Command(BaseCommand):
    help = "Create (or remove) a published event for load testing. Staging only."

    def add_arguments(self, parser):
        parser.add_argument("--capacity", type=int, default=2500)
        parser.add_argument("--yes", action="store_true", help="Confirm you meant to run this.")
        parser.add_argument("--cleanup", metavar="SLUG", help="Delete a load-test event and its registrations.")

    def handle(self, *args, **opts):
        if not (settings.DEBUG or os.environ.get("ALLOW_LOADTEST_SEED") == "true"):
            raise CommandError("Refusing to run. Set ALLOW_LOADTEST_SEED=true, on a staging server only.")
        if not opts["yes"]:
            raise CommandError("Pass --yes to confirm.")

        if opts["cleanup"]:
            event = Event.objects.filter(slug=opts["cleanup"], organization__name=ORG_NAME).first()
            if event is None:
                raise CommandError("No load-test event with that slug.")
            event.orders.all().delete()  # orders protect their form version, so they go first
            invalidate_public_event(event.slug)
            event.delete()
            self.stdout.write(self.style.SUCCESS(f"Deleted {opts['cleanup']}."))
            return

        user, _ = get_user_model().objects.get_or_create(email="loadtest@example.test")
        org, _ = Organization.objects.get_or_create(name=ORG_NAME)
        Membership.objects.get_or_create(user=user, organization=org, defaults={"role": Membership.Role.OWNER})
        start = timezone.now() + timedelta(days=30)
        event = create_event(
            org, user, name=f"Load test {secrets.token_hex(2)}", starts_at=start,
            ends_at=start + timedelta(hours=4), capacity=opts["capacity"], max_tickets_per_order=1,
            status=Event.Status.PUBLISHED,
        )
        self.stdout.write(self.style.SUCCESS(f"Ready. slug={event.slug} capacity={opts['capacity']}"))
