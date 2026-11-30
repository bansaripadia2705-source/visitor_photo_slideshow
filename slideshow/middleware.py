from django.conf import settings
from django.http import HttpResponse


class RequestSizeLimitMiddleware:
    """Reject oversized request bodies from the Content-Length header, before
    Django (or CSRF) reads a single byte of the body."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method in ("POST", "PUT", "PATCH"):
            try:
                length = int(request.META.get("CONTENT_LENGTH") or 0)
            except ValueError:
                length = 0
            if length > settings.MAX_REQUEST_BYTES:
                limit_mb = settings.MAX_REQUEST_BYTES // (1024 * 1024)
                return HttpResponse(
                    f"Upload too large. Send at most {limit_mb} MB at a time.",
                    status=413,
                    content_type="text/plain",
                )
        return self.get_response(request)
