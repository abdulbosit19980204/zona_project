import json
import os
import tempfile
import time
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from zona import modules
from zona.models import Profile


class ModulesTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file = Path(self.tmp.name) / "modules.json"
        os.environ["ZONA_MODULES_FILE"] = str(self.file)
        self.addCleanup(os.environ.pop, "ZONA_MODULES_FILE", None)
        modules._cache.update(mtime=None, path=None, data={})
        u = get_user_model().objects.create_user("boss", password="x")
        Profile.objects.update_or_create(user=u, defaults={"role": Profile.ADMIN})
        self.c = APIClient()
        self.c.force_authenticate(u)

    def write(self, **state):
        time.sleep(0.01)  # mtime o'zgarsin
        self.file.write_text(json.dumps({"modules": {k: {"enabled": v} for k, v in state.items()}}), "utf-8")

    def test_no_file_all_on(self):
        self.assertTrue(all(modules.states().values()))
        self.assertNotEqual(self.c.get("/api/nsi/bootstrap/").status_code, 503)

    def test_broken_file_all_on(self):
        self.file.write_text("{buzilgan", "utf-8")
        self.assertTrue(all(modules.states().values()))

    def test_disabled_module_503(self):
        self.write(nsi=False, prbc=False)
        r = self.c.get("/api/nsi/bootstrap/")
        self.assertEqual((r.status_code, r.json()["module"]), (503, "nsi"))
        self.assertEqual(self.c.get("/api/prbc/control/").status_code, 503)
        self.assertNotEqual(self.c.get("/api/inventory/bootstrap/").status_code, 503)
        self.assertEqual(self.c.get("/api/auth/me/").status_code, 200)  # asosiy qism ishlaydi
        me = self.c.get("/api/auth/me/").json()
        self.assertEqual((me["modules"]["nsi"], me["modules"]["inventory"]), (False, True))
        pub = {m["key"]: m["enabled"] for m in APIClient().get("/api/modules/").json()["modules"]}
        self.assertEqual((pub["nsi"], pub["support"]), (False, True))
        self.write(nsi=True)
        self.assertNotEqual(self.c.get("/api/nsi/bootstrap/").status_code, 503)


