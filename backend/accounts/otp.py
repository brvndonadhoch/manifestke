import pyotp
from django.core.cache import cache

ISSUER = "Manifest.KE"


def new_secret():
    return pyotp.random_base32()


def verify_totp(secret, code, user_id=None):
    """True for a currently valid code. With `user_id`, each code is accepted once (a shoulder-surfed or
    intercepted code cannot be replayed within its roughly 90-second validity window)."""
    if not secret or not code:
        return False
    code = str(code).strip()
    if not pyotp.TOTP(secret).verify(code, valid_window=1):
        return False
    if user_id is not None and not cache.add(f"otp-used:{user_id}:{code}", 1, 120):
        return False
    return True


def provisioning_uri(user):
    return pyotp.TOTP(user.otp_secret).provisioning_uri(name=user.email, issuer_name=ISSUER)
