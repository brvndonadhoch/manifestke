from django.db.models import Q

from .models import Registration

ORDERINGS = {"created_at", "-created_at", "email", "-email"}


def filtered_registrations(event, params):
    """Registrations of an event filtered by q (name, email, ticket code), status and checked_in.
    `params` is any mapping with those keys (query params or a stored export filter)."""
    qs = Registration.objects.filter(event=event).select_related("order")
    status = params.get("status") or ""
    if status in Registration.Status.values:
        qs = qs.filter(status=status)
    checked_in = params.get("checked_in") or ""
    if checked_in == "yes":
        qs = qs.filter(checked_in_at__isnull=False)
    elif checked_in == "no":
        qs = qs.filter(checked_in_at__isnull=True)
    for term in (params.get("q") or "")[:100].split()[:5]:  # every word must match somewhere
        qs = qs.filter(
            Q(email__icontains=term)
            | Q(ticket_code__icontains=term)
            | Q(order__buyer_email__icontains=term)
            | Q(answers__first_name__icontains=term)
            | Q(answers__last_name__icontains=term)
        )
    ordering = params.get("ordering") or "-created_at"
    return qs.order_by(ordering if ordering in ORDERINGS else "-created_at", "-id")
