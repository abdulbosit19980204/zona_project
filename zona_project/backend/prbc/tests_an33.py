"""AN33 (PM 02.12 11:00): yopiq savolga xodimning bir so'zli javobi mazmunli (28854: «С&С га борми кушимча акция?» → Said: «Bor» — vazifa
ochilmagan, holat / audit / vazifasiz ish ko'rmagan). «ok», «+», «👍» — avvalgidek mazmunsiz; ochiq savolga «Bor» — avvalgidek."""
from django.test import SimpleTestCase

from support.models import Message, Settings, SupportTask

from . import control, tasks
from .tests_an9b import FixBase

Q28854 = "Ассалому алайкум С& С га борми кушимча акция?"


class YesNoTests(SimpleTestCase):
    def test_closed_question_short_answers(self):
        for q in (Q28854, "Aksiya bormi", "Bu nuqtaga skidka bo'ladimi?", "Есть ли акция на Strong?", "Можно ли продлить?", "Ertaga kelasizmi?"):
            for a in ("Bor", "bor.", "Yo'q", "Ha", "Да", "Нет", "Есть", "Bo'ladi", "mumkin", "Bor 5%"):
                self.assertTrue(tasks.meaningful(a, question=q), (q, a))
        for a in ("ok", "+", "👍", "@StargroupSaid"):
            self.assertFalse(tasks.meaningful(a, question=Q28854), a)

    def test_open_question_or_no_question_keeps_old_rule(self):
        self.assertFalse(tasks.meaningful("Bor"))
        self.assertFalse(tasks.meaningful("Bor", question="Aksiya chiqmayapti, nima qilay"))
        self.assertFalse(tasks.meaningful("Да", question="Почему не выходит скидка"))
        self.assertTrue(tasks.meaningful("Есть"))                                       # ≥ 4 harf — avvalgidek


class AnsweredYesNoTests(FixBase):
    def setUp(self):
        super().setUp()
        Settings.objects.update(category_owners={"promo": self.said.pk, "client": self.pt.pk}, task_all_escalated=True)

    def reply(self, q, user, text):
        from support.runner import Handler
        h = Handler.__new__(Handler)
        h.tg, h.bot, h.history, h.executor, h.settings = self.tg, self.bot, False, None, Settings.load()
        h._answered_task(q, user, text)
        return SupportTask.objects.filter(message=q).first()

    def test_28854_bor_opens_done_task_for_saidabror(self):
        q = self.question(Q28854, category="promo")
        Message.objects.filter(pk=q.pk).update(stage="ask")
        st = self.reply(q, self.u_said, "Bor")
        self.assertEqual((st.assignee, st.reason), ("StargroupSaid", "answered:Saidabror"))
        self.staff(q, "Bor")
        tasks.process_support_queue(self.conn, self.fake)
        self.assertEqual(control.push_status(self.conn, self.fake), 1)
        from .models import Task
        self.assertEqual(Task.objects.get(support_task=st).status_category, "done")

    def test_ok_plus_thumb_still_no_task(self):
        for i, text in enumerate(("ok", "+", "👍")):
            q = self.question(Q28854 + f" {i}", category="promo")
            Message.objects.filter(pk=q.pk).update(stage="ask")
            self.assertIsNone(self.reply(q, self.u_said, text), text)
