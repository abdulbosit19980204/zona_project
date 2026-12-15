"""AN52 (PM 09.12 10:00): (a) belgilangan ichki xodim — jamoa kontakti (29627, @Alisher_1c_prog «Dasturchilar jamoasi») PRBC'da ism
bo'yicha topilsin, aks holda vazifa mavzu mas'uliga (Said) tushardi; (b) savol o'z vazifasiga takror bo'lib yozilmasin (ST228 / 29769)."""
from django.test import TestCase

from support import tasks as st_tasks
from support.engine import Decision
from support.models import Bot, Group, Message, SupportTask, TgUser
from zona.models import Department, Member, TeamContact

from .models import Person
from .tasks import assignee_ids_for


class TeamContactMappingTests(TestCase):
    def setUp(self):
        dep = Department.objects.create(name="IT")
        self.dev = Member.objects.create(name="Dasturchilar jamoasi", role="1C", department=dep, level="L3", is_team=True)
        self.pt = Member.objects.create(name="Pro-target", role="P", department=dep, level="EXT", is_team=True)
        TeamContact.objects.create(member=self.dev, name="Alisher Xidirov", telegram="Alisher_1c_prog")
        TeamContact.objects.create(member=self.pt, name="Guzel Taipova", telegram="Guzel_Taipova")
        Person.objects.create(prbc_user=52, full_name="XIDIROV ALISHER ABDIAXATOVICH", name_key="xidirov alisher", in_roster=True)
        Person.objects.create(prbc_user=77, full_name="TAIPOVA GUZEL", name_key="taipova guzel", in_roster=True)

    def test_internal_team_contact_found_by_name(self):
        self.assertEqual(assignee_ids_for("Alisher_1c_prog"), [52])
        self.assertEqual(assignee_ids_for("@alisher_1c_prog"), [52])

    def test_ext_and_ambiguous_not_mapped(self):
        self.assertEqual(assignee_ids_for("Guzel_Taipova"), [])  # tashqi jamoa — PRBC ijrochisi bo'lmaydi
        Person.objects.create(prbc_user=53, full_name="XIDIROV ALISHER BAXTIYOROVICH", name_key="xidirov alisher b", in_roster=True)
        self.assertEqual(assignee_ids_for("Alisher_1c_prog"), [])  # ikki odam — taxmin qilinmaydi


class SelfDuplicateTests(TestCase):
    def test_own_task_is_not_its_duplicate(self):
        bot = Bot.objects.create(name="b")
        g = Group.objects.create(bot=bot, chat_id=-1, title="ROP", mode="live")
        u = TgUser.objects.create(tg_id=5, name="Agent")
        q = Message.objects.create(bot=bot, group=g, chat_id=-1, message_id=1, user=u, kind=Message.QUESTION, text="nma boldi",
                                   status=Message.ESCALATED)
        st = SupportTask.objects.create(message=q, assignee="StargroupSaid", title="Zakaz")
        q = Message.objects.get(pk=q.pk)
        got = st_tasks.maybe_create(q, Decision("", None, 0, "", True, []))
        st.refresh_from_db()
        self.assertEqual(got.pk, st.pk)
        self.assertEqual(st.duplicates, [])
        self.assertIsNone(st_tasks._same_topic(q, Decision("", None, 0, "", True, [])))
