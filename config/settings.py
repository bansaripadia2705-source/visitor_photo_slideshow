import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def env_list(name, default=""):
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-key-change-me")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "slideshow",
]

MIDDLEWARE = [
    # Must run before anything that parses the body (CSRF reads request.POST,
    # which would spool a huge multipart upload to disk before our view runs).
    "slideshow.middleware.RequestSizeLimitMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "slideshow.context.site",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        "OPTIONS": {
            "timeout": 20,
            # BEGIN IMMEDIATE: take the write lock up-front and wait for it. The default
            # (deferred) reads first, then fails instantly with "database is locked"
            # when it tries to upgrade to a write while another upload commits.
            "transaction_mode": "IMMEDIATE",
        },
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATIC_ROOT.mkdir(exist_ok=True)
MEDIA_ROOT = BASE_DIR / "media"  # served only through an access-checked view

# Cookies
SECURE_COOKIES = env_bool("DJANGO_SECURE_COOKIES", not DEBUG)
SESSION_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_SECURE = SECURE_COOKIES
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True

# ---- Slideshow app settings -------------------------------------------------
DISPLAY_KEY = os.environ.get("DISPLAY_KEY", "")  # empty => display is disabled
# Address visitors should type, shown on the TV. Set it when the TV opens the page as
# "localhost" but phones reach the server at e.g. http://192.168.1.20:8000
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
SLIDE_SECONDS = env_int("SLIDE_SECONDS", 8)
MY_SLIDE_SECONDS = env_int("MY_SLIDE_SECONDS", 4)  # per-photo time in a visitor's own slide show
MAX_FILE_BYTES = env_int("MAX_FILE_MB", 8) * 1024 * 1024
MAX_REQUEST_BYTES = env_int("MAX_REQUEST_MB", 25) * 1024 * 1024
MAX_FILES_PER_REQUEST = 5
MAX_PIXELS = 40_000_000  # decompression-bomb guard (checked from the header)
OUTPUT_MAX_DIM = 1920
UPLOADS_PER_HOUR = 20
RECOVERY_ATTEMPTS_PER_15_MIN = 10
VISIT_GAP_MINUTES = 120  # inactivity after which the next request starts a new visit
MAX_REPLAY_PHOTOS = 5
RETENTION_DAYS = env_int("RETENTION_DAYS", 30)
MODERATION_REQUIRED = env_bool("MODERATION_REQUIRED", False)
CONSENT_VERSION = "v1"
