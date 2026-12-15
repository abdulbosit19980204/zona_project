"""AN56 (PM 09.12 17:00): SupportTask holati va ijrochisi PRBC'dan orqada. (a) PRBC'da qayta ochilgan vazifa (ST254 / TASK-3744)
botda ham ochiq, bot uni eski «hal bo'ldi» bilan qayta yopmaydi; (b) PRBC'da qo'lda almashtirilgan ijrochi (ST257 / TASK-3748) bot
vazifasiga ham; (c) «kim yopdi»: bot (egasining PRBC akkaunti bilan) / ijrochi / boshqa — tezlik statistikasiga faqat ijrochi o'zi."""
from datetime import timedelta

from django.utils import timezone

from support import resolution
from support.models import Message, SupportTask
from zona.models import Department, Member

from . import control, tasks
from .models import Person, Task
from .tests_control import Base

LIVE = {"name": "In Progress", "category": "in_progress"}
DONE = {"name": "Done", "category": "done"}


class An56Base(Base):
    def bot_closed(self, text="Профиль не завершается"):
        """Savol egasi «hal bo'ldi» -> bot PRBC'da Done (pushed) -> poll hisobot yozadi."""
        q = self.question(text)
        t = self.open_task(q)
        resolution.mark(q, Message.YES, "savol egasi")
        control.push_status(self.conn, self.fake)
        tasks.poll(self.conn, self.fake)
        t.refresh_from_db()
        self.assertEqual((t.status_category, (t.sync or {}).get("pushed")), ("done", "done"))
        self.assertTrue(t.report)
        return q, t

    def reopen_in_prbc(self, t, ago=timedelta(hours=2)):
        Task.objects.filter(pk=t.pk).update(checked_at=timezone.now() - ago)
        self.fake.task_status[t.prbc_id] = dict(LIVE)
        tasks.poll(self.conn, self.fake)
        t.refresh_from_db()
        return t


class ReopenTests(An56Base):
    def test_reopened_in_prbc_is_open_in_bot(self):
        q, t = self.bot_closed()
        st = SupportTask.objects.get(pk=t.support_task_id)
        self.assertEqual(st.status, SupportTask.DONE)
        t = self.reopen_in_prbc(t)
        st.refresh_from_db()
        self.assertEqual(t.status_category, "in_progress")
        self.assertEqual((t.report, t.completed_by), ({}, ""))
        self.assertNotIn("pushed", t.sync)
        self.assertEqual(t.sync["reopens"], 1)
        self.assertEqual(st.status, SupportTask.SENT)
        self.assertIn("qayta ochildi", st.reply)

    def test_old_yes_does_not_close_again(self):
        q, t = self.bot_closed()
        t = self.reopen_in_prbc(t)
        for _ in range(2):
            control.push_status(self.conn, self.fake)
            tasks.poll(self.conn, self.fake)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "in_progress")  # qayta ochilishdan oldingi «hal bo'ldi» yopmaydi
        Message.objects.filter(pk=q.pk).update(resolved_at=timezone.now() + timedelta(minutes=1))  # yangi «hal bo'ldi»
        control.push_status(self.conn, self.fake)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "done")

    def test_recheck_is_rate_limited(self):
        _q, t = self.bot_closed()
        t = self.reopen_in_prbc(t, ago=timedelta(minutes=5))  # 5 daqiqa oldin tekshirilgan — hali qayta o'qilmaydi
        self.assertEqual(t.status_category, "done")
        Task.objects.filter(pk=t.pk).update(completed_at=timezone.now() - timedelta(days=4))  # 3 kundan eski — o'qilmaydi
        t = self.reopen_in_prbc(t)
        self.assertEqual(t.status_category, "done")

    def test_done_again_after_reopen_rebuilds_report(self):
        _q, t = self.bot_closed()
        t = self.reopen_in_prbc(t)
        self.fake.task_status[t.prbc_id] = dict(DONE)
        sent = len(self.tg.sent)
        tasks.poll(self.conn, self.fake)
        t.refresh_from_db()
        self.assertTrue(t.report)
        self.assertEqual(tasks.closed_by(t)[0], "other")  # endi odam yopdi (fake tarix: Said Abror), bot emas
        self.assertEqual(SupportTask.objects.get(pk=t.support_task_id).status, SupportTask.DONE)
        # birinchi Done'ni bot yopgan (savol egasi «hal bo'ldi») — guruhga yozilmagan; qayta ochilib bajarilgani — bir marta
        self.assertEqual(sum("bajarildi" in str(m).lower() for m in self.tg.sent[sent:]), 1)
        tasks.poll(self.conn, self.fake)
        Task.objects.filter(pk=t.pk).update(checked_at=timezone.now() - timedelta(hours=2))
        tasks.poll(self.conn, self.fake)
        self.assertEqual(sum("bajarildi" in str(m).lower() for m in self.tg.sent[sent:]), 1)


class AssigneeSyncTests(An56Base):
    def setUp(self):
        super().setUp()
        dep = Department.objects.create(name="IT")
        self.xm = Member.objects.create(name="Xusniddin", role="r", department=dep, telegram="ganiyevxusniddin")
        Person.objects.filter(prbc_user=167).update(member=self.xm)

    def test_prbc_assignee_change_follows(self):
        q = self.question()
        t = self.open_task(q)
        SupportTask.objects.filter(pk=t.support_task_id).update(assignee="StargroupSaid")
        tasks.poll(self.conn, self.fake)
        self.assertEqual(SupportTask.objects.get(pk=t.support_task_id).assignee, "ganiyevxusniddin")
        t.refresh_from_db()
        self.assertEqual(t.sync["assignee_pid"], 167)

    def test_same_person_via_shared_account_unchanged(self):
        self.conn.assignee_map = {"IT_StarGroup": 167}
        self.conn.save()
        q = self.question()
        t = self.open_task(q)
        SupportTask.objects.filter(pk=t.support_task_id).update(assignee="IT_StarGroup")
        tasks.poll(self.conn, self.fake)
        self.assertEqual(SupportTask.objects.get(pk=t.support_task_id).assignee, "IT_StarGroup")


class ClosedByTests(An56Base):
    def test_kinds_report_and_stats(self):
        _q, t = self.bot_closed()
        self.assertEqual(tasks.closed_by(t), ("bot", "bot (savol hal bo'ldi)"))
        self.assertIn("yopdi: bot (savol hal bo'ldi)", SupportTask.objects.get(pk=t.support_task_id).reply)
        q2 = self.question("Boshqa savol")
        t2 = self.open_task(q2)
        self.fake.task_status[t2.prbc_id] = dict(DONE)
        tasks.poll(self.conn, self.fake)
        t2.refresh_from_db()
        self.assertEqual(tasks.closed_by(t2), ("other", "Said Abror"))  # ijrochi «User 167», yopgan — Said Abror
        row = next(r for r in tasks.stats() if r["name"] == "User 167")
        self.assertEqual((row["done"], row["closed_bot"], row["closed_other"], row["avg_minutes"]), (2, 1, 1, None))
        Task.objects.filter(pk=t2.pk).update(people=[{"id": 51, "name": "Said Abror", "role": "assignee"}], assignee="Said Abror",
                                             prbc_created_at=t2.completed_at - timedelta(minutes=30))
        t2.refresh_from_db()
        self.assertEqual(tasks.closed_by(t2)[0], "self")
        row = next(r for r in tasks.stats() if r["name"] == "Said Abror")
        self.assertEqual((row["done"], row["closed_bot"], row["closed_other"]), (1, 0, 0))
        self.assertIsNotNone(row["avg_minutes"])
