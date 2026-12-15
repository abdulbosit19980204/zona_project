"""AN60 (1) (PM 10.12–11.12): 30058 / 30098 — «Оформление заказа» ekranida inglizcha 1C xatosi «Delivery routes were found only on warehouses
that do not match the resolved outlet+portfolio warehouse. Check warehouse mapping…» — bot 174 («Ошибка при отправке заказа») va 393
(«Заказ остался в Корзине», ishonch 100) ni bergan, vazifa yo'q. To'g'risi — yetkazish marshruti yozuvi (2371, Saidabror, vazifa)."""
from django.test import TestCase

from zona.models import Member

from . import engine, systems
from .models import Entry, Settings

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

    def test_plain_order_question_unchanged(self):
        d = engine.decide("заказ в корзине остался", "ru", text="заказ в корзине остался", ocr="")
        self.assertNotEqual(getattr(d, "entry", None), self.route)
