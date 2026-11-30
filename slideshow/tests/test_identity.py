from django.test import Client
from django.urls import reverse

from slideshow import identity
from slideshow.models import Visitor

from .helpers import BaseTest


class IdentityTests(BaseTest):
    def test_registration_requires_consent(self):
        resp = self.client.post(reverse("register"), {"name": "Ana"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Visitor.objects.count(), 0)

    def test_registration_rejects_blank_and_control_chars(self):
        for bad in ("   ", "Ana\x00"):
            resp = self.client.post(reverse("register"), {"name": bad, "consent": "on"})
            self.assertEqual(resp.status_code, 400)
        self.assertEqual(Visitor.objects.count(), 0)

    def test_registration_stores_only_hashes_and_records_consent(self):
        visitor, client = self.register("Ana")
        cookie = client.cookies[identity.COOKIE_NAME].value
        self.assertNotEqual(visitor.token_hash, cookie)
        self.assertEqual(visitor.token_hash, identity.hash_secret(cookie))
        self.assertIsNotNone(visitor.consent_at)
        self.assertEqual(visitor.consent_version, "v1")
        self.assertTrue(client.cookies[identity.COOKIE_NAME]["httponly"])

    def test_recovery_code_shown_once(self):
        _, client = self.register()
        first = client.get(reverse("welcome"))
        self.assertEqual(first.status_code, 200)
        self.assertRegex(first.content.decode(), r"[A-Z2-9]{4}-[A-Z2-9]{4}")
        self.assertEqual(client.get(reverse("welcome")).status_code, 302)

    def test_cookie_recognises_returning_visitor(self):
        _, client = self.register()
        self.assertEqual(client.get(reverse("upload")).status_code, 200)
        self.assertEqual(client.get(reverse("home")).status_code, 302)  # straight to upload

    def test_anonymous_cannot_upload(self):
        self.assertEqual(Client().get(reverse("upload")).status_code, 302)

    def test_recovery_on_new_device(self):
        _, a = self.register("Ana")
        code = a.get(reverse("welcome")).context["code"]
        phone2 = Client()
        resp = phone2.post(reverse("returning"), {"name": "  ana ", "code": code.lower()})  # forgiving input
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(phone2.get(reverse("upload")).status_code, 200)

    def test_recovery_rejects_wrong_code_or_name(self):
        _, a = self.register("Ana")
        code = a.get(reverse("welcome")).context["code"]
        self.assertEqual(Client().post(reverse("returning"), {"name": "Ana", "code": "AAAA-AAAA"}).status_code, 400)
        self.assertEqual(Client().post(reverse("returning"), {"name": "Bob", "code": code}).status_code, 400)

    def test_recovery_rotates_token_signing_out_old_device(self):
        _, old = self.register("Ana")
        code = old.get(reverse("welcome")).context["code"]
        Client().post(reverse("returning"), {"name": "Ana", "code": code})
        self.assertEqual(old.get(reverse("upload")).status_code, 302)

    def test_recovery_is_rate_limited(self):
        from django.core.cache import cache

        cache.clear()
        c = Client()
        for _ in range(10):
            c.post(reverse("returning"), {"name": "Ana", "code": "AAAA-AAAA"})
        self.assertEqual(c.post(reverse("returning"), {"name": "Ana", "code": "AAAA-AAAA"}).status_code, 429)
        cache.clear()

    def test_two_people_with_the_same_name_are_separate(self):
        self.register("Sam")
        c2 = Client()
        c2.post(reverse("register"), {"name": "Sam", "consent": "on"})
        self.assertEqual(Visitor.objects.filter(name="Sam").count(), 2)

    def test_name_is_escaped_in_html(self):
        self.register("<script>alert(1)</script>")
        html = self.client.get(reverse("upload")).content.decode()
        self.assertNotIn("<script>alert(1)</script>", html)
