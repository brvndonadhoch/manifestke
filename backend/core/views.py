from django.core.cache import cache
from django.db import connection
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render


def healthz(request):
    """Liveness: the process is up and can reach its database."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return JsonResponse({"status": "error"}, status=503)
    return JsonResponse({"status": "ok"})


def readyz(request):
    """Readiness: database and cache both work. Not exposed publicly (nginx restricts it to private addresses)."""
    checks = {}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
    try:
        cache.set("readyz", "1", 5)
        checks["cache"] = "ok" if cache.get("readyz") == "1" else "error"
    except Exception:
        checks["cache"] = "error"
    healthy = all(v == "ok" for v in checks.values())
    return JsonResponse({"status": "ok" if healthy else "error", **checks}, status=200 if healthy else 503)


def landing(request):
    """Shown when someone opens the API server directly. In production nginx serves the web app at / instead."""
    return render(request, "landing.html", {"debug": settings.DEBUG, "admin_url": settings.ADMIN_URL})
