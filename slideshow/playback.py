"""The playlist: what the display shows next."""
from django.conf import settings
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from .images import ProcessedImage
from .models import Photo, QueueItem, Visitor


class DuplicatePhoto(Exception):
    pass


_PRIORITY = {QueueItem.Kind.NEW: 0, QueueItem.Kind.REPLAY: 1}


def _queue(photo, kind):
    return QueueItem.objects.create(photo=photo, kind=kind, priority=_PRIORITY[kind])


@transaction.atomic
def add_photo(visitor: Visitor, processed: ProcessedImage) -> Photo:
    if Photo.objects.filter(visitor=visitor, sha256=processed.sha256).exists():
        raise DuplicatePhoto()
    status = Photo.Status.PENDING if settings.MODERATION_REQUIRED else Photo.Status.APPROVED
    photo = Photo(
        visitor=visitor,
        sha256=processed.sha256,
        size_bytes=len(processed.data),
        width=processed.width,
        height=processed.height,
        status=status,
    )
    from django.core.files.base import ContentFile

    photo.image.save(f"{photo.id}.jpg", ContentFile(processed.data), save=False)
    photo.save()
    if status == Photo.Status.APPROVED:
        enqueue(photo)
    return photo


def approve_photo(photo: Photo) -> None:
    with transaction.atomic():
        updated = Photo.objects.filter(pk=photo.pk, status=Photo.Status.PENDING).update(
            status=Photo.Status.APPROVED
        )
        if updated:
            photo.refresh_from_db()
            enqueue(photo)


def enqueue(photo: Photo) -> None:
    """New photo goes first; a returning visitor's older photos follow it."""
    _queue(photo, QueueItem.Kind.NEW)
    _enqueue_replays(photo.visitor, exclude=photo)


def _enqueue_replays(visitor: Visitor, exclude: Photo) -> int:
    """At most once per visit. The conditional UPDATE is the lock: if two uploads
    race, only one of them sees `updated == 1` and queues the replays."""
    won = (
        Visitor.objects.filter(pk=visitor.pk)
        .filter(Q(replayed_visit_at__isnull=True) | Q(replayed_visit_at__lt=F("visit_started_at")))
        .update(replayed_visit_at=F("visit_started_at"))
    )
    if not won:
        return 0
    fresh = Visitor.objects.get(pk=visitor.pk)
    previous = list(
        Photo.objects.filter(
            visitor=fresh,
            status=Photo.Status.APPROVED,
            created_at__lt=fresh.visit_started_at,  # earlier visits only
        )
        .exclude(pk=exclude.pk)
        .order_by("-created_at")[: settings.MAX_REPLAY_PHOTOS]
    )
    for photo in reversed(previous):  # play oldest-of-the-batch first
        _queue(photo, QueueItem.Kind.REPLAY)
    return len(previous)


def _try_claim(item_id: int) -> bool:
    """Compare-and-set: succeeds for exactly one caller, even under concurrency."""
    return (
        QueueItem.objects.filter(pk=item_id, claimed_at__isnull=True).update(claimed_at=timezone.now())
        == 1
    )


def _mark_shown(photo: Photo) -> None:
    Photo.objects.filter(pk=photo.pk).update(last_shown_at=timezone.now(), play_count=F("play_count") + 1)


def claim_next():
    """Returns (photo, kind) where kind is 'new' | 'replay' | 'gallery', or None."""
    for _ in range(10):
        item = (
            QueueItem.objects.filter(claimed_at__isnull=True, photo__status=Photo.Status.APPROVED)
            .select_related("photo__visitor")
            .order_by("priority", "id")
            .first()
        )
        if item is None:
            break
        if _try_claim(item.pk):
            _mark_shown(item.photo)
            return item.photo, item.kind
    # Nothing queued: keep the screen alive by cycling the whole gallery,
    # least-recently-shown first.
    photo = (
        Photo.objects.filter(status=Photo.Status.APPROVED)
        .select_related("visitor")
        .order_by(F("last_shown_at").asc(nulls_first=True), "created_at")
        .first()
    )
    if photo is None:
        return None
    _mark_shown(photo)
    return photo, "gallery"


def pending_count() -> int:
    return QueueItem.objects.filter(claimed_at__isnull=True, photo__status=Photo.Status.APPROVED).count()
