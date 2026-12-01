"""AN23 (PM 01.12 17:25): agent 👍 — xato emas (holat hisobi, panel «Xato», shikoyat, kunlik audit); qayta shikoyat yozilgan holat —
bot hal qilmagan (28625 …). «Salom + hudud» bo'lagi — savol emas (28825). Da'vo sabab uzatilgan savollar soni — ertalabki hisobotda."""
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from . import cases, control_report, daily_audit, engine, levels, resolution
from .models import Bot, Entry, Group, Message, Settings, TgUser
from .tests import group_msg
from .tests_v21 import ThreadBase


class CheckIsNotWrongTests(TestCase):
    def setUp(self):
        cache.clear()
        self.bot = Bot.objects.create(name="b")
        self.group = Group.objects.create(bot=self.bot, chat_id=-500, title="MDLZ ROP", mode="live")
        self.user = TgUser.objects.create(tg_id=77, name="Agent")
        self.n = 0

    def q(self, text="Nuqta chiqmayapti", minutes=0, **kw):
        self.n += 1
        at = timezone.now() - timedelta(hours=2) + timedelta(minutes=minutes)
        d = dict(bot=self.bot, group=self.group, chat_id=-500, message_id=self.n, user=self.user, kind=Message.QUESTION, text=text,
                 status=Message.ANSWERED, stage="ai", answered_by="bot", answered_at=at + timedelta(seconds=10), category="client",
                 answer_text="Javob")
        m = Message.objects.create(**{**d, **kw})
        Message.objects.filter(pk=m.pk).update(created_at=at)
        m.refresh_from_db()
        return m

    def test_like_is_solved_but_rules_stay(self):
        liked = self.q(review="check", feedback=1, resolution=Message.YES)
        self.assertTrue(cases.solved([liked]))
        self.assertFalse(resolution.complained(liked))
        self.assertNotIn("bad", daily_audit.flags(liked))
        self.assertFalse(cases.solved([self.q(review="wrong", feedback=-1)]))
        self.assertTrue(resolution.complained(self.q(review="wrong")))
        esc = self.q(review="check", feedback=1, status=Message.ESCALATED)         # 👍 o'zi «hal qildi» qilmaydi (28838 oilasi)
        self.assertFalse(cases.solved([esc]))
        staff = self.q(review="check", feedback=1)
        Message.objects.create(bot=self.bot, group=self.group, chat_id=-500, message_id=900, kind=Message.STAFF, question=staff, text="Вопрос решен, проверьте")
        self.assertFalse(cases.solved([staff]))

    def test_repeated_complaint_is_not_solved(self):
        """28625 (👍) → 28628 «Yana shuqa bolib qolyaptiku» → 28652 → 28675 «Nimaga shuqa kop bolyapti»."""
        a = self.q("tochka qoshdimda podkulucheniyada sariq bolib qoldi", review="check", feedback=1)
        b = self.q("Yana shuqa bolib qolyaptiku", minutes=15)
        self.assertTrue(cases.solved([a]))
        self.assertFalse(cases.solved([a, b]))
        c = self.q("Rahmat, endi ikkinchi nuqta", minutes=15)
        self.assertTrue(cases.solved([a, c]))

    def test_panel_counts_wrong_and_liked_separately(self):
        self.q(review="check", feedback=1)
        self.q(review="check", feedback=1)
        self.q(review="wrong", feedback=-1)
        u = get_user_model().objects.create_superuser("adm23", password="x12345678X")
        c = APIClient()
        c.force_authenticate(u)
        panel = c.get("/api/support/stats/?days=7").json()["panel"]
        self.assertEqual((panel["wrong"], panel["liked"]), (1, 2))

    def test_claim_line_in_morning_report(self):
        self.q("Ustun joyini o'zgartiring", timing={"claim": 1, "decide": 5})
        self.q("Oddiy savol", timing={"decide": 5})
        lines = control_report._claim_lines(Message.objects.filter(kind=Message.QUESTION))
        self.assertIn("</b> 1", lines[0])
        self.assertIn("Ustun joyini", lines[1])
        self.assertEqual(control_report._claim_lines(Message.objects.none()), [])


class GreetRegionTests(TestCase):
    def test_fragment(self):
        for t in ("Ассалому алайкум.\nСамарканд к33.", "Нукус к3", "Assalomu aleykum k100 buxara", "Здравствуйте, самарканд к66", "Denov k1", "Jizzax viloyati K2"):
            self.assertTrue(engine.greet_region(t), t)
        for t in ("Ассалому алайкум.\nСамарканд к33.", "Assalomu aleykum k100 buxara", "Здравствуйте, самарканд к66"):
            self.assertEqual(levels.not_question(Message(kind=Message.QUESTION, text=t)), "bo'lak", t)
        self.assertEqual(levels.not_question(Message(kind=Message.QUESTION, text="Sr-7")), "")      # yakka pozivnoy — L1 hisobi avvalgidek
        for t in ("Самарканд к33 акция не работает", "К5 Фаргона визит очилмаяпти", "Ассалому алайкум", "Самарканд к33?", "Нукус к3 посмотрите пожалуйста", "SR4 ga magazin qo'shing"):
            self.assertFalse(engine.greet_region(t), t)
        self.assertEqual(levels.not_question(Message(kind=Message.QUESTION, text="Нукус к3", photo_file_id="x")), "")


class ClaimMarkTests(ThreadBase):
    def test_claim_is_marked_in_timing(self):
        cache.clear()
        Settings.objects.update(ai_enabled=True, ai_primary=True)
        data = {"answer": "Ustunlar joyi o'zgartirildi.", "confidence": 0.95, "needs_human": False, "reason": ""}
        with mock.patch("zona.ai.service.run", return_value=(data, {})), mock.patch.object(engine, "ai_quota_left", return_value=10):
            self.h().handle(group_msg(700, 1, "Umumiy hisobotdagi ustunlar joyini almashtirish kerak edi"))
        q = Message.objects.get(message_id=700)
        self.assertEqual((q.status, q.timing.get("claim")), (Message.ESCALATED, 1))
        self.assertFalse(Entry.objects.filter(answer__contains="Ustunlar joyi o'zgartirildi").exists())
