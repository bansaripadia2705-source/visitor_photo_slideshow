"""Upload validation + sanitising. Never trust the filename, extension or
Content-Type the browser sends: we decode the bytes with Pillow and re-encode."""
import hashlib
from dataclasses import dataclass
from io import BytesIO

from django.conf import settings
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


class ImageRejected(Exception):
    """Raised with a message that is safe to show to the visitor."""


@dataclass
class ProcessedImage:
    data: bytes
    sha256: str
    width: int
    height: int


def process_upload(uploaded) -> ProcessedImage:
    max_mb = settings.MAX_FILE_BYTES // (1024 * 1024)
    if uploaded.size > settings.MAX_FILE_BYTES:
        raise ImageRejected(f"is larger than {max_mb} MB")
    if uploaded.size == 0:
        raise ImageRejected("is empty")

    # 1. Header only: real format + dimensions (no pixel decoding yet)
    try:
        uploaded.seek(0)
        img = Image.open(uploaded)
        fmt, (w, h) = img.format, img.size
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ImageRejected("is not a readable image")
    if fmt not in ALLOWED_FORMATS:
        raise ImageRejected("is not a JPEG, PNG or WebP image")
    if w * h > settings.MAX_PIXELS:
        raise ImageRejected("has too many pixels (max about 40 megapixels)")

    # 2. Full decode (catches truncated/corrupt files), fix rotation, flatten, shrink
    try:
        img.load()
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            flat = Image.new("RGB", rgba.size, (255, 255, 255))
            flat.paste(rgba, mask=rgba.split()[3])
            img = flat
        else:
            img = img.convert("RGB")
        img.thumbnail((settings.OUTPUT_MAX_DIM, settings.OUTPUT_MAX_DIM), Image.LANCZOS)
        out = BytesIO()
        # No exif= argument: GPS location, camera serial etc. are dropped.
        img.save(out, "JPEG", quality=85, optimize=True)
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ImageRejected("is corrupt or incomplete")

    data = out.getvalue()
    return ProcessedImage(data, hashlib.sha256(data).hexdigest(), img.width, img.height)
