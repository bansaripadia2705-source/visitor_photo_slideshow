from django.conf import settings


def site(request):
    return {
        "RETENTION_DAYS": settings.RETENTION_DAYS,
        "SLIDE_SECONDS": settings.SLIDE_SECONDS,
        "MAX_FILE_MB": settings.MAX_FILE_BYTES // (1024 * 1024),
        "MAX_FILES": settings.MAX_FILES_PER_REQUEST,
        "MODERATION_REQUIRED": settings.MODERATION_REQUIRED,
    }
