"""AN75 (PM 15.12 10:00): 30465 (MDLZ, Muruvvat) — Xusniddin «chiqib qayta kirib tekshirib koring» → TASK-3931 `answered:Xusniddin`, shu
soniyada Done → savol `resolution=yes` («prbc: TASK-3931 bajarildi»), agent natijani yozmagan. Endi: hisob vazifasining Done holati savolni
«hal bo'ldi» qilmaydi — odatdagi tasdiq yo'li (savol egasidan «hal bo'ldimi?»); «hal bo'lmadi» desa — vazifa qayta ochiladi."""
from datetime import timedelta

from django.utils import timezone

from support import resolution
from support.models import Message, Settings, SupportTask

from . import control, tasks
from .models import Task
from .tests_an17d import Team
from .tests_an9b import FixBase


class AnsweredDoneKeepsQuestionOpenTests(Team, FixBase):
    def setUp(self):
        super().setUp()
        self.team()
        Settings.objects.update(category_owners={"login": self.xus.pk}, task_all_escalated=True)

    def answered_task(self, q, user, text):
        from support.runner import Handler
        h = Handler.__new__(Handler)
        h.tg, h.bot, h.history, h.executor, h.settings = self.tg, self.bot, False, None, Settings.load()
        h._answered_task(q, user, text)
        self.staff(q, text, user)
        Message.objects.filter(pk=q.pk).update(status=Message.ANSWERED, stage="staff", answered_by=user.staff_name(),
                                               answered_at=timezone.now() - timedelta(minutes=30))
        return SupportTask.objects.get(message=q)

    def test_30465_done_does_not_resolve_and_asks_agent(self):
        q = self.question("Номер бу аккаунтга боғланмаган, Мр 15 да маршрут чиқмаяпти", category="login")
        self.staff(q, "qaysi biri", self.u_xus, Message.CLARIFY)
        st = self.answered_task(q, self.u_xus, "chiqib qayta kirib tekshirib koring")
        self.assertEqual((st.assignee, st.reason), ("ganiyevxusniddin", "answered:Xusniddin"))
        tasks.process_support_queue(self.conn, self.fake)
        self.cycle(2)
        t = Task.objects.get(support_task=st)
        self.assertEqual(t.status_category, "done")                     # hisob vazifasi yopildi (o'zgarmagan)
        q.refresh_from_db()
        self.assertNotEqual(q.resolution, Message.YES)                  # savol «hal bo'ldi» emas
        self.assertFalse((q.resolved_by or "").startswith("prbc:"))
        self.assertIn(q.pk, [m.pk for m in resolution.due()])           # savol egasidan «hal bo'ldimi?» so'raladi
        resolution.mark(q, Message.NO, "savol egasi")                   # agent: hal bo'lmadi → vazifa qayta ochiladi
        control.push_status(self.conn, self.fake)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "in_progress")

    def test_agent_yes_still_closes(self):
        q = self.question("Profil ochilmayapti, kirolmayapman", category="login")
        st = self.answered_task(q, self.u_xus, "Parolni tikladim, qayta kiring")
        tasks.process_support_queue(self.conn, self.fake)
        self.cycle(2)
        resolution.mark(q, Message.YES, "savol egasi")
        q.refresh_from_db()
        self.assertEqual(q.resolution, Message.YES)
        self.assertEqual(Task.objects.get(support_task=st).status_category, "done")
