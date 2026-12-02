"""AN32 (PM 02.12 11:00): kechagi Done vazifaga shikoyat bog'lanadi (28856 ↔ TASK-3403). 02.12 10:05 supervayzer Самир: «По Нигоре Абдулаевой
тошкент мр2 тт не исправлены…» — 01.12 da 28750 (Nigora, TASK-3403, Xusniddin, Done). Bot yangi savol qilib Pro-target'ga yo'naltirgan edi.
Endi: savol egasi / supervayzeri / matnda F.I.Sh. + «не исправлен / tuzatilmagan / hal bo'lmadi / всё ещё» — o'sha vazifaning takrori, AN9 (a)
uni qayta ochadi; mas'ul — vazifaniki."""
from django.utils import timezone

from prbc import control
from prbc.models import Task
from zona.models import StaffPerson, StaffProject

from .models import Group, Message, Settings, SupportTask, TgUser
from .tests import group_msg
from .tests_v6 import FlowBase

T28856 = "Асалому алекум По Нигоре Абдулаевой тошкент мр2 тт не исправлены было изменение в ее базе , совсем другие точки у нее"


class DoneComplaintTests(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.load()
        Settings.objects.update(thread_window=2, merge_window=0)
        self.h().handle(group_msg(1, 999, "salom"))
        self.group = Group.objects.get(chat_id=-100)
        pr = StaffProject.objects.create(name="MDLZ")
        boss = StaffPerson.objects.create(project=pr, name="Mustafayev Samir Vladimirovich", role="SVR")
        nig = StaffPerson.objects.create(project=pr, name="Abdulaeva Nigora Valijon qizi", role="MER", manager=boss)
        self.samir = TgUser.objects.create(tg_id=118, name="Самир Мустафаев", staff_person=boss)
        self.nigora = TgUser.objects.create(tg_id=455, name="НИГОРА АБДУЛЛАЙЕВА", real_name="ABDULLAYEVA NIGORAXON VALIJON QIZI", staff_person=nig)
        self.root = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=300, user=self.nigora, kind=Message.QUESTION,
                                           text="Мени пиратаргетимде доконларим орнига бошка вилоят доконлар турипти", category="route",
                                           status=Message.ESCALATED, resolution=Message.YES)
        Message.objects.filter(pk=self.root.pk).update(created_at=timezone.now() - timezone.timedelta(hours=22))
        self.st = SupportTask.objects.create(message=self.root, assignee="ganiyevxusniddin", title="ProTarget: boshqa viloyat do'konlari")
        self.task = Task.objects.create(prbc_id=3403, code="TASK-3403", title="t", kind=Task.OURS, status_category="done",
                                        assignee="G‘ANIYEV XUSNIDDIN", support_task=self.st,
                                        completed_at=timezone.now() - timezone.timedelta(hours=20))

    def send(self, mid, uid, text):
        self.h().handle(group_msg(mid, uid, text))
        return Message.objects.get(message_id=mid, chat_id=-100)

    def test_28856_supervisor_complaint_reopens_task_3403(self):
        m = self.send(505, 118, T28856)
        self.assertEqual((m.kind, m.stage, m.question_id), (Message.QUESTION, "dup", self.root.pk))
        self.st.refresh_from_db()
        self.assertIn(m.pk, self.st.duplicates)
        self.assertFalse(SupportTask.objects.exclude(pk=self.st.pk).exists())                   # yangi vazifa (Pro-target) yo'q
        self.assertTrue(any("TASK-3403" in x["text"] for x in self.tg.sent))
        self.assertEqual(control._dup_again(Task.objects.get(pk=self.task.pk)).pk, m.pk)        # AN9 (a) qayta ochadi

    def test_owner_says_still_not_fixed(self):
        m = self.send(506, 455, "Хали хам бошка вилоят доконлари турипти")
        self.assertEqual((m.stage, m.question_id), ("dup", self.root.pk))

    def test_unrelated_other_person_or_old_task_is_not_linked(self):
        self.assertNotEqual(self.send(507, 118, "Ассалому алайкум, Самарканд к33 агентида аксия чикмаяпти").stage, "dup")  # «не исправлен» yo'q
        self.assertNotEqual(self.send(508, 777, "Каримов Алишерда тт не исправлены").stage, "dup")                      # boshqa odam, ismi yo'q
        Task.objects.filter(pk=self.task.pk).update(completed_at=timezone.now() - timezone.timedelta(days=4))
        self.assertNotEqual(self.send(509, 118, T28856).stage, "dup")                                                   # 3 kundan eski
