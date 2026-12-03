"""AN42 (PM 03.12 10:40): xodim xabariga ertasi kuni reply yangi savol bo'lib ketgan — 29029 ← 28856 (Самир, MDLZ supervayzeri, Eldarning
«Пусть корректируют маршрут через 1с» xabariga: «Ответа некакова нету может обясните кто это изменил и как это исправлять»; bot AI bilan
yana «система / объект / время / скриншот» so'ragan). Endi: 3 kun ichida savol zanjiridagi xodim / bot xabariga reply — o'sha savolning
davomi, savol qayta ochiladi, AI javobi va qayta so'rash yo'q, guruhda mas'ulga eslatma."""
from unittest import mock

from django.utils import timezone

from .models import Group, Message, TgUser
from .tests import group_msg
from .tests_v6 import FlowBase

Q28856 = "По Нигоре Абдулаевой тошкент мр2 тт не исправлены было изменение в ее базе"
R29029 = "Ответа некакова нету может обясните кто это изменил и как это исправлять"


class Base(FlowBase):
    def setUp(self):
        super().setUp()
        self.h().handle(group_msg(1, 999, "salom"))
        self.group = Group.objects.get(chat_id=-100)
        self.samir = TgUser.objects.get_or_create(tg_id=600, defaults={"name": "Самир"})[0]
        self.eldar = TgUser.objects.get_or_create(tg_id=601, defaults={"name": "Eldar"})[0]

    def root(self, days=1, resolved=True, user=None):
        q = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=450, user=user or self.samir,
                                   kind=Message.QUESTION, text=Q28856, status=Message.ANSWERED, answered_by="Eldar", stage="staff",
                                   category="client", bot_reply_id=451)
        staff = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=461, user=self.eldar, kind=Message.STAFF,
                                       question=q, text="Пусть корректируют маршрут через 1с", status=Message.CLOSED, stage="staff")
        ago = timezone.now() - timezone.timedelta(days=days)
        Message.objects.filter(pk__in=[q.pk, staff.pk]).update(created_at=ago)
        if resolved:
            Message.objects.filter(pk=q.pk).update(resolution=Message.YES, resolved_at=ago, resolved_by="savol egasi")
        q.refresh_from_db()
        return q

    def reply(self, mid, uid, text, reply_to=461):
        from . import engine
        human = engine.Decision("", None, 0, "", True, [])
        with mock.patch("support.engine.decide", return_value=human) as dec,                 mock.patch("support.engine.followup", return_value=human) as fu:
            self.h().handle(group_msg(mid, uid, text, reply_to=reply_to))
        return Message.objects.get(message_id=mid), dec, fu


class UnsavedStaffMessageTests(Base):
    def test_reply_to_unsaved_staff_message_continues(self):
        """Prod 29029: Samir Eldarning bazada saqlanmagan 461-xabariga reply qilgan (Eldar zanjirda 452 da javob bergan)."""
        from zona.models import Member, TeamContact
        pt = Member.objects.create(name="Pro-target", role="P", level="EXT", is_team=True)
        TgUser.objects.filter(pk=self.eldar.pk).update(contact=TeamContact.objects.create(member=pt, name="Eldar", telegram="anarbekoov"))
        q = self.root()
        msg = group_msg(480, 600, R29029, reply_to=499)
        msg["message"]["reply_to_message"]["from"] = {"id": 601, "first_name": "Eldar"}
        from . import engine
        human = engine.Decision("", None, 0, "", True, [])
        with mock.patch("support.engine.decide", return_value=human) as dec:
            self.h().handle(msg)
        m = Message.objects.get(message_id=480)
        self.assertEqual((m.kind, m.question_id), (Message.INFO, q.pk))
        dec.assert_not_called()
        q.refresh_from_db()
        self.assertEqual(q.status, Message.ESCALATED)


class UnknownAuthorTests(Base):
    def test_reply_to_unknown_author_with_marker_continues_own_question(self):
        """Prod: 461 muallifi (9136836377) bazada yo'q — savol egasining xodim javob bergan savoliga «нету / как исправить» bilan."""
        q = self.root()
        msg = group_msg(481, 600, R29029, reply_to=499)
        msg["message"]["reply_to_message"]["from"] = {"id": 9136836377, "first_name": "Eldar"}
        from . import engine
        with mock.patch("support.engine.decide", return_value=engine.Decision("", None, 0, "", True, [])) as dec:
            self.h().handle(msg)
        self.assertEqual(Message.objects.get(message_id=481).question_id, q.pk)
        dec.assert_not_called()

    def test_reply_to_unknown_author_without_marker_is_new(self):
        self.root()
        msg = group_msg(482, 600, "Aksiya chiqmayapti Strong 13%", reply_to=499)
        msg["message"]["reply_to_message"]["from"] = {"id": 9136836377, "first_name": "X"}
        from . import engine
        with mock.patch("support.engine.decide", return_value=engine.Decision("", None, 0, "", True, [])):
            self.h().handle(msg)
        self.assertEqual(Message.objects.get(message_id=482).kind, Message.QUESTION)


class ContinueTests(Base):
    def test_29029_reply_to_staff_next_day_reopens_root(self):
        q = self.root()
        sent = len(self.tg.sent)
        m, dec, fu = self.reply(470, 600, R29029)
        self.assertEqual((m.kind, m.question_id), (Message.INFO, q.pk))                 # yangi savol yo'q
        dec.assert_not_called()
        fu.assert_not_called()                                                          # AI javobi / qayta so'rash yo'q
        q.refresh_from_db()
        self.assertEqual((q.resolution, q.status), (Message.NO, Message.ESCALATED))     # qayta ochildi
        self.assertEqual(Message.objects.filter(kind=Message.QUESTION).exclude(message_id__in=[1, 450]).count(), 0)
        self.assertTrue(any("⏰" in (x.get("text") or "") for x in self.tg.sent[sent:]))  # guruhda mas'ulga eslatma

    def test_reply_to_bot_answer_with_not_fixed_continues(self):
        q = self.root()
        m, _d, _f = self.reply(471, 600, "hali ham to'g'rilanmagan, nuqtalar boshqa", reply_to=451)
        self.assertEqual((m.kind, m.question_id), (Message.INFO, q.pk))

    def test_older_than_3_days_or_other_outlet_is_new_question(self):
        self.root(days=4)
        m, _d, _f = self.reply(472, 600, R29029)
        self.assertEqual(m.kind, Message.QUESTION)
        Message.objects.all().exclude(message_id=1).delete()
        self.root()
        m, _d, _f = self.reply(473, 600, "UZ-00077777 nuqta ham chiqmayapti, nega?")
        self.assertEqual(m.kind, Message.QUESTION)                                      # boshqa obyekt — yangi holat

    def test_other_agent_reply_is_own_question(self):
        self.root()
        m, _d, _f = self.reply(474, 602, "Менда ham нету, как это исправлять?")
        self.assertNotEqual(m.question_id, Message.objects.get(message_id=450).pk)
