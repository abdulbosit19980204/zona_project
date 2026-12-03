"""Modullarni o'chirish-yoqish: python -m unittest discover -s services/control/tests"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import control  # noqa: E402
from modules import Modules  # noqa: E402

PY = sys.executable


class ModulesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = {"mode": "process", "modules": [
            {"key": "support", "label": "Support bot", "services": ["bot"]},
            {"key": "core", "label": "Asosiy", "core": True, "services": []}],
            "services": [{"name": "bot", "label": "Bot", "cmd": [PY, "-c", "import time; time.sleep(60)"], "cwd": "."}]}
        self.mods = Modules(self.cfg, Path(self.tmp.name))
        self.sup = control.Supervisor(self.cfg)
        self.sup.modules = self.mods
        self.addCleanup(self.sup.stop_all)

    def test_default_on_and_toggle(self):
        self.assertTrue(self.mods.enabled("support"))
        r = self.mods.set("support", False, "test")
        self.assertTrue(r["changed"])
        self.assertFalse(self.mods.enabled("support"))
        data = json.loads(self.mods.path.read_text("utf-8"))
        self.assertEqual((data["modules"]["support"]["enabled"], data["history"][0]["enabled"]), (False, False))
        self.assertFalse(self.mods.set("support", False, "test")["changed"])  # tarixga takror yozilmaydi
        self.assertEqual(len(self.mods.history()), 1)

    def test_core_cannot_be_disabled(self):
        with self.assertRaises(ValueError):
            self.mods.set("core", False, "test")

    def test_disabled_module_service_not_started(self):
        self.mods.set("support", False, "test")
        bot = self.sup.by_name["bot"]
        self.assertIn("Modul", self.sup.start(bot))
        self.sup.start_all()
        self.assertIsNone(bot.proc)
        self.assertTrue(next(s for s in self.sup.status()["services"] if s["name"] == "bot")["module_off"])
        self.mods.set("support", True, "test")
        self.assertEqual(self.sup.start(bot), "ok")

    def test_broken_file_means_enabled(self):
        self.mods.path.write_text("{", "utf-8")
        self.assertTrue(self.mods.enabled("support"))
        self.assertEqual(self.mods.disabled_services(), set())


if __name__ == "__main__":
    unittest.main()
