"""Ertalabki nazorat hisoboti (KOORDINATSIYA T13): kecha savollar, bot hal qildi (hammasi / mustaqil), odamga uzatildi —
mas'ul bo'yicha, 24 soatdan ortiq ochiq savollar (guruh, mas'ul, havola), PRBC vazifalari — ijrochi bo'yicha; test guruhsiz;
09:00 dan keyin, AI hisobotidan keyin, kuniga bir marta."""
from datetime import datetime, time as dtime, timedelta

from django.test import TestCase

from prbc.models import Task
from zona.crypto import encrypt
from zona.models import Member

from . import control_report
from .models import Bot, Entry, Group, Message, Settings, SupportTask, TgUser
from .resolution import TZ


class ControlReportTests(TestCase):
    def setUp(self):
        Settings.load()
        self.bot = Bot.objects.create(name="S", token_enc=encrypt("1:x"), admin_chat_id=555)
        self.g = Group.objects.create(bot=self.bot, chat_id=-100123, title="Samarqand SR")
        self.test = Group.objects.create(bot=self.bot, chat_id=-100999, title="VAZIFALAR", is_test=True)
        self.said = Member.objects.create(name="Saidabror")
        self.entry = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Aksiya chiqmayapti", answer="x",
                                          responsible=self.said)
        today = datetime.now(TZ).date()
        self.now = datetime.combine(today, dtime(10, 0), tzinfo=TZ)
        self.yday = datetime.combine(today - timedelta(days=1), dtime(12, 0), tzinfo=TZ)
        self.n = 0

    def q(self, at, group=None, uid=None, **kw):
        self.n += 1
        u = TgUser.objects.get_or_create(tg_id=uid or 100 + self.n, defaults={"name": f"Agent {self.n}"})[0]
        g = group or self.g
        m = Message.objects.create(bot=self.bot, group=g, chat_id=g.chat_id, message_id=self.n, user=u,
                                   kind=Message.QUESTION, text=kw.pop("text", f"savol {self.n} aksiya"), **kw)
        Message.objects.filter(pk=m.pk).update(created_at=at)
        return m

    def task(self, assignee, due=None, msg=None, status="new"):
        self.n += 1
        st = SupportTask.objects.create(message=msg, assignee=assignee) if msg is not None else None
        return Task.objects.create(prbc_id=self.n, title="t", kind=Task.OURS, status_category=status, assignee=assignee,
                                   due_at=due, support_task=st)

    def test_report_numbers_owner_open_and_prbc(self):
        self.q(self.yday, stage="faq", status=Message.ANSWERED)
        self.q(self.yday + timedelta(minutes=5), stage="template", status=Message.ANSWERED)
        self.q(self.yday + timedelta(minutes=9), status=Message.ESCALATED, entry=self.entry)
        self.q(self.yday, group=self.test, status=Message.ESCALATED, entry=self.entry)  # test guruh — hisobsiz
        self.q(self.yday, stage="dup")  # takror — hisobsiz
        old = self.q(self.now - timedelta(hours=40), status=Message.ESCALATED, text="Klient 1C'da chiqmayapti")
        self.task("Xusniddin", msg=old)
        self.task("Saidabror", due=self.now - timedelta(hours=2))
        self.task("Jahongir")
        self.task("Jahongir", status="done")
        tmsg = self.q(self.now - timedelta(hours=40), group=self.test, status=Message.ESCALATED)
        self.task("Saidabror", due=self.now - timedelta(hours=2), msg=tmsg)  # test guruh vazifasi — hisobsiz

        text = control_report.build(now=self.now)
        self.assertIn("Savollar:</b> 3", text)
        self.assertIn("hammasi 2/3 (67%)", text)
        self.assertIn("mustaqil 2/3 (67%)", text)
        self.assertIn("odamga uzatildi: 1", text)
        self.assertIn("– Saidabror: 1", text)
        self.assertIn("24 soatdan ortiq ochiq:</b> 1", text)
        self.assertIn(">40 soat</a>", text)
        self.assertIn('href="https://t.me/c/123/', text)
        self.assertIn("Xusniddin — Klient 1C&#x27;da chiqmayapti", text)
        self.assertNotIn("VAZIFALAR", text)
        self.assertIn("ochiq 3, muddati o'tgan 1", text)
        self.assertIn("– Saidabror: ochiq 1, muddati o'tgan 1", text)
        self.assertIn("– Jahongir: ochiq 1, muddati o'tgan 0", text)

    def test_tick_once_after_ai_report(self):
        store, sent = {}, []
        kw = {"get": store.get, "put": store.__setitem__}
        early = self.now.replace(hour=8, minute=50)
        self.assertFalse(control_report.tick(sent.append, now=early, **kw))
        self.assertFalse(control_report.tick(sent.append, now=self.now.replace(hour=9, minute=5), **kw))  # AI hali yo'q
        store["summary_day"] = self.now.strftime("%Y-%m-%d")
        self.assertTrue(control_report.tick(sent.append, now=self.now.replace(hour=9, minute=6), **kw))
        self.assertFalse(control_report.tick(sent.append, now=self.now.replace(hour=12), **kw))
        self.assertEqual(len(sent), 1)
        self.assertIn("Nazorat hisoboti", sent[0])

    def test_tick_without_ai_report_after_an_hour(self):
        store, sent = {}, []
        self.assertTrue(control_report.tick(sent.append, now=self.now.replace(hour=10, minute=1), get=store.get,
                                            put=store.__setitem__))

    def test_command_prints(self):
        import io

        from django.core.management import call_command
        out = io.StringIO()
        call_command("support_control_report", "--date", self.yday.date().isoformat(), stdout=out)
        self.assertIn("Nazorat hisoboti", out.getvalue())
