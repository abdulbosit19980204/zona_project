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


class Base(TestCase):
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


class ControlReportTests(Base):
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


class ControlReportOwnersAN29Tests(Base):
    """AN29: 02.12 09:01 `_Owners.category` NameError (O1) — uzatilgan, toifali savol bo'lsa hisobot har kuni yiqilardi va
    `control_day` yuborishdan oldin qo'yilgani uchun qayta urinilmasdi."""

    def setUp(self):
        super().setUp()
        self.ops = Group.objects.create(bot=self.bot, chat_id=-100777, title="Операторы Star Group", profile="operators")
        self.pt = Member.objects.create(name="Pro-target", level="EXT", is_team=True)
        Settings.objects.update(category_owners={"order": self.pt.pk}, operator_owners={"order": self.said.pk})

    def test_build_with_categorised_escalation_by_group_profile(self):
        self.q(self.yday, status=Message.ESCALATED, category="order")                       # agentlar — umumiy mas'ul
        self.q(self.yday, group=self.ops, status=Message.ESCALATED, category="order")       # operatorlar (guruh 20) — operator mas'uli
        self.q(self.now - timedelta(hours=30), group=self.ops, status=Message.ESCALATED, category="order", text="Nonfood zakaz")
        text = control_report.build(now=self.now)
        self.assertIn("– Pro-target: 1", text)
        self.assertIn("– Saidabror: 2", text)                                                 # 30 soat oldingi ham kecha
        self.assertIn("Saidabror — Nonfood zakaz", text)
        control_report.build(now=self.now, day=self.now.date())                              # bugungi kun ham xatosiz

    def test_owner_cache_is_per_profile_and_ignores_thread_profile(self):
        from .engine import group_profile
        o = control_report._Owners()
        with group_profile(self.ops):                                                       # oqimda qolgan profil ta'sir qilmasin
            self.assertEqual(o.category("order"), "Pro-target")
        self.assertEqual(o.category("order", self.ops), "Saidabror")
        self.assertEqual(o.category("order", self.g), "Pro-target")
        self.assertEqual(o.category(""), "")

    def test_tick_retries_then_reports_error_once(self):
        from unittest import mock
        store, sent = {"summary_day": self.now.strftime("%Y-%m-%d")}, []
        kw = {"get": store.get, "put": store.__setitem__}
        at = lambda m: self.now.replace(hour=9, minute=m)  # noqa: E731
        with mock.patch.object(control_report, "build", side_effect=NameError("name 'q' is not defined")), \
                self.assertLogs("support", "ERROR"):
            self.assertFalse(control_report.tick(sent.append, now=at(1), **kw))
            self.assertNotIn("control_day", store)                                          # kun belgilanmadi — qayta urinadi
            self.assertFalse(control_report.tick(sent.append, now=at(3), **kw))             # oraliq hali o'tmagan
            self.assertEqual(store["control_fail"]["n"], 1)
            self.assertFalse(control_report.tick(sent.append, now=at(7), **kw))
            self.assertFalse(control_report.tick(sent.append, now=at(13), **kw))
        self.assertEqual(store["control_day"], self.now.strftime("%Y-%m-%d"))
        self.assertEqual(len(sent), 1)
        self.assertIn("Nazorat hisoboti bugun yuborilmadi (3 urinish)", sent[0])
        self.assertIn("NameError", sent[0])
        self.assertFalse(control_report.tick(sent.append, now=at(30), **kw))
        self.assertEqual(len(sent), 1)

    def test_tick_recovers_on_second_try(self):
        from unittest import mock
        store, sent = {"summary_day": self.now.strftime("%Y-%m-%d")}, []
        kw = {"get": store.get, "put": store.__setitem__}
        real = control_report.build
        with mock.patch.object(control_report, "build", side_effect=[RuntimeError("database is locked"), real(self.now)]), \
                self.assertLogs("support", "ERROR"):
            self.assertFalse(control_report.tick(sent.append, now=self.now.replace(hour=9, minute=1), **kw))
            self.assertTrue(control_report.tick(sent.append, now=self.now.replace(hour=9, minute=6), **kw))
        self.assertEqual(len(sent), 1)
        self.assertIn("Nazorat hisoboti", sent[0])
        self.assertFalse(control_report.tick(sent.append, now=self.now.replace(hour=11), **kw))


