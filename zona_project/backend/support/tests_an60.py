"""AN60 (1) (PM 10.12–11.12): 30058 / 30098 — «Оформление заказа» ekranida inglizcha 1C xatosi «Delivery routes were found only on warehouses
that do not match the resolved outlet+portfolio warehouse. Check warehouse mapping…» — bot 174 («Ошибка при отправке заказа») va 393
(«Заказ остался в Корзине», ishonch 100) ni bergan, vazifa yo'q. To'g'risi — yetkazish marshruti yozuvi (2371, Saidabror, vazifa)."""
from unittest import mock

from django.test import TestCase

from zona.models import Member

from . import engine, systems
from .models import Entry, Message, Settings, SupportTask
from .tests import group_msg
from .tests_v6 import FlowBase

EN_OCR = ("Оформление заказа\nDelivery routes were found only on warehouses that do not match the resolved outlet+portfolio warehouse. "
          "Check warehouse mapping for outlet location\nДоставщик")


class RouteErrorTests(TestCase):
    def setUp(self):
        Settings.load()
        Settings.objects.update(ai_enabled=False, ai_primary=False)
        said = Member.objects.create(name="Saidabror", role="Operator", level="L1")
        self.route = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, responsible=said, creates_task=True,
                                          title="ProTarget: «Для данной ТТ не найдены активные маршруты доставки»",
                                          triggers=["не найдены активные маршруты доставки"], answer="Yetkazish marshruti yo'q.")
        self.e174 = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Ошибка при отправке заказа",
                                         questions=["заказ не отправляется", "Не могу пробить заказ"], answer="Zakaz yuborilmadi.")
        self.e393 = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Заказ остался в Корзине",
                                         questions=["Не могу пробить заказ", "заказ в корзине"], answer="Sinxronlang.")

    def test_english_route_error_goes_to_route_entry(self):
        text = "Доброе утро. Не могу пробить заказ"
        d = engine.decide(text + "\n" + EN_OCR, "ru", text=text, ocr=EN_OCR)
        self.assertEqual(d.entry, self.route)
        self.assertEqual(systems.detect("", EN_OCR)["category"], "delivery")

    def test_393_needs_cart_sign(self):
        d = engine.decide("Не могу пробить заказ", "ru", text="Не могу пробить заказ", ocr="")
        self.assertNotEqual(getattr(d, "entry", None), self.e393)  # AN60 (2): savat belgisi yo'q
        d = engine.decide("Не могу пробить заказ\nКорзина", "ru", text="Не могу пробить заказ", ocr="Корзина\nОформить")
        self.assertEqual(d.entry, self.e393)

    def test_plain_order_question_unchanged(self):
        d = engine.decide("заказ в корзине остался", "ru", text="заказ в корзине остался", ocr="")
        self.assertNotEqual(getattr(d, "entry", None), self.route)


class SameScreenOneTaskTests(FlowBase):
    """AN60 (3): 30058 (10.12) va 30098 (11.12) — bitta agent, bitta ekran: bitta vazifa, ikkinchisi takror."""

    def setUp(self):
        super().setUp()
        said = Member.objects.create(name="Saidabror", role="Operator", level="L1", telegram="StargroupSaid")
        self.route = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, responsible=said, creates_task=True,
                                          task_assignee="StargroupSaid",
                                          title="ProTarget: «Для данной ТТ не найдены активные маршруты доставки»",
                                          triggers=["не найдены активные маршруты доставки"], answer="Yetkazish marshruti yo'q.")
        s = Settings.load()
        s.ai_enabled = s.ai_primary = False
        s.tasks_enabled, s.task_all_escalated, s.task_mode, s.merge_window = True, True, "api", 0
        s.category_owners = {"delivery": said.pk}
        s.save()

    def ask(self, mid, text):
        with mock.patch("support.runner.ocr.read_text", return_value=EN_OCR), mock.patch("support.runner.ocr.red_text", return_value=""):
            self.h().handle(group_msg(mid, 801, text, photo=True))
        return Message.objects.get(message_id=mid, chat_id=-100)

    def test_same_agent_same_screen_one_task(self):
        q1 = self.ask(1, "Доброе утро. Не могу пробить заказ")
        self.assertEqual(q1.entry_id, self.route.pk)
        st = SupportTask.objects.get(message=q1)
        from datetime import timedelta

        from django.utils import timezone
        ago = timezone.now() - timedelta(hours=20)  # 30098 — ertasi kuni
        Message.objects.filter(chat_id=-100).update(created_at=ago)
        SupportTask.objects.filter(pk=st.pk).update(created_at=ago)
        q2 = self.ask(2, "Заказ не проходит")
        self.assertEqual((q2.stage, q2.question_id), ("dup", q1.pk))  # avvalgi ochiq savolga takror
        self.assertEqual(SupportTask.objects.count(), 1)
