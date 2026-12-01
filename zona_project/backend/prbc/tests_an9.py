"""AN9 (PM 30.11 17:25): vazifasiz ichki ish bo'lmasin — Done vazifaga tushgan yangi shikoyat vazifani qayta ochadi (28691);
xodim @ bilan ko'rsatgan ichki xodimga vazifa (28677); «hal bo'lmadi» bosilgan vazifasiz savol — toifa egasiga; jonli kartada
1C tomoni kamchiligi — Pro-target emas (28697); tashqi jamoa (EXT) — vazifa yo'q (28705); hisobotda «vazifasiz ichki ish»."""
from datetime import timedelta
from unittest import mock

from django.utils import timezone

from support import engine
from support.models import Entry, Message, Settings, SupportTask
from zona.models import Department, Member

from . import control, outlets, tasks
from .models import Task
from .tests_control import Base
from .tests_outlets import SENT, FakeOutlets


class AN9Tests(Base):
    def setUp(self):
        super().setUp()
        dep = Department.objects.create(name="IT")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1", telegram="StargroupSaid")
        self.pt = Member.objects.create(name="Pro-target", role="ProTarget", department=dep, level="EXT", is_team=True)
        Settings.objects.update(category_owners={"promo": self.said.pk, "price": self.said.pk, "client": self.pt.pk},
                                task_all_escalated=True)

    def test_new_complaint_on_done_task_reopens_it(self):
        q = self.question("Uz-00026479 Не срабатывает скидка на новогодний микс")
        t = self.open_task(q)
        self.fake.task_status[t.prbc_id] = {"name": "Done", "category": "done"}
        tasks.poll(self.conn, self.fake)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "done")
        Task.objects.filter(pk=t.pk).update(completed_at=timezone.now() - timedelta(hours=2))
        dup = self.question("Uz-00026479 скидка всё ещё не срабатывает")
        SupportTask.objects.filter(pk=t.support_task_id).update(duplicates=[dup.pk])
        self.assertEqual(control.push_status(self.conn, self.fake), 1)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "in_progress")
        self.assertIn("🔁 Yana", self.fake.comments[-1][1])
        self.assertIn("всё ещё не срабатывает", self.fake.comments[-1][1])
        self.assertEqual(control.push_status(self.conn, self.fake), 0)  # bir marta

    def test_staff_mention_and_not_solved_open_task_to_internal_only(self):
        q = self.question("Ассалому алайкум, менда 1 трт тадбиркорлиги узгарибди шуни узгартириб берилар илтимос")
        from support import tasks as st_tasks
        self.assertEqual(st_tasks.mentioned_internal("Kilent malumotlari bilan detalni @StargroupSaid  ga yozing"), self.said)
        self.assertIsNone(st_tasks.mentioned_internal("@Guzel_Taipova @anarbekoov"))
        st = st_tasks.owner_task(q, self.said, "staff-mention:Saidabror")
        self.assertIsNotNone(st)
        self.assertEqual(st.assignee, "StargroupSaid")
        # EXT — vazifa yo'q (28705)
        q2 = self.question("Можно узнать причину отклонения", category="client")
        self.assertIsNone(st_tasks.owner_task(q2, self.pt, "not-solved:Pro-target"))
        from support.runner import not_solved_task
        self.assertIsNone(not_solved_task(q2))
        q3 = self.question("Скидка не выходит", category="promo")
        st3 = not_solved_task(q3)
        self.assertIsNotNone(st3)
        self.assertEqual(st3.assignee, "StargroupSaid")

    def test_onec_side_card_owner_not_pro_target(self):
        outlets._cache.clear()
        Entry.objects.create(title="TT protargetda chiqmayapti", kind=Entry.TEMPLATE, status=Entry.APPROVED,
                             triggers=["не появилось"], answer="Moderatsiyani kuting. Проверит **Pro-target**.")
        with mock.patch("prbc.outlets.Client", lambda conn: FakeOutlets([SENT])):
            d = engine.decide("309035202 В программе это точка не появилось?", "ru",
                              text="309035202 В программе это точка не появилось?", live=True)
        self.assertNotIn("СоответствиеТиповТРТ", d.text)  # 1C ichki matni agentga ketmaydi (AN18) — vazifada to'liq
        self.assertIn("(сторона 1С)", d.text)
        self.assertNotIn("Проверит **Pro-target**", d.text)
        self.assertEqual(d.responsible[0]["name"], "Saidabror")
        self.assertTrue(d.needs_human)
        from support import tasks as st_tasks
        need, assignee, _r = st_tasks.decide_task(Message(kind=Message.QUESTION, text="x", status=Message.ESCALATED), d)
        self.assertEqual((need, assignee), (True, "StargroupSaid"))

    def test_report_line_taskless_inner(self):
        from support import control_report
        q = self.question("Скидка не выходит", category="promo")
        self.question("Клиент не появился", category="client")  # EXT — hisobga kirmaydi
        start, end = timezone.now() - timedelta(hours=1), timezone.now() + timedelta(minutes=1)
        rows = control_report.taskless_inner(start, end)
        self.assertEqual([(x.pk, who) for x, who in rows], [(q.pk, "Saidabror")])
        self.assertIn("Vazifasiz ichki ish:</b> 1", "\n".join(control_report._taskless_lines(start, end)))


class AN12Tests(Base):
    """AN12: «In Progress» faqat ichki xodimning mazmunli javobi / reaksiyasi bilan; bot javobi va faqat @belgi — yo'q."""

    def test_bot_answer_or_mention_is_not_staff_touch(self):
        from support import tasks as st_tasks
        q = self.question()
        t = self.open_task(q)
        Message.objects.filter(pk=q.pk).update(answered_by="bot", status=Message.ANSWERED)
        Message.objects.create(bot=self.bot, group=self.group, chat_id=-300, message_id=990, kind=Message.STAFF,
                               question=q, text="@StargroupSaid")
        self.assertEqual(control.push_status(self.conn, self.fake), 0)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "new")
        Message.objects.create(bot=self.bot, group=self.group, chat_id=-300, message_id=991, kind=Message.STAFF,
                               question=q, text="Profilni tekshiryapman, hozir to'g'rilayman")
        self.assertEqual(control.push_status(self.conn, self.fake), 1)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "in_progress")
        self.assertNotIn("bot savolga", self.fake.comments[-1][1])
        self.assertEqual(st_tasks.strip_greeting("Salom aleykum Samarqand SR 4 tochka qo'shilmayapti"),
                         "Samarqand SR 4 tochka qo'shilmayapti")
