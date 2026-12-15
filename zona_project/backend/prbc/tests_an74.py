"""AN74 (2) (PM 14.12 17:00): 30355 (11:12, HEINZ, Nilufar) va 30367 (11:35, J&J, Adilova Umida) — bir xil «Не удалось загрузить PRBC —
net::ERR_CONNECTION_RESET» ekrani, ikki guruh, ikki vazifa (TASK-3888, TASK-3894). Endi: 30 daqiqa ichida — bitta hodisa vazifasi, keyingilari
unga takror (`duplicates`)."""
from datetime import timedelta

from django.utils import timezone

from support import engine
from support import tasks as st_tasks
from support.models import Group, Message, SupportTask, TgUser

from .tests_an9b import FixBase

OCR = "Не удалось загрузить PRBC\nnet::ERR_CONNECTION_RESET\nПовторить"


class PrbcOutageTests(FixBase):
    def setUp(self):
        super().setUp()
        self.g2 = Group.objects.create(bot=self.bot, chat_id=-301, title="J&J ROP")
        self.u2 = TgUser.objects.create(tg_id=992, name="Adilova Umida")

    def ask(self, group, user, minutes=0, ocr=OCR, text=""):
        q = Message.objects.create(bot=self.bot, group=group, chat_id=group.chat_id, message_id=600 + Message.objects.count(), user=user,
                                   kind="question", text=text, ocr_text=ocr, photo_file_id="p", status=Message.ESCALATED)
        if minutes:
            Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timedelta(minutes=minutes))
            q.refresh_from_db()
        return q

    def task(self, q):
        d = engine.Decision("", None, 0, "", True, [])
        return st_tasks.maybe_create(q, d, force=(True, "ganiyevxusniddin", "responsible:Xusniddin"))

    def test_30355_30367_one_incident(self):
        q1 = self.ask(self.group, self.user, minutes=23)
        t1 = self.task(q1)
        q2 = self.ask(self.g2, self.u2)
        t2 = self.task(q2)
        self.assertEqual(t2.pk, t1.pk)
        self.assertEqual(SupportTask.objects.count(), 1)
        self.assertEqual(SupportTask.objects.get(pk=t1.pk).duplicates, [q2.pk])

    def test_after_window_or_other_screen_new_task(self):
        q1 = self.ask(self.group, self.user, minutes=40)
        t1 = self.task(q1)
        q2 = self.ask(self.g2, self.u2)
        self.assertNotEqual(self.task(q2).pk, t1.pk)                       # 30 daqiqadan keyin — yangi hodisa
        q3 = self.ask(self.g2, self.u2, ocr="Заявки на точки\nОтклонена 1", text="kira olmayapman")
        self.assertNotIn(self.task(q3).pk, (t1.pk,))

    def test_resolved_first_not_joined(self):
        q1 = self.ask(self.group, self.user, minutes=10)
        t1 = self.task(q1)
        Message.objects.filter(pk=q1.pk).update(resolution=Message.YES)
        q2 = self.ask(self.g2, self.u2)
        self.assertNotEqual(self.task(q2).pk, t1.pk)
