import hashlib

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.db import transaction
from django.utils.decorators import method_decorator
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record
from organizations.models import Membership, Organization

from . import otp
from .models import User
from .serializers import (
    LoginSerializer,
    OtpCodeSerializer,
    OtpDisableSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UserSerializer,
    _check_password,
)
from .tasks import send_password_reset_email
from rest_framework import serializers as drf_serializers


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """GET to receive the csrftoken cookie; the SPA echoes it in X-CSRFToken."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)


class _PublicAuthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth"


@method_decorator(csrf_protect, name="dispatch")
class RegisterView(_PublicAuthView):
    def post(self, request):
        s = RegisterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        with transaction.atomic():
            user = User.objects.create_user(d["email"], d["password"], full_name=d.get("full_name", ""))
            org = Organization.objects.create(name=d["organization_name"])
            Membership.objects.create(user=user, organization=org, role=Membership.Role.OWNER)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        record("auth.register", request=request, actor=user, organization=org)
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


LOGIN_FAIL_LIMIT = 5
LOGIN_FAIL_WINDOW = 15 * 60  # seconds


def _fail_key(email):
    return "login-fail:" + hashlib.sha256(email.encode()).hexdigest()[:32]


def _count_failure(key):
    cache.add(key, 0, LOGIN_FAIL_WINDOW)
    try:
        cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.set(key, 1, LOGIN_FAIL_WINDOW)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(_PublicAuthView):
    def post(self, request):
        s = LoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        email = d["email"].strip().lower()
        fail_key = _fail_key(email)
        # Per-account lockout on top of the per-IP throttle: slows password guessing from many addresses.
        if cache.get(fail_key, 0) >= LOGIN_FAIL_LIMIT:
            return Response({"detail": "Too many failed attempts. Try again in 15 minutes."},
                            status=status.HTTP_429_TOO_MANY_REQUESTS)
        user = authenticate(request, email=email, password=d["password"])
        if user is None:
            _count_failure(fail_key)
            record("auth.login_failed", request=request)  # no email in the log: it may be someone else's address
            return Response({"detail": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)
        if user.otp_enabled:
            code = d.get("otp", "")
            if not code:
                return Response(
                    {"detail": "A verification code is required.", "otp_required": True},
                    status=status.HTTP_401_UNAUTHORIZED,
                )
            if not otp.verify_totp(user.otp_secret, code, user_id=user.pk):
                _count_failure(fail_key)
                record("auth.otp_failed", request=request, actor=user)
                return Response(
                    {"detail": "Invalid verification code.", "otp_required": True},
                    status=status.HTTP_401_UNAUTHORIZED,
                )
        cache.delete(fail_key)
        login(request, user)
        record("auth.login", request=request, actor=user)
        return Response(UserSerializer(user).data)


class LogoutView(APIView):
    def post(self, request):
        record("auth.logout", request=request, actor=request.user)
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        s = UserSerializer(request.user, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


@method_decorator(csrf_protect, name="dispatch")
class PasswordResetRequestView(_PublicAuthView):
    def post(self, request):
        s = PasswordResetRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = User.objects.filter(email=s.validated_data["email"].strip().lower(), is_active=True).first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            send_password_reset_email.delay(user.pk, uid, token)
            record("auth.password_reset_requested", request=request, actor=user)
        # Same response whether or not the account exists (no account enumeration).
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(csrf_protect, name="dispatch")
class PasswordResetConfirmView(_PublicAuthView):
    def post(self, request):
        s = PasswordResetConfirmSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(d["uid"])), is_active=True)
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            user = None
        if user is None or not default_token_generator.check_token(user, d["token"]):
            return Response({"detail": "Invalid or expired link."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            _check_password(d["password"], user=user)
        except drf_serializers.ValidationError as exc:
            return Response({"password": exc.detail}, status=status.HTTP_400_BAD_REQUEST)
        user.set_password(d["password"])
        user.save(update_fields=["password"])
        record("auth.password_reset_done", request=request, actor=user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TwoFactorSetupView(APIView):
    """Start enrolment: returns a secret and otpauth URI. 2FA is not active until confirmed."""

    def post(self, request):
        user = request.user
        if user.otp_enabled:
            return Response({"detail": "Two-factor authentication is already enabled."}, status=400)
        user.otp_secret = otp.new_secret()
        user.save(update_fields=["otp_secret"])
        return Response({"secret": user.otp_secret, "otp_uri": otp.provisioning_uri(user)})


class TwoFactorEnableView(APIView):
    throttle_scope = "auth"

    def post(self, request):
        s = OtpCodeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = request.user
        if not otp.verify_totp(user.otp_secret, s.validated_data["code"]):
            return Response({"detail": "Invalid verification code."}, status=status.HTTP_400_BAD_REQUEST)
        user.otp_enabled = True
        user.save(update_fields=["otp_enabled"])
        record("auth.2fa_enabled", request=request, actor=user)
        return Response(UserSerializer(user).data)


class TwoFactorDisableView(APIView):
    throttle_scope = "auth"

    def post(self, request):
        s = OtpDisableSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(s.validated_data["password"]) or not otp.verify_totp(
            user.otp_secret, s.validated_data["code"], user_id=user.pk
        ):
            return Response({"detail": "Invalid password or code."}, status=status.HTTP_400_BAD_REQUEST)
        user.otp_enabled = False
        user.otp_secret = ""
        user.save(update_fields=["otp_enabled", "otp_secret"])
        record("auth.2fa_disabled", request=request, actor=user)
        return Response(UserSerializer(user).data)
