"""AN37 (PM 02.12 17:30): «Bu — yuqoridagi holatning o'zi» noto'g'ri qo'llangan — 28885 (02.12 11:30) kechagi 17:15 javobiga bog'langan;
28870 (10:59) — kartadan 34 daqiqa keyin yana skrin, bot yana «o'sha holat». Endi: faqat shu Toshkent kuni ichida va ≤ 3 soat;
10 daqiqadan keyin takror yoki oldingi javob o'zi «o'sha holat» bo'lsa — hal bo'lmagan, mas'ulga. 28916 (5 daqiqa) — avvalgidek."""
from datetime import datetime, timedelta, timezone as dt_tz
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from . import engine
from .models import Bot, Entry, Message, TgUser
from .runner import REPEAT_SHORT, is_repeat_short, repeat_card, repeat_complaint

UTC5 = dt_tz(timedelta(hours=5))
FULL = "Nuqta moderatsiyaga yuborildi — bu odatiy holat.\nMuddat: 5-10 daqiqa."
CARD = ("📋 Skrinshotdagi nuqta bo'yicha arizangiz (PRBC, jonli):\n🏪 «\"KUMUSHBONU FARM\" MCHJ»\n🟢 Ariza: **1C da yaratildi**\n"
        "🟢 Marshrut: **Marshrutda**")


class Base(TestCase):
    def setUp(self):
        self.bot = Bot.objects.create(name="S")
        self.u = TgUser.objects.create(tg_id=4702, name="Agent")
        self.e = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, title="Moderatsiya", answer="Moderatsiyada")
        self.n = 0

    def at(self, h, m, day=2):
        return datetime(2026, 12, day, h, m, tzinfo=UTC5)

    def ask(self, when, text="", answer=None, card=False):
        self.n += 1
        q = Message.objects.create(bot=self.bot, chat_id=-1, message_id=self.n, user=self.u, kind=Message.QUESTION, text=text)
        upd = {"created_at": when}
        if answer is not None:
            upd.update(entry=None if card else self.e, stage="prbc" if card else "image", status=Message.ANSWERED, answered_by="bot",
                       answer_text=answer)
        Message.objects.filter(pk=q.pk).update(**upd)
        q.refresh_from_db()
        return q

    def dec(self):
        return engine.Decision("image", self.e, 95, FULL, False, [])

    def card_dec(self):
        return engine.Decision("prbc", None, 100, CARD, False, [], live=CARD)


class RepeatWindowTests(Base):
    def test_28885_yesterday_answer_is_not_same_situation(self):
        self.ask(self.at(17, 15, day=1), "doʻkon qoshtim pragmada chiqmayapti", answer=FULL)
        d = repeat_complaint(self.ask(self.at(11, 30), "shu dokon qoshtim chiqmaypdi"), self.dec())
        self.assertEqual((d.text, d.needs_human), (FULL, False))                       # yangi to'liq javob

    def test_older_than_3_hours_is_full_answer(self):
        self.ask(self.at(8, 10), "moderatsiya", answer=FULL)
        d = repeat_complaint(self.ask(self.at(11, 30), "yana moderatsiya"), self.dec())
        self.assertEqual(d.text, FULL)

    def test_28916_quick_resend_keeps_short(self):
        self.ask(self.at(12, 44), "Шуни кушип беринг", answer=FULL)
        d = repeat_complaint(self.ask(self.at(12, 49), "Нимага атказ килопти"), self.dec())
        self.assertFalse(d.needs_human)
        self.assertTrue(is_repeat_short(d.text))

    def test_repeat_after_10_minutes_goes_to_human(self):
        self.ask(self.at(10, 25), "moderatsiya", answer=FULL)
        d = repeat_complaint(self.ask(self.at(10, 59), "yana moderatsiya"), self.dec())
        self.assertTrue(d.needs_human)
        self.assertIn("AN37", d.note)

    def test_after_short_answer_any_repeat_goes_to_human(self):
        short = REPEAT_SHORT["uz"].format(at="12:44", line="Nuqta moderatsiyaga yuborildi")
        self.ask(self.at(12, 49), "moderatsiya", answer=short)
        d = repeat_complaint(self.ask(self.at(12, 52), "yana"), self.dec())
        self.assertTrue(d.needs_human)


class RepeatCardTests(Base):
    def test_28870_same_card_after_34_minutes_goes_to_human(self):
        self.ask(self.at(10, 25), answer=CARD, card=True)
        q = self.ask(self.at(10, 59))
        d = self.card_dec()
        self.assertTrue(repeat_card(q, d))
        self.assertTrue(d.needs_human)

    def test_same_card_quick_resend_is_short(self):
        self.ask(self.at(10, 25), answer=CARD, card=True)
        q = self.ask(self.at(10, 29))
        d = self.card_dec()
        self.assertTrue(repeat_card(q, d))
        self.assertFalse(d.needs_human)
        self.assertTrue(is_repeat_short(d.text))

    def test_same_card_yesterday_is_full(self):
        self.ask(self.at(17, 15, day=1), answer=CARD, card=True)
        d = self.card_dec()
        self.assertFalse(repeat_card(self.ask(self.at(9, 5)), d))
        self.assertEqual(d.text, CARD)


class FollowupAfterShortTests(Base):
    def test_followup_after_short_answer_skips_ai(self):
        from .runner import Handler
        short = REPEAT_SHORT["ru"].format(at="10:25", line="🏪 «KUMUSHBONU FARM»")
        root = self.ask(timezone.now() - timedelta(minutes=5), "", answer=short)
        info = Message.objects.create(bot=self.bot, chat_id=-1, message_id=99, user=self.u, kind=Message.INFO, question=root, text="Ещё не вышло")
        h = Handler(self.bot, mock.Mock())
        with mock.patch("support.engine.followup") as fu, mock.patch("support.tasks.maybe_create") as mc:
            h._reanswer_in(root, info.pk)
        fu.assert_not_called()                                                          # AI qayta javob bermaydi
        root.refresh_from_db()
        self.assertEqual(root.status, Message.ESCALATED)                                # mas'ulga
        mc.assert_called_once()
