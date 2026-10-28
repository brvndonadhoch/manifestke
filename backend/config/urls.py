from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from core.views import healthz, landing, readyz

admin.site.site_header = "Manifest.KE administration"
admin.site.site_title = "Manifest.KE"
admin.site.index_title = "Administration"

urlpatterns = [
    path("", landing),
    path(settings.ADMIN_URL, admin.site.urls),
    path("healthz", healthz),
    path("readyz", readyz),
    path("api/v1/auth/", include("accounts.urls")),
    path("api/v1/organizations/", include("organizations.urls")),
    path("api/v1/", include("events.urls")),
    path("api/v1/public/", include("registrations.public_urls")),
    path("api/v1/", include("registrations.admin_urls")),
]

if settings.DEBUG:
    urlpatterns += [
        path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
        path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
    ]
