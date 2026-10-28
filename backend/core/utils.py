def get_client_ip(request):
    """Client IP. CF-Connecting-IP is only trustworthy because the origin accepts
    traffic from Cloudflare IP ranges only (enforced by the EC2 security group)."""
    return request.META.get("HTTP_CF_CONNECTING_IP") or request.META.get("REMOTE_ADDR") or None
