"""AN51 (PM 09.12 10:00): «Vazifasiz ichki ish» ro'yxatida soxta holatlar — xodim faqat Pro-target'ni @ bilan ko'rsatgan (29403: Said
«@Guzel_Taipova», agent «@StargroupSaid»), savolni EXT yopgan (29750: «xodim: Guzel Taipova», agent «@IT_StarGroup???»). Ichki xodim
o'zi yopgani (29246, 29300 — Said) — avvalgidek."""
from datetime import timedelta

from django.utils import timezone

from support import control_report
from support import tasks as st_tasks
from support.models import Message

from .tests_an35 import Base


def taskless():
    now = timezone.now()
    return {q.pk: who for q, who in control_report.taskless_inner(now - timedelta(hours=1), now + timedelta(hours=1))}


class ExtOnlyTests(Base):
    def test_ext_only_mention(self):
        for t in ("@Guzel_Taipova", " @Guzel_Taipova ", "@Guzel_Taipova!"):
            self.assertTrue(st_tasks.ext_only_mention(t), t)
        for t in ("@Guzel_Taipova tekshirib bering", "@StargroupSaid", "@Guzel_Taipova @StargroupSaid", "Проверьте", ""):
            self.assertFalse(st_tasks.ext_only_mention(t), t)

    def test_29403_staff_only_points_to_ext(self):
        q = self.question("Geoteg ishlamayapti, sovuqda turibman", category="client")
        Message.objects.filter(pk=q.pk).update(handler=self.u_guzel, resolution=Message.YES, resolved_by="savol egasi",
                                               status=Message.ANSWERED)
        self.staff(q, "@StargroupSaid", user=self.user, kind=Message.INFO)
        self.staff(q, "@Guzel_Taipova", user=self.u_said)
        q.refresh_from_db()
        self.assertIsNone(st_tasks.work_doer(q))
        self.assertNotIn(q.pk, taskless())

    def test_29750_closed_by_ext(self):
        q = self.question("SR3 marshrutga nuqta qo'sha olmayapti", category="route")
        Message.objects.filter(pk=q.pk).update(handler=self.u_guzel, resolution=Message.YES, resolved_by="xodim: Guzel Taipova",
                                               status=Message.ANSWERED)
        self.staff(q, "@IT_StarGroup???", user=self.user, kind=Message.INFO)
        q.refresh_from_db()
        self.assertTrue(st_tasks.ext_closed(q))
        self.assertIsNone(st_tasks.work_doer(q))
        self.assertNotIn(q.pk, taskless())

    def test_open_question_redirected_to_ext_not_listed(self):
        q = self.question("Aksiya chiqmayapti", category="promo")  # toifa egasi — Said; Said faqat Guzelni ko'rsatdi
        self.staff(q, "@Guzel_Taipova", user=self.u_said)
        self.assertNotIn(q.pk, taskless())

    def test_29246_internal_closer_still_listed(self):
        q = self.bot_answered("Kumushbonu farm skidka", resolution=Message.YES)
        Message.objects.filter(pk=q.pk).update(handler=self.u_said, resolved_by="xodim: Saidabror")
        q.refresh_from_db()
        self.assertEqual(st_tasks.work_doer(q), self.said)
        self.assertEqual(taskless().get(q.pk), "Saidabror")
        self.assertFalse(st_tasks.ext_closed(q))
