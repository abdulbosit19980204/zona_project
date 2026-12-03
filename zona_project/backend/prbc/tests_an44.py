"""AN44 (PM 03.12 17:30): (a) «✅ Javob berildi» tugmasi bilan yopilgan savol vazifasiz qolgan (29246, 29300 — Saidabror); (b) agent
erta «Спасибо» yozgandan keyingi xodim ko'rsatmasi («Marshuritga qoshing!» — 29187, 29264) «late» deb e'tiborsiz qolgan."""
from datetime import timedelta

from django.utils import timezone

from support import control_report, resolution
from support.models import Message, SupportTask

from .tests_an35 import Base


class ButtonTests(Base):
    def test_29246_staff_done_button_opens_done_task(self):
        q = self.bot_answered("Добавьте в маршрут E Tash SR-8")
        resolution.press(self.tg, q, self.u_said, "1")
        st = SupportTask.objects.get(message=q)
        self.assertEqual((st.assignee, st.reason), ("StargroupSaid", "answered:Saidabror"))
        q.refresh_from_db()
        self.assertEqual(q.resolution, Message.YES)                                       # qayta ochilmaydi

    def test_work_button_opens_open_task(self):
        q = self.bot_answered("Диадемага куйиб беринг")
        resolution.press(self.tg, q, self.u_it, "w")
        st = SupportTask.objects.get(message=q)
        self.assertEqual((st.assignee, st.reason), ("ganiyevxusniddin", "staff-work:Xusniddin"))

    def test_ext_button_no_task(self):
        q = self.bot_answered("Klient boshqa agentda")
        resolution.press(self.tg, q, self.u_guzel, "1")
        self.assertFalse(SupportTask.objects.filter(message=q).exists())

    def test_button_closed_listed_in_taskless_until_task(self):
        q = self.bot_answered("Добавьте в маршрут E Tash SR-8")
        Message.objects.filter(pk=q.pk).update(resolution=Message.YES, resolved_by="xodim: Saidabror", handler=self.u_said)
        now = timezone.now()
        rows = {x.pk: w for x, w in control_report.taskless_inner(now - timedelta(hours=1), now + timedelta(hours=1))}
        self.assertEqual(rows.get(q.pk), "Saidabror")


class LateWorkTests(Base):
    def test_29187_instruction_after_early_thanks_is_work(self):
        q = self.bot_answered("Yangi nuqta ProTarget'da chiqmayapti")
        resolution.mark(q, Message.YES, "savol egasi")
        q.refresh_from_db()
        st = self.say(q, self.u_it, "Marshuritga qoshing!")
        self.assertEqual((st.assignee, st.reason), ("ganiyevxusniddin", "answered:Xusniddin"))
        q.refresh_from_db()
        self.assertEqual(q.resolution, Message.YES)

    def test_29264_joins_same_agent_open_task_same_family(self):
        prev = self.bot_answered("Nuqta ProTarget'da ko'rinmayapti, marshrut yo'q", category="client")
        task = SupportTask.objects.create(message=prev, assignee="ganiyevxusniddin", title="Nuqta")
        q = self.bot_answered("Yangi nuqta ProTarget'da hali ham ko'rinmayapti", category="client")
        resolution.mark(q, Message.YES, "savol egasi")
        q.refresh_from_db()
        self.say(q, self.u_it, "Marshuritizga qoshilmagan tekshirib qoshib oling")
        task.refresh_from_db()
        self.assertIn(q.pk, task.duplicates)                                             # o'sha agentning shu oiladagi vazifasiga takror
        self.assertFalse(SupportTask.objects.filter(message=q).exists())

    def test_late_thanks_or_ok_not_work(self):
        for i, t in enumerate(("Raxmat", "ok")):
            q = self.bot_answered(f"Savol {i} nuqta chiqmayapti")
            resolution.mark(q, Message.YES, "savol egasi")
            q.refresh_from_db()
            self.assertIsNone(self.say(q, self.u_it, t), t)
