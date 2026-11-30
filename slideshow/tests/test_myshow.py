from django.test import Client
from django.urls import reverse

from slideshow.models import Photo

from .helpers import BaseTest, unique_img


class MySlideshowTests(BaseTest):
    def _urls(self, resp):
        return [p.pk for p in resp.context["photos"]]

    def test_requires_a_visitor(self):
        resp = Client().get(reverse("my_slideshow"))
        self.assertRedirects(resp, reverse("home"), fetch_redirect_response=False)

    def test_upload_goes_straight_into_the_slide_show(self):
        self.register()
        resp = self.upload([unique_img(1), unique_img(2)])
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], reverse("my_slideshow") + "?new=2")

    def test_failed_upload_stays_on_upload_page(self):
        self.register()
        resp = self.upload([unique_img(1)], confirm=False)
        self.assertEqual(resp.status_code, 400)  # not redirected, errors are shown

    def test_plays_every_photo_with_one_slide_each(self):
        self.register()
        self.upload([unique_img(i) for i in range(3)])
        resp = self.client.get(reverse("my_slideshow") + "?new=3")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'class="slide"', count=3)
        for p in Photo.objects.all():
            self.assertContains(resp, reverse("photo_image", args=[p.pk]))

    def test_just_uploaded_play_first_in_upload_order_then_older_newest_first(self):
        self.register()
        self.upload([unique_img(1), unique_img(2)])  # older batch
        self.upload([unique_img(3), unique_img(4)])  # just uploaded
        by_age = list(Photo.objects.order_by("created_at", "id"))
        resp = self.client.get(reverse("my_slideshow") + "?new=2")
        expected = [by_age[2].pk, by_age[3].pk, by_age[1].pk, by_age[0].pk]
        self.assertEqual(self._urls(resp), expected)
        self.assertContains(resp, "Just added", count=2)

    def test_without_new_param_nothing_is_marked_new(self):
        self.register()
        self.upload([unique_img(1), unique_img(2)])
        resp = self.client.get(reverse("my_slideshow"))
        self.assertNotContains(resp, "Just added")
        by_age = list(Photo.objects.order_by("created_at", "id"))
        self.assertEqual(self._urls(resp), [by_age[1].pk, by_age[0].pk])  # newest first

    def test_bad_new_param_is_harmless(self):
        self.register()
        self.upload([unique_img(1)])
        for q in ("?new=abc", "?new=-5", "?new=999", "?new="):
            resp = self.client.get(reverse("my_slideshow") + q)
            self.assertEqual(resp.status_code, 200, q)
            self.assertEqual(len(self._urls(resp)), 1, q)

    def test_only_my_own_photos_are_included(self):
        self.register("Ana")
        self.upload([unique_img(1)])
        other = Client()
        self.register("Ben", client=other)
        self.upload([unique_img(2), unique_img(3)], client=other)
        mine = Photo.objects.get(visitor__name="Ana")
        resp = self.client.get(reverse("my_slideshow"))
        self.assertEqual(self._urls(resp), [mine.pk])

    def test_empty_state_has_no_player(self):
        self.register()
        resp = self.client.get(reverse("my_slideshow"))
        self.assertContains(resp, "No photos to play yet")
        self.assertNotContains(resp, "myshow.js")

    def test_player_assets_and_autoplay_setting_are_wired(self):
        self.register()
        self.upload([unique_img(1), unique_img(2)])
        resp = self.client.get(reverse("my_slideshow"))
        self.assertContains(resp, "slideshow/myshow.js")
        self.assertContains(resp, "slideshow/myshow.css")
        self.assertContains(resp, 'data-seconds="4"')

    def test_success_message_is_shown_on_the_slide_show(self):
        self.register()
        resp = self.upload([unique_img(1)])
        page = self.client.get(resp["Location"])
        self.assertContains(page, "photo(s) added")

    def test_entry_points_on_upload_and_my_photos_pages(self):
        self.register()
        self.assertNotContains(self.client.get(reverse("upload")), reverse("my_slideshow"))  # nothing to play yet
        self.upload([unique_img(1)])
        self.assertContains(self.client.get(reverse("upload")), reverse("my_slideshow"))
        self.assertContains(self.client.get(reverse("me")), reverse("my_slideshow"))

    def test_deleted_photo_disappears_from_the_show(self):
        self.register()
        self.upload([unique_img(1), unique_img(2)])
        victim = Photo.objects.order_by("created_at").first()
        self.client.post(reverse("delete_photo", args=[victim.pk]))
        resp = self.client.get(reverse("my_slideshow"))
        self.assertEqual(len(self._urls(resp)), 1)
        self.assertNotIn(victim.pk, self._urls(resp))
