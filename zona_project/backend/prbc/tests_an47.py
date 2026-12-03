"""AN47 (PM 03.12 17:30): 29268 — Guzel «@IT_StarGroup» → TASK-3533 Xusniddin (staff-mention); keyin Said «Код тт дайте» deb ishni oldi,
Xusniddin yozmadi. Endi: staff-mention vazifasidan keyin 30 daqiqa ichida boshqa ichki xodim ishni olsa, chaqirilgan yozmasa — bot ochgan
vazifaning ijrochisi o'sha xodimga (PRBC'da, bir marta). Eski vazifalarga (3 soatdan oldin ochilgan) tegilmaydi."""
from datetime import timedelta

from django.utils import timezone

from support.models import Message, SupportTask

from . import control
from .tests_assignee import AssigneeBase


class MentionTakeoverTests(AssigneeBase):
    def mention_task(self, q, hours=0):
        st = SupportTask.objects.create(message=q, assignee="ganiyevxusniddin", title="Zakaz", text="Savol", status=SupportTask.QUEUED,
                                        reason="staff-mention:Xusniddin")
        from . import tasks
        tasks.process_support_queue(self.conn, self.fake)
        if hours:
            SupportTask.objects.filter(pk=st.pk).update(created_at=timezone.now() - timedelta(hours=hours))
        from .models import Task
        return Task.objects.get(support_task=st)

    def clarify(self, q, user, text):
        return Message.objects.create(bot=self.bot, group=self.group, chat_id=-300, message_id=9500 + Message.objects.count(),
                                      kind=Message.CLARIFY, question=q, user=user, text=text)

    def test_29268_said_takes_over(self):
        q = self.question("Заказ уролмадим котиб колди")
        t = self.mention_task(q)
        self.clarify(q, self.said_tg, "Код тт дайте")
        control.push_status(self.conn, self.fake)
        t.refresh_from_db()
        self.assertEqual([p["id"] for p in t.people if p["role"] == "assignee"], [51])

    def test_called_staff_wrote_no_change(self):
        q = self.question("Заказ уролмадим котиб колди 2")
        t = self.mention_task(q)
        self.reply(q, self.it_tg, "Tekshiryapman")
        self.clarify(q, self.said_tg, "Код тт дайте")
        control.push_status(self.conn, self.fake)
        t.refresh_from_db()
        self.assertFalse((t.sync or {}).get("reassigned"))

    def test_old_task_untouched(self):
        q = self.question("Заказ уролмадим котиб колди 3")
        t = self.mention_task(q, hours=4)
        self.clarify(q, self.said_tg, "Код тт дайте")
        control.push_status(self.conn, self.fake)
        t.refresh_from_db()
        self.assertFalse((t.sync or {}).get("reassigned"))
