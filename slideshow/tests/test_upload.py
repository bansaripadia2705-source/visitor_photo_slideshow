import os

from django.test import override_settings
from django.urls import reverse

from slideshow import playback
from slideshow.models import Photo, QueueItem, Visitor

from .helpers import BaseTest, img_file, unique_img


class UploadTests(BaseTest):
    def test_upload_creates_photo_and_new_queue_item(self):
        self.register()
        resp = self.upload([unique_img(1)])
        self.assertEqual(resp.status_code, 302)
        photo = Photo.objects.get()
        self.assertTrue(os.path.exists(photo.image.path))
        item = QueueItem.objects.get()
        self.assertEqual((item.kind, item.photo_id), ("new", photo.id))

    def test_multiple_files_in_one_request(self):
        self.register()
        self.upload([unique_img(i) for i in range(3)])
        self.assertEqual(Photo.objects.count(), 3)

    def test_too_many_files_rejected(self):
        self.register()
        resp = self.upload([unique_img(i) for i in range(6)])
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Photo.objects.count(), 0)

    def test_consent_confirmation_required_per_upload(self):
        self.register()
        resp = self.upload([unique_img(1)], confirm=False)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Photo.objects.count(), 0)

    def test_invalid_only_returns_400_and_stores_nothing(self):
        self.register()
        from django.core.files.uploadedfile import SimpleUploadedFile

        resp = self.upload([SimpleUploadedFile("x.jpg", b"not an image")])
        self.assertEqual(resp.status_code, 400)
        self.assertEqual((Photo.objects.count(), QueueItem.objects.count()), (0, 0))

    def test_mixed_batch_keeps_valid_reports_invalid(self):
        self.register()
        from django.core.files.uploadedfile import SimpleUploadedFile

        resp = self.upload([unique_img(1), SimpleUploadedFile("bad.jpg", b"nope")], )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Photo.objects.count(), 1)
        msgs = [str(m) for m in self.client.get(reverse("upload")).context["messages"]]
        self.assertTrue(any("bad.jpg" in m for m in msgs))

    def test_duplicate_upload_is_ignored(self):
        self.register()
        self.upload([unique_img(1)])
        self.upload([unique_img(1)])
        self.assertEqual(Photo.objects.count(), 1)
        self.assertEqual(QueueItem.objects.count(), 1)

    @override_settings(UPLOADS_PER_HOUR=2)
    def test_hourly_limit_per_visitor(self):
        self.register()
        self.upload([unique_img(1), unique_img(2)])
        resp = self.upload([unique_img(3)])
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Photo.objects.count(), 2)

    @override_settings(MAX_REQUEST_BYTES=1000)
    def test_oversize_request_rejected_before_parsing(self):
        self.register()
        resp = self.upload([img_file(size=(300, 300), fmt="PNG")])
        self.assertEqual(resp.status_code, 413)
        self.assertEqual(Photo.objects.count(), 0)

    def test_moderation_holds_photo_until_approved(self):
        with override_settings(MODERATION_REQUIRED=True):
            self.register()
            self.upload([unique_img(1)])
            photo = Photo.objects.get()
            self.assertEqual(photo.status, "pending")
            self.assertEqual(QueueItem.objects.count(), 0)
            self.assertIsNone(playback.claim_next())  # not shown while pending
            playback.approve_photo(photo)
            playback.approve_photo(photo)  # idempotent
            self.assertEqual(QueueItem.objects.count(), 1)

    def test_many_people_uploading_each_photo_queued_and_claimed_exactly_once(self):
        from django.test import Client

        clients = []
        for n in range(6):
            _, c = self.register(f"User{n}", client=Client())
            clients.append(c)
        for n, c in enumerate(clients):
            self.upload([unique_img(n * 10 + k) for k in range(2)], client=c)
        self.assertEqual(QueueItem.objects.count(), 12)
        seen = [playback.claim_next()[0].id for _ in range(12)]
        self.assertEqual(len(set(seen)), 12)

    def test_claim_is_compare_and_set(self):
        self.register()
        self.upload([unique_img(1)])
        item = QueueItem.objects.get()
        self.assertTrue(playback._try_claim(item.pk))
        self.assertFalse(playback._try_claim(item.pk))  # a racing second claimer loses
