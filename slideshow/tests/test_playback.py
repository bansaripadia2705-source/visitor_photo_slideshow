from datetime import timedelta

from django.conf import settings
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from slideshow import playback
from slideshow.models import Photo, QueueItem, Visitor

from .helpers import BaseTest, unique_img


def make_old_photos(visitor, n, base_sha="old"):
    now = timezone.now()
    out = []
    for i in range(n):
        p = Photo.objects.create(
            visitor=visitor, image=f"photos/none/{base_sha}{i}.jpg", sha256=f"{base_sha}{i}",
            size_bytes=1, width=1, height=1,
        )
        Photo.objects.filter(pk=p.pk).update(created_at=now - timedelta(days=1, minutes=n - i))
        out.append(p)
    return out


def start_new_visit(visitor):
    gone = timezone.now() - timedelta(hours=5)
    Visitor.objects.filter(pk=visitor.pk).update(last_seen_at=gone, visit_started_at=gone)


class PlaybackTests(BaseTest):
    def test_empty_returns_none(self):
        self.assertIsNone(playback.claim_next())

    def test_new_photo_plays_before_replays(self):
        visitor, c = self.register()
        old = make_old_photos(visitor, 2)
        start_new_visit(visitor)
        c.get(reverse("upload"))  # a request in the new visit
        self.upload([unique_img(1)], client=c)
        kinds = [playback.claim_next()[1] for _ in range(3)]
        self.assertEqual(kinds, ["new", "replay", "replay"])

    def test_first_time_visitor_has_no_replays(self):
        self.register()
        self.upload([unique_img(1)])
        self.assertEqual(QueueItem.objects.filter(kind="replay").count(), 0)

    def test_second_upload_in_same_visit_does_not_replay_this_visits_photos(self):
        self.register()
        self.upload([unique_img(1)])
        self.upload([unique_img(2)])
        self.assertEqual(QueueItem.objects.filter(kind="replay").count(), 0)

    def test_replays_queue_once_per_visit(self):
        visitor, c = self.register()
        make_old_photos(visitor, 2)
        start_new_visit(visitor)
        c.get(reverse("upload"))
        self.upload([unique_img(1)], client=c)
        self.upload([unique_img(2)], client=c)
        self.assertEqual(QueueItem.objects.filter(kind="replay").count(), 2)

    @override_settings(MAX_REPLAY_PHOTOS=3)
    def test_replays_are_capped_to_most_recent(self):
        visitor, c = self.register()
        old = make_old_photos(visitor, 6)
        start_new_visit(visitor)
        c.get(reverse("upload"))
        self.upload([unique_img(1)], client=c)
        replayed = set(QueueItem.objects.filter(kind="replay").values_list("photo_id", flat=True))
        self.assertEqual(replayed, {p.id for p in old[-3:]})

    def test_next_visit_replays_again(self):
        visitor, c = self.register()
        make_old_photos(visitor, 1)
        start_new_visit(visitor); c.get(reverse("upload")); self.upload([unique_img(1)], client=c)
        start_new_visit(visitor); c.get(reverse("upload")); self.upload([unique_img(2)], client=c)
        self.assertEqual(QueueItem.objects.filter(kind="replay").count(), 1 + 2)

    def test_gallery_fallback_rotates_least_recently_shown(self):
        self.register()
        self.upload([unique_img(1), unique_img(2)])
        playback.claim_next(); playback.claim_next()  # drain queue
        first = playback.claim_next()
        second = playback.claim_next()
        self.assertEqual((first[1], second[1]), ("gallery", "gallery"))
        self.assertNotEqual(first[0].id, second[0].id)

    def test_deleting_a_photo_removes_it_from_the_queue(self):
        self.register()
        self.upload([unique_img(1)])
        Photo.objects.get().delete()
        self.assertEqual(QueueItem.objects.count(), 0)
        self.assertIsNone(playback.claim_next())


class DisplayAccessTests(BaseTest):
    def test_display_api_needs_key(self):
        self.assertEqual(self.client.get(reverse("display_next")).status_code, 403)
        self.assertEqual(self.client.get(reverse("display") + "?key=wrong").status_code, 403)
        self.assertEqual(self.client.get(reverse("display")).status_code, 403)

    @override_settings(DISPLAY_KEY="")
    def test_display_disabled_when_key_unset(self):
        self.assertEqual(self.client.get(reverse("display") + "?key=").status_code, 403)

    def test_display_serves_next_photo_json(self):
        self.register("Ana")
        self.upload([unique_img(1)])
        tv = self.display_client()
        self.assertEqual(tv.get(reverse("display")).status_code, 200)
        data = tv.get(reverse("display_next")).json()
        self.assertEqual((data["kind"], data["duration"]), ("new", settings.SLIDE_SECONDS))
        self.assertIn("Ana", data["caption"])
        self.assertEqual(tv.get(data["url"]).status_code, 200)
        self.assertEqual(tv.get(reverse("display_status")).json(), {"pending": 0})

    @override_settings(PUBLIC_BASE_URL="http://192.168.1.20:8000")
    def test_tv_shows_public_url_not_localhost(self):
        html = self.display_client().get(reverse("display")).content.decode()
        self.assertIn("http://192.168.1.20:8000/", html)
        self.assertNotIn("testserver", html)

    def test_empty_state(self):
        tv = self.display_client()
        self.assertTrue(tv.get(reverse("display_next")).json()["empty"])

    def test_image_hidden_from_strangers_visible_to_owner_and_tv(self):
        from django.test import Client

        self.register("Ana")
        self.upload([unique_img(1)])
        photo = Photo.objects.get()
        url = reverse("photo_image", args=[photo.pk])
        self.assertEqual(Client().get(url).status_code, 404)
        owner = self.client.get(url)
        self.assertEqual((owner.status_code, owner["Content-Type"]), (200, "image/jpeg"))
        self.assertEqual(self.display_client().get(url).status_code, 200)
        _, other = self.register("Bob", client=Client())
        self.assertEqual(other.get(url).status_code, 404)

    def test_pending_photo_not_visible_to_tv(self):
        from django.test import Client

        with override_settings(MODERATION_REQUIRED=True):
            self.register("Ana")
            self.upload([unique_img(1)])
            url = reverse("photo_image", args=[Photo.objects.get().pk])
            self.assertEqual(self.display_client().get(url).status_code, 404)
            self.assertEqual(self.client.get(url).status_code, 200)  # owner can see own pending photo
