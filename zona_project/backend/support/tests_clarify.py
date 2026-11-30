"""Noma'lum skrinshot / mazmunsiz xabar -> bitta aniqlovchi savol (KOORDINATSIYA L1-2): bot darhol xodimga uzatmaydi —
«Nima ishlamayapti?» (tugmalar: vizit / zakaz / aksiya / nuqta qo'shish / boshqa); tugma yoki matn javobi bilan odatdagi
yo'l; 15 daqiqada javob bo'lmasa — xodimga."""
from unittest import mock

from django.utils import timezone

from . import clarify
from .models import Message, Settings, TgUser
from .tests import group_msg
from .tests_v20 import cb
from .tests_v21 import PROBLEM, ThreadBase

EMPTY = "Sr-7 ko'rib bering?"


class ClarifyTests(ThreadBase):
    def ask(self, text=EMPTY, mid=10, uid=1, photo=False):
        with mock.patch("support.runner.ocr.read_text", return_value=""):
            self.h().handle(group_msg(mid, uid, text, photo=photo))
        return Message.objects.get(message_id=mid, kind=Message.QUESTION)

    def prompt(self):
        return next(m for m in self.tg.sent if m["buttons"] and m["buttons"][0][0]["callback_data"].startswith("clr:"))

    def test_contentless_text_gets_one_clarifying_question(self):
        q = self.ask()
        self.assertEqual((q.stage, q.status), ("ask", Message.NEW))
        self.assertIsNotNone(q.next_ask_at)
        p = self.prompt()
        # M4: faqat yetishmagani so'raladi — matnda rasm va nuqta / zakaz yo'q: uchala band
        self.assertIn("nima bo&#x27;lyapti", p["text"])
        self.assertIn("ekran rasmi", p["text"])
        self.assertIn("zakaz raqami", p["text"])
        self.assertLessEqual(abs((q.next_ask_at - timezone.now()).total_seconds() - 600), 30)  # 10 daqiqa
        keys = [b["callback_data"].split(":")[2] for row in p["buttons"] for b in row]
        self.assertEqual(keys, ["visit", "order", "promo", "outlet", "other"])

    def test_unknown_screenshot_without_caption_asks(self):
        q = self.ask("@Guzel_Taipova ko'rib bering", photo=True)
        self.assertEqual(q.stage, "ask")
        p = self.prompt()
        self.assertNotIn("ekran rasmi", p["text"])  # rasm bor — qayta so'ralmaydi (M4)
        self.assertIn("zakaz raqami", p["text"])

    def test_known_case_id_not_asked_again(self):
        """M4: xabarda UZ-kod bor — nuqta / zakaz raqami qayta so'ralmaydi."""
        from .clarify import prompt
        q = type("Q", (), {"lang": "uz", "photo_file_id": "", "text": "UZ-00012345 ko'rib bering", "ocr_text": ""})()
        t = prompt(q)
        self.assertNotIn("zakaz raqami", t)
        self.assertIn("ekran rasmi", t)

    def test_button_adds_topic_and_continues_without_second_ask(self):
        q = self.ask()
        self.h().handle(cb(1, f"clr:{q.pk}:visit"))
        q.refresh_from_db()
        self.assertIn("Vizitni boshlab bo'lmayapti", q.text)
        self.assertNotEqual(q.stage, "ask")  # qayta ishlandi (javob yoki xodimga), ikkinchi marta so'ralmadi
        self.assertEqual(sum(1 for m in self.tg.sent if m["buttons"] and str(m["buttons"]).count("clr:")), 1)

    def test_other_users_button_is_refused(self):
        q = self.ask()
        TgUser.objects.create(tg_id=2, name="Boshqa agent")
        self.h().handle(cb(2, f"clr:{q.pk}:order"))
        self.assertIn("savol egasi uchun", self.tg.callbacks[-1])
        q.refresh_from_db()
        self.assertEqual(q.stage, "ask")

    def test_other_button_asks_to_write(self):
        q = self.ask()
        self.h().handle(cb(1, f"clr:{q.pk}:other"))
        q.refresh_from_db()
        self.assertEqual(q.stage, "ask")  # matn kutilmoqda
        self.assertIn("Qisqa yozing", self.tg.callbacks[-1])

    def test_text_answer_continues_normally(self):
        q = self.ask()
        self.h().handle(group_msg(11, 1, PROBLEM))
        q.refresh_from_db()
        self.assertIn(PROBLEM, q.text)
        self.assertNotEqual(q.stage, "ask")

    def test_timeout_15_min_goes_to_staff(self):
        q = self.ask()
        Message.objects.filter(pk=q.pk).update(next_ask_at=timezone.now() - timezone.timedelta(minutes=1))
        self.assertEqual(clarify.timeouts(self.h()), 1)
        q.refresh_from_db()
        self.assertEqual(q.status, Message.ESCALATED)
        self.assertNotEqual(q.stage, "ask")
        self.assertEqual(clarify.timeouts(self.h()), 0)  # bir marta: endi «ask» emas
        self.assertFalse(clarify.due(timezone.now() + timezone.timedelta(hours=1)).exists())

    def test_substantive_question_is_not_clarified(self):
        q = self.ask("Klient qo'shishda STIR xato deb chiqyapti, nima qilish kerak")
        self.assertNotEqual(q.stage, "ask")

    def test_setting_off_no_clarify(self):
        Settings.objects.update(ask_first_prompt=False)
        q = self.ask()
        self.assertNotEqual(q.stage, "ask")

    def test_action_request_with_screenshot_not_clarified(self):
        q = self.ask("Кушиб беринг Навоий СР3", photo=True)
        self.assertNotEqual(q.stage, "ask")
