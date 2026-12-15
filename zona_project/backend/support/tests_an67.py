"""AN67 / AN60 (4) (PM 11.12–15.12): agent o'z ochiq savoli haqida qayta yozadi — yangi savol emas.
30403 «Мою проблему когда решите?» (ochiq 30318), 30129 «Жавоб берилмади» (ochiq 30098 / 30058), AN67 (c): 30457 «hal bo'lmadi» (18:10) →
18:11 «Офис точка чикмаяпти Кориб берилар» + rasm (30464) — bot «tushunarsiz» deb yangi savol qilgan edi."""
from django.utils import timezone

from .models import Group, Message, Settings, TgUser
from .tests import group_msg
from .tests_v6 import FlowBase


class PendingFollowupTests(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.load()
        Settings.objects.update(merge_window=0, thread_window=0)
        self.h().handle(group_msg(1, 777, "salom"))

    def open_q(self, mid, text, **kw):
        user, _ = TgUser.objects.get_or_create(tg_id=777, defaults={"name": "Timur"})
        q = Message.objects.create(bot=self.bot, group=Group.objects.get(chat_id=-100), chat_id=-100, message_id=mid,
                                   user=user, kind=Message.QUESTION, text=text,
                                   status=kw.pop("status", Message.ESCALATED), **kw)
        Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timezone.timedelta(hours=5))
        return q

    def test_30403_when_solve_links_to_open_question(self):
        root = self.open_q(10, "3 ta nuqta nomi 1C da noto'g'ri, tuzatib bering")
        self.h().handle(group_msg(11, 777, "Мою проблему когда решите?"))
        m = Message.objects.get(message_id=11, chat_id=-100)
        self.assertEqual((m.kind, m.question_id), (Message.INFO, root.pk))

    def test_30129_no_answer_links_to_wrong_answered(self):
        root = self.open_q(20, "Не могу пробить заказ", status=Message.ANSWERED, review="wrong")
        self.h().handle(group_msg(21, 777, "Жавоб берилмади"))
        m = Message.objects.get(message_id=21, chat_id=-100)
        self.assertEqual((m.kind, m.question_id), (Message.INFO, root.pk))
        root.refresh_from_db()
        self.assertEqual(root.status, Message.ESCALATED)

    def test_30464_after_not_solved_same_topic(self):
        root = self.open_q(30, "К4 Фаргона Офис точкам чикмаяти", resolution=Message.NO, resolved_at=timezone.now())
        self.h().handle(group_msg(31, 777, "Офис точка чикмаяпти Кориб берилар"))
        m = Message.objects.get(message_id=31, chat_id=-100)
        self.assertEqual((m.kind, m.question_id), (Message.INFO, root.pk))

    def test_new_topic_after_not_solved_is_new_question(self):
        self.open_q(40, "К4 Фаргона Офис точкам чикмаяти", resolution=Message.NO, resolved_at=timezone.now())
        self.h().handle(group_msg(41, 777, "Aksiya 9+1 chiqmayapti Vivienne Sabo"))
        self.assertEqual(Message.objects.get(message_id=41, chat_id=-100).kind, Message.QUESTION)

    def test_no_open_question_regular_flow(self):
        self.h().handle(group_msg(51, 777, "Мою проблему когда решите?"))
        self.assertEqual(Message.objects.get(message_id=51, chat_id=-100).kind, Message.QUESTION)


class InfoFollowupTests(PendingFollowupTests):
    """AN54 (d): 29857 — Shahlo ertasi kuni ma'lumotini yozdi (30021) — alohida savol bo'lib qolgan edi; «aloo», faqat @xodim ham."""

    def test_next_day_phone_info_links(self):
        root = self.open_q(60, "PRBC: raqam boshqa akkauntga bog'langan")
        self.h().handle(group_msg(61, 777, "Shahlo Karimova +998 90 123 45 67"))
        m = Message.objects.get(message_id=61, chat_id=-100)
        self.assertEqual((m.kind, m.question_id), (Message.INFO, root.pk))

    def test_aloo_links(self):
        root = self.open_q(70, "Zakaz yuborilmayapti")
        self.h().handle(group_msg(71, 777, "Aloo"))
        self.assertEqual(Message.objects.get(message_id=71, chat_id=-100).question_id, root.pk)

    def test_new_question_next_day_not_linked(self):
        self.open_q(80, "PRBC: raqam boshqa akkauntga bog'langan")
        self.h().handle(group_msg(81, 777, "Aksiya 9+1 chiqmayapti Vivienne Sabo SR9"))
        self.assertEqual(Message.objects.get(message_id=81, chat_id=-100).kind, Message.QUESTION)

    def test_parent_tests_not_rerun(self):
        pass
