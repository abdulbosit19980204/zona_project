"""Qoldiq va tovar 1C'dan (KOORDINATSIYA 1C-1 + 1C-3). 1C soxta — prod javobi shaklida (28.11: stocks product_id = tovar
kodi, kirill «Г»; skrinshot «на складе «0.1 L'Oreal» недостаточно остатка … №ГО0009829»)."""
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from support.models import Message
from support.tests import group_msg
from support.tests_controls import ControlsBase
from zona.crypto import encrypt

from . import stock
from .models import Connection

WH = [{"warehouse_id": "N0001", "name": "0.1 L'Oreal"}, {"warehouse_id": "N0002", "name": "0.1 Иберия"},
      {"warehouse_id": "N0003", "name": "Самарканд склад"}]
BRANDS = [{"brand_id": "g-lor", "name": "L'Oreal"}, {"brand_id": "g-ibr", "name": "Iberia"}]
STOCKS = [{"warehouse_id": "N0001", "product_id": "NГ00009829", "quantity": 2},
          {"warehouse_id": "N0002", "product_id": "NГ00009829", "quantity": 40},
          {"warehouse_id": "N0002", "product_id": "NГ00001111", "quantity": 7},
          {"warehouse_id": "N0001", "product_id": "NГ00005555", "quantity": 0}]
CATALOG = [{"code": "NГ00009829", "name": "Elseve шампунь Полное восстановление 400 мл", "brand": "L'Oreal",
            "article": "С0007895", "base_price": 52000},
           {"code": "NГ00001111", "name": "Iberia крем для рук 75 мл", "brand": "Iberia", "article": "IB-75", "base_price": 0},
           {"code": "NГ00005555", "name": "Elseve бальзам 200 мл", "brand": "L'Oreal", "article": "C000555", "base_price": 41000}]


class Fake:
    calls = []

    def __init__(self, conn, background=False):
        self.background = background

    def query(self, type_query, **params):
        Fake.calls.append((type_query, params, self.background))
        if type_query == "stocks":
            return STOCKS
        if type_query == "warehouses":
            return WH
        if type_query == "brands":
            return BRANDS
        if type_query == "products":
            rows = CATALOG if len(params.get("brands") or []) > 1 else [
                {**p, "base_price": 0 if params["warehouse_code"] == "N0002" and p["brand"] == "L'Oreal" else p["base_price"]}
                for p in CATALOG if {"g-lor": "L'Oreal", "g-ibr": "Iberia"}[params["brands"][0]] == p["brand"]]
            return rows
        raise AssertionError(type_query)


def ready():
    Connection.ensure()
    Connection.objects.filter(code="nonfood").update(enabled=True, login="bot", password_enc=encrypt("x"))


class StockTests(TestCase):
    def setUp(self):
        cache.clear()
        Fake.calls = []
        ready()

    def warm(self):
        with mock.patch("onec.stock.Client", Fake):
            self.assertEqual(stock.warm(), 1)

    def test_norm_ocr_codes(self):
        self.assertEqual(stock.norm("№ГО0009829"), stock.norm("NГ00009829"))
        self.assertEqual(stock.norm("С0007895"), stock.norm("C0007895"))

    def test_warm_background_and_top_warehouse(self):
        self.warm()
        self.assertTrue(all(bg for _t, _p, bg in Fake.calls))  # fon: 180 s
        prods = next(p for t, p, _ in Fake.calls if t == "products")
        self.assertEqual((prods["warehouse_code"], sorted(prods["brands"])), ("N0002", ["g-ibr", "g-lor"]))  # eng ko'p qoldiqli

    def test_not_warmed_means_normal_flow(self):
        self.assertIsNone(stock.handle("", "на складе «0.1 L'Oreal» недостаточно остатка для 1 товарной позиции: №ГО0009829"))

    def test_shortage_from_screenshot(self):
        self.warm()
        ocr = "Заказ №377340 не оформлен: на складе «0.1\nL’Oreal» недостаточно остатка для 1 товарной позиции: №ГО0009829."
        text, esc = stock.handle("@StargroupSaid нима бовоти", ocr, "uz")
        self.assertIn("«0.1 L'Oreal» omborida NГ00009829", text)
        self.assertIn("hozir 2 dona", text)
        self.assertIn("kamaytiring", text)
        self.assertFalse(esc)
        text, _ = stock.handle("", "на складе «0.1 L'Oreal» недостаточно остатка: №NГ00005555", "ru")
        self.assertIn("сейчас 0 шт", text)
        self.assertIn("Saidabror", text)

    def test_missing_product_with_warehouse_price(self):
        self.warm()
        with mock.patch("onec.stock.Client", Fake):
            text, esc = stock.handle("Товар артикул С0007895 нету в программе, склад «0.1 L'Oreal»", "", "ru")
            self.assertIn("В 1С всё верно", text)
            self.assertIn("цена 52 000 сум", text)
            self.assertFalse(esc)
            text, esc = stock.handle("tovar artikul IB-75 chiqmayapti «0.1 Иберия» omborida", "", "uz")
        self.assertIn("narx qo'yilmagan", text)
        self.assertTrue(esc)

    def test_missing_product_without_warehouse_lists_stock(self):
        self.warm()
        text, esc = stock.handle("Elseve шампунь Полное восстановление товар нету", "", "ru")
        self.assertIn("«0.1 Иберия» — 40", text)
        self.assertIn("Напишите ваш филиал", text)
        self.assertFalse(esc)

    def test_ask_when_no_product(self):
        self.warm()
        self.assertEqual(stock.handle("Товар на складе, в программе нету его")[0], "ask")
        self.assertIsNone(stock.handle("Товар на складе, в программе нету его", asked=True))
        self.assertIsNone(stock.handle("aksiya chiqmayapti"))


class FlowTests(ControlsBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        ready()
        with mock.patch("onec.stock.Client", Fake):
            stock.warm()

    def test_bot_adds_stock_card(self):
        self.handler().handle(group_msg(1, 10, "Заказ не оформлен: на складе «0.1 L'Oreal» недостаточно остатка №ГО0009829"))
        out = self.tg.sent[-1]["text"]
        self.assertIn("2 шт", out)
        self.assertEqual(Message.objects.get(message_id=1).stage, "onec")
