from rest_framework.permissions import SAFE_METHODS, BasePermission

from organizations.services import has_role


class OrgObjectPermission(BasePermission):
    """Object-level role check. The object must implement get_organization().

    Read: viewer or above. Write: editor or above. Delete: owner.
    Pair it with querysets scoped via Event.objects.for_user(...) so other
    organizations' objects are never visible (404, not 403).
    """

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            needed = "viewer"
        elif request.method == "DELETE":
            needed = "owner"
        else:
            needed = "editor"
        return has_role(request.user, obj.get_organization().pk, needed)
