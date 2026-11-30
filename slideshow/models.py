import uuid

from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver


class Visitor(models.Model):
    """One person. Identified by a secret cookie token (stored only as a hash)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=50)
    token_hash = models.CharField(max_length=64, unique=True)
    recovery_hash = models.CharField(max_length=64, unique=True)
    consent_at = models.DateTimeField()
    consent_version = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField()
    visit_started_at = models.DateTimeField()
    # Which visit we already queued "previous photos" for (makes replay once-per-visit).
    replayed_visit_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name


class Photo(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for approval"
        APPROVED = "approved", "Approved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    visitor = models.ForeignKey(Visitor, on_delete=models.CASCADE, related_name="photos")
    image = models.FileField(upload_to="photos/%Y/%m/")
    sha256 = models.CharField(max_length=64)
    size_bytes = models.PositiveIntegerField()
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.APPROVED)
    created_at = models.DateTimeField(auto_now_add=True)
    last_shown_at = models.DateTimeField(null=True, blank=True)
    play_count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            # Same visitor + same processed bytes = same photo (double-click safe)
            models.UniqueConstraint(fields=["visitor", "sha256"], name="uniq_visitor_photo"),
        ]
        indexes = [models.Index(fields=["status", "last_shown_at"])]

    def __str__(self):
        return f"{self.visitor.name}: {self.id}"


class QueueItem(models.Model):
    """A slot waiting to be played. Claimed exactly once via compare-and-set."""

    class Kind(models.TextChoices):
        NEW = "new", "Just uploaded"
        REPLAY = "replay", "From a previous visit"

    photo = models.ForeignKey(Photo, on_delete=models.CASCADE, related_name="queue_items")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    priority = models.PositiveSmallIntegerField()  # 0 = new, 1 = replay
    created_at = models.DateTimeField(auto_now_add=True)
    claimed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["claimed_at", "priority", "id"])]


@receiver(post_delete, sender=Photo)
def delete_photo_file(sender, instance, **kwargs):
    """Whenever a Photo row goes (own delete, admin, purge, cascade) its file goes too."""
    if instance.image and instance.image.name:
        instance.image.delete(save=False)
