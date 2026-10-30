from django.urls import path

from . import admin_views as v

E = "events/<int:event_id>/"
urlpatterns = [
    path("overview/", v.OverviewView.as_view()),
    path(f"{E}participants/", v.ParticipantListView.as_view()),
    path(f"{E}participants/<int:pk>/", v.ParticipantDetailView.as_view()),
    path(f"{E}participants/<int:pk>/cancel/", v.ParticipantCancelView.as_view()),
    path(f"{E}participants/<int:pk>/check-in/", v.ParticipantCheckInView.as_view()),
    path(f"{E}participants/<int:pk>/resend/", v.ParticipantResendView.as_view()),
    path(f"{E}participants/<int:pk>/file/", v.ParticipantFileView.as_view()),
    path(f"{E}dashboard/", v.DashboardView.as_view()),
    path(f"{E}exports/", v.ExportListCreateView.as_view()),
    path(f"{E}exports/<int:pk>/", v.ExportDetailView.as_view()),
    path(f"{E}exports/<int:pk>/download/", v.ExportDownloadView.as_view()),
    path(f"{E}exports/<int:pk>/file/", v.ExportFileView.as_view()),
    path("organizations/<int:org_id>/privacy/export/", v.PrivacyExportView.as_view()),
    path("organizations/<int:org_id>/privacy/erase/", v.PrivacyEraseView.as_view()),
]
