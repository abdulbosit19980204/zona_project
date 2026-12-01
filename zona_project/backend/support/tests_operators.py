"""NAVBAT 12 (PM 01.12 17:30), guruh profili «operators»: O1 — EXT mas'ul emas, toifa mas'ullari va yozuvlar alohida; O3 — davom xabarlari
bitta holat; O4 — ommaviy nosozlik kartasi. Agentlar guruhida hech narsa o'zgarmaydi."""
from unittest import mock

from django.core.cache import cache
from django.utils import timezone

from zona.models import Department, Member, TeamContact

from . import control_report, engine, operators, tasks
from .models import Entry, Group, Message, Settings, SupportTask
from .tests import group_msg
from .tests_v21 import ThreadBase

Q28819 = "В базе Nonfood выходят заказы всех регионов"


class Base(ThreadBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        dep = Department.objects.create(name="IT")
        mk = lambda n, tg, lvl="L1", team=False: Member.objects.create(name=n, role="x", department=dep, level=lvl, telegram=tg, is_team=team)  # noqa: E731
        self.said, self.xus, self.timur, self.jah = mk("Saidabror", "StargroupSaid"), mk("Xusniddin", "ganiyevxusniddin"), mk("Timur", "timurdoskabilov", "L3"), mk("Jahongir", "Jo6777")
        self.pt = mk("Pro-target", "", "EXT", True)
        TeamContact.objects.create(member=self.pt, name="Guzel Taipova", telegram="Guzel_Taipova")
        self.devs = mk("Dasturchilar jamoasi", "", "L3", True)
        TeamContact.objects.create(member=self.devs, name="Ulug'bek", telegram="stargroupUlugbek")
        it = mk("IT support (umumiy akkaunt)", "", "L1", True)
        TeamContact.objects.create(member=it, name="STAR GROUP | IT SUPPORT", telegram="IT_StarGroup", operator=self.xus)
        Settings.objects.update(tasks_enabled=True, task_mode="api", task_all_escalated=True, ai_enabled=False, escalation_ack=True, mention_responsible=True,
                                category_owners={"order": self.pt.pk, "client": self.pt.pk, "visit": self.pt.pk, "promo": self.said.pk, "network": self.jah.pk},
                                category_backups={"promo": self.pt.pk},
                                operator_owners={"order": self.said.pk, "client": self.said.pk, "payment": self.devs.pk, "network": self.timur.pk},
                                operator_backups={"network": self.jah.pk})
        self.h().handle(group_msg(1, 999, "salom"))
        self.group = Group.objects.get(chat_id=-100)
        self.profile("operators")

    def profile(self, p):
        Group.objects.filter(pk=self.group.pk).update(profile=p)
        self.group.refresh_from_db()

    def ask(self, mid, uid, text, **kw):
        with mock.patch("support.runner.ocr.read_text", return_value=""):
            self.h().handle(group_msg(mid, uid, text, **kw))
        return Message.objects.filter(message_id=mid).first()


class ProfileTests(Base):
    def test_owner_by_profile(self):
        self.assertEqual(engine.category_owner("order", group=self.group), self.said)
        self.assertEqual(engine.category_owner("visit", group=self.group), self.xus)      # umumiy mas'ul EXT — birinchi liniya
        self.assertEqual(engine.category_owner("promo", group=self.group), self.said)
        self.assertIsNone(engine.category_backup("promo", group=self.group))              # zaxira EXT
        self.assertEqual(engine.category_owner("order"), self.pt)                          # agentlar — avvalgidek
        self.assertEqual(engine.category_backup("promo"), self.pt)
        self.assertIsNone(engine.category_owner("", group=self.group))

    def test_28819_goes_to_said_not_guzel(self):
        q = self.ask(10, 1, Q28819)
        texts = str(self.tg.sent)
        self.assertNotIn("Guzel", texts)
        self.assertIn("StargroupSaid", texts)
        self.assertEqual(SupportTask.objects.get(message=q).assignee, "StargroupSaid")

    def test_agents_group_is_unchanged(self):
        self.profile("agents")
        q = self.ask(11, 2, Q28819)
        self.assertIn("Guzel_Taipova", str(self.tg.sent))
        self.assertFalse(SupportTask.objects.filter(message=q).exists())                   # EXT

    def test_entry_audience(self):
        op = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, audience="operators", responsible=self.said, title="Operator: begona zakazlar",
                                  triggers=["выходят заказы всех регионов"], answer="Filtrda «Организация»ni tanlang.")
        ag = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, audience="agents", responsible=self.pt, title="Agent: vizit",
                                  triggers=["визит не открывается"], answer="Vizitni yoping.")
        with engine.group_profile(self.group):
            self.assertEqual(engine.decide(Q28819, "ru").entry, op)
            self.assertNotEqual(engine.decide("визит не открывается у меня", "ru").entry, ag)
        self.assertNotEqual(engine.decide(Q28819, "ru").entry, op)                         # agentlar guruhida ko'rinmaydi
        self.assertEqual(engine.decide("визит не открывается у меня", "ru").entry, ag)

    def test_ext_entry_owner_is_replaced(self):
        Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, responsible=self.pt, creates_task=True, title="Moderatsiya", triggers=["модерация не проходит"], answer="Kuting.")
        with engine.group_profile(self.group):
            d = engine.decide("модерация не проходит заказ", "ru")
        self.assertNotIn("EXT", [r["level"] for r in d.responsible])
        self.assertFalse(tasks.is_external(d))

    def test_ai_naming_pro_target_goes_to_human(self):
        Settings.objects.update(ai_enabled=True, ai_primary=True)
        fake = {"text": "Bu savolni Pro-target jamoasi hal qiladi, ularga skrinshot yuboring.", "confidence": 95, "needs_human": False, "reason": "", "meta": {}}
        with mock.patch.object(engine, "ai_answer", return_value=fake):
            with engine.group_profile(self.group):
                self.assertTrue(engine.decide("Hisobot oynasida ustunlar joyi almashib qolgan ekan", "uz").needs_human)

    def test_report_owner_uses_profile(self):
        q = self.ask(12, 3, Q28819)
        SupportTask.objects.all().delete()
        Message.objects.filter(pk=q.pk).update(status=Message.ESCALATED, category="order", handler=None)
        start, end = timezone.now() - timezone.timedelta(hours=1), timezone.now() + timezone.timedelta(minutes=1)
        self.assertEqual([w for _q, w in control_report.taskless_inner(start, end)], ["Saidabror"])

    def test_learned_entry_gets_audience(self):
        from .runner import learn
        q = self.ask(13, 4, "Реестрда товар сони нотўғри чиқяпти, нима қилай")
        e, new = learn(q, "Реестрни қайта шакллантиринг: «Заполнить» тугмасини босинг ва сақланг.", "Alisher")
        self.assertTrue(new)
        self.assertEqual(e.audience, "operators")


