"""PM avto-nazorat (KOORDINATSIYA AN1–AN8, 30.11) — regressiya testlari."""
from django.test import TestCase
from django.utils import timezone

from . import systems
from .models import Message
from .tests import group_msg
from .tests_v21 import ThreadBase


class ClosedReplyNewIssueTests(ThreadBase):
    """AN1: yopilgan / eski savolga (bot javobiga) reply qilingan yangi muammo — yangi savol, jim yutilmaydi."""

    def closed(self, mid=10, hours=23):
        q = self.escalated(mid)
        Message.objects.filter(pk=q.pk).update(bot_reply_id=5000 + mid, resolution=Message.YES,
                                               resolved_at=timezone.now() - timezone.timedelta(hours=hours - 1),
                                               created_at=timezone.now() - timezone.timedelta(hours=hours))
        q.refresh_from_db()
        return q

    def test_reply_to_closed_answer_with_new_problem_is_a_new_question(self):
        q = self.closed()
        self.h().handle(group_msg(20, 1, "Надо поменять этому клиенту рассрочка причисление UZ-00064898", reply_to=q.bot_reply_id,
                                  photo=True))
        new = Message.objects.filter(kind=Message.QUESTION, message_id=20).first()
        self.assertIsNotNone(new)  # 28561: avval kind=info bo'lib yutilardi
        self.assertFalse(Message.objects.filter(kind=Message.INFO, message_id=20).exists())
        self.assertEqual(systems.detect(new.text)["category"], "payment")

    def test_thanks_to_closed_answer_is_not_a_new_question(self):
        q = self.closed(11)
        self.h().handle(group_msg(21, 1, "Ҳал қилдик, раҳмат!", reply_to=q.bot_reply_id))
        self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=21).exists())

    def test_thanks_sentence_to_closed_answer_is_not_new(self):  # 28472
        q = self.closed(15)
        self.h().handle(group_msg(25, 1, "Видимо вы отвязали у агента вышло правильно  Спасибо большое", reply_to=q.bot_reply_id))
        self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=25).exists())

    def test_answer_to_bot_ask_stays_info(self):
        q = self.escalated(12)
        Message.objects.filter(pk=q.pk).update(bot_reply_id=6012, stage="ask", status=Message.NEW,
                                               created_at=timezone.now() - timezone.timedelta(hours=2))
        self.h().handle(group_msg(22, 1, "UZ-00012345 klient, vizit ochilmayapti", reply_to=6012))
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=22, question=q).exists())
        self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=22).exists())

    def test_fresh_open_question_reply_stays_info(self):
        q = self.escalated(13)
        Message.objects.filter(pk=q.pk).update(bot_reply_id=6013)  # ochiq, yangi — odatdagidek davom
        self.h().handle(group_msg(23, 1, "yana shu xato chiqyapti, nima qilay", reply_to=6013))
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=23, question=q).exists())

    def test_payment_category_words(self):
        for t in ("Надо поменять этому клиенту рассрочка причисление", "rassrochka qilib bering klientga",
                  "клиенту нужно перечисление"):
            self.assertEqual(systems.detect(t)["category"], "payment", t)

    def test_control_report_lists_unanswered_info_after_close(self):
        from . import control_report
        q = self.closed(14, hours=5)
        Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=24, user=q.user, kind=Message.INFO,
                               question=q, text="yana chiqmayapti", status=Message.CLOSED)
        start = timezone.now() - timezone.timedelta(hours=1)
        lines = control_report._closed_reply_lines(start, timezone.now() + timezone.timedelta(minutes=1))
        self.assertTrue(lines and "javobsiz xabarlar:</b> 1" in lines[0], lines)


