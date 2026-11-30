"""Noto'g'ri javoblar (30.11): supervayzer-PRBC qatori, yuklanish ekrani, mavzudan chetga javob, mavzusiz ibora."""
from django.test import SimpleTestCase, TestCase

from . import engine, selflearn
from .models import Entry


class RouteRuleTests(SimpleTestCase):
    def test_supervisor_prbc_line_replaced(self):
        src = ("1. Проверьте раздел «Подключения».\n3. Если в сегодняшнем маршруте точка не появилась, ваш супервайзер должен "
               "добавить её в ваш план визитов через PRBC.\n4. Нажмите «Синхронизировать»")
        out = engine.route_rule(src, "ru")
        self.assertIn("3. " + engine.ROUTE_RU, out)
        self.assertNotIn("план визитов через PRBC", out)
        self.assertTrue(out.endswith("4. Нажмите «Синхронизировать»"))

    def test_uzbek_and_once(self):
        src = "Supervayzeringiz nuqtani PRBC orqali marshrutga qo'shadi.\nSupervayzer PRBC'da nuqtani marshrutga qo'shib beradi."
        self.assertEqual(engine.route_rule(src, "uz"), engine.ROUTE_UZ)

    def test_correct_lines_untouched(self):
        for s in ("Супервайзер добавит точку в маршрут через 1С, не через PRBC.",
                  "Supervayzer PRBC → «Marshrut muddatlari» da uzaytiradi",
                  "Xusniddin PRBC akkauntini ochadi", engine.ROUTE_RU, engine.ROUTE_UZ):
            self.assertEqual(engine.route_rule(s, "ru"), s)


class AddedRxTests(SimpleTestCase):
    def test_added_not_visible(self):
        for s in ("добавила клиента,но не выходит в визиты", "dokon qoshdim vizitga chiqmayapti", "подключил точку, не появилась"):
            self.assertTrue(engine.ADDED_RX.search(s), s)
        self.assertFalse(engine.ADDED_RX.search("визит не открывается"))


class DecideTests(TestCase):
    def setUp(self):
        self.who = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Pro-target nima bilan shug'ullanadi",
                                        questions=["pro target kim", "moderator kim"], answer="Moderatorlar", answer_ru="Модераторы")
        self.slow = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Sinxronizatsiya qotib qoldi",
                                         questions=["программа не грузит", "dastur yuklanmayapti"], answer="Qayta kiring",
                                         answer_ru="Перезайдите")
        self.mod = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Nuqta moderatsiyada",
                                        questions=["Здравствуйте sr2 Urgench подключите пожалуйста", "точка на модерации"],
                                        answer="Kuting", answer_ru="Ждите модерации")

    def dec(self, text, ocr=""):
        with engine.no_ai():
            return engine.decide(text or ocr, "ru", text=text, ocr=ocr)

    def test_splash_screen(self):
        d = self.dec("", "PRO TARGET в © 4")
        self.assertEqual(d.entry, self.slow)

    def test_who_question_still_works(self):
        self.assertEqual(self.dec("pro target kim").entry, self.who)

    def test_discount_is_not_moderation(self):
        d = self.dec("Здравствуйте sr2 Urgench скидку дайте пожалуйста")
        self.assertNotEqual(getattr(d, "entry", None), self.mod)

    def test_generic_phrase_not_learned(self):
        for s in ("Yana shuqa bolib qolyaptiku", "Nimaga shuqa kop bolyapti"):
            self.assertFalse(selflearn.add_variant(self.mod, s), s)
        self.assertTrue(selflearn.add_variant(self.mod, "Точка долго висит в модерации у меня"))


class SkillFileTests(SimpleTestCase):
    """AI ko'rsatmasi va bilim paketining o'zida «supervayzer PRBC orqali» qolmasin — 30.11 xatoning asl sababi shu edi."""

    def test_no_supervisor_prbc_rule(self):
        for line in engine.bot_skill().split("\n"):
            self.assertEqual(engine.route_rule(line, "uz"), line, line)
        self.assertNotIn("supervayzer (PRBC", engine.bot_skill())
