"""PRBC orqali panelga kirish (prbc.login) — soxta PRBC auth (javob shakllari prbc.uz/api/docs sxemasidan)."""
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from zona.models import Profile

from . import login as L
from .models import Connection, Person

PROFILE = {"id": 495, "username": "tg_1", "phone": "+998 90 123-45-67", "first_name": "Abdulbosit", "last_name": "To'ychiyev",
           "is_active": True, "business_active": {"active": True}, "telegram_username": "abdulbosit",
           "employee": {"full_name": "TO‘YCHIYEV ABDULBOSIT ORIBJON O‘G‘LI", "position": "Инженер DevOps"}}


class FakeAuth:
    """PRBC auth yo'llari: /auth/login/, /auth/web-login/start|poll/, /auth/profile/, /auth/logout/."""

    def __init__(self, profile=None, password="ok", web=("approved",)):
        self.profile, self.password, self.web = dict(profile or PROFILE), password, list(web)
        self.calls = []

    def __call__(self, client, method, path, body=None, token=None):
        self.calls.append((method, path, body))
        if path == "/auth/login/":
            if body.get("password") != self.password:
                return 400, {"detail": "No active account found with the given credentials"}
            return 200, {"access": "A1", "refresh": "R1"}
        if path == "/auth/web-login/start/":
            return 200, {"nonce": "N1", "browser_secret": "S1", "deep_link": "https://telegram.me/prbc_bot?startapp=N1",
                         "expires_in": 300}
        if path == "/auth/web-login/poll/":
            assert body == {"nonce": "N1", "browser_secret": "S1"}
            state = self.web.pop(0) if self.web else "expired"
            if state == "approved":
                return 200, {"status": "approved", "tokens": {"access": "A2", "refresh": "R2"}, "user": {"id": self.profile["id"]}}
            return 200, {"status": state}
        if path == "/auth/profile/":
            assert token in ("A1", "A2")
            return 200, self.profile
        if path == "/auth/logout/":
            return 205, None
        raise AssertionError(path)


class PrbcLoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.api = APIClient()
        self.conn = Connection.get()

    def fake(self, **kw):
        f = FakeAuth(**kw)
        p = mock.patch.object(L, "_http", f)
        p.start()
        self.addCleanup(p.stop)
        return f

    def login(self, password="ok", phone="901234567"):
        return self.api.post("/api/auth/prbc/password/", {"phone": phone, "password": password}, format="json")

    def test_linked_person_logs_in_and_prbc_session_closed(self):
        f = self.fake()
        user = User.objects.create_user("abdulbosit", password="x")
        person = Person.objects.create(prbc_user=495, full_name="TO‘YCHIYEV ABDULBOSIT")
        Profile.objects.create(user=user, role=Profile.ADMIN, person=person)
        r = self.login()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["user"]["username"], "abdulbosit")
        self.assertEqual(r.data["how"], "person")
        self.assertTrue(r.data["access"] and r.data["refresh"])
        self.assertIn(("POST", "/auth/logout/", {"refresh": "R1"}), f.calls)

    def test_wrong_password_and_lockout(self):
        self.fake()
        r = self.login(password="bad")
        self.assertEqual(r.status_code, 400)
        self.assertIn("noto'g'ri", r.data["detail"])
        for _ in range(8):
            self.login(password="bad")
        self.assertEqual(self.login().status_code, 429)

    def test_inactive_prbc_account_refused(self):
        self.fake(profile={**PROFILE, "business_active": {"active": False, "reason": "no_organization"}})
        r = self.login()
        self.assertEqual(r.status_code, 403)
        self.assertIn("no_organization", r.data["detail"])
        self.assertFalse(User.objects.exists())

    def test_left_person_refused(self):
        self.fake()
        Person.objects.create(prbc_user=495, full_name="X", status=Person.LEFT)
        self.assertEqual(self.login().status_code, 403)

    def test_autocreate_closed_account_then_same_user(self):
        self.fake()
        r = self.login()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["how"], "created")
        user = User.objects.get(username="prbc495")
        self.assertFalse(user.has_usable_password())
        pr = user.zona_profile
        self.assertEqual(pr.role, Profile.VIEWER)
        self.assertTrue(all(v is None for v in pr.modules.values()))  # hech qaysi modul ochiq emas
        self.assertEqual(pr.person.prbc_user, 495)
        r2 = self.login()
        self.assertEqual((r2.data["user"]["username"], r2.data["how"]), ("prbc495", "person"))
        self.assertEqual(User.objects.count(), 1)

    def test_autocreate_off(self):
        self.fake()
        Connection.objects.filter(pk=1).update(login_autocreate=False)
        r = self.login()
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["code_name"], "not_linked")

    def test_phone_and_name_match_links_existing(self):
        self.fake()
        user = User.objects.create_user("ab", password="x", first_name="Abdulbosit", last_name="To'ychiyev")
        Profile.objects.create(user=user, phone="90 123 45 67")
        r = self.login()
        self.assertEqual((r.status_code, r.data["user"]["username"], r.data["how"]), (200, "ab", "phone"))
        self.assertEqual(user.zona_profile.__class__.objects.get(user=user).person.prbc_user, 495)

    def test_phone_without_name_match_asks_to_link(self):
        """Telefonni foydalanuvchi o'zi o'zgartira oladi — begona akkauntga kiritib yubormaymiz."""
        self.fake()
        other = User.objects.create_user("begona", password="x", first_name="Ali", last_name="Valiyev")
        Profile.objects.create(user=other, phone="+998901234567")
        r = self.login()
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["code_name"], "link_required")
        self.assertFalse(User.objects.filter(username="prbc495").exists())

    def test_disabled(self):
        self.fake()
        Connection.objects.filter(pk=1).update(login_enabled=False)
        self.assertEqual(self.login().status_code, 403)
        self.assertFalse(self.api.get("/api/auth/prbc/").data["enabled"])

    def test_telegram_flow_ticket_hides_secret(self):
        f = self.fake(web=["pending", "approved"])
        User.objects.create_user("abdulbosit", password="x")
        Profile.objects.create(user=User.objects.get(username="abdulbosit"),
                               person=Person.objects.create(prbc_user=495, full_name="A"))
        r = self.api.post("/api/auth/prbc/web/start/", {}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("browser_secret", r.data)
        self.assertNotIn("S1", str(r.data))
        self.assertTrue(r.data["deep_link"].startswith("https://telegram.me/prbc_bot"))
        ticket = r.data["ticket"]
        # QR'dagi nonce bilan kirib bo'lmaydi — faqat brauzerdagi ticket
        self.assertEqual(self.api.post("/api/auth/prbc/web/poll/", {"ticket": "N1"}, format="json").data["status"], "expired")
        self.assertEqual(self.api.post("/api/auth/prbc/web/poll/", {"ticket": ticket}, format="json").data["status"], "pending")
        polls = sum(1 for c in f.calls if c[1] == "/auth/web-login/poll/")
        # soniyasiga bittadan ko'p so'rov PRBC'ga bormaydi
        self.assertEqual(self.api.post("/api/auth/prbc/web/poll/", {"ticket": ticket}, format="json").data["status"], "pending")
        self.assertEqual(sum(1 for c in f.calls if c[1] == "/auth/web-login/poll/"), polls)
        cache.delete(f"prbc:weblogin-poll:{ticket}")
        r = self.api.post("/api/auth/prbc/web/poll/", {"ticket": ticket}, format="json")
        self.assertEqual((r.status_code, r.data["status"], r.data["user"]["username"]), (200, "approved", "abdulbosit"))
        # bir marta ishlaydi
        cache.delete(f"prbc:weblogin-poll:{ticket}")
        self.assertEqual(self.api.post("/api/auth/prbc/web/poll/", {"ticket": ticket}, format="json").data["status"], "expired")

    def test_link_own_account(self):
        self.fake()
        user = User.objects.create_user("ab", password="x", first_name="Boshqa", last_name="Ism")
        Profile.objects.create(user=user)
        self.api.force_authenticate(user)
        r = self.api.post("/api/auth/prbc/password/", {"phone": "901234567", "password": "ok", "link": True}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(r.data["linked"])
        self.assertEqual(Profile.objects.get(user=user).person.prbc_user, 495)
        # endi PRBC orqali shu akkauntga kiradi
        self.api.force_authenticate(None)
        self.assertEqual(self.login().data["user"]["username"], "ab")

    def test_link_taken_by_other(self):
        self.fake()
        owner = User.objects.create_user("egasi", password="x")
        Profile.objects.create(user=owner, person=Person.objects.create(prbc_user=495, full_name="A"))
        user = User.objects.create_user("ab", password="x")
        self.api.force_authenticate(user)
        r = self.api.post("/api/auth/prbc/password/", {"phone": "901234567", "password": "ok", "link": True}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["code_name"], "taken")

    def test_link_requires_login(self):
        self.fake()
        r = self.api.post("/api/auth/prbc/password/", {"phone": "901234567", "password": "ok", "link": True}, format="json")
        self.assertEqual(r.status_code, 401)

    def test_inactive_reason_shapes(self):
        self.assertIsNone(L.inactive_reason({"business_active": {"reason": ""}}))
        self.assertIsNone(L.inactive_reason({"business_active": True}))
        self.assertTrue(L.inactive_reason({"business_active": False}))
        self.assertTrue(L.inactive_reason({"is_active": False}))
        self.assertTrue(L.inactive_reason({"business_active": {"is_active": False}}))