class FragmentTests(Base):
    def test_photo_and_short_messages_join(self):
        q = self.ask(20, 5, "Наряд койиб булмаябти, ошибка чикяпти")
        for i, t in enumerate(("FOOD", "Фергана", "1 234 567 890", "+")):
            m = self.ask(21 + i, 5, t)
            self.assertEqual((m.kind, m.question_id), (Message.INFO, q.pk), t)
        m = self.ask(26, 5, "", photo=True)
        self.assertEqual(m.question_id, q.pk)
        self.assertEqual(Message.objects.filter(kind=Message.QUESTION).count(), 1)

    def test_other_branch_plus_joins_outage_only(self):
        q = self.ask(30, 6, "1С не работает")
        self.assertEqual(self.ask(31, 7, "+").question_id, q.pk)
        Message.objects.all().delete()
        self.ask(32, 6, "Клиент не выходит в оплатах")
        m = self.ask(33, 7, "FOOD")                                                        # boshqa odamning bo'lagi — nosozlik emas
        self.assertTrue(m is None or m.kind != Message.INFO)

    def test_agents_group_has_no_fragment_rule(self):
        self.profile("agents")
        with mock.patch.object(operators, "handle") as h:
            self.ask(40, 8, "Klient qo'shishda STIR xato deb chiqyapti")
        self.assertFalse(h.called)


class OutageTests(Base):
    def test_three_branches_one_card(self):
        a = self.ask(50, 11, "Базы не работают")
        b = self.ask(51, 12, "1С не работает, Фергана")
        n = len(self.tg.sent)
        c = self.ask(52, 13, "1C ishlamayapti")
        self.assertEqual((c.kind, c.question_id), (Message.INFO, a.pk))
        cards = [m["text"] for m in self.tg.sent[n:]]
        self.assertEqual(len(cards), 1)
        self.assertIn("Массовый сбой", cards[0])
        self.assertIn("@timurdoskabilov @Jo6777", cards[0])
        a.refresh_from_db()
        b.refresh_from_db()
        self.assertEqual((a.category, b.stage, b.question_id), ("network", "dup", a.pk))
        self.assertTrue(hasattr(a, "task"))
        d = self.ask(53, 14, "У нас тоже не работает 1С")                                  # 4-filial — jim qo'shiladi
        self.assertEqual(d.question_id, a.pk)
        self.assertEqual(len(self.tg.sent), n + 1)
        e = self.ask(54, 15, "+")
        self.assertEqual(e.question_id, a.pk)

    def test_two_branches_or_other_topic_is_not_mass(self):
        self.ask(60, 11, "Базы не работают")
        self.ask(61, 12, "1С не работает")
        m = self.ask(62, 13, "Клиент оплатаси чикмаяпти")
        self.assertEqual(m.kind, Message.QUESTION)
        self.assertNotIn("сбой", str(self.tg.sent))

    def test_old_reports_do_not_count(self):
        for i, uid in enumerate((11, 12)):
            q = self.ask(70 + i, uid, "1С не работает")
            Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timezone.timedelta(minutes=40))
        m = self.ask(73, 13, "1C ishlamayapti")
        self.assertEqual(m.kind, Message.QUESTION)

    def test_shadow_group_sends_nothing(self):
        Group.objects.filter(pk=self.group.pk).update(mode="shadow")
        self.tg.sent.clear()
        for i, uid in enumerate((11, 12, 13)):
            self.ask(80 + i, uid, "1С не работает")
        self.assertFalse([m for m in self.tg.sent if m.get("chat") == -100 or "сбой" in str(m)])
        self.assertFalse(SupportTask.objects.exists())
