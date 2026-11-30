"""AN7: PRBC «Заявка на точку» skrinshoti (ariza raqami + holat OCR'da) — matn boshqa mavzuda bo'lsa ham jonli karta birinchi
(28643: «добавила клиента, но не выходит в визиты» + «1c DMS nonfood · #3862 · Создана в1С» — AI javob bergan edi)."""
from unittest import mock

from django.test import TestCase

from support import engine
from support.models import Settings
from zona.crypto import encrypt

from . import outlets
from .models import Connection
from .tests_outlets import SENT, FakeOutlets

OCR_28643 = ("10:07 ше Sl GD / < PRBC м / Ic DMS nonfood : #3862 версия ( » Создана в1С / < 1 / KOBILOVA OLESYA / ASHUROVNA / "
             "Торговая точка создана в IC DMS. / Предупреждения 1С Проверьте 2) К сведению 4 / ® Совсем рядом есть другая точка")
REQ = {**SENT, "id": 3862, "inn": "", "pinfl": "", "outlet_name": "KOBILOVA OLESYA ASHUROVNA", "dms_outlet_code": "UZ-00069400"}
OTHER = {**SENT, "id": 386, "outlet_name": "Boshqa"}  # q=3862 qidiruvi o'xshashini ham qaytaradi


class RequestScreenTests(TestCase):
    def setUp(self):
        outlets._cache.clear()
        c = Connection.get()
        c.enabled, c.phone, c.password_enc = True, "998900000000", encrypt("x")
        c.save()
        Settings.objects.update(ai_enabled=False)
        self.fake = FakeOutlets([OTHER, REQ])
        p = mock.patch("prbc.outlets.Client", lambda conn: self.fake)
        p.start()
        self.addCleanup(p.stop)

    def test_request_ids_only_on_prbc_request_screen(self):
        self.assertEqual(outlets.request_ids(OCR_28643), ["#3862"])
        self.assertEqual(outlets.request_ids("1c DMS food - #3810 версия 1 ® Создана в1С"), ["#3810"])
        self.assertEqual(outlets.request_ids("Zakaz #3862 o'tmayapti"), [])  # ekran belgisi yo'q
        self.assertEqual(outlets.find_ids(OCR_28643), [])  # UZ-kod / STIR ekranda yo'q — avval karta chiqmagan

    def test_screenshot_with_other_topic_text_gets_live_card(self):
        t = "E-NAVOI SR1 добавила клиента,но не выходит в визиты"
        d = engine.decide(t, "ru", text=t, ocr=OCR_28643, live=True)
        self.assertEqual(d.stage, "prbc")
        self.assertIn("KOBILOVA OLESYA ASHUROVNA", d.text)
        self.assertNotIn("Boshqa", d.text)  # faqat aynan #3862
        self.assertEqual(self.fake.calls[0][1]["q"], "3862")

    def test_without_screen_other_topic_still_no_card(self):
        ocr = "Активный визит 27.11.2026 Информация UZ-00034372 ИНН 309035202"
        t = "309035202 shu klientga aksiya chiqmayapti"
        d = engine.decide(t, "ru", text=t, ocr=ocr, live=True)
        self.assertNotEqual(getattr(d, "stage", ""), "prbc")


class PinflMaskTests(TestCase):
    def test_pinfl_masked_in_group_card(self):
        row = {**SENT, "inn": "620894697", "pinfl": "41302764160035"}
        lines, _todo = outlets.describe_request(row, "uz")
        text = "\n".join(lines)
        self.assertIn("JShShIR 4130…0035", text)
        self.assertNotIn("41302764160035", text)
        self.assertIn("STIR 620894697", text)
