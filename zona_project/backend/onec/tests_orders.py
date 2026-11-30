"""Zakaz holati 1C'dan (KOORDINATSIYA 1C-2). 1C so'rovi soxta (status-orders javobi shaklida); haqiqiy 1C'ga so'rov yo'q."""
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from support.models import Entry, Message
from support.tests import group_msg
from support.tests_controls import ControlsBase
from zona.crypto import encrypt

from . import orders
from .models import Connection

ROWS = [{"sub_order_id": "254966/1", "status": "assembled", "delivery_date": "2026-11-25T00:00:00", "invoice_number": "SGF-1"},
        {"sub_order_id": "254966/2", "status": "approved", "delivery_date": "2026-11-26T00:00:00", "invoice_number": ""},
        {"sub_order_id": "359649/1", "status": "rejected", "delivery_date": "", "invoice_number": ""},
        {"sub_order_id": "194654/1", "status": "completed", "delivery_date": "2026-11-20T00:00:00", "invoice_number": "SGF-9"}]


def ready_base():
    Connection.ensure()
    Connection.objects.filter(code="nonfood").update(enabled=True, login="bot", password_enc=encrypt("x"))


class OrdersTests(TestCase):
    def setUp(self):
        cache.clear()
        orders._mass.update(at=[], alerted=0.0)

    def test_mass_cancel_incident_no_number_asked(self):
        """M5a: raqamsiz ommaviy «отменен» — raqam so'ralmaydi; 3-xabarda bitta hodisa (first), keyingilari «known»."""
        ready_base()
        orders._incident.update(at=[], notified=0.0)
        texts = ["Здравствуйте, у меня один за одним приходят сообщения что статус заказа изменен на отменен",
                 "Добрый день! У меня тоже все заказы отменены стоит",
                 "Очень много заказов вышло сейчас в статусе отменен, хотя давно отгружено",
                 "Ср 25 уведомления о смене статуса заказа на отменен приходят"]
        res = [orders.handle(t, lang="ru") for t in texts]
        self.assertTrue(all(r is not None and r.kind == "card" for r in res))
        self.assertEqual([r.incident for r in res], ["single", "single", "first", "known"])
        self.assertEqual([r.escalate for r in res], [True, True, True, False])
        self.assertIn("Номер заказа присылать не нужно", res[3].text)
        self.assertNotIn("напишите номер", " ".join(r.text for r in res))
        # bitta agentning oddiy savoli (raqamsiz, ommaviy emas) — avvalgidek raqam so'raladi
        self.assertEqual(orders.handle("Zakaz otmen bo'ldi, nega?", lang="uz").kind, "ask")

    def test_numbers_and_detect(self):
        self.assertEqual(orders.numbers("статус изменен на отклонен, №254966"), ["254966"])
        self.assertEqual(orders.numbers("подзаказы 359649/1 отклонены"), ["359649/1"])
        self.assertEqual(orders.numbers("tel 998901234567, STIR 302563046"), [])
        self.assertTrue(orders.is_question("Заказ №194654 отменен, хотя отгружено"))
        self.assertTrue(orders.is_question("359649/1 отклонен"))
        self.assertFalse(orders.is_question("aksiya chiqmayapti"))

    def test_nothing_without_ready_connection(self):
        self.assertIsNone(orders.handle("zakaz №254966 qayerda"))  # 1C ulanmagan — oddiy oqim

    def test_status_texts_and_query_once(self):
        ready_base()
        with mock.patch("onec.orders.Client") as C:
            C.return_value.query.return_value = ROWS
            r = orders.handle("Заказ №254966 где?", "", "ru")
            orders.handle("zakaz №254966 qayerda", "", "uz")
        self.assertEqual(C.return_value.query.call_count, 1)  # 30 daqiqa kesh
        args = C.return_value.query.call_args
        self.assertEqual(args.args[0], "status-orders")
        self.assertIn("Заказ №254966/1 собран и передан в доставку (25.11.2026)", r.text)
        self.assertIn("Заказ №254966/2 принят в 1С, ещё не отгружен", r.text)
        self.assertIn("Проверено в 1С сейчас", r.text)
        self.assertFalse(r.escalate)

    def test_rejected_and_app_cancel_but_ok_escalate(self):
        ready_base()
        with mock.patch("onec.orders.Client") as C:
            C.return_value.query.return_value = ROWS
            r = orders.handle("1С не приняла заказ: подзаказы 359649/1 отклонены", "", "ru")
            self.assertTrue(r.escalate)
            self.assertIn("Повторить отправку", r.text)
            r = orders.handle("zakaz №194654 otmenen bo'lib qoldi", "", "uz")
        self.assertTrue(r.app_cancel_ok and r.escalate)
        self.assertIn("ProTarget tomonidan", r.text)

    def test_ask_and_not_found(self):
        ready_base()
        r = orders.handle("zakaz statusi otmenen bo'lib qoldi")
        self.assertEqual(r.kind, "ask")
        self.assertIsNone(orders.handle("zakaz statusi otmenen", asked=True))
        with mock.patch("onec.orders.Client") as C:
            C.return_value.query.return_value = ROWS
            r = orders.handle("zakaz №111111 qayerda")
        self.assertIn("topilmadi", r.text)

    def test_warm_fills_cache_in_background(self):
        ready_base()
        with mock.patch("onec.orders.Client") as C:
            C.return_value.query.return_value = ROWS
            self.assertEqual(orders.warm(), 1)
            self.assertTrue(C.call_args.kwargs["background"])  # fon: 180 s
            orders.handle("zakaz №254966 qayerda")
        self.assertEqual(C.return_value.query.call_count, 1)  # savol keshdan — 1C qayta so'ralmadi

    def test_mass_event_once_per_hour(self):
        self.assertEqual([orders.mass_event() for _ in range(5)], [False, False, True, False, False])


class FlowTests(ControlsBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        ready_base()

    def test_bot_answers_order_status(self):
        with mock.patch("onec.orders.Client") as C:
            C.return_value.query.return_value = ROWS
            self.handler().handle(group_msg(1, 10, "Zakaz №254966 qayerda, yetkazildimi?"))
        out = self.tg.sent[-1]["text"]
        self.assertIn("254966/1 yig&#x27;ilgan", out.replace("'", "&#x27;"))
        self.assertEqual(Message.objects.get(message_id=1).stage, "onec")

    def test_specific_standard_not_replaced_by_number_question(self):
        Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Заказ не оформлен: недостаточно остатка",
                             answer="Qoldiq yetmaydi — miqdorni kamaytiring.", questions=["zakaz o'tmayapti ostatka yetmaydi"])
        self.handler().handle(group_msg(1, 10, "zakaz o'tmayapti ostatka yetmaydi"))
        self.assertIn("Qoldiq yetmaydi", self.tg.sent[-1]["text"])
        self.assertNotEqual(Message.objects.get(message_id=1).stage, "ask")
