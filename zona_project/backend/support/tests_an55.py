"""AN55 (PM 09.12 17:00): panel «Xato» ko'rsatkichiga bot javobi bo'lmagan savollar kirmasin. «Qabul qilindi / javob beradi: @X»
ostidagi ⚠️ (29906, 29932, 30006 — `answer_text` bo'sh) — «uzatish / eslatma noto'g'ri», alohida son. Panel «bot» soni bosh sahifa
bilan bir formula (levels.bot_q — AN61)."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from . import levels
from .models import Bot, Group, Message, Settings, TgUser
from .tests_v20 import cb
from .tests_v27 import OpenBase


class WrongCountTests(TestCase):
    def setUp(self):
        cache.clear()
        self.bot = Bot.objects.create(name="b")
        self.group = Group.objects.create(bot=self.bot, chat_id=-500, title="MDLZ ROP", mode="live")
        self.user = TgUser.objects.create(tg_id=77, name="Agent")
        self.n = 0

    def q(self, **kw):
        self.n += 1
        at = timezone.now() - timedelta(hours=2)
        d = dict(bot=self.bot, group=self.group, chat_id=-500, message_id=self.n, user=self.user, kind=Message.QUESTION,
                 text="Nuqta chiqmayapti", status=Message.ANSWERED, stage="faq", answered_by="bot", answer_text="Javob")
        m = Message.objects.create(**{**d, **kw})
        Message.objects.filter(pk=m.pk).update(created_at=at)
        return m

    def panel(self):
        u = get_user_model().objects.create_superuser(f"adm55{self.n}", password="x12345678X")
        c = APIClient()
        c.force_authenticate(u)
        return c.get("/api/support/stats/?days=7").json()["panel"]

    def test_wrong_only_with_bot_answer(self):
        self.q(review="wrong")                                                          # bot javobi xato — «Xato»
        self.q(review="wrong", stage="", status=Message.ESCALATED, answer_text="")      # 29906: ack ostidagi ⚠️
        self.q(review="wrong", stage="", status=Message.ANSWERED, answered_by="Guzel", answer_text="")  # 30006
        self.q()
        qs = Message.objects.filter(kind=Message.QUESTION)
        self.assertEqual(qs.filter(levels.wrong_q()).count(), 1)
        self.assertEqual(qs.filter(levels.misroute_q()).count(), 2)
        p = self.panel()
        self.assertEqual((p["wrong"], p["misroute"]), (1, 2))

    def test_panel_bot_uses_bot_q(self):
        self.q()                                                    # hal qildi
        self.q(status=Message.DRAFTED)                              # yuborilmagan qoralama — kirmaydi (AN61)
        self.q(review="wrong")                                      # «xato» — kirmaydi (AN61)
        self.q(stage="", status=Message.ESCALATED, answer_text="")
        p = self.panel()
        self.assertEqual(p["bot"], 1)


class MisrouteMarkTests(OpenBase):
    def test_ack_wrong_is_misroute(self):
        Settings.objects.update(review_button=True)
        q = self.q(mid=550, stage="", answer_text="")
        Message.objects.filter(pk=q.pk).update(bot_reply_id=77)
        self.h().handle(cb(9, f"bad:{q.id}"))
        q.refresh_from_db()
        self.assertEqual(q.review, "wrong")
        self.assertIn("uzatish", q.review_note)
        self.assertIn("uzatish / mas'ul noto'g'ri", self.tg.callbacks[-1])
        self.assertFalse(q.answer_hidden)                          # «qabul qilindi» xabari yashirilmaydi
        admin = [m for m in self.tg.sent if m["chat"] == 555]
        self.assertTrue(admin and "Uzatish / mas'ul noto'g'ri" in admin[-1]["text"])

    def test_answer_wrong_stays_wrong(self):
        Settings.objects.update(review_button=True)
        q = self.q(mid=551, status=Message.ANSWERED, stage="faq", answered_by="bot", answer_text="Ko'rsatma")
        Message.objects.filter(pk=q.pk).update(bot_reply_id=78)
        self.h().handle(cb(9, f"bad:{q.id}"))
        q.refresh_from_db()
        self.assertEqual((q.review, q.review_note), ("wrong", ""))
        self.assertIn("yashirildi", self.tg.callbacks[-1])
