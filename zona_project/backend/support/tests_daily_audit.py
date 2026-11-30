"""M7: kunlik jonli audit — kunning hamma bot javobi faylga, shubhalilari tepada; admin chatiga bir marta (18:00 dan keyin)."""
import os
import tempfile
from datetime import datetime, time as dtime, timedelta

from django.test import TestCase

from zona.crypto import encrypt

from . import daily_audit
from .models import Bot, Entry, Group, Message, Settings, TgUser
from .resolution import TZ


class DailyAuditTests(TestCase):
    def setUp(self):
        Settings.load()
        self.bot = Bot.objects.create(name="S", token_enc=encrypt("1:x"))
        self.g = Group.objects.create(bot=self.bot, chat_id=-100777, title="ROP Navoi")
        self.agent = TgUser.objects.create(tg_id=701, name="Navoi SR1")
        self.staff = TgUser.objects.create(tg_id=702, name="Guzel")
        self.e = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Moderatsiya",
                                      answer="Nuqta moderatsiyaga yuborilgan, odatda 5-10 daqiqada tasdiqlanadi")
        self.day = datetime.now(TZ).date() - timedelta(days=1)
        self.n = 0

    def q(self, hour, text, stage="faq", answer="Nuqta moderatsiyaga yuborilgan, odatda 5-10 daqiqada tasdiqlanadi", **kw):
        self.n += 1
        at = datetime.combine(self.day, dtime(hour, self.n), tzinfo=TZ)
        m = Message.objects.create(bot=self.bot, group=self.g, chat_id=self.g.chat_id, message_id=100 + self.n, user=self.agent,
                                   kind=Message.QUESTION, text=text, stage=stage, status=Message.ANSWERED, answer_text=answer,
                                   answered_by="bot", **kw)
        Message.objects.filter(pk=m.pk).update(created_at=at, answered_at=at + timedelta(seconds=20))
        m.refresh_from_db()
        return m

    def test_file_flags_and_order(self):
        ok = self.q(9, "Nuqta moderatsiyada", entry=self.e)
        staff = self.q(10, "Tochka chiqmayapti", entry=self.e)
        self.n += 1
        Message.objects.create(bot=self.bot, group=self.g, chat_id=self.g.chat_id, message_id=500, user=self.staff,
                               kind=Message.STAFF, question=staff, text="переподключите, нельзя внутри магазина фотографировать")
        Message.objects.filter(message_id=500).update(created_at=staff.answered_at + timedelta(minutes=2))
        ai = self.q(11, "Klientlar yo'qoldi", stage="ai", answer="Supervayzer marshrutga PRBC orqali qo'shadi va hammasi bo'ladi",
                    entry=self.e)
        bad = self.q(12, "Skidka chiqmayapti", entry=self.e, review="wrong")
        self.q(13, "Yana shuqa", entry=self.e)  # ok dan keyin shu standart bilan yana savol — «agent qaytgan» (ok uchun)
        text, summ = daily_audit.build(self.day)
        self.assertEqual(summ["total"], 5)
        self.assertGreaterEqual(summ["suspicious"], 4)
        self.assertIn("xodim keyin boshqa gap yozgan", text)
        self.assertIn("AI javobi bazaga mos emas", text)
        self.assertIn("👎 / tekshirish", text)
        self.assertIn("agent qaytgan", text)
        self.assertLess(text.index(f"#{staff.pk} "), text.index("## Qolganlari"))
        for m in (ai, bad):
            self.assertLess(text.index(f"#{m.pk} "), text.index("## Qolganlari"))
        with tempfile.TemporaryDirectory() as d:
            fp = daily_audit.write(self.day, text, d)
            self.assertTrue(os.path.exists(fp))
            self.assertTrue(fp.endswith(f"javoblar_{self.day:%Y%m%d}.md"))
        msg = daily_audit.message(self.day, summ, "/x/javoblar.md")
        self.assertIn("bugun 5 bot javobi", msg)
        self.assertNotIn(f"#{ok.pk} Nuqta", msg.split("shubhali")[0])

    def test_tick_once_after_18(self):
        store, sent = {}, []
        get, put = store.get, store.__setitem__
        today = datetime.now(TZ).date()
        with tempfile.TemporaryDirectory() as d:
            early = datetime.combine(today, dtime(17, 30), tzinfo=TZ)
            self.assertFalse(daily_audit.tick(sent.append, now=early, get=get, put=put, path=d))
            late = datetime.combine(today, dtime(18, 5), tzinfo=TZ)
            self.assertTrue(daily_audit.tick(sent.append, now=late, get=get, put=put, path=d))
            self.assertFalse(daily_audit.tick(sent.append, now=late + timedelta(minutes=30), get=get, put=put, path=d))
        self.assertEqual(len(sent), 1)
        self.assertIn("Kunlik audit", sent[0])

    def test_staff_stage_bot_answer_included_and_evening_goes_next_day(self):
        staff = self.q(10, "Skidka yoq", stage="staff", entry=self.e, bot_reply_id=7001, review="wrong")
        late = self.q(19, "Kech savol", entry=self.e)  # 18:00 dan keyin — ertasi kun auditida
        text, summ = daily_audit.build(self.day)
        self.assertIn(f"### #{staff.pk} ", text)
        self.assertNotIn(f"### #{late.pk} ", text)
        text2, _ = daily_audit.build(self.day + timedelta(days=1))
        self.assertIn(f"### #{late.pk} ", text2)
