import re
import uuid

from .logging import request_id_var

_VALID = re.compile(r"[A-Za-z0-9._-]{8,64}")


class RequestIdMiddleware:
    """Tags every request (and its log lines) with an id: nginx's $request_id, or a fresh one.
    The id is returned in the X-Request-ID response header so a user's report can be traced."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        rid = request.headers.get("X-Request-ID", "")
        if not _VALID.fullmatch(rid):
            rid = uuid.uuid4().hex
        token = request_id_var.set(rid)
        try:
            response = self.get_response(request)
        finally:
            request_id_var.reset(token)
        response["X-Request-ID"] = rid
        return response
