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
