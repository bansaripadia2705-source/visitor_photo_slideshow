from django.core.management.base import BaseCommand

from slideshow.retention import purge_expired


class Command(BaseCommand):
    help = "Delete photos older than RETENTION_DAYS, idle visitors with no photos, and old queue rows."

    def handle(self, *args, **options):
        result = purge_expired()
        self.stdout.write(self.style.SUCCESS(f"Purged: {result}"))
