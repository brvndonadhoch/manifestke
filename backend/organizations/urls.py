from django.urls import path

from .views import MyOrganizationsView

urlpatterns = [path("", MyOrganizationsView.as_view())]
