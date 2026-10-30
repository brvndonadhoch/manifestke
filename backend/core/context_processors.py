from django.db.models import Count, Q
from django.urls import reverse


def admin_overview(request):
    """Platform-wide counts for the Django admin dashboard. Computed only on that one page, and only for staff."""
    user = getattr(request, "user", None)
    if not (user and user.is_active and user.is_staff) or request.path != reverse("admin:index"):
        return {}
    from events.models import Event
    from registrations.models import Order, Registration

    events = Event.objects.aggregate(
        total=Count("id"),
        published=Count("id", filter=Q(status=Event.Status.PUBLISHED)),
        draft=Count("id", filter=Q(status=Event.Status.DRAFT)),
    )
    return {"mk_stats": {
        "events": events["total"], "published": events["published"], "draft": events["draft"],
        "registrations": Registration.objects.filter(status=Registration.Status.CONFIRMED).count(),
        "orders": Order.objects.filter(status=Order.Status.CONFIRMED).count(),
    }}
