"""Bot saqlamagan xabarga reply — davom qoidasi (KOORDINATSIYA T8, PM qarori 29.11):
reply qilingan xabar muallifi o'zi yoki noma'lum (bot, xodim) va shu odamning ochiq savoli (o'zi — 3 soat, noma'lum — 30 daqiqa)
bo'lsa VA yangi xabarda yangi identifikator (boshqa UZ-kod / STIR / zakaz / tovar kodi) bo'lmasa — o'sha savolning davomi;
boshqa agentning xabariga reply — alohida savol."""
from datetime import timedelta

from .models import Message, Settings, TgUser
from .tests import group_msg
from .tests_v21 import PROBLEM, ThreadBase


def reply(mid, uid, text, to, author_id, author_bot=False, photo=False):
    m = group_msg(mid, uid, text, reply_to=to, photo=photo)
    m["message"]["reply_to_message"]["from"] = {"id": author_id, "is_bot": author_bot, "first_name": "X"}
    return m


class ReplyRuleTests(ThreadBase):
    def setUp(self):
        super().setUp()
        Settings.objects.update(thread_window=2)  # prod: 2 daqiqa — oyna emas, reply hal qiladi

    def test_reply_to_own_unsaved_message_is_follow_up(self):
        q = self.escalated()
        # agentning o'z rasmiga (bot saqlamagan, message_id 5) reply — 25 daqiqa o'tgan bo'lsa ham davom
        Message.objects.filter(pk=q.pk).update(created_at=q.created_at - timedelta(minutes=25))
        self.h().handle(reply(11, 1, "Nma qlshm kere", to=5, author_id=1))
        self.assertEqual(self.questions(), 1)
        self.assertTrue(Message.objects.filter(kind=Message.INFO, question=q, message_id=11).exists())

    def test_reply_to_unknown_or_staff_within_30_min(self):
        q = self.escalated()
        self.h().handle(reply(11, 1, "@Guzel_Taipova", to=6, author_id=999, author_bot=True))  # botning saqlanmagan xabari
        self.assertEqual(self.questions(), 1)
        self.assertTrue(Message.objects.filter(kind=Message.INFO, question=q, message_id=11).exists())

    def test_unknown_author_after_30_min_is_new_question(self):
        q = self.escalated()
        Message.objects.filter(pk=q.pk).update(created_at=q.created_at - timedelta(minutes=40))
        self.h().handle(reply(11, 1, "Klient qo'shishda STIR xato deb chiqyapti", to=6, author_id=999, author_bot=True))
        self.assertEqual(self.questions(), 2)

    def test_reply_to_other_agent_is_separate(self):
        self.escalated()
        TgUser.objects.create(tg_id=2, name="Boshqa agent")
        self.h().handle(reply(11, 1, "Вот такая же история у меня", to=7, author_id=2))
        self.assertEqual(self.questions(), 2)

    def test_new_identifier_is_new_case(self):
        q = self.escalated()
        Message.objects.filter(pk=q.pk).update(text=PROBLEM + " UZ-00011111")
        self.h().handle(reply(11, 1, "UZ-00022222 klientda ham shunday", to=5, author_id=1))
        self.assertEqual(self.questions(), 2)
        self.h().handle(reply(12, 1, "UZ-00011111 hali ham turibdi", to=5, author_id=1))  # birinchi savol obyekti — davom
        self.assertEqual(self.questions(), 2)
        self.assertTrue(Message.objects.filter(kind=Message.INFO, question=q, message_id=12).exists())

    def test_reply_author_saved(self):
        self.h().handle(reply(11, 1, PROBLEM, to=7, author_id=2))
        self.assertEqual(Message.objects.get(message_id=11).reply_to_from, 2)
