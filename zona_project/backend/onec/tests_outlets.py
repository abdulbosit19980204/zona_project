"""TT 1C'dan (KOORDINATSIYA 3c b): yopilganmi, turi; aksiya javobidagi 1C tekshiruvi. 1C soxta — prod javobi shaklida
(29.11: FOOD «UZ-00002064 … закрыто», NONFOOD 9 raqamli «UZ-000010703»; updates_inf_outlets FOOD — turlar, NONFOOD — null)."""
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from support import promo
from zona.crypto import encrypt

from . import outlets
from .models import Connection

OUTLETS = [{"outlet_code": "UZ-00002064 ", "outlet_id": "g-closed", "name": "TURDIYEV R.X.  закрыто"},
           {"outlet_code": "UZ-00001769", "outlet_id": "g-open", "name": "TANHO MARKET"}]
TYPES = {"outlet_types": {"outlet_id": "g-open", "outlet_types": [{"outlet_type_name": "Традиционная база"},
                                                                    {"outlet_type_name": "C"}]}}


def ready():
    Connection.ensure()
    Connection.objects.filter(code="food").update(enabled=True, login="bot", password_enc=encrypt("x"))


class OutletTests(TestCase):
    def setUp(self):
        cache.clear()
        ready()
        with mock.patch("onec.outlets.Client") as C:
            C.return_value.query.return_value = OUTLETS
            self.assertEqual(outlets.warm(), 1)

    def test_nums_and_find(self):
        self.assertEqual(outlets.nums("UZ-000010703 va UZ-00002064, uz 1769"), ["10703", "2064", "1769"])
        conn, guid, name = outlets.find("2064")[0]
        self.assertEqual((conn.code, guid), ("food", "g-closed"))
        self.assertTrue(outlets.closed(name))
        self.assertEqual(outlets.find("99999"), [])

    def test_types_food_and_null(self):
        conn = Connection.objects.get(code="food")
        with mock.patch("onec.outlets.Client") as C:
            C.return_value.query.return_value = TYPES
            self.assertEqual(outlets.types(conn, "g-open"), ["Традиционная база", "C"])
            C.return_value.query.return_value = None
            self.assertEqual(outlets.types(conn, "g-other"), [])  # NONFOOD kabi — null

    def test_promo_check_closed_and_type_mismatch(self):
        info = promo.analyse("Strong skidka chiqmayapti UZ-00002064 Samarqand SR4", "", True)
        text = promo.check(info, "Strong skidka chiqmayapti UZ-00002064 Samarqand SR4", "", "uz")
        self.assertIn("1C'da (food) yopilgan", text)
        with mock.patch("onec.outlets.Client") as C:
            C.return_value.query.return_value = TYPES
            text = promo.check(promo.analyse("Strong 13% skidka chiqmayapti UZ-00001769", "", True),
                               "Strong 13% skidka chiqmayapti UZ-00001769", "", "uz")
        self.assertIn("turi 1C'da: Традиционная база, C — «Strong» emas", text)
        self.assertIsNone(promo.check(promo.analyse("skidka yoqib bering UZ-55555", "", True), "skidka yoqib bering UZ-55555"))


class BaseHintTests(TestCase):
    def test_group_brand_picks_base(self):
        cache.clear()
        Connection.ensure()
        Connection.objects.update(enabled=True, login="bot", password_enc=encrypt("x"))
        cache.set("onec:brands:food", {"Heinz": "g1", "MDLZ оборудование": "g2", "MILKA": "g5"})
        cache.set("onec:brands:nonfood", {"L'Oreal Paris": "g3", "BIC": "g4", "JOHNSON": "g6", "Eveline": "g7"})
        cache.set("onec:outlets:food", {"34771": ["gf", "AZAMAT OPTOM"]})
        cache.set("onec:outlets:nonfood", {"34771": ["gn", "АЛИШЕР ОПТОМ"]})
        self.assertEqual(outlets.base_hint("LOREAL ROP"), "nonfood")
        self.assertEqual(outlets.base_hint("HEINZ ROP"), "food")
        self.assertIsNone(outlets.base_hint("VAZIFALAR"))
        for g, want in (("MDLZ ROP", "food"), ("J&J-JOHNSON ROP", "nonfood"), ("COSMOPROF-EVELIN ROP", "nonfood"),
                        ("BIC-SILVER-СХЗ ROP", "nonfood"), ("Мерчендайзери фоод/нонфоод", None)):
            self.assertEqual(outlets.base_hint(g), want, g)
        self.assertEqual([c.code for c, _g, _n in outlets.find("34771", "nonfood")], ["nonfood"])
        self.assertEqual(len(outlets.find("34771")), 2)  # baza aniqlanmasa — ikkalasi (javobda baza nomi bilan)
