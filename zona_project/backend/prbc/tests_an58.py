"""AN58 (c) (PM 10.12 13:00): 30000 (LOREAL, ikkinchi nuqta) — bot «bu yuqoridagi holatning o'zi» deb TASK-3764 ga takror qo'shgan
(ST264 duplicates = [30000]), lekin Saidabror belgilangach `staff-mention` bilan alohida TASK-3766 ochildi. Endi: takror savolga alohida
vazifa yo'q — xodim belgisi mavjud vazifaga izoh bo'ladi."""
from support import tasks as st_tasks
from support.models import Message, SupportTask

from . import tasks
from .models import Task
from .tests_an9b import FixBase


class DuplicateMentionTests(FixBase):
    def test_30000_mention_goes_to_existing_task(self):
        q1 = self.question("Удалит килиш керак Андижон ср2")
        t = self.open_task(q1)
        q2 = self.question("Удалит килиш керак Андижон ср2 (ikkinchi nuqta)")
        SupportTask.objects.filter(pk=t.support_task_id).update(duplicates=[q2.pk])
        self.assertIsNone(st_tasks.owner_task(q2, self.said, "staff-mention:Saidabror"))
        self.assertEqual(SupportTask.objects.count(), 1)                      # alohida vazifa ochilmadi
        tasks.sync_question(self.conn, self.fake, Task.objects.get(pk=t.pk))
        notes = [c for _id, c in self.fake.comments if c.startswith("👤")]
        self.assertEqual(len(notes), 1)
        self.assertIn("Saidabror", notes[0])
        tasks.sync_question(self.conn, self.fake, Task.objects.get(pk=t.pk))
        self.assertEqual(len([c for _id, c in self.fake.comments if c.startswith("👤")]), 1)  # bir marta

    def test_not_duplicate_still_gets_task(self):
        q = self.question("Profil ochilmayapti, kirolmayapman")
        st_tasks.owner_task(q, self.said, "staff-mention:Saidabror")
        self.assertTrue(SupportTask.objects.filter(message=q).exists())
        self.assertEqual(Message.objects.get(pk=q.pk).task.reason, "staff-mention:Saidabror")
