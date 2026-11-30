from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from PIL import Image

from slideshow.images import ImageRejected, process_upload

from .helpers import img_file


class ImageValidationTests(SimpleTestCase):
    def test_accepts_jpeg_png_webp_and_outputs_jpeg(self):
        for fmt in ("JPEG", "PNG", "WEBP"):
            out = process_upload(img_file(f"x.{fmt.lower()}", fmt=fmt))
            self.assertEqual(Image.open(BytesIO(out.data)).format, "JPEG", fmt)

    def test_rejects_text_renamed_to_jpg(self):
        fake = SimpleUploadedFile("evil.jpg", b"<?php echo 1; ?>", content_type="image/jpeg")
        with self.assertRaises(ImageRejected):
            process_upload(fake)

    def test_rejects_gif_even_though_it_is_a_real_image(self):
        with self.assertRaises(ImageRejected):
            process_upload(img_file("a.jpg", fmt="GIF"))  # extension lies, bytes are GIF

    def test_rejects_empty_file(self):
        with self.assertRaises(ImageRejected):
            process_upload(SimpleUploadedFile("e.jpg", b""))

    @override_settings(MAX_FILE_BYTES=500)
    def test_rejects_oversize_file(self):
        with self.assertRaisesMessage(ImageRejected, "larger than"):
            process_upload(img_file(size=(300, 300)))

    @override_settings(MAX_PIXELS=1000)
    def test_rejects_too_many_pixels(self):
        with self.assertRaisesMessage(ImageRejected, "too many pixels"):
            process_upload(img_file(size=(100, 100)))

    def test_rejects_truncated_file(self):
        good = img_file(size=(400, 400), fmt="PNG")
        data = good.read()
        with self.assertRaises(ImageRejected):
            process_upload(SimpleUploadedFile("t.png", data[: len(data) // 2]))

    def test_strips_exif(self):
        exif = Image.Exif()
        exif[0x010F] = "SecretCamCo"  # Make
        exif[0x0110] = "Model-123"
        out = process_upload(img_file(exif=exif))
        self.assertEqual(len(Image.open(BytesIO(out.data)).getexif()), 0)

    def test_applies_exif_rotation_before_stripping(self):
        exif = Image.Exif()
        exif[0x0112] = 6  # rotate 90 CW when displayed
        out = process_upload(img_file(size=(40, 20), exif=exif))
        self.assertEqual((out.width, out.height), (20, 40))

    @override_settings(OUTPUT_MAX_DIM=100)
    def test_downsizes_large_images(self):
        out = process_upload(img_file(size=(400, 200)))
        self.assertEqual((out.width, out.height), (100, 50))

    def test_transparent_png_is_flattened(self):
        out = process_upload(img_file("t.png", fmt="PNG", mode="RGBA", color=(0, 0, 0, 0)))
        self.assertEqual(Image.open(BytesIO(out.data)).mode, "RGB")
