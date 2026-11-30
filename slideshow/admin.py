from django.contrib import admin

from . import playback
from .models import Photo, QueueItem, Visitor


@admin.register(Visitor)
class VisitorAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at", "last_seen_at", "consent_at", "consent_version")
    readonly_fields = [f.name for f in Visitor._meta.fields]  # hashes are never editable

    def has_add_permission(self, request):
        return False


@admin.register(Photo)
class PhotoAdmin(admin.ModelAdmin):
    list_display = ("preview", "visitor", "status", "play_count", "created_at")
    list_filter = ("status",)
    actions = ["approve", "take_down"]

    @admin.display(description="Photo")
    def preview(self, obj):
        return str(obj.id)[:8]

    @admin.action(description="Approve selected (queue for display)")
    def approve(self, request, queryset):
        for photo in queryset.filter(status=Photo.Status.PENDING):
            playback.approve_photo(photo)

    @admin.action(description="Take down selected (deletes file and record)")
    def take_down(self, request, queryset):
        for photo in queryset:
            photo.delete()


admin.site.register(QueueItem)
