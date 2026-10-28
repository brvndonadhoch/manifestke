from core.utils import get_client_ip

from .models import AuditLog


def record(action, *, request=None, actor=None, organization=None, obj=None, changes=None):
    """Append an audit entry. Never put secrets or full PII in `changes`."""
    if actor is None and request is not None and getattr(request.user, "is_authenticated", False):
        actor = request.user
    return AuditLog.objects.create(
        actor=actor,
        organization=organization,
        action=action,
        object_type=obj.__class__.__name__ if obj is not None else "",
        object_id=str(obj.pk) if obj is not None else "",
        changes=changes or {},
        ip=get_client_ip(request) if request is not None else None,
    )
