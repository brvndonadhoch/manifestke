from rest_framework.throttling import SimpleRateThrottle

from .utils import get_client_ip


class ClientIPRateThrottle(SimpleRateThrottle):
    """Per client IP, using the real visitor address (CF-Connecting-IP) rather than Cloudflare's."""

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": get_client_ip(request) or "unknown"}


class PublicReadThrottle(ClientIPRateThrottle):
    scope = "public_read"


class RegisterThrottle(ClientIPRateThrottle):
    scope = "register"


class PublicUploadThrottle(ClientIPRateThrottle):
    scope = "public_upload"
