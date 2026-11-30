"""AN9 (a, b), AN12, AN13 — PM 30.11 21:40 qaytarishlari: takror bilan qayta ochilgan vazifani asosiy savolning eski «hal bo'ldi»si
yopmaydi (TASK-3292 / 28604); @ bilan ochilgan vazifa avto-yopish yoki eski YES bilan yopilmaydi (28738, 28627 → 28530)."""
from datetime import timedelta

from django.utils import timezone

from support import resolution
from support import tasks as st_tasks
from support.models import Entry, Message, SupportTask, TgUser
from zona.models import Department, Member, TeamContact

from . import control, tasks
from .models import Task
from .tests_control import Base


class FixBase(Base):
    def setUp(self):
        super().setUp()
        dep = Department.objects.create(name="IT")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1", telegram="StargroupSaid")
        self.pt = Member.objects.create(name="Pro-target", role="P", department=dep, level="EXT", is_team=True)
        eldar = TeamContact.objects.create(member=self.pt, name="Eldar", telegram="anarbekoov")
        self.u_said = TgUser.objects.create(tg_id=8101, name="Said", username="StargroupSaid", member=self.said)
        self.u_eldar = TgUser.objects.create(tg_id=8102, name="Eldar", username="anarbekoov", contact=eldar)

    def staff(self, q, text, user=None, kind=Message.STAFF):
        return Message.objects.create(bot=self.bot, group=self.group, chat_id=-300, message_id=5000 + Message.objects.count(),
                                      user=user or self.u_said, kind=kind, question=q, text=text)

    def cycle(self, n=3):
        for _ in range(n):
            control.push_status(self.conn, self.fake)
            tasks.poll(self.conn, self.fake)


class ReopenByDuplicateTests(FixBase):
    def closed_task(self, by):
        q = self.question("Uz-00026479 Не срабатывает скидка на новогодний микс")
        t = self.open_task(q)
        resolution.mark(q, Message.YES, by)
        self.cycle(1)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "done")
        Task.objects.filter(pk=t.pk).update(completed_at=timezone.now() - timedelta(hours=2))
        Message.objects.filter(pk=q.pk).update(resolved_at=timezone.now() - timedelta(hours=2))
        dup = self.question("Uz-00026479 скидка всё ещё не срабатывает")
        SupportTask.objects.filter(pk=t.support_task_id).update(duplicates=[dup.pk])
        return q, t, dup

    def test_old_yes_of_main_question_does_not_close_again(self):
        for by in ("savol egasi", "xodim: Saidabror", "👍 Saidabror"):
            _q, t, dup = self.closed_task(by)
            self.cycle(3)
            t.refresh_from_db()
            dup.refresh_from_db()
            self.assertEqual(t.status_category, "in_progress", by)
            self.assertNotEqual(dup.resolution, Message.YES, by)
            resolution.mark(dup, Message.YES, "savol egasi")  # takror hal bo'ldi — endi yopiladi
            self.cycle(1)
            t.refresh_from_db()
            self.assertEqual(t.status_category, "done", by)

    def test_second_complaint_keeps_open_until_all_solved(self):
        _q, t, dup = self.closed_task("savol egasi")
        self.cycle(1)
        dup2 = self.question("Uz-00026479 yana o'sha")
        SupportTask.objects.filter(pk=t.support_task_id).update(duplicates=[dup.pk, dup2.pk])
        resolution.mark(dup, Message.YES, "savol egasi")
        self.cycle(2)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "in_progress")

    def test_old_staff_answer_is_not_proof_for_new_complaint(self):
        q, t, dup = self.closed_task("savol egasi")
        self.staff(q, "Исправил, пробейте заказ заново")
        Message.objects.filter(kind=Message.STAFF).update(created_at=timezone.now() - timedelta(hours=3))
        self.cycle(1)
        t.refresh_from_db()
        self.assertEqual(tasks.done_proof(t, [q.pk, dup.pk]), "")
        self.staff(dup, "Исправил повторно, проверьте скидку")
        self.assertEqual(tasks.done_proof(t, [q.pk, dup.pk]), "guruh")

    def test_test_group_is_not_reopened(self):
        _q, t, _dup = self.closed_task("savol egasi")
        self.group.is_test = True
        self.group.save()
        self.cycle(2)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "done")


