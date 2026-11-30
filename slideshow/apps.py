from django.apps import AppConfig
from django.db.backends.signals import connection_created


def _sqlite_pragmas(sender, connection, **kwargs):
    # WAL lets readers (the TV polling) and writers (uploads) work at the same time.
    if connection.vendor == "sqlite":
        cur = connection.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA busy_timeout=20000;")


class SlideshowConfig(AppConfig):
    name = "slideshow"

    def ready(self):
        connection_created.connect(_sqlite_pragmas)
