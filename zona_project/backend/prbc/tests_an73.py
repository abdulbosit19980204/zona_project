"""AN73 (PM 14.12 17:00): 30390 («Beznal qib berilaa») — Saidabror «☑️» bilan javob berdi → ST324 / TASK-3899 Xusniddinga (`answered:Xusniddin`);
30439 — Saidabror «Buni qayta tekwiring» → ST331 / TASK-3921 Xusniddinga. Sabab: javob paytida savol toifasiz va yozuvsiz edi — AN17 (d)
«egasi» (aniqlashtirgan / IT support operatori) olinardi. Endi javobni o'zi yozgan ichki xodim — ijrochi (= work_doer)."""
from support import tasks as st_tasks
from support.models import Message, Settings, SupportTask

from .tests_an17d import Team
from .tests_an9b import FixBase


class AnsweredDoerTests(Team, FixBase):
    def setUp(self):
        super().setUp()
        self.team()
        Settings.objects.update(task_all_escalated=True)

    def reply(self, q, user, text):
        from support.runner import Handler
        h = Handler.__new__(Handler)
        h.tg, h.bot, h.history, h.executor, h.settings = self.tg, self.bot, False, None, Settings.load()
        h._answered_task(q, user, text)
        self.staff(q, text, user)
        return SupportTask.objects.filter(message=q).first()

    def test_30390_check_mark_by_said(self):
        q = self.question("Beznal qib berilaa")
        st = self.reply(q, self.u_said, "☑️")
        self.assertEqual((st.assignee, st.reason), ("StargroupSaid", "answered:Saidabror"))
        self.assertEqual(st_tasks.work_doer(q).name, "Saidabror")

    def test_30439_said_instruction(self):
        q = self.question("3 ta klient chiqmayapti")
        st = self.reply(q, self.u_said, "Buni qayta tekwiring")
        self.assertEqual(st.reason, "answered:Saidabror")

    def test_it_account_after_clarifier_unchanged(self):
        q = self.question("Ilova ishlamayapti bugun hech narsa")
        self.staff(q, "qaysi bo'limda?", self.u_xus, Message.CLARIFY)
        self.assertEqual(self.reply(q, self.u_it, "Endi qayta kirib ko'ring").reason, "answered:Xusniddin")