class OwnerNamesTests(Base):
    """PM 02.12 12:35 (P2): bir odam ikki qatorda chiqmasin — «Said Abror: 6» (PRBC ijrochi nomi) va «Saidabror: 1» (toifa mas'uli);
    PRBC'dagi to'liq F.I.Sh. va umumiy akkaunt («STAR GROUP | IT SUPPORT») — xodim nomi bilan."""

    def setUp(self):
        super().setUp()
        from zona.models import TeamContact
        self.said.telegram = "StargroupSaid"
        self.said.save()
        self.xus = Member.objects.create(name="Xusniddin", telegram="ganiyevxusniddin")
        it = Member.objects.create(name="IT support (umumiy akkaunt)", is_team=True)
        self.itc = TeamContact.objects.create(member=it, name="STAR GROUP | IT SUPPORT", telegram="IT_StarGroup", operator=self.xus)

    def test_one_name_per_person(self):
        a = self.q(self.yday, status=Message.ESCALATED)
        st = SupportTask.objects.create(message=a, assignee="StargroupSaid")
        Task.objects.create(prbc_id=901, title="t", kind=Task.OURS, status_category="new", assignee="Said Abror", support_task=st)
        b = self.q(self.yday, status=Message.ESCALATED, entry=self.entry)                 # yozuv mas'uli — Saidabror
        c = self.q(self.yday, status=Message.ESCALATED)
        st2 = SupportTask.objects.create(message=c, assignee="IT_StarGroup")
        Task.objects.create(prbc_id=902, title="t", kind=Task.OURS, status_category="new", assignee="STAR GROUP | IT SUPPORT", support_task=st2)
        d = self.q(self.yday, status=Message.ESCALATED)
        st3 = SupportTask.objects.create(message=d, assignee="ganiyevxusniddin")
        Task.objects.create(prbc_id=903, title="t", kind=Task.OURS, status_category="new", assignee="G‘ANIYEV XUSNIDDIN RUSTAM O‘G‘LI", support_task=st3)
        text = control_report.build(now=self.now)
        self.assertIn("– Saidabror: 2", text)
        self.assertIn("– Xusniddin: 2", text)
        for bad in ("Said Abror", "G‘ANIYEV", "STAR GROUP | IT SUPPORT"):
            self.assertNotIn(bad, text, bad)
        self.assertIn("– Xusniddin: ochiq 2", text)                                          # PRBC vazifalari bo'limi ham
        e = self.q(self.yday, status=Message.ESCALATED)                                    # tanlangan @stargroupUlugbek bog'lanmagan —
        st4 = SupportTask.objects.create(message=e, assignee="stargroupUlugbek")           # PRBC'da Xusniddinga tushgan (AN24)
        Task.objects.create(prbc_id=904, title="t", kind=Task.OURS, status_category="new", assignee="G‘ANIYEV XUSNIDDIN RUSTAM O‘G‘LI", support_task=st4)
        text = control_report.build(now=self.now)
        self.assertIn("– Xusniddin: 3", text)
        self.assertNotIn("G‘ANIYEV", text)
        self.assertEqual(b.status, Message.ESCALATED)

    def test_team_contact_owner_and_unknown_tg(self):
        from .engine import ContactOwner
        self.assertEqual(control_report.person_name(ContactOwner(self.itc)), "Xusniddin")
        self.assertIsNone(control_report.member_by_tg("stargroupUlugbek"))
        self.assertEqual(control_report.member_by_tg("@ganiyevxusniddin"), self.xus)


class BotUpdateRetryTests(TestCase):
    """AN34 (1): 01.12 20:01 «database is locked» — Bot holati yozuvi qayta urinadi, so'rov sikli yiqilmaydi."""

    def test_retries_on_lock_then_gives_up_quietly(self):
        from unittest import mock

        from django.db import OperationalError

        from . import runner
        bot = Bot.objects.create(name="S", token_enc=encrypt("1:x"))
        real = runner.Bot.objects.filter
        calls = {"n": 0}

        def flaky(*a, **k):
            qs = real(*a, **k)
            calls["n"] += 1
            if calls["n"] < 3:
                m = mock.Mock()
                m.update.side_effect = OperationalError("database is locked")
                return m
            return qs
        with mock.patch.object(runner.Bot.objects, "filter", side_effect=flaky), mock.patch.object(runner.time, "sleep"):
            self.assertEqual(runner._bot_update(bot.pk, last_error="x"), 1)
        self.assertEqual(Bot.objects.get(pk=bot.pk).last_error, "x")
        m = mock.Mock()
        m.update.side_effect = OperationalError("database is locked")
        with mock.patch.object(runner.Bot.objects, "filter", return_value=m), mock.patch.object(runner.time, "sleep"), \
                self.assertLogs("support", "WARNING"):
            self.assertEqual(runner._bot_update(bot.pk, last_error="y"), 0)
