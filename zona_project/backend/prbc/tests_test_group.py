"""Test guruh (KOORDINATSIYA T1, 2026-11-29): VAZIFALAR — egasi botni sinaydigan guruh. Bot jonli javob beradi, lekin
statistika, baholash, nazorat hisoblari, o'rganish va «hal bo'ldimi» eslatmalaridan chiqariladi; PRBC vazifa «[TEST]»,
muddat / eslatma / eskalatsiyasiz."""
from datetime import timedelta

from django.utils import timezone

from support import evaluate, resolution
from support.models import Message, SupportTask, TgUser
from support.runner import learn
from support.workload import scoped

from . import control, tasks
from .models import Task
from .tests_control import Base

ANSWER = ("Aksiya klient turiga biriktirilmagan. Supervayzer orqali klient turini Elit qiling, keyin ilovada "
          "sinxronizatsiya qiling.")


class TestGroupTests(Base):
    def setUp(self):
        super().setUp()
        self.group.title, self.group.is_test = "VAZIFALAR", True
        self.group.save()

    def test_prbc_task_is_marked_and_has_no_deadline(self):
        q = self.question("Aksiya qushilmayapti")
        SupportTask.objects.create(message=q, assignee="", title="Aksiya", text="Savol", status=SupportTask.QUEUED)
        self.assertEqual(tasks.process_support_queue(self.conn, self.fake), 1)
        kw = self.fake.created[0]["kw"]
        self.assertTrue(kw["title"].startswith("[TEST] "))
        self.assertIsNone(kw.get("due_at"))
        self.assertIsNone(kw.get("start_at"))
        self.assertIsNone(kw.get("estimated_minutes"))
        self.assertIn("TEST guruh", kw["description"])
        t = Task.objects.get(support_task__message=q)
        Task.objects.filter(pk=t.pk).update(kind=Task.OURS, status_category="new")
        self.assertEqual(control.control_summary(self.conn)["open"], 0)  # nazorat hisobiga kirmaydi

    def test_real_group_still_gets_deadline(self):
        self.group.is_test = False
        self.group.save()
        q = self.question("Aksiya qushilmayapti")
        SupportTask.objects.create(message=q, assignee="", title="Aksiya", text="Savol", status=SupportTask.QUEUED)
        tasks.process_support_queue(self.conn, self.fake)
        kw = self.fake.created[0]["kw"]
        self.assertFalse(kw["title"].startswith("[TEST]"))
        self.assertTrue(kw.get("due_at"))

    def test_excluded_from_stats_eval_untasked_learning_and_reminders(self):
        q = self.question("Aksiya qushilmayapti, UZ-00011111 klientga skidka chiqmayapti")
        self.assertFalse(scoped(Message.objects.filter(pk=q.pk)).exists())
        self.assertFalse(control.untasked().filter(pk=q.pk).exists())
        staff = TgUser.objects.create(tg_id=992, name="Saidabror")
        Message.objects.create(bot=self.bot, group=self.group, chat_id=-300, message_id=900, kind=Message.STAFF,
                               question=q, user=staff, text=ANSWER)
        self.assertNotIn(q.pk, [x.pk for x, _r in evaluate.sample(days=7)])  # baholash to'plamiga kirmaydi
        self.group.is_test = False
        self.group.save()
        self.assertIn(q.pk, [x.pk for x, _r in evaluate.sample(days=7)])
        self.group.is_test = True
        self.group.save()
        q.refresh_from_db()
        entry, new = learn(q, ANSWER, "Saidabror")
        self.assertEqual((entry, new), (None, False))
        Message.objects.filter(pk=q.pk).update(status=Message.ANSWERED, answered_by="Saidabror",
                                               answered_at=timezone.now() - timedelta(minutes=30))
        self.assertFalse(resolution.due().filter(pk=q.pk).exists())

    def test_real_group_learns(self):
        self.group.is_test = False
        self.group.save()
        q = self.question("Aksiya qushilmayapti, UZ-00011111 klientga skidka chiqmayapti")
        entry, _new = learn(q, ANSWER, "Saidabror")
        self.assertIsNotNone(entry)