class ThanksAndStaffReplyTests(ThreadBase):
    """AN2 (a, b): rahmat / yopuvchi gap va xodim javobiga reply — yangi savol ham, vazifa ham emas."""

    def test_thanks_without_open_question_is_attached_not_new(self):
        q = self.escalated(30)
        Message.objects.filter(pk=q.pk).update(resolution=Message.YES, resolved_at=timezone.now())
        self.h().handle(group_msg(31, 1, "Спасибо. Следующим заказом проверим"))
        self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=31).exists())
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=31, question=q).exists())

    def test_reply_to_staff_answer_joins_the_conversation(self):
        q = self.escalated(32)
        Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=33, user=self.staff_user(),
                               kind=Message.STAFF, question=q, text="Qayta yuboring, endi ishlaydi", status=Message.CLOSED)
        self.h().handle(group_msg(34, 1, "Уже заказ пробит, накладные вышли", reply_to=33))
        self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=34).exists())
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=34, question=q).exists())

    def test_reply_to_staff_with_question_mark_is_not_swallowed(self):
        q = self.escalated(35)
        Message.objects.filter(pk=q.pk).update(resolution=Message.YES, resolved_at=timezone.now(),
                                               created_at=timezone.now() - timezone.timedelta(hours=3))
        Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=36, user=self.staff_user(),
                               kind=Message.STAFF, question=q, text="Qayta yuboring", status=Message.CLOSED)
        self.h().handle(group_msg(37, 1, "Boshqa nuqtada ham shunday, UZ-00099999 nima qilay?", reply_to=36))
        self.assertFalse(Message.objects.filter(kind=Message.INFO, message_id=37, question=q).exists())
        self.assertTrue(Message.objects.filter(kind=Message.QUESTION, message_id=37).exists())  # yangi muammo — savol

    def staff_user(self):
        from zona.models import Department, Member

        from .models import TgUser
        dep = Department.objects.first() or Department.objects.create(name="IT")
        m = Member.objects.create(name="Eldar", role="r", department=dep)
        return TgUser.objects.get_or_create(tg_id=777, defaults={"name": "Eldar", "member": m})[0]


class WaitingListTests(TestCase):
    """AN8: /support «Javob kutmoqda» — kartadagi son va ro'yxat bir xil doirada (7 kun, jonli, testsiz, «hal bo'ldi» siz)."""

    def setUp(self):
        from django.contrib.auth.models import User
        from rest_framework.test import APIClient

        from zona.crypto import encrypt

        from .models import Bot, Group
        bot = Bot.objects.create(name="S", token_enc=encrypt("1:x"))
        self.rop = Group.objects.create(bot=bot, chat_id=-1, title="ROP")
        self.test = Group.objects.create(bot=bot, chat_id=-2, title="VAZIFALAR", is_test=True)
        self.bot, self.n = bot, 0
        self.api = APIClient()
        self.api.force_authenticate(User.objects.create_superuser("adm", "a@x.uz", "x"))

    def q(self, group, status=Message.ESCALATED, resolution="", days=0):
        self.n += 1
        m = Message.objects.create(bot=self.bot, group=group, chat_id=group.chat_id, message_id=self.n, kind=Message.QUESTION,
                                   text=f"savol {self.n}", status=status, resolution=resolution)
        if days:
            Message.objects.filter(pk=m.pk).update(created_at=timezone.now() - timezone.timedelta(days=days))
        return m

    def test_card_count_equals_list(self):
        keep = [self.q(self.rop), self.q(self.rop, Message.DRAFTED), self.q(self.rop, Message.NEW, Message.ASKED)]
        self.q(self.test)  # test guruh
        self.q(self.rop, resolution=Message.YES)  # hal bo'lgan
        self.q(self.rop, days=20)  # davrdan tashqari
        self.q(self.rop, Message.ANSWERED)
        w = self.api.get("/api/support/stats/", {"days": 7}).json()["waiting"]
        self.assertEqual(sum(w.values()), 3)
        rows = self.api.get("/api/support/messages/", {"status": "escalated,drafted,new", "waiting": 1, "days": 7}).json()
        rows = rows["results"] if isinstance(rows, dict) else rows
        self.assertEqual(sorted(r["id"] for r in rows), sorted(m.pk for m in keep))
        # filtrsiz (eski) so'rov o'zgarmagan
        old = self.api.get("/api/support/messages/", {"status": "escalated,drafted,new"}).json()
        old = old["results"] if isinstance(old, dict) else old
        self.assertEqual(len(old), 6)
