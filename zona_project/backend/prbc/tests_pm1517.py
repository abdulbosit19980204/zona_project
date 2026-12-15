"""PM 15.12 17:00 savollari: (3) TASK-3434 — PRBC ijrochisi jamoa kontakti (XIDIROV ALISHER ← @Alisher_1c_prog) bo'lsa bot vazifasi
ham unga (AN56 (b) eski yozuvni bir marta qayta tekshiradi); (4) TASK-3816 — PRBC'da ochiq vazifaning bot vazifasi «done» qolmasin."""
from django.test import TestCase

from support.models import Bot, Group, Message, SupportTask, TgUser
from zona.models import Department, Member, TeamContact

from . import tasks
from .models import Connection, Person, Task

NAME = "XIDIROV ALISHER ABDIAXATOVICH"


class Pm1517Tests(TestCase):
    def setUp(self):
        dep = Department.objects.create(name="IT")
        dev = Member.objects.create(name="Dasturchilar jamoasi", role="1C", department=dep, level="L3", is_team=True)
        TeamContact.objects.create(member=dev, name="Alisher Xidirov", telegram="Alisher_1c_prog")
        Person.objects.create(prbc_user=52, full_name=NAME, name_key="xidirov alisher", in_roster=True)
        bot = Bot.objects.create(name="b")
        g = Group.objects.create(bot=bot, chat_id=-1, title="ROP", mode="live")
        u = TgUser.objects.create(tg_id=5, name="Agent")
        q = Message.objects.create(bot=bot, group=g, chat_id=-1, message_id=1, user=u, kind=Message.QUESTION, text="Profil",
                                   status=Message.ESCALATED)
        self.st = SupportTask.objects.create(message=q, assignee="ganiyevxusniddin", title="Profil", status=SupportTask.SENT)
        self.conn = Connection.get()
        self.t = Task.objects.create(prbc_id=3586, code="TASK-3434", title="Profil", kind=Task.OURS, status_category="new",
                                     status_name="New", assignee=NAME, support_task=self.st,
                                     people=[{"id": 52, "name": NAME, "role": "assignee"}],
                                     sync={"assignee_pid": 52, "reassigned": 52})

    def test_team_contact_reverse_and_old_record_rechecked_once(self):
        self.assertEqual(tasks.tg_names(52, self.conn), ["Alisher_1c_prog"])
        tasks._sync_assignee(self.conn, self.t)  # assignee_pid bor, lekin jamoa kontakti qidirilmagan — bir marta qayta
        self.st.refresh_from_db()
        self.assertEqual(self.st.assignee, "Alisher_1c_prog")
        self.t.refresh_from_db()
        self.assertEqual(self.t.sync["assignee_v"], 2)
        SupportTask.objects.filter(pk=self.st.pk).update(assignee="boshqa")
        tasks._sync_assignee(self.conn, self.t)  # endi takrorlanmaydi
        self.assertEqual(SupportTask.objects.get(pk=self.st.pk).assignee, "boshqa")

    def test_open_in_prbc_done_in_bot_is_aligned(self):
        SupportTask.objects.filter(pk=self.st.pk).update(status=SupportTask.DONE)
        self.t.status_category, self.t.status_name = "in_progress", "In Progress"
        self.assertEqual(tasks.support_live(self.conn, self.t, "PRBC'da ochiq"), 1)
        self.st.refresh_from_db()
        self.assertEqual(self.st.status, SupportTask.SENT)
        self.assertIn("PRBC'da ochiq", self.st.reply)
        self.assertEqual(tasks.support_live(self.conn, self.t), 0)  # «sent» ga tegilmaydi
