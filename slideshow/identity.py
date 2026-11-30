"""Who is this visitor? Cookie token first, recovery code as the cross-device fallback."""
import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError
from django.utils import timezone

from .models import Visitor

# No 0/O/1/I/L so a code read off a phone screen is hard to mistype
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
COOKIE_NAME = "visitor_token"
COOKIE_MAX_AGE = 60 * 60 * 24 * 365


def hash_secret(raw: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), raw.encode(), hashlib.sha256).hexdigest()


def normalize_code(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", raw or "").upper()


def _new_code() -> str:
    c = "".join(secrets.choice(_ALPHABET) for _ in range(8))
    return f"{c[:4]}-{c[4:]}"


def create_visitor(name: str):
    """Returns (visitor, cookie_token, recovery_code). Only hashes are stored."""
    now = timezone.now()
    for _ in range(5):
        token, code = secrets.token_urlsafe(32), _new_code()
        try:
            visitor = Visitor.objects.create(
                name=name,
                token_hash=hash_secret(token),
                recovery_hash=hash_secret(normalize_code(code)),
                consent_at=now,
                consent_version=settings.CONSENT_VERSION,
                last_seen_at=now,
                visit_started_at=now,
            )
            return visitor, token, code
        except IntegrityError:
            continue
    raise RuntimeError("could not generate unique credentials")


def touch(visitor: Visitor) -> None:
    now = timezone.now()
    if now - visitor.last_seen_at > timedelta(minutes=settings.VISIT_GAP_MINUTES):
        visitor.visit_started_at = now  # a new visit begins
    visitor.last_seen_at = now
    visitor.save(update_fields=["last_seen_at", "visit_started_at"])


def identify(token):
    if not token:
        return None
    visitor = Visitor.objects.filter(token_hash=hash_secret(token)).first()
    if visitor:
        touch(visitor)
    return visitor


def recover(name: str, code: str):
    """Name + recovery code -> (visitor, NEW token) or None. Rotating the token
    signs out the old device, which is what you want if a phone was lost."""
    visitor = Visitor.objects.filter(recovery_hash=hash_secret(normalize_code(code))).first()
    if not visitor or visitor.name.casefold() != " ".join(name.split()).casefold():
        return None
    token = secrets.token_urlsafe(32)
    visitor.token_hash = hash_secret(token)
    visitor.save(update_fields=["token_hash"])
    touch(visitor)
    return visitor, token


def new_recovery_code(visitor: Visitor) -> str:
    code = _new_code()
    visitor.recovery_hash = hash_secret(normalize_code(code))
    visitor.save(update_fields=["recovery_hash"])
    return code


def rate_limited(key: str, limit: int, window_seconds: int) -> bool:
    """Counts a hit and says whether `key` is over `limit` in the window.
    Uses Django's cache (per-process locmem by default: fine for one server)."""
    cache.add(key, 0, window_seconds)
    try:
        n = cache.incr(key)
    except ValueError:
        cache.set(key, 1, window_seconds)
        n = 1
    return n > limit
