"""PRBC o'qish (KOORDINATSIYA 3d P5 / P6, T5): takror arizalar (prbc.dupes) va lokatsiya bo'yicha viloyat/tuman
(prbc.address). Faqat o'qiydi; ma'lumot yo'q bo'lsa — bir marta so'raydi; PRBC javob bermasa — oddiy oqim."""
from django.test import SimpleTestCase

from . import address, dupes, existing
from .client import PrbcError


class Fake:
    def __init__(self, dup_rows=None, resolve=None, fail=False):
        self.dup_rows, self.resolve, self.fail, self.calls = dup_rows or [], resolve, fail, []

    def get(self, path, params=None):
        self.calls.append((path, params))
        if self.fail:
            raise PrbcError("timeout")
        if path == "/integrations/connections/":
            return {"results": [{"id": 3, "code": "nonfood", "existing_outlets_enabled": True},
                                {"id": 4, "code": "nonfood-copy", "existing_outlets_enabled": True}]}
        if path == "/integrations/outlet-requests/duplicates/":
            return {"results": self.dup_rows}
        raise AssertionError(path)

    def post(self, path, body):
        self.calls.append((path, body))
        if self.fail:
            raise PrbcError("timeout")
        assert path == "/integrations/addressing/resolve/", path
        return self.resolve


ROW = {"id": 812, "reason": "inn", "outlet_name": "ASSORTI DISCOUNT MARKET 67", "inn": "301234567", "pinfl": "",
       "status": "pending_review", "fact_address": "Toshkent sh., Yashnobod t.", "created_at": "2026-11-27T10:00:00Z",
       "dms_outlet_code": ""}


class DupesTests(SimpleTestCase):
    def setUp(self):
        existing._conns.update(at=0.0, rows=[])
        dupes._cache.clear()

    def test_question_detection(self):
        for t in ["Dublikat deyapti", "ikki marta zayavka qo'shilib qoldi", "Заявка уже существует", "такая заявка есть"]:
            self.assertTrue(dupes.is_question(t), t)
        self.assertFalse(dupes.is_question("Aksiya chiqmayapti"))

    def test_ask_for_tax_id_once(self):
        r = dupes.handle("Dublikat deyapti", lang="uz", client=Fake())
        self.assertEqual(r.kind, "ask")
        self.assertIsNone(dupes.handle("Dublikat deyapti", asked=True, client=Fake()))

    def test_card_with_existing_request(self):
        fake = Fake(dup_rows=[ROW])
        r = dupes.handle("Dublikat deyapti STIR 301234567", lang="uz", client=fake)
        self.assertEqual(r.kind, "card")
        self.assertIn("№812", r.text)
        self.assertIn("Tekshiruv kutilmoqda", r.text)
        self.assertIn("Yangi ariza ochmang", r.text)
        self.assertIn("Nega takror: STIR bir xil", r.text)  # PRBC «reason: inn» — tushunarli matn
        dup_calls = [p for path, p in fake.calls if path.endswith("duplicates/")]
        self.assertEqual(dup_calls, [{"connection": 3, "inn": "301234567", "page_size": 20}])  # «copy» baza so'ralmaydi

    def test_not_found_only_when_typed(self):
        self.assertIn("takror) ariza yo'q", dupes.handle("Dublikat STIR 301234567", client=Fake()).text)
        dupes._cache.clear()
        self.assertIsNone(dupes.handle("Dublikat deyapti", ocr="ИНН 301234567", client=Fake()))  # faqat skrinshotda

    def test_prbc_down_is_silent(self):
        self.assertIsNone(dupes.handle("Dublikat STIR 301234567", client=Fake(fail=True)))


class AddressTests(SimpleTestCase):
    def setUp(self):
        address._cache.clear()

    def test_question_detection_text_only(self):
        for t in ["Tumanni tanlab bo'lmayapti", "район не выбирается", "Viloyat ro'yxatda yo'q", "адрес не определяется"]:
            self.assertTrue(address.is_question(t), t)
        self.assertFalse(address.is_question("Skidka chiqmayapti", ocr="Район Яшнабадский"))

    def test_coords(self):
        self.assertEqual(address.coords("📍 Lokatsiya: https://maps.google.com/?q=41.311081,69.240562"), (41.311081, 69.240562))
        self.assertEqual(address.coords("41.2995, 69.2401"), (41.2995, 69.2401))
        self.assertIsNone(address.coords("UZ-00011111 summa 120.5000, 60.0000"))
        self.assertIsNone(address.coords("55.751244, 37.618423"))  # Moskva — O'zbekiston emas

    def test_ask_then_card(self):
        r = address.handle("Tumanni tanlab bo'lmayapti", lang="uz", client=Fake())
        self.assertEqual(r.kind, "ask")
        fake = Fake(resolve={"status": "matched", "classification": {"region_name": "Toshkent shahri",
                                                                     "district_name": "Yashnobod tumani"}})
        r = address.handle("Tumanni tanlab bo'lmayapti\n📍 Lokatsiya: https://maps.google.com/?q=41.311081,69.240562",
                           lang="uz", asked=True, client=fake)
        self.assertEqual(r.kind, "card")
        self.assertIn("Viloyat: Toshkent shahri", r.text)
        self.assertIn("Tuman: Yashnobod tumani", r.text)
        self.assertEqual(fake.calls[0][1], {"lat": "41.311081", "lon": "69.240562", "locale": "uz"})

    def test_unmatched_or_down_is_silent(self):
        text = "район не выбирается 41.311081, 69.240562"
        self.assertIsNone(address.handle(text, lang="ru", client=Fake(resolve={"status": "unmatched"})))
        address._cache.clear()
        self.assertIsNone(address.handle(text, lang="ru", client=Fake(fail=True)))

    def test_address_correction_request_is_not_selection_problem(self):
        self.assertFalse(address.is_question("Klient manzili noto'g'ri, to'g'irlab bering"))
        self.assertFalse(address.is_question("адрес неправильный, исправьте"))

    def test_other_topics_with_region_words_not_caught(self):
        for t in ["Samarqand region skidka chiqmayapti", "Toshkent viloyati zakaz o'tmayapti", "Район Яшнабадский, акция не выходит"]:
            self.assertFalse(address.is_question(t), t)


class DupesOrderTests(SimpleTestCase):
    def test_duplicate_order_is_other_case(self):
        self.assertFalse(dupes.is_question("Zakaz dublikat bo'lib tushdi"))
        self.assertFalse(dupes.is_question("Заказ задублировался, дубликат"))
