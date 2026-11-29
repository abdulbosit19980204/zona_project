"""O'rganish sifati (KOORDINATSIYA T7, 2026-11-29): faqat salomdan iborat, 3 so'zdan kam, @belgi bilan boshlanib mazmunsiz
yoki faqat umumiy iltimosdan iborat xabar savol ko'rinishi sifatida yozuvga qo'shilmaydi."""
from django.test import TestCase

from . import selflearn
from .models import Entry


class VariantFilterTests(TestCase):
    def test_rejected(self):
        for t in ["Ассалому алейкум", "Assalomu alaykum yaxshimisiz", "Нукус к3", "Можете проверить", "@Guzel_Taipova",
                  "@StargroupSaid bir ko'rib berasizmi", "Можете проверить пожалуйста срочно", "Sr 21 korib bering"]:
            self.assertFalse(selflearn.variant_ok(t), t)

    def test_accepted(self):
        for t in ["@StargroupSaid klientga skidka chiqmayapti", "skidka chiqmayapti zakazda", "aktiv vizit bor deyapti",
                  "Salom aleykum UZ-00011111 skidka chiqmayapti", "Vizit yopilmayapti nima qilish kerak",
                  "1c da bor lekin protargetda yo'q",  # «bor», «yo'q» — mazmun (yadro qidiruvi ularni tashlaydi)
                  "Ошибка «This number belongs to another PRBC account».",  # qo'shtirnoqdagi xato matni — savolning o'zi
                  "У меня нет кнопки «Добавить клиента»."]:
            self.assertTrue(selflearn.variant_ok(t), t)

    def test_add_variant_uses_filter(self):
        e = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Aksiya chiqmayapti", answer="x",
                                 questions=["skidka chiqmayapti"])
        self.assertFalse(selflearn.add_variant(e, "@Guzel_Taipova ko'rib bering"))
        self.assertFalse(selflearn.add_variant(e, "Ассалому алейкум яхшимисиз"))
        self.assertTrue(selflearn.add_variant(e, "Namangan zakazida chegirma tushmadi"))
        e.refresh_from_db()
        self.assertEqual(e.questions, ["skidka chiqmayapti", "Namangan zakazida chegirma tushmadi"])

    def test_staff_name_is_not_content(self):
        from zona.models import Department, Member
        Member.objects.create(name="Eldar", role="PT", department=Department.objects.create(name="IT"))
        from . import engine
        engine._NAMES["at"] = 0.0
        self.assertFalse(selflearn.variant_ok("Ассаламу алейкум Eldar ko'rib bering"))
        self.assertTrue(selflearn.variant_ok("Eldar vizit yopilmayapti nima qilay"))

    def test_short_generic_words_are_not_prefixes(self):
        self.assertTrue(selflearn.variant_ok("buyurtma 1C da yo'q"))       # «bu» — «buyurtma» emas
        self.assertTrue(selflearn.variant_ok("shunday xato chiqyapti zakazda"))
        self.assertFalse(selflearn.variant_ok("bir ko'rib bering iltimos"))
