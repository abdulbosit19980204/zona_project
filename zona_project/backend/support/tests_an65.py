"""AN65 (PM 12.12 10:00): 30221 (COSMOPROF-EVELIN, Тима) — «Можете этот заказ удалить что бы товар мне показывалась в остатках» + «Детали
заказа №406916» → bot (AI, 80) 1C qoldig'ini yozib berdi, agent 👍 — zakaz o'chirilmagan, hech kimga uzatilmagan. Endi: zakazni o'chirish /
bekor qilish so'rovida qoldiq tekshiruvi ishlamaydi, AI javobi «hal qildi» emas — savol mas'ulga."""
from unittest import mock

from onec import stock

from . import engine
from .models import Message, Settings
from .tests import group_msg
from .tests_v6 import FlowBase

TEXT = "Можете этот заказ удалить что бы товар мне показывалась в остатках"


class OrderDeleteTests(FlowBase):
    def test_regex(self):
        for t in (TEXT, "zakazni bekor qiling", "заказни учириб беринг", "удалите заказ, чтобы товар вернулся в остаток",
                  "zakaz xato urildi, o'chirib bering"):
            self.assertTrue(stock.order_delete(t), t)
        for t in ("Заказ №393942 в 1С отменен", "zakaz yuborilmayapti", "товар не показывается в остатках", "Сколько остаток Igora?"):
            self.assertFalse(stock.order_delete(t), t)
        self.assertIsNone(stock.handle(TEXT, "Детали заказа №406916\nIgora Royal Oil Developer"))

    def test_30221_ai_answer_goes_to_human(self):
        s = Settings.load()
        s.merge_window = 0
        s.save()

        def fake(*a, **k):
            return engine.Decision("ai", None, 80, "📦 Остаток Igora Royal Oil Developer в 1С: — 519", False, [])
        with mock.patch("support.runner.engine.decide", side_effect=fake):
            self.h().handle(group_msg(1, 701, TEXT))
        q = Message.objects.get(message_id=1, chat_id=-100)
        self.assertEqual(q.status, Message.ESCALATED)
        self.assertFalse(any("519" in m["text"] for m in self.tg.sent if m["chat"] == -100))  # qoldiq javobi guruhga ketmadi

    def test_stock_question_unchanged(self):
        def fake(*a, **k):
            return engine.Decision("ai", None, 80, "Qoldiq 519 dona", False, [])
        with mock.patch("support.runner.engine.decide", side_effect=fake):
            self.h().handle(group_msg(2, 702, "Igora Royal Oil Developer qoldig'i qancha?"))
        q = Message.objects.get(message_id=2, chat_id=-100)
        self.assertNotEqual(q.status, Message.ESCALATED)
