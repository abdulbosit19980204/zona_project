"""ask_first faqat yetishmaganini so'raydi (KOORDINATSIYA T15, 7fbf0f9 `engine.info_given` asosida): ma'lumotning bir qismi
yozilgan bo'lsa (masalan, faqat telefon) — ro'yxatning hammasi emas, faqat yo'q bandlar so'raladi."""
from django.test import TestCase

from . import engine
from .models import Entry
from .tests_ask_given import ASK

BI = ("### 🇺🇿 O‘zbekcha\nTelefon raqamingiz?\nHudud kodingiz?\n\n### 🇷🇺 Русский\nНомер телефона?\nКод территории?")


class AskMissingTests(TestCase):
    def test_only_phone_given_asks_rest(self):
        body, dropped = engine.ask_missing(ASK, "PRBC da bo'lim yo'q, +998901234567")
        self.assertEqual(dropped, 1)
        self.assertNotIn("Telefon", body)
        for line in ("Ism-familiyangiz?", "Hudud kodingiz?", "Lavozimingiz?", "skrinshotini yuboring"):
            self.assertIn(line, body)

    def test_nothing_given_unchanged(self):
        self.assertEqual(engine.ask_missing(ASK, "yangi klient qo'shish bo'limi ko'rinmayapti"), (ASK.strip(), 0))

    def test_greeting_is_not_a_name(self):
        body, dropped = engine.ask_missing(ASK, "Assalomu Alaykum Hammaga bo'lim ko'rinmayapti")
        self.assertEqual(dropped, 0)
        self.assertIn("Ism-familiyangiz?", body)

    def test_bilingual_both_phone_lines_dropped(self):
        body, dropped = engine.ask_missing(BI, "+998 90 123 45 67 tovar chiqmayapti")
        self.assertEqual(dropped, 2)
        self.assertNotIn("Telefon", body)
        self.assertNotIn("телефон", body.lower())
        self.assertIn("### 🇺🇿 O‘zbekcha\nHudud kodingiz?", body)
        self.assertIn("### 🇷🇺 Русский\nКод территории?", body)

    def test_empty_section_heading_removed_and_all_given(self):
        body, _ = engine.ask_missing("### 🇺🇿 O‘zbekcha\nTelefon raqamingiz?\n\n### 🇷🇺 Русский\nНомер телефона?",
                                     "+998901234567")
        self.assertEqual(body, "")

    def test_ask_first_text_head(self):
        e = Entry(kind=Entry.FAQ, title="t", answer="a", ask_first=ASK)
        self.assertTrue(engine.ask_first_text(e, "uz").startswith("Tezroq yordam berishimiz uchun"))
        part = engine.ask_first_text(e, "uz", "PRBC da bo'lim yo'q, +998901234567")
        self.assertTrue(part.startswith("Rahmat! Yana quyidagilarni yuboring:"))
        self.assertNotIn("Telefon raqamingiz", part)
        self.assertTrue(engine.ask_first_text(e, "ru", "+998901234567", thanks=False).startswith("Чтобы помочь"))
