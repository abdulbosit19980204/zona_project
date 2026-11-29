"""O'rganish 60 ta ko'rinishdan oshsa — boshidagi asosiy iboralar o'chmaydi, eng eski o'rganilgani chiqadi."""
from django.test import TestCase

from . import selflearn
from .models import Entry


class KeepCoreTests(TestCase):
    def test_core_variants_survive_learning(self):
        core = ["skidka chiqmayapti", "скидка не выходит", "aksiya ishlamayapti"]
        words = ["olma", "anor", "behi", "uzum", "nok", "gilos", "shaftoli", "o'rik", "qovun", "tarvuz", "limon", "banan"]
        learned = [f"{words[i % 12]} {words[(i * 5 + 3) % 12]} tovar {i * 37} dona" for i in range(57)]
        e = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Aksiya chiqmayapti", answer="x",
                                 questions=core + learned)
        new = ["Toshkentdagi do'konda chegirma qo'llanmadi", "Samarqand K4 bonus berilmadi zakazda", "Farg'ona nuqtasida promo ko'rinmaydi",
               "Navoiy SR1 strong skidka ishlamadi", "Buxoro agentida aksiya tushmadi", "Andijon klientiga 15% tushmadi",
               "Namangan zakazida sovg'a chiqmadi", "Qarshi do'konida maks fan bermadi", "Urganch nuqtada elit chegirmasi yo'q",
               "Jizzax K2 aksiyasi to'xtab qoldi"]
        for t in new:
            self.assertTrue(selflearn.add_variant(e, t), t)
            e.refresh_from_db()
        self.assertEqual(len(e.questions), 60)
        for c in core:
            self.assertIn(c, e.questions)
        self.assertIn("Jizzax K2 aksiyasi to'xtab qoldi", e.questions)
        self.assertNotIn(learned[18], e.questions)  # eng eski o'rganilganlardan biri chiqdi
