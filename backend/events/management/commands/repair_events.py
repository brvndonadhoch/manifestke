from django.core.management.base import BaseCommand

from events.models import Event, Form
from events.public import invalidate_public_event
from events.services import ensure_form


class Command(BaseCommand):
    help = "Give every event a form with at least one version, and store slugs in lowercase."

    def handle(self, *args, **options):
        forms = slugs = 0
        for event in Event.objects.all():
            old_slug = event.slug
            lower = old_slug.lower()
            if lower != old_slug:
                if Event.objects.filter(slug=lower).exclude(pk=event.pk).exists():
                    self.stderr.write(f"Skipped slug '{old_slug}': '{lower}' is already taken.")
                else:
                    event.slug = lower
                    event.save(update_fields=["slug"])
                    slugs += 1
            if not Form.objects.filter(event=event, current_version__gt=0).exists():
                ensure_form(event)
                forms += 1
            invalidate_public_event(old_slug, event.slug)
        self.stdout.write(self.style.SUCCESS(f"Created {forms} missing form(s); lowercased {slugs} slug(s)."))
