"""AN31 (PM 02.12 11:00): aksiya savolida PRBC kartasi agentga emas (28860, 👎: «Umuman shu dokonga skidka chiqmayapti» + ProTarget vizitlar skrini →
javob karta bilan boshlangan: ariza, marshrut, «ProTarget: Qisman — 1C tomoni kamchilik», keyin umumiy sabablar). Endi karta — vazifa matnida;
agentga qisqa: nuqta nomi + kodi, «Saidabror tekshiradi», aksiya nomi yo'q bo'lsa — so'raladi. Yangi nuqta / klient savolida karta avvalgidek."""
from unittest import mock

from django.test import TestCase

from zona.models import Department, Member

from . import engine
from .models import Entry, Message, Settings
from .tasks import build_text

CARD = ("📋 PRBC'dagi holat (jonli tekshiruv):\n\n🏪 «\"XASANJON ZUXRAXON\" MAS'ULIYATI CHEKLANGAN JAMIYAT»\nSTIR 203620914 · 1C kodi UZ-00033937 · FOOD\n"
        "Savdo vakili: 1 Ташкент Д-7 VS · Юнусабадский район\n🟢 Ariza: **1C da yaratildi** (30.09 12:43)\n🟢 Marshrut: **Marshrutda** (№ YUNUSABAD000014)\n"
        "🟡 ProTarget: **Qisman**\n   kartada kamchilik bor (1C tomoni)")
OCR = "10:18 Визиты План Посещено Заказы Сумма MAS'ULIYATI CHEKLANGAN JAMIYAT, \"XASANJON ZUXRAXON\" UZ-00033937 КОЗИТАРНОВ 2 ТОР"


class PromoCardTests(TestCase):
    def setUp(self):
        Settings.load()
        dep = Department.objects.create(name="IT")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1", telegram="StargroupSaid")
        Settings.objects.update(category_owners={"promo": self.said.pk})
        self.promo = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, answer="Sabablar: 1) … 2) …",
                                          title="Aksiya yoki skidka chiqmayapti / ishlamayapti — tez-tez uchraydigan sabablar")
        self.client_e = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, answer="Ariza holati pastda.",
                                             title="PRBC: yangi nuqta arizasi qachon o'tadi")

    def live(self, entry, text, ocr=OCR):
        d = engine.Decision("template", entry, 90, entry.answer, False, [])
        with mock.patch("prbc.outlets.status_for", return_value=(CARD, ["UZ-00033937"])):
            return engine.live_prbc(d, text or ocr, text, ocr, "uz")

    def test_28860_promo_card_goes_to_task_short_text_to_agent(self):
        d = self.live(self.promo, "")
        self.assertEqual((d.stage, d.needs_human), ("promo", True))
        self.assertIn("XASANJON ZUXRAXON", d.text)
        self.assertIn("UZ-00033937", d.text)
        self.assertIn("Saidabror tekshiradi", d.text)
        self.assertIn("nomi yoki foizini yozing", d.text)                      # aksiya nomi yozilmagan
        for word in ("STIR", "Savdo vakili", "Marshrut", "ProTarget", "Sabablar"):
            self.assertNotIn(word, d.text, word)
        self.assertEqual(d.task_card, CARD)

    def test_promo_name_given_is_not_asked(self):
        d = self.live(self.promo, "Strong 13% skidka chiqmayapti shu dokonda")
        self.assertNotIn("nomi yoki foizini", d.text)

    def test_client_question_keeps_full_card(self):
        d = self.live(self.client_e, "ariza qachon o'tadi")
        self.assertTrue(d.text.startswith("📋 PRBC'dagi holat"))
        self.assertEqual(d.task_card, "")

    def test_task_text_has_card(self):
        q = Message(text="", ocr_text=OCR, answer_text="🏪 «X» · UZ-00033937\nSaidabror tekshiradi.", status=Message.ESCALATED)
        text, _link = build_text(q, "Aksiya yoki skidka chiqmayapti", "StargroupSaid", CARD)
        self.assertIn("PRBC kartasi", text)
        self.assertIn("STIR 203620914", text)
        self.assertNotIn("PRBC kartasi", build_text(q, "t", "StargroupSaid")[0])
