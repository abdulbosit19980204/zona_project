"""«Avval so'raladigan ma'lumot» matnda bo'lsa — bot qayta so'ramaydi (29.11, xabar 28616)."""
from django.test import SimpleTestCase

from . import engine

ASK = ("### 🇺🇿 O‘zbekcha\n\nIsm-familiyangiz?\nTelefon raqamingiz?\nHudud kodingiz? (Masalan: Toshkent K1)\n"
       "Lavozimingiz? (Agent / Supervayzer)\n1C tizimida rasmiy ishga olinganmisiz?\nPRBC profilingiz skrinshotini yuboring.")


class InfoGivenTests(SimpleTestCase):
    def test_owner_message_has_everything(self):
        t = ("yangi klient qo'shish bo'limi ko'rinmaydi (rol Employee)\nABDUGANIYEV BAXODIR ALISHEROVICH\n+998875283035\n"
             "1.3 Samarkand SR6")
        self.assertTrue(engine.info_given(ASK, t))

    def test_partial_or_none(self):
        self.assertFalse(engine.info_given(ASK, "yangi klient qo'shish bo'limi ko'rinmayapti"))
        self.assertFalse(engine.info_given(ASK, "PRBC da bo'lim yo'q, +998901234567"))  # faqat telefon
        self.assertTrue(engine.info_given(ASK, "Karimov Anvar, Toshkent K1, bo'lim ko'rinmayapti"))

    def test_single_item_ask(self):
        ask = "Zakaz raqamini yozing (номер заказа)"
        self.assertTrue(engine.info_given(ask, "zakaz 364350 otmen bo'ldi"))
        self.assertFalse(engine.info_given(ask, "zakazim otmen bo'ldi"))
        self.assertFalse(engine.info_given("", "Karimov Anvar +998901234567"))
