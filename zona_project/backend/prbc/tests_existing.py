"""«Этот ИНН/ПИНФЛ уже есть в 1С» — 1C'dagi kontragent va nuqtalar (KOORDINATSIYA 3d P2). PRBC so'rovlari soxta:
prod'dagi haqiqiy javob shaklida (28.11: «МАКРО (СЕТЬ)», 153 nuqta; «null null» nomli kontragent)."""
from unittest import mock

from django.test import TestCase

from support.models import Entry, Message
from support.tests import group_msg
from support.tests_controls import ControlsBase

from . import existing
from .client import PrbcError

FOUND = {"found": True, "tax_id": "302563046", "counterparty": {"name": "МАКРО (СЕТЬ)", "active": True},
         "outlets": [{"code": "UZ-00007230", "name": "\"DARVOZA SAVDO\" MCHJ", "territory_name": "Toshkent",
                      "outlet_type_name": "C", "active": True, "visit_days": ["mon", "wed"], "lat": 41.3, "lon": 69.2,
                      "routes": [{"employee_name": "0.01 Владимир Ким", "visit_days": ["mon", "wed"]}]},
                     {"code": "UZ-00026752", "name": "M108 ТОШКЕНТ МАРКЕТ", "active": False, "routes": []}]}


class FakeClient:
    def __init__(self, results=None, fail=False):
        self.results, self.fail, self.posts = results or {}, fail, []

    def get(self, path, params=None):
        return {"results": [{"id": 1, "code": "food", "existing_outlets_enabled": True},
                            {"id": 3, "code": "food_copy", "existing_outlets_enabled": True},
                            {"id": 2, "code": "nonfood", "existing_outlets_enabled": True},
                            {"id": 9, "code": "old", "existing_outlets_enabled": False}]}

    def post(self, path, body=None):
        self.posts.append(body)
        if self.fail:
            raise PrbcError("1C javob bermadi", 502)
        return self.results.get(body["connection"], {"found": False, "outlets": []})


class ExistingTests(TestCase):
    def setUp(self):
        existing._cache.clear()
        existing._conns.update(at=0.0, rows=[])

    def test_detect(self):
        self.assertTrue(existing.is_question("", 'Этот ИНН/ПИНФЛ уже есть в 1C как контрагент: "XALQ RE'))
        self.assertTrue(existing.is_question("klient 1c da allaqachon bor ekan"))
        self.assertTrue(existing.is_question("shu", "", "PRBC → 1C: klient 1C'da allaqachon bor"))
        self.assertFalse(existing.is_question("nuqta marshrutda chiqmayapti"))
        self.assertEqual(existing.tax_ids("STIR 302 563 046, UZ-00007230"), ["302563046"])

    def test_asks_tax_id_once(self):
        r = existing.handle("", "Этот ИНН уже есть в 1С", "uz")
        self.assertEqual(r.kind, "ask")
        self.assertIn("STIR", r.text)
        self.assertIsNone(existing.handle("", "Этот ИНН уже есть в 1С", "uz", asked=True))

    def test_card_with_outlets_routes_and_closed(self):
        c = FakeClient({1: FOUND})
        r = existing.handle("STIR 302563046", "уже есть в 1С", "uz", client=c)
        self.assertEqual(r.kind, "card")
        self.assertIn("1C (food) da bor: «МАКРО (СЕТЬ)»", r.text)
        self.assertIn("UZ-00007230", r.text)
        self.assertIn("turi: C", r.text)
        self.assertIn("0.01 Владимир Ким (Du, Chor)", r.text)
        self.assertIn("yopiq", r.text)                      # 2-nuqta faol emas
        self.assertIn("Hech kimning marshrutida emas", r.text)
        self.assertIn("Yangi ariza ochmang", r.text)
        self.assertNotIn("41.3", r.text)                    # koordinata javobga chiqmaydi
        self.assertEqual([b["connection"] for b in c.posts], [1, 2])  # nusxa va o'chiq bazalar so'ralmaydi
        self.assertIn("Есть в 1С (food)", existing.card([("food", FOUND)], "302563046", "ru"))

    def test_null_counterparty_name_uses_outlet(self):
        res = {"found": True, "counterparty": {"name": "null null", "active": True},
               "outlets": [{"code": "UZ-000008108", "name": "ФАЙЗ маркет", "active": True,
                            "routes": [{"employee_name": "SR Andijan 1", "visit_days": ["thu"]}]}]}
        text = existing.card([("nonfood", res)], "123456789")
        self.assertIn("«ФАЙЗ маркет»", text)
        self.assertIn("SR Andijan 1 (Pay)", text)

    def test_not_found_and_prbc_down(self):
        r = existing.handle("INN 123456789", "уже есть в 1С", client=FakeClient())
        self.assertIn("topilmadi", r.text)
        # raqam faqat skrinshotda (OCR xato o'qigan bo'lishi mumkin) — «topilmadi» deyilmaydi
        self.assertIsNone(existing.handle("", "уже есть в 1С ПИНФЛ 42601987390796", client=FakeClient()))
        self.assertIsNone(existing.handle("INN 987654321", "уже есть в 1С", client=FakeClient(fail=True)))


class FlowTests(ControlsBase):
    def setUp(self):
        super().setUp()
        existing._cache.clear()
        Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, title="PRBC → 1C: klient 1C'da allaqachon bor",
                             triggers=["уже есть в 1"], answer="Bu klient 1C'da avvaldan bor — marshrutingizga qo'shib olasiz.")

    def test_template_answer_gets_live_card_on_top(self):
        with mock.patch("prbc.existing.lookup", return_value=[("food", FOUND)]):
            self.handler().handle(group_msg(1, 10, "Этот ИНН уже есть в 1С STIR 302563046"))
        out = self.tg.sent[-1]["text"]
        self.assertIn("«МАКРО (СЕТЬ)»", out)
        self.assertIn("marshrutingizga qo&#x27;shib olasiz", out.replace("'", "&#x27;"))
        self.assertLess(out.index("МАКРО"), out.index("avvaldan bor"))

    def test_asks_then_answers(self):
        h = self.handler()
        h.handle(group_msg(1, 10, "Этот ИНН уже есть в 1С, nima qilay"))
        self.assertIn("напишите его ИНН", self.tg.sent[-1]["text"])  # savol tilida
        q = Message.objects.get(message_id=1)
        self.assertEqual(q.stage, "ask")
        with mock.patch("prbc.existing.lookup", return_value=[("food", FOUND)]):
            h.handle(group_msg(2, 10, "302563046", reply_to=q.bot_reply_id))
        self.assertIn("UZ-00007230", self.tg.sent[-1]["text"])