class MentionTaskTests(FixBase):
    def test_28738_auto_close_does_not_finish_task(self):
        e = Entry.objects.create(kind=Entry.TEMPLATE, title="Moderatsiya", answer="Kuting", status=Entry.APPROVED, auto_close=30)
        q = self.question("", entry=e, stage="image", answered_by="bot", source="live")
        Message.objects.filter(pk=q.pk).update(status=Message.ANSWERED, created_at=timezone.now() - timedelta(hours=1))
        q.refresh_from_db()
        self.assertIsNotNone(st_tasks.owner_task(q, self.said, "staff-mention:Saidabror"))
        tasks.process_support_queue(self.conn, self.fake)
        self.assertEqual(resolution.auto_close_due(None), 0)
        self.cycle(2)
        q.refresh_from_db()
        self.assertNotEqual(q.resolution, Message.YES)
        self.assertNotEqual(Task.objects.get(support_task__message=q).status_category, "done")

    def test_closed_question_is_reopened_and_task_stays(self):
        q = self.question("Безнал не выходит", source="live")
        resolution.mark(q, Message.YES, "savol egasi")
        self.assertIsNotNone(st_tasks.owner_task(q, self.said, "staff-mention:Saidabror"))
        tasks.process_support_queue(self.conn, self.fake)
        self.cycle(2)
        q.refresh_from_db()
        self.assertEqual((q.resolution, q.status), ("", Message.ESCALATED))
        self.assertNotEqual(Task.objects.get(support_task__message=q).status_category, "done")

    def test_ignored_and_panel_final_get_no_task(self):
        q = self.question("ok")
        Message.objects.filter(pk=q.pk).update(status=Message.IGNORED)  # 28117
        q.refresh_from_db()
        self.assertIsNone(st_tasks.owner_task(q, self.said, "staff-mention:Saidabror"))
        q2 = self.question("Skidka")
        resolution.admin_mark(q2, Message.YES, "admin")
        self.assertIsNone(st_tasks.owner_task(q2, self.said, "staff-mention:Saidabror"))
        q2.refresh_from_db()
        self.assertEqual(q2.resolution, Message.YES)  # admin qarori o'zgarmaydi


class InProgressTests(FixBase):
    def test_handoff_and_external_are_not_start(self):
        for text, user in (("@StargroupSaid Bir korib berasizmi", None), ("@StargroupSaid Караб бер", None),
                           ("Assalomu alaykum! Kilent malumotlari bilan detalni @StargroupSaid  ga yozing", None),
                           ("@StargroupSaid UZ-00056518 - тип тт добавьте", self.u_eldar),
                           ("перезайдите в приложение", self.u_eldar)):
            q = self.question(text[:20] + " savol")
            t = self.open_task(q)
            self.staff(q, text, user)
            control.push_status(self.conn, self.fake)
            t.refresh_from_db()
            self.assertEqual(t.status_category, "new", text)
        q = self.question("reaksiya")
        t = self.open_task(q)
        Message.objects.filter(pk=q.pk).update(accepted_at=timezone.now(), handler=self.u_eldar)  # tashqi jamoa reaksiyasi
        control.push_status(self.conn, self.fake)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "new")

    def test_internal_answers_start(self):
        for text in ("programmadan chiqib qayta kirib tekshirib koirng", "Assalomu alekum, narxi tuwgan skidka yoq", "Проверьте"):
            q = self.question(text[:15] + " savol")
            t = self.open_task(q)
            self.staff(q, text)
            control.push_status(self.conn, self.fake)
            t.refresh_from_db()
            self.assertEqual(t.status_category, "in_progress", text)


class AutoCloseTests(FixBase):
    def test_family_and_any_staff_message_block_auto_close(self):
        e = Entry.objects.create(kind=Entry.TEMPLATE, title="Moderatsiya", answer="Kuting", status=Entry.APPROVED, auto_close=30)

        def ask(uid, category="client"):
            u = TgUser.objects.create(tg_id=uid, name=f"A{uid}")
            q = self.question("Nimaga bunaqa bolgan", entry=e, stage="image", answered_by="bot", source="live", category=category)
            Message.objects.filter(pk=q.pk).update(user=u, status=Message.ANSWERED, created_at=timezone.now() - timedelta(minutes=60))
            q.refresh_from_db()
            return q

        def later(q, **kw):
            m = self.question("keyingi", **kw)
            Message.objects.filter(pk=m.pk).update(user=q.user, created_at=timezone.now() - timedelta(minutes=40))
        visit, mention, promo, other = ask(9001), ask(9002), ask(9003), ask(9004)
        later(visit, category="visit")            # 28687 → 28688 (visit) — bitta oila
        self.staff(mention, "@StargroupSaid")     # 28738
        later(promo, category="promo")            # 28341 → 28342 (promo) — boshqa mavzu: yopiladi
        later(other)                              # 28428 → 28430 (toifasiz) — yopiladi
        resolution.auto_close_due(None)
        got = {q.pk: Message.objects.get(pk=q.pk).resolution for q in (visit, mention, promo, other)}
        self.assertEqual([got[x.pk] for x in (visit, mention, promo, other)], ["", "", "yes", "yes"])


class TasklessReportTests(FixBase):
    def test_onec_side_card_is_counted(self):
        """28697: toifa client (EXT), lekin kartada 1C tomoni kamchiligi — hisobotda ichki ish (Saidabror)."""
        from support import control_report
        from support.models import Settings
        Settings.objects.update(category_owners={"price": self.said.pk, "client": self.pt.pk})
        q = self.question("В программе это точка не появилось?", category="client",
                          answer_text="1C: Нет кода в СоответствиеТиповТРТ_Протаргет")
        self.question("Клиент не появился", category="client", answer_text="Kuting")
        rows = control_report.taskless_inner(timezone.now() - timedelta(hours=1), timezone.now() + timedelta(minutes=1))
        self.assertEqual([(x.pk, who) for x, who in rows], [(q.pk, "Saidabror")])