class UserModulesTests(TestCase):
    """Foydalanuvchiga modullarni dinamik berish: belgilanmagan modul API'si 403 (JWT bilan ham), menyuda yashirin."""

    def setUp(self):
        modules._cache.update(mtime=None, path=None, data={})
        os.environ["ZONA_MODULES_FILE"] = str(Path(tempfile.gettempdir()) / "no-such-modules.json")
        self.addCleanup(os.environ.pop, "ZONA_MODULES_FILE", None)
        boss = get_user_model().objects.create_user("boss", password="x")
        Profile.objects.update_or_create(user=boss, defaults={"role": Profile.ADMIN})
        self.admin = APIClient()
        self.admin.force_authenticate(boss)
        self.u = get_user_model().objects.create_user("ali", password="x")
        Profile.objects.update_or_create(user=self.u, defaults={"role": Profile.VIEWER})

    def jwt(self, user):
        from rest_framework_simplejwt.tokens import RefreshToken
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
        return c

    def test_allowlist_blocks_other_modules(self):
        c = self.jwt(self.u)
        self.assertNotEqual(c.get("/api/aiusage/me/devices/").status_code, 403)  # viewer andozasi: o'z AI sarfi
        r = self.admin.patch(f"/api/admin/users/{self.u.pk}/", {"username": "ali", "modules": {"aiusage": "view"}}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["allowed_modules"], {"aiusage": "view"})
        self.assertEqual((r.data["access"]["aiusage"], r.data["access"]["zona"], r.data["access"]["support"]), ("view", None, None))
        self.assertFalse(r.data["modules"]["inventory"])
        self.assertEqual(c.get("/api/aiusage/me/devices/").status_code, 200)
        self.assertEqual(c.get("/api/aiusage/devices/").status_code, 403)  # hamma qurilmalar — faqat «to'liq»
        self.assertEqual(c.get("/api/inventory/me/").json().get("module"), "inventory")
        self.assertEqual(c.get("/api/nsi/bootstrap/").json().get("module"), "nsi")
        self.assertEqual(c.get("/api/members/").json().get("module"), "zona")  # Mas'uliyat platformasi ham modul
        self.assertEqual(c.get("/api/state/").json()["members"], [])
        # noto'g'ri kalit / daraja qabul qilinmaydi
        self.assertEqual(self.admin.patch(f"/api/admin/users/{self.u.pk}/", {"username": "ali", "modules": {"xyz": "view"}}, format="json").status_code, 400)
        self.assertEqual(self.admin.patch(f"/api/admin/users/{self.u.pk}/", {"username": "ali", "modules": {"zona": "god"}}, format="json").status_code, 400)
        # bo'sh — hech qaysi modul ochilmaydi (rol andozasi qaytmaydi); AI sarfi esa hammaga ochiq (faqat o'zi)
        self.admin.patch(f"/api/admin/users/{self.u.pk}/", {"username": "ali", "modules": {}}, format="json")
        self.assertEqual(c.get("/api/aiusage/me/devices/").status_code, 200)
        self.assertEqual(c.get("/api/aiusage/devices/").status_code, 403)
        self.assertEqual(c.get("/api/support/stats/").status_code, 403)

    def test_levels_view_edit_full(self):
        """Ko'rish — o'qiydi, yozolmaydi; tahrirlash — yozadi, sozlamaga kira olmaydi; to'liq — modul administratori."""
        c = self.jwt(self.u)
        for lvl, read, write, full in (("view", 200, 403, 403), ("edit", 200, 201, 403), ("full", 200, 201, 200)):
            self.admin.patch(f"/api/admin/users/{self.u.pk}/", {"username": "ali", "modules": {"zona": lvl, "aiusage": lvl}}, format="json")
            self.assertEqual(c.get("/api/departments/").status_code, read, lvl)
            self.assertEqual(c.post("/api/departments/", {"name": f"D-{lvl}"}, format="json").status_code, write, lvl)
            self.assertEqual(c.get("/api/aiusage/devices/").status_code, full, lvl)
        # moduldagi «to'liq» butun tizim sozlamalarini bermaydi
        self.assertEqual(c.get("/api/admin/users/").status_code, 403)

    def test_profile_without_modules_gets_nothing(self):
        u = get_user_model().objects.create_user("bare", password="x")
        c = self.jwt(u)
        self.assertEqual(c.get("/api/members/").status_code, 403)
        self.assertEqual(c.get("/api/support/stats/").status_code, 403)

    def test_aiusage_open_to_all_only_own(self):
        """Egasi 15.12: AI sarfi hammaga ochiq — yopiq akkaunt (PRBC orqali kirgan, modullari null) ham o'z sarfini ko'radi,
        lekin hamma qurilmalar / akkauntlar yopiq; menyuda bor; nofaol foydalanuvchiga yo'q."""
        from zona.modules import explicit, levels, user_states
        u = get_user_model().objects.create_user("closed", password="x")
        Profile.objects.update_or_create(user=u, defaults={"role": Profile.VIEWER, "modules": explicit({})})
        c = self.jwt(u)
        self.assertEqual(c.get("/api/aiusage/me/devices/").status_code, 200)
        self.assertEqual(c.get("/api/aiusage/me/summary/").status_code, 200)
        self.assertEqual(c.get("/api/aiusage/devices/").status_code, 403)
        self.assertEqual(c.get("/api/aiusage/accounts/").status_code, 403)
        self.assertEqual(levels(u)["aiusage"], "view")
        self.assertTrue(user_states(u)["aiusage"])
        self.assertIsNone(levels(u)["support"])
        # moduldan tashqari umumiy API'lar ochilib qolmaydi (AI sarfi ochiqligi «biror modulda ko'rish» hisobiga kirmaydi)
        from rest_framework.test import APIRequestFactory
        from zona.permissions import has_role
        req = APIRequestFactory().get("/api/not-a-module/")
        req.user = u
        self.assertFalse(has_role(req, Profile.VIEWER))
        u.is_active = False
        self.assertIsNone(levels(u)["aiusage"])
        # yuqori daraja pasaytirilmaydi
        Profile.objects.filter(user=u).update(modules=explicit({"aiusage": "full"}))
        u.is_active = True
        u.zona_profile.refresh_from_db()
        self.assertEqual(levels(u)["aiusage"], "full")

    def test_admin_never_restricted(self):
        boss = get_user_model().objects.get(username="boss")
        boss.zona_profile.modules = {"aiusage": "view"}
        boss.zona_profile.save()
        self.assertNotIn("module", self.jwt(boss).get("/api/nsi/bootstrap/").json())
