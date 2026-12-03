"""AN43 (PM 03.12 10:40): (a) 29028 «Tu SwiftKey» — klaviatura qoldig'i savol bo'lib AI chaqirilgan (decide 29,2 s) va uzatilgan;
(b) 29027 ProTarget «Ведутся технические работы» — toifa «network» (Jahongir) bo'lib «vazifasiz ichki ish» ga tushgan.
P3: aiwatch kesh kalitida bo'shliq («aiwatch:state:Anthrophic claude» — CacheKeyWarning)."""
from unittest import mock

from django.test import SimpleTestCase

from . import ai_watch, engine, systems

TECH = "18:43 ачА СЕЗА 54\nТехнические работъ\nВедутся технические работы.\nШ О <"


class KeyboardTests(SimpleTestCase):
    def test_keyboard_leftovers_are_not_questions(self):
        for t in ("Tu SwiftKey", "SwiftKey", "Gboard", "Swift key", "Microsoft SwiftKey"):
            self.assertFalse(engine.is_question(t), t)
        for t in ("Internet ishlamayapti", "VPN ulanmayapti, nima qilay", "Klaviatura ishlamayapti zakaz yozolmayman"):
            self.assertTrue(engine.is_question(t), t)


class TechWorksTests(SimpleTestCase):
    def test_29027_tech_works_is_protarget_not_network(self):
        r = systems.detect("", TECH)
        self.assertEqual((r["app"], r["category"]), ("protarget", "sync"))
        self.assertEqual(systems.detect("internet yo'q, VPN ulanmayapti")["category"], "network")     # haqiqiy tarmoq — avvalgidek

    def test_ai_network_label_does_not_override_rule(self):
        q = mock.Mock(text="", ocr_text=TECH, entry_id=None)
        s = mock.Mock(category_owners={"sync": 16, "network": 14})
        self.assertEqual(systems.final_category(q, "network", s), "sync")                    # mas'ul — Pro-target, Jahongir emas


class CacheKeyTests(SimpleTestCase):
    def test_key_has_no_spaces(self):
        self.assertEqual(ai_watch._ck("state:Anthrophic claude"), "aiwatch:state:Anthrophic_claude")
        self.assertEqual(ai_watch._ck("control_day"), "aiwatch:control_day")
