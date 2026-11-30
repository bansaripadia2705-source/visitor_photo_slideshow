import shutil
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from slideshow.models import Visitor

_MEDIA = tempfile.mkdtemp(prefix="slideshow-test-media-")


def img_file(name="p.jpg", fmt="JPEG", size=(64, 48), color=(200, 30, 30), mode="RGB", exif=None):
    buf = BytesIO()
    im = Image.new(mode, size, color)
    kwargs = {"exif": exif} if exif is not None else {}
    im.save(buf, fmt, **kwargs)
    return SimpleUploadedFile(name, buf.getvalue(), content_type=f"image/{fmt.lower()}")


def unique_img(i, name=None):
    """Visually different images so their processed bytes (and hashes) differ."""
    return img_file(name or f"p{i}.jpg", size=(40 + i, 30), color=((i * 37) % 255, (i * 91) % 255, 120))


@override_settings(MEDIA_ROOT=_MEDIA, DISPLAY_KEY="test-key", MODERATION_REQUIRED=False)
class BaseTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(_MEDIA, ignore_errors=True)

    def register(self, name="Ana", client=None):
        client = client or self.client
        resp = client.post(reverse("register"), {"name": name, "consent": "on"})
        self.assertEqual(resp.status_code, 302, resp.content[:300])
        return Visitor.objects.get(name=name), client

    def upload(self, files, client=None, confirm=True):
        client = client or self.client
        data = {"photos": files}
        if confirm:
            data["confirm"] = "on"
        return client.post(reverse("upload"), data)

    def display_client(self):
        c = Client()
        self.assertEqual(c.get(reverse("display") + "?key=test-key").status_code, 302)
        return c
