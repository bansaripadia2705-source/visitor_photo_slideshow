from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import Photo, QueueItem, Visitor


def delete_visitor(visitor: Visitor) -> None:
    """'Forget me': photos (and their files via the post_delete signal) and the visitor."""
    for photo in visitor.photos.all():
        photo.delete()
    visitor.delete()


def purge_expired(now=None) -> dict:
    now = now or timezone.now()
    cutoff = now - timedelta(days=settings.RETENTION_DAYS)
    photos = 0
    for photo in Photo.objects.filter(created_at__lt=cutoff):
        photo.delete()
        photos += 1
    visitors, _ = Visitor.objects.filter(photos__isnull=True, last_seen_at__lt=cutoff).delete()
    items, _ = QueueItem.objects.filter(claimed_at__lt=now - timedelta(days=1)).delete()
    return {"photos": photos, "visitors": visitors, "queue_items": items}
