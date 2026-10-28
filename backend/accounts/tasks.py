from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail

from .models import User


@shared_task
def send_password_reset_email(user_id, uid, token):
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if user is None:
        return
    link = f"{settings.FRONTEND_URL}/reset-password?uid={uid}&token={token}"
    send_mail(
        "Reset your Manifest.KE password",
        f"Use this link to choose a new password for Manifest.KE:\n\n{link}\n\nIf you did not ask for this, ignore this email.",
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
    )
