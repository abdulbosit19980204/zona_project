"""AN50 (PM 09.12 10:00): 29639 (MDLZ, «urganch k2 korib bering …», login) — Xusniddin 09:44 / 09:47 da aniqlashtirdi, agent javob berdi,
savol 2 kun `escalated` qoldi, vazifa yo'q edi. Endi: ichki xodim (EXT emas) aniqlashtirgan savol 30 daqiqadan keyin ham yopilmagan va
vazifasiz bo'lsa — vazifa shu xodimga (sabab `clarified:<ism>`). EXT aniqlashtirgan, agent «rahmat» bilan yopgan — vazifa yo'q.
Orqaga (deploydan oldingi aniqlashtirishlarga) vazifa ochilmaydi."""
from datetime import datetime, timedelta, timezone as dt_tz
from unittest import mock

from django.utils import timezone

from support import tasks as st_tasks
from support.models import Message, SupportTask

from .tests_an17d import Team
from .tests_an9b import FixBase

OLD = datetime(2026, 1, 1, tzinfo=dt_tz.utc)


class ClarifiedTaskTests(Team, FixBase):
    def setUp(self):
        super().setUp()
        self.team()
        p = mock.patch.object(st_tasks, "CLARIFIED_SINCE", OLD)
        p.start()
        self.addCleanup(p.stop)

    def clarify(self, q, user, text, minutes=40, kind=Message.CLARIFY):
        m = self.staff(q, text, user, kind)
        Message.objects.filter(pk=m.pk).update(created_at=timezone.now() - timedelta(minutes=minutes))
        return m

    def agent(self, q, text):
        return Message.objects.create(bot=self.bot, group=self.group, chat_id=-300, message_id=7000 + Message.objects.count(),
                                      user=self.user, kind=Message.INFO, question=q, text=text)

    def test_29639_clarifier_gets_task(self):
        q = self.question("urganch k2 korib bering Pulatov Abdugafur +998901234567", category="login")
        self.clarify(q, self.u_xus, "qaysi baza?", minutes=45)
        self.clarify(q, self.u_xus, "login nima?", minutes=42)
        self.agent(q, "mdlz, login pulatov_a")
        out = st_tasks.clarified_due()
        st = SupportTask.objects.get(message=q)
        self.assertEqual((st.assignee, st.reason), ("ganiyevxusniddin", "clarified:Xusniddin"))
        self.assertEqual(len(out), 1)
        self.assertEqual(st_tasks.clarified_due(), [])  # ikkinchi siklda takror yo'q
        self.assertEqual(SupportTask.objects.filter(message=q).count(), 1)

    def test_it_account_clarify_goes_to_operator(self):
        q = self.question("Ilova ochilmayapti ertalabdan beri")
        self.clarify(q, self.u_it, "Qaysi ilova?")
        st_tasks.clarified_due()
        self.assertEqual(SupportTask.objects.get(message=q).reason, "clarified:Xusniddin")

    def test_29750_ext_clarify_no_task(self):
        q = self.question("Vizit ochilmayapti UZ-00012345")
        self.clarify(q, self.u_eldar, "Skrinshot bormi?")
        self.assertEqual(st_tasks.clarified_due(), [])
        self.assertFalse(SupportTask.objects.filter(message=q).exists())

    def test_closed_by_agent_or_too_early_no_task(self):
        q = self.question("Aksiya chiqmayapti Toshkent d19")
        self.clarify(q, self.u_said, "Qaysi tovar?")
        Message.objects.filter(pk=q.pk).update(resolution=Message.YES, resolved_by="savol egasi")  # agent «rahmat» / 👍
        q2 = self.question("Zakaz yuborilmayapti bugun")
        self.clarify(q2, self.u_said, "Kod tt?", minutes=10)  # hali 30 daqiqa bo'lmadi
        self.assertEqual(st_tasks.clarified_due(), [])
        self.assertFalse(SupportTask.objects.exists())

    def test_staff_question_counts_redirect_does_not(self):
        q = self.question("Narx noto'g'ri chiqyapti")
        self.clarify(q, self.u_said, "Nima muammo", kind=Message.STAFF)  # «?» siz so'roq — aniqlashtirish
        q2 = self.question("Lokatsiya xato deyapti")
        self.clarify(q2, self.u_said, "Обратитесь к супервайзеру", kind=Message.STAFF)  # yo'naltirish — ish emas
        st_tasks.clarified_due()
        self.assertEqual(SupportTask.objects.get(message=q).reason, "clarified:Saidabror")
        self.assertFalse(SupportTask.objects.filter(message=q2).exists())

    def test_existing_task_or_before_deploy_untouched(self):
        q = self.question("Printer ishlamayapti")
        SupportTask.objects.create(message=q, assignee="StargroupSaid", title="Printer", text="Savol", reason="mention:Saidabror")
        self.clarify(q, self.u_xus, "Qaysi filial?")
        q2 = self.question("Kassa ochilmayapti")
        self.clarify(q2, self.u_xus, "Qaysi kassa?")
        with mock.patch.object(st_tasks, "CLARIFIED_SINCE", timezone.now() - timedelta(minutes=35)):  # deploydan oldingi — orqaga yo'q
            self.assertEqual(st_tasks.clarified_due(), [])
        self.assertEqual(SupportTask.objects.get(message=q).reason, "mention:Saidabror")
        self.assertFalse(SupportTask.objects.filter(message=q2).exists())
