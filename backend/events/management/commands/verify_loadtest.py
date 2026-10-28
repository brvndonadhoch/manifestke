from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count

from events.models import Event
from registrations.models import EmailLog, Registration


class Command(BaseCommand):
    help = "After a load test, check the event's numbers are consistent (no overselling, no duplicates)."

    def add_arguments(self, parser):
        parser.add_argument("slug")

    def handle(self, *args, slug, **opts):
        event = Event.objects.filter(slug=slug).first()
        if event is None:
            raise CommandError("No such event.")
        confirmed = Registration.objects.filter(event=event, status=Registration.Status.CONFIRMED)
        n = confirmed.count()
        duplicates = (confirmed.exclude(email="").values("email").annotate(c=Count("id")).filter(c__gt=1).count())
        codes = confirmed.values("ticket_code").annotate(c=Count("id")).filter(c__gt=1).count()
        emails = dict(EmailLog.objects.filter(order__event=event).values_list("status").annotate(c=Count("id")))

        self.stdout.write(f"capacity           {event.capacity}")
        self.stdout.write(f"registered_count   {event.registered_count}")
        self.stdout.write(f"confirmed tickets  {n}")
        self.stdout.write(f"orders             {event.orders.count()}")
        self.stdout.write(f"duplicate emails   {duplicates}")
        self.stdout.write(f"duplicate codes    {codes}")
        self.stdout.write(f"email logs         {emails or 'none'}")

        problems = []
        if event.registered_count != n:
            problems.append(f"registered_count ({event.registered_count}) does not match confirmed tickets ({n})")
        if event.capacity is not None and n > event.capacity:
            problems.append(f"OVERSOLD: {n} tickets for capacity {event.capacity}")
        if duplicates:
            problems.append(f"{duplicates} duplicate participant emails")
        if codes:
            problems.append(f"{codes} duplicate ticket codes")
        if problems:
            raise CommandError("; ".join(problems))
        self.stdout.write(self.style.SUCCESS("Consistent: no overselling, no duplicates."))
