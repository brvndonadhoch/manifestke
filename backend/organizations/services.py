from .models import Membership

ROLE_RANK = {"viewer": 1, "editor": 2, "owner": 3}


def roles_at_least(minimum):
    return [role for role, rank in ROLE_RANK.items() if rank >= ROLE_RANK[minimum]]


def org_ids_for_user(user, minimum="viewer"):
    """Queryset of organization ids where the user holds at least `minimum` role."""
    if not getattr(user, "is_authenticated", False):
        return Membership.objects.none().values_list("organization_id", flat=True)
    return Membership.objects.filter(user=user, role__in=roles_at_least(minimum)).values_list(
        "organization_id", flat=True
    )


def has_role(user, organization_id, minimum="viewer"):
    return org_ids_for_user(user, minimum).filter(organization_id=organization_id).exists()
