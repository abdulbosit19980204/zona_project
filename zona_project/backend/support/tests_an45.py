"""AN45 / AN46 (PM 03.12 17:30).
AN45: 29196 «Мой вопрос так не решился я немогу зайти в программу !!! … возле магазина стою 2 часа» — o'sha agentning Done TASK-3516
(29166, login) qayta ochilmagan, yangi savol client → Pro-target bo'lib qolgan. AN46: 29298 — o'sha zakaz oynasi («Способ оплаты …
Выберите дату доставки») «To'lov» bo'lib ikkinchi vazifa (TASK-3551 ≈ TASK-3522)."""
from django.test import SimpleTestCase
from django.utils import timezone

from prbc.models import Task

from . import systems
from .engine import Decision
from .models import Group, Message, Settings, SupportTask, TgUser
from .tasks import _same_topic
from .tests import group_msg
from .tests_v6 import FlowBase

T29196 = "Мой вопрос так не решился я немогу зайти в программу !!! Когда решите мою проблему возле магазина стою 2 часа"
OCR_ORDER = "Оформление заказа\nЗаказ №393942\nСпособ оплаты\nБезналичными\nВыберите дату доставки\nДоставщик"


class DetectTests(SimpleTestCase):
    def test_cant_login_is_login_even_with_shop(self):
        self.assertEqual(systems.detect(T29196)["category"], "login")
        self.assertEqual(systems.detect("Xaliyam kirolmayapman dasturga")["category"], "login")
        self.assertNotEqual(systems.detect("В программе не входит ИНН 310208121")["category"], "login")     # nuqta ko'rinmaydi — login emas

    def test_order_screen_payment_word_not_payment(self):
        self.assertNotEqual(systems.detect("", OCR_ORDER)["category"], "payment")
        self.assertEqual(systems.detect("Akt sverka chiqmayapti, qarz qancha")["category"], "payment")      # matndan — avvalgidek


class NotSolvedReopenTests(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.load()
        Settings.objects.update(thread_window=2, merge_window=0)
        self.h().handle(group_msg(1, 999, "salom"))
        self.group = Group.objects.get(chat_id=-100)
        self.agent = TgUser.objects.create(tg_id=1196, name="Dark angel")
        self.root = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=300, user=self.agent, kind=Message.QUESTION,
                                           text="Programmaga kira olmayapman", category="login", status=Message.ANSWERED, resolution=Message.YES)
        Message.objects.filter(pk=self.root.pk).update(created_at=timezone.now() - timezone.timedelta(hours=1))
        self.st = SupportTask.objects.create(message=self.root, assignee="ganiyevxusniddin", title="Kirish")
        Task.objects.create(prbc_id=3516, code="TASK-3516", title="t", kind=Task.OURS, status_category="done", support_task=self.st,
                            completed_at=timezone.now() - timezone.timedelta(minutes=40))

    def test_29196_reopens_task_3516(self):
        self.h().handle(group_msg(505, 1196, T29196))
        m = Message.objects.get(message_id=505, chat_id=-100)
        self.assertEqual((m.stage, m.question_id), ("dup", self.root.pk))
        self.st.refresh_from_db()
        self.assertIn(m.pk, self.st.duplicates)
        self.assertFalse(SupportTask.objects.exclude(pk=self.st.pk).exists())

    def test_other_agent_not_linked(self):
        self.h().handle(group_msg(506, 7777, "Мой вопрос так не решился, акция не работает"))
        self.assertNotEqual(Message.objects.get(message_id=506, chat_id=-100).stage, "dup")


class SameOrderTests(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.load()
        self.h().handle(group_msg(1, 999, "salom"))
        self.group = Group.objects.get(chat_id=-100)
        self.agent = TgUser.objects.create(tg_id=1202, name="Xurshida")

    def q(self, mid, text, ocr, category):
        return Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=mid, user=self.agent, kind=Message.QUESTION,
                                      text=text, ocr_text=ocr, photo_file_id="big", category=category)

    def test_29298_joins_delivery_task_3522(self):
        root = self.q(400, "", "Для данной ТТ не найдены активные маршруты доставки\nЗаказ №393942", "delivery")
        task = SupportTask.objects.create(message=root, assignee="StargroupSaid", title="Yetkazish marshruti")
        later = self.q(401, "", OCR_ORDER, systems.detect("", OCR_ORDER)["category"])
        self.assertEqual(_same_topic(later, Decision("", None, 0, "", True, [])), task)


class CompletedAfterComplaintTests(NotSolvedReopenTests):
    def test_task_closed_after_complaint_not_reopened_by_it(self):
        """Prod: 29231 (14:07) — 29135 vazifasi 17:47 da Done bo'lgan; shikoyat paytida Done emas edi — AN32 yo'li ishlamaydi."""
        Task.objects.filter(code="TASK-3516").update(completed_at=timezone.now() + timezone.timedelta(hours=1))
        self.h().handle(group_msg(507, 1196, "Xaliyam kirolmayapman"))
        self.assertNotEqual(Message.objects.get(message_id=507, chat_id=-100).stage, "dup")
