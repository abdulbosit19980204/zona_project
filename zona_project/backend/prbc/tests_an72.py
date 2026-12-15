"""AN72 (a) (PM 14.12 17:00): 30432 (BIC) — «moderatsiyaga yuborildi» ekrani → yozuv (mas'ul Pro-target, vazifa ochmaydi), bot PRBC kartasini
berdi («ProTarget: Qisman — nuqta turi 1C'da to'liq belgilanmagan (1C tomoni)»); 3 daqiqadan keyin agent «Хали куринмади» → TASK-3910
Saidabrorga. Sabab (prod'da qayta hisoblandi): kartadagi «(1C tomoni)» → AN16 — 1C tomoni egasi. Endi: moderatsiya kutish muddatida (60 daq.)
vazifa yo'q; muddatdan keyin — avvalgidek."""
from datetime import timedelta

from django.utils import timezone

from support import tasks as st_tasks
from support.models import Entry, Message, Settings
from support.runner import Handler, ext_wait, not_solved_task

from .tests_an9b import FixBase

CARD = ("📋 Skrinshotdagi nuqta bo'yicha arizangiz (PRBC, jonli):\n🟢 Ariza: **1C da yaratildi**\n🟡 ProTarget: **Qisman**\n"
        "   nuqta turi 1C'da to'liq belgilanmagan (1C tomoni)\nNuqta moderatsiyaga yuborildi — bu odatiy holat, odatda o'zi tasdiqlanadi.")


class ModerationWaitTests(FixBase):
    def setUp(self):
        super().setUp()
        Settings.objects.update(category_owners={"client": self.pt.pk, "price": self.said.pk}, category_backups={"client": self.said.pk},
                                task_all_escalated=True)
        self.entry = Entry.objects.create(kind="template", title="ProTarget: yangi nuqta moderatsiyaga yuborilgan", answer="Kuting",
                                          responsible=self.pt, creates_task=False, status="approved")

    def root(self, minutes, follow="Хали куринмади"):
        q = self.question("", category="client", entry=self.entry, answer_text=CARD, answered_by="bot",
                          answered_at=timezone.now() - timedelta(minutes=minutes))
        Message.objects.create(bot=self.bot, group=self.group, chat_id=-300, message_id=900 + Message.objects.count(), user=self.user,
                               kind=Message.INFO, question=q, text=follow, stage="re")
        return q

    def test_30432_three_minutes_no_task(self):
        q = self.root(3)
        self.assertTrue(ext_wait(q))
        d = Handler._root_decision(q)
        self.assertEqual(st_tasks.decide_task(q, d)[0], False)
        self.assertIsNone(not_solved_task(q))

    def test_after_wait_onec_side_as_before(self):
        q = self.root(70)
        self.assertFalse(ext_wait(q))
        need, who, reason = st_tasks.decide_task(q, Handler._root_decision(q))
        self.assertEqual((need, who), (True, "StargroupSaid"))

    def test_info_followup_keeps_an36(self):
        q = self.root(0, follow="Навоий sr3")                             # AN36 (28877): ma'lumot — 1C tomoni egasiga, avvalgidek
        self.assertFalse(ext_wait(q))
        self.assertEqual(st_tasks.decide_task(q, Handler._root_decision(q))[1], "StargroupSaid")
        for t in ("ещё не появилась", "hali korinmayapti", "не видно в протаргете"):
            self.assertTrue(ext_wait(self.root(5, follow=t)), t)

    def test_internal_entry_not_affected(self):
        e = Entry.objects.create(kind="template", title="Narx", answer="x", responsible=self.said, creates_task=True, status="approved")
        q = self.question("narx", category="price", entry=e, answer_text="(1C tomoni)", answered_at=timezone.now())
        self.assertFalse(ext_wait(q))
