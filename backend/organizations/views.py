from rest_framework.generics import ListAPIView

from .models import Membership
from .serializers import MembershipSerializer


class MyOrganizationsView(ListAPIView):
    """Organizations the current user belongs to, with their role."""

    serializer_class = MembershipSerializer
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Membership.objects.none()
        return (
            Membership.objects.filter(user=self.request.user)
            .select_related("organization")
            .order_by("organization__name")
        )
