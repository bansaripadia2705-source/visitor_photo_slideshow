import os
from datetime import timedelta

from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from slideshow import identity
from slideshow.models import Photo, QueueItem, Visitor
from slideshow.retention import purge_expired

from .helpers import BaseTest, unique_img


class PrivacyTests(BaseTest):
    def test_visitor_can_delete_one_photo_and_file_goes(self):
        self.register()
        self.upload([unique_img(1), unique_img(2)])
        photo = Photo.objects.first()
        path = photo.image.path
        resp = self.client.post(reverse("delete_photo", args=[photo.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Photo.objects.filter(pk=photo.pk).exists())
        self.assertFalse(os.path.exists(path))
        self.assertEqual(Photo.objects.count(), 1)

    def test_cannot_delete_someone_elses_photo(self):
        self.register("Ana")
        self.upload([unique_img(1)])
        photo = Photo.objects.get()
        _, bob = self.register("Bob", client=Client())
        self.assertEqual(bob.post(reverse("delete_photo", args=[photo.pk])).status_code, 404)
        self.assertTrue(Photo.objects.filter(pk=photo.pk).exists())

    def test_forget_me_deletes_everything(self):
        self.register("Ana")
        self.upload([unique_img(1), unique_img(2)])
        paths = [p.image.path for p in Photo.objects.all()]
        resp = self.client.post(reverse("delete_me"))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual((Visitor.objects.count(), Photo.objects.count(), QueueItem.objects.count()), (0, 0, 0))
        self.assertFalse(any(os.path.exists(p) for p in paths))
        self.assertEqual(resp.cookies[identity.COOKIE_NAME].value, "")

    def test_delete_requires_post(self):
        self.register()
        self.assertEqual(self.client.get(reverse("delete_me")).status_code, 405)

    def test_new_recovery_code_invalidates_old(self):
        _, a = self.register("Ana")
        old = a.get(reverse("welcome")).context["code"]
        a.post(reverse("new_code"))
        new = a.get(reverse("welcome")).context["code"]
        self.assertNotEqual(old, new)
        self.assertEqual(Client().post(reverse("returning"), {"name": "Ana", "code": old}).status_code, 400)
        self.assertEqual(Client().post(reverse("returning"), {"name": "Ana", "code": new}).status_code, 302)

    def test_purge_removes_expired_photos_and_idle_visitors_only(self):
        visitor, _ = self.register("Ana")
        self.upload([unique_img(1), unique_img(2)])
        old = Photo.objects.first()
        path = old.image.path
        Photo.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=31))
        stale = Visitor.objects.create(
            name="Idle", token_hash="a", recovery_hash="b", consent_at=timezone.now(),
            consent_version="v1", last_seen_at=timezone.now() - timedelta(days=40),
            visit_started_at=timezone.now() - timedelta(days=40),
        )
        result = purge_expired()
        self.assertEqual(result["photos"], 1)
        self.assertFalse(os.path.exists(path))
        self.assertEqual(Photo.objects.count(), 1)
        self.assertTrue(Visitor.objects.filter(pk=visitor.pk).exists())
        self.assertFalse(Visitor.objects.filter(pk=stale.pk).exists())

    def test_purge_command_runs(self):
        from django.core.management import call_command
        from io import StringIO

        out = StringIO()
        call_command("purge_expired", stdout=out)
        self.assertIn("Purged", out.getvalue())
