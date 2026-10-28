from django.urls import path

from . import public_views as v

urlpatterns = [
    path("events/<slug:slug>/", v.PublicEventView.as_view()),
    path("events/<slug:slug>/register/", v.RegisterView.as_view()),
    path("events/<slug:slug>/upload-url/", v.UploadUrlView.as_view()),
    path("registrations/<str:code>/qr.png", v.QrView.as_view()),
    path("registrations/<str:code>/", v.RegistrationLookupView.as_view()),
]
