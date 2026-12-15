"""AN66 (c) (PM 14.12): 30424 (MDLZ, Uldanay, dostavshik Sergeli → Yashnobod) — toifa order (egasi EXT), Saidabror savolni qabul qilgan
(handler, stage staff), guruhga faqat «Assalomu alekum» yozgan, agent «hal bo'ldi» bosgan → work_doer = None: vazifa ham, «vazifasiz ichki ish»
qatori ham yo'q edi. Endi: qabul qilgan ichki xodim — ishni qilgan (EXT qabul qilgan bo'lsa — yo'q)."""
from datetime import timedelta

from django.utils import timezone

from support import control_report
from support import tasks as st_tasks
from support.models import Message

from .tests_an35 import Base


class HandlerDoerTests(Base):
    def test_30424_handler_closed_by_asker_is_doer(self):
        q = self.question("Dostavshik Sergelidan Yashnobodga o'zgartirib bering", category="order", stage="staff",
                          handler=self.u_said, resolution=Message.YES, resolved_by="savol egasi")
        self.staff(q, "Assalomu alekum")
        self.assertEqual(st_tasks.work_doer(q), self.said)
        now = timezone.now()
        rows = {x.pk: who for x, who in control_report.taskless_inner(now - timedelta(hours=1), now + timedelta(hours=1))}
        self.assertEqual(rows.get(q.pk), "Saidabror")

    def test_ext_handler_not_doer(self):
        q = self.question("Lokatsiya xato", category="client", stage="staff", handler=self.u_eldar,
                          resolution=Message.YES, resolved_by="savol egasi")
        self.assertIsNone(st_tasks.work_doer(q))


class MentionInExtCategoryTests(Base):
    """AN62 (a) (PM 11.12–12.12): 30190 «@StargroupSaid zakaz ura olmaypman» — toifa order (egasi Pro-target, EXT), vazifa ochilmagan edi."""

    def decision(self):
        from support.engine import Decision, _person
        d = Decision("", None, 0, "", True, [_person(self.pt)])
        d.owner = True
        return d

    def test_30190_internal_mention_gets_task(self):
        q = self.question("@StargroupSaid zakaz ura olmaypman", category="order")
        need, _tg, reason = st_tasks.decide_task(q, self.decision())
        self.assertEqual((need, reason), (True, "mention:Saidabror"))

    def test_ext_mention_no_task(self):
        q = self.question("@Guzel_Taipova lokatsiya xato", category="client")
        self.assertFalse(st_tasks.decide_task(q, self.decision())[0])
