"""AN57 (PM 10.12 13:00): COSMOPROF, E-Navoi SR1 — 24 soatda 2371 bo'yicha 5 ta savol: bot ko'rsatmani qayta-qayta to'liq yozdi; ST254 botda
`done`, PRBC'da TASK-3744 In Progress; botning «kodni yozing» so'roviga kelgan «Код: UZ-00069590.» (30032, 30041) alohida savol va vazifa
bo'ldi. Endi: (a) uchinchisidan qisqa «Bu muammo TASK-… da»; (b) PRBC'da ochiq vazifaning bot yozuvi «sent»; (c) kod xabari — davom."""
from datetime import timedelta
from unittest import mock

from django.utils import timezone

from prbc.models import Task as PrbcTask
from zona.models import Member

from . import runner
from .models import Entry, Message, Settings, SupportTask
from .tests import group_msg
from .tests_v6 import FlowBase

ROUTE = "Для данной ТТ не найдены активные маршруты доставки"


class Base(FlowBase):
    def setUp(self):
        super().setUp()
        self.said = Member.objects.create(name="Saidabror", role="Operator", level="L1", telegram="StargroupSaid")
        self.route = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, responsible=self.said, creates_task=True,
                                          task_assignee="StargroupSaid", title="ProTarget: «" + ROUTE + "»",
                                          triggers=["не найдены активные маршруты доставки"],
                                          answer="Yetkazish marshruti yo'q. Nuqta kodini (UZ-…) yozing — Saidabror bog'laydi.")
        s = Settings.load()
        s.ai_enabled = s.ai_primary = False
        s.tasks_enabled, s.task_all_escalated, s.task_mode, s.merge_window = True, True, "api", 0
        s.category_owners = {"delivery": self.said.pk}
        s.save()

    def ask(self, mid, text, hours_ago=0):
        Message.objects.filter(chat_id=-100).update(created_at=timezone.now() - timedelta(hours=1))
        runner.Handler._answered.clear()  # 90 soniyalik «shu javob berildi» belgisi — prod'da savollar daqiqalar oralig'ida
        self.h().handle(group_msg(mid, 901, text))
        return Message.objects.get(message_id=mid, chat_id=-100)


class OpenTaskRepeatTests(Base):
    def test_third_question_short_and_duplicate(self):
        q1 = self.ask(1, ROUTE + ". Заказ не проходит")
        st = SupportTask.objects.get(message=q1)
        PrbcTask.objects.create(prbc_id=3744, code="TASK-3744", title="x", kind=PrbcTask.OURS, status_category="in_progress",
                                support_task=st)
        SupportTask.objects.filter(pk=st.pk).update(duplicates=[], status=SupportTask.DONE)  # AN57 (b): botda «done»
        q2 = self.ask(2, "Опять " + ROUTE.lower() + ", клиент другой не выходит")
        st.refresh_from_db()
        self.assertEqual(st.status, SupportTask.SENT)  # PRBC'da ochiq — bot yozuvi qaytdi
        self.assertIn(q2.pk, st.duplicates)
        q3 = self.ask(3, ROUTE + " — снова не могу пробить заказ")
        self.assertIn("TASK-3744", q3.answer_text)
        self.assertIn("Saidabror", q3.answer_text)
        self.assertNotIn("Nuqta kodini", q3.answer_text)
        st.refresh_from_db()
        self.assertIn(q3.pk, st.duplicates)
        self.assertEqual(SupportTask.objects.count(), 1)

    def test_code_reply_is_continuation(self):
        root = Message.objects.create(bot=self.bot, chat_id=-100, message_id=50, kind=Message.QUESTION, status=Message.ESCALATED,
                                      user=self.tgu(901), text=ROUTE, entry=self.route,
                                      answer_text="🚚 Маршрут не найден. Напишите код точки (UZ-…), Саидаброр привяжет.")
        Message.objects.filter(pk=root.pk).update(created_at=timezone.now() - timedelta(minutes=20))
        with mock.patch.object(runner.Handler, "_nudge", return_value=False):
            self.h().handle(group_msg(51, 901, "Код: UZ-00069590."))
        m = Message.objects.get(message_id=51, chat_id=-100)
        self.assertEqual((m.kind, m.question_id), (Message.INFO, root.pk))
        self.assertEqual(Message.objects.filter(kind=Message.QUESTION).count(), 1)

    def test_code_without_request_is_question(self):
        self.h().handle(group_msg(60, 902, "Код: UZ-00069411."))
        self.assertEqual(Message.objects.get(message_id=60, chat_id=-100).kind, Message.QUESTION)

    def tgu(self, uid):
        from .models import TgUser
        return TgUser.objects.get_or_create(tg_id=uid, defaults={"name": f"U{uid}"})[0]


class MassIncidentTests(Base):
    """AN57 (09.12): 2371 — bir guruhda bir soatda 7 savol, 3 vazifa; endi 3-savoldan «ommaviy holat», vazifa bitta."""

    def ask_as(self, mid, uid, text, chat=-100):
        runner.Handler._answered.clear()
        self.h().handle(group_msg(mid, uid, text, chat=chat))
        return Message.objects.get(message_id=mid, chat_id=chat)

    def test_three_agents_one_group_mass(self):
        q1 = self.ask_as(1, 911, ROUTE + ". Заказ не проходит")
        st = SupportTask.objects.get(message=q1)
        q2 = self.ask_as(2, 912, ROUTE + " у меня тоже")
        self.assertNotIn("массов", q2.answer_text)  # 2 ta — hali ommaviy emas
        q3 = self.ask_as(3, 913, ROUTE + ", не могу пробить заказ")
        self.assertIn("массовый случай", q3.answer_text)
        self.assertIn("@StargroupSaid", q3.answer_text)  # chegaraga yetgan birinchi marta — mas'ul chaqiriladi
        q4 = self.ask_as(4, 914, ROUTE)
        self.assertIn("массовый случай", q4.answer_text)
        self.assertNotIn("@StargroupSaid", q4.answer_text)
        st.refresh_from_db()
        self.assertTrue({q3.pk, q4.pk} <= set(st.duplicates), st.duplicates)
        self.assertEqual(SupportTask.objects.exclude(pk=st.pk).filter(message__in=[q3, q4]).count(), 0)
        other = self.ask_as(5, 915, ROUTE + ". Заказ не проходит", chat=-200)  # boshqa guruh — odatdagidek
        self.assertNotIn("массов", other.answer_text)

    def test_off_when_zero(self):
        s = Settings.load()
        s.mass_count = 0
        s.save()
        for i, uid in enumerate((921, 922, 923), start=10):
            q = self.ask_as(i, uid, ROUTE + f" {i}")
        self.assertNotIn("массов", q.answer_text)
