import json
import logging
import urllib.parse
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)
VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def is_required():
    """Skipped only in DEBUG/tests with no secret configured; production always enforces."""
    return bool(settings.TURNSTILE_SECRET_KEY) or not (settings.DEBUG or settings.TESTING)


def _post(token, ip):
    fields = {"secret": settings.TURNSTILE_SECRET_KEY, "response": token}
    if ip:
        fields["remoteip"] = ip
    req = urllib.request.Request(VERIFY_URL, data=urllib.parse.urlencode(fields).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=5) as resp:  # noqa: S310 (fixed https URL)
        return json.loads(resp.read().decode())


def verify(token, ip=None):
    """True if the visitor passed the challenge. Fails closed on misconfiguration or network errors."""
    if not is_required():
        return True
    if not settings.TURNSTILE_SECRET_KEY:
        logger.error("TURNSTILE_SECRET_KEY is not set; rejecting registration.")
        return False
    if not isinstance(token, str) or not token or len(token) > 2048:
        return False
    try:
        return bool(_post(token, ip).get("success"))
    except Exception:
        logger.warning("Turnstile verification failed", exc_info=True)
        return False
