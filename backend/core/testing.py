from datetime import timedelta

from django.utils import timezone

from events.services import create_event


def make_event(organization, user=None, **overrides):
    start = timezone.now() + timedelta(days=30)
    fields = {
        "name": "Launch Night",
        "starts_at": start,
        "ends_at": start + timedelta(hours=3),
        "location": "London, UK",
        "capacity": 100,
    }
    fields.update(overrides)
    return create_event(organization, user, **fields)
