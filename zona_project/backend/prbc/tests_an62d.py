"""AN62 (d) (PM 12.12 10:00): 30226 (LOREAL ROP, Шукурулло) — «@vazifa @StargroupSaid шуни лакатса нотухри узгатирип беринг» + nuqta kartasi →
TASK-3844 Saidabrorga (`mention:Saidabror`); 09:52 da Said vazifani Done qildi, 09:59 da Said ham, Xusniddin ham faqat «@Guzel_Taipova» deb
yozdi (ish Pro-target'da). Bot savolni keyin «savol egasi javob bermadi» bilan «hal bo'ldi» qildi — Pro-target hali ishlayotgan edi.
Endi: (d1) ichki xodimning oxirgi javobi faqat tashqi jamoa a'zosini ko'rsatsa — ochiq vazifa «↪ Yo'naltirildi» izohi bilan yopiladi,
savol ochiq qoladi (hal bo'ldi emas); Done'dan keyin yo'naltirilsa — «hal bo'ldimi?» kutish ham savolni yopmaydi; (d3) «лакатса нотухри» — vizit."""
from datetime import timedelta

from django.utils import timezone

from support import systems
from support.models import Message

from . import control, tasks
from .models import Task
from .tests_an35 import Base

TEXT = "@vazifa @StargroupSaid шуни лакатса нотухри узгатирип беринг"


class ExtRedirectTests(Base):
    def test_30226_open_task_closed_as_redirected_question_open(self):
        q = self.question(TEXT, category="visit")
        t = self.open_task(q)
        self.staff(q, "@Guzel_Taipova", user=self.u_xus)
        self.staff(q, "@Guzel_Taipova", user=self.u_said)
        control.push_status(self.conn, self.fake)
        t.refresh_from_db()
        self.assertFalse((t.sync or {}).get("redirected"))  # 15 daqiqa kutiladi — ichki xodim o'zi javob yozishi mumkin
        from support.models import SupportTask
        ago = timezone.now() - timedelta(minutes=control.REDIRECT_GRACE_MIN + 5)
        Task.objects.filter(pk=t.pk).update(prbc_created_at=ago)
        SupportTask.objects.filter(pk=t.support_task_id).update(created_at=ago)
        Message.objects.filter(question=q).update(created_at=ago + timedelta(minutes=2))
        self.assertEqual(control.push_status(self.conn, self.fake), 1)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "done")
        self.assertEqual(t.sync["redirected"]["to"], "Pro-target")
        self.assertTrue(any("Yo'naltirildi" in c[1] for c in self.fake.comments), self.fake.comments)
        for _ in range(3):
            control.push_status(self.conn, self.fake)
            tasks.poll(self.conn, self.fake)
        q.refresh_from_db()
        self.assertNotEqual(q.resolution, Message.YES)
        self.assertEqual(q.status, Message.ESCALATED)

    def test_ext_reply_after_redirect_keeps_redirect(self):
        q = self.question(TEXT, category="visit")
        self.staff(q, "@Guzel_Taipova", user=self.u_said)
        self.staff(q, "Dokonning rasimini yuborin", user=self.u_eldar)  # Pro-target o'zi ishlayapti — hisobga olinmaydi
        self.assertIsNotNone(control.ext_redirect(q, now=timezone.now() + timedelta(minutes=20)))

    def test_internal_answer_after_redirect_is_not_redirect(self):
        q = self.question(TEXT, category="visit")
        self.staff(q, "@Guzel_Taipova", user=self.u_said)
        self.staff(q, "Lokatsiyani to'g'irladim, qayta kirib ko'ring", user=self.u_said)
        self.assertIsNone(control.ext_redirect(q, now=timezone.now() + timedelta(minutes=20)))

    def test_internal_mention_is_not_redirect(self):
        q = self.question(TEXT, category="visit")
        self.staff(q, "@ganiyevxusniddin", user=self.u_said)
        self.assertIsNone(control.ext_redirect(q, now=timezone.now() + timedelta(minutes=20)))

    def test_done_then_redirect_await_does_not_close(self):
        from support.models import SupportTask
        q = self.question(TEXT, category="visit")
        t = self.open_task(q)
        start = timezone.now()
        Task.objects.filter(pk=t.pk).update(status_category="done", completed_at=start,
                                            sync={"await": {"at": start.isoformat(), "q": [q.pk], "asked": "", "by": "prbc: done"}})
        SupportTask.objects.filter(pk=t.support_task_id).update(status=SupportTask.DONE)
        Message.objects.filter(pk=q.pk).update(resolution=Message.ASKED, confirm_msg_id=777)
        self.staff(q, "@Guzel_Taipova", user=self.u_said)
        t.refresh_from_db()
        tasks.await_agent(self.conn, now=start + timedelta(hours=tasks.DONE_ASK_HOURS + 1), rows=[t])
        t.refresh_from_db()
        q.refresh_from_db()
        self.assertEqual(t.sync["await"]["outcome"], "redirected")
        self.assertNotEqual(q.resolution, Message.YES)
        self.assertEqual(q.resolution, "")
        self.assertIsNone(q.confirm_msg_id)

    def test_d3_wrong_location_is_visit(self):
        self.assertEqual(systems.detect(TEXT, "")["category"], "visit")
        self.assertEqual(systems.detect("lokatsiya noto'g'ri, o'zgartirib bering", "")["category"], "visit")
