"""AN66 (c) (PM 14.12): 30424 (MDLZ, Uldanay, dostavshik Sergeli → Yashnobod) — toifa order (egasi EXT), Saidabror savolni qabul qilgan
(handler, stage staff), guruhga faqat «Assalomu alekum» yozgan, agent «hal bo'ldi» bosgan → work_doer = None: vazifa ham, «vazifasiz ichki ish»
qatori ham yo'q edi. Endi: qabul qilgan ichki xodim — ishni qilgan (EXT qabul qilgan bo'lsa — yo'q)."""
from datetime import timedelta

from django.utils import timezone

from support import control_report
from support import tasks as st_tasks
from support.models import Message, Settings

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


class PickedByStaffTests(Base):
    """AN54 (g) (PM 10.12): 30058 — toifa order (Pro-target), Saidabror aniqlashtirdi («Какой точка ?») — vazifa ochilmagan edi."""

    def test_30058_internal_clarify_opens_task(self):
        s = Settings.load()
        s.category_owners = {**(s.category_owners or {}), "order": self.pt.pk}  # prod: order → Pro-target (EXT)
        s.save()
        q = self.question("Заказ не проходит, доставщик не выбирается", category="order")
        Message.objects.filter(pk=q.pk).update(status=Message.ESCALATED)
        q.refresh_from_db()
        st = self.say(q, self.u_said, "Какой точка ?")
        self.assertIsNotNone(st)
        self.assertTrue(st.reason.startswith("picked:Saidabror"), st.reason)

    def test_ext_staff_clarify_no_task(self):
        q = self.question("Lokatsiya xato, to'g'irlab bering", category="client")
        Message.objects.filter(pk=q.pk).update(status=Message.ESCALATED)
        q.refresh_from_db()
        self.assertIsNone(self.say(q, self.u_eldar, "Какой точка ?"))

    def test_bot_answered_clarify_no_task(self):
        q = self.question("Заказ не проходит", category="order")
        Message.objects.filter(pk=q.pk).update(status=Message.ANSWERED, answered_by="bot")
        q.refresh_from_db()
        self.assertIsNone(self.say(q, self.u_said, "Какой точка ?"))  # bot javob bergan — vazifa yakuniy javobda (AN35)


class TasklessOrphanTests(Base):
    """AN54 (b) / (c) / (e) (PM 09.12–10.12): 29857 — uzatilgan, toifasiz, mas'ulsiz, 5,5 soat javobsiz savol «vazifasiz ichki ish» da
    yo'q edi; Xusniddin keyin «tekshirib koring» deb yozgach ham yo'q (birinchi bosqich uni «ko'rilgan» qilib qo'yardi). Операторы
    qoralamasi (29922) 30 daqiqada javobsiz — ham ro'yxatda."""

    def rows(self):
        now = timezone.now()
        return {x.pk: who for x, who in control_report.taskless_inner(now - timedelta(days=1), now + timedelta(hours=1))}

    def old(self, q, minutes=40):
        Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timedelta(minutes=minutes))

    def test_29857_orphan_listed_then_staff_doer(self):
        q = self.question("This number belongs to another PRBC account", category="")
        Message.objects.filter(pk=q.pk).update(status=Message.ESCALATED, stage="prbc")
        self.old(q)
        self.assertEqual(self.rows().get(q.pk), control_report.ORPHAN)
        self.staff(q, "tekshirib koring", user=self.u_xus)
        self.assertEqual(self.rows().get(q.pk), "Xusniddin")

    def test_fresh_or_ext_category_not_orphan(self):
        q = self.question("Savol yangi", category="")
        Message.objects.filter(pk=q.pk).update(status=Message.ESCALATED)
        self.assertNotIn(q.pk, self.rows())  # 30 daqiqa o'tmagan
        q2 = self.question("Klient qo'shilmayapti", category="client")  # Pro-target (29848)
        Message.objects.filter(pk=q2.pk).update(status=Message.ESCALATED)
        self.old(q2)
        self.assertNotIn(q2.pk, self.rows())

    def test_drafted_after_30_min_listed(self):
        q = self.question("База Food - Самарканд aksiya chiqmayapti", category="promo")
        Message.objects.filter(pk=q.pk).update(status=Message.DRAFTED)
        self.assertNotIn(q.pk, self.rows())
        self.old(q)
        self.assertEqual(self.rows().get(q.pk), "Saidabror")
