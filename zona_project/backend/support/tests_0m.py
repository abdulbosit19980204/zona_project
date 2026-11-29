"""Bot xato javoblari (KOORDINATSIYA 0m, 2026-11-29): /support/review → Bot javoblari namunalari a)–f) AI'siz to'g'ri
standart va to'g'ri mas'ul bilan; «ilova ishlamayapti» — sync (Pro-target); «narx o'zgardi» — narx (Saidabror, 1C);
bot matnida tashqi jamoa a'zosining shaxsiy ismi emas, jamoa nomi."""
from django.test import TestCase

from zona.models import Department, Member, TeamContact

from . import engine, systems
from .models import Entry, Settings

SYNC = ("🔄 **ProTarget sekin ishlayapti / ilova ishlamayapti / sinxronizatsiya qotdi**\n\n1. Play Market'da ProTarget "
        "yangilanishini qo'lda tekshiring va o'rnating, so'ng ilovaga qayta kiring.")
SYNC_RU = ("🔄 **ProTarget медленно работает / не работает приложение / зависла синхронизация**\n\n1. Проверьте вручную "
           "обновление ProTarget в Play Market и установите, затем перезайдите в приложение.")
PROMO = "🎁 **Aksiya yoki skidka chiqmayapti**\n\nKo'pincha sababi: 1. Limit tugagan. 2. Mexanika sharti bajarilmagan."
PROMO_RU = "🎁 **Акция или скидка не выходит**\n\nЧаще всего причина: 1. Закончился лимит. 2. Не выполнено условие."
OUTLET = ("🏪 **Yangi nuqta qo'sha olmayapman**\n\nQaysi ilovada qo'shyapsiz?\n\n🅰️ **PRBC** (mini-ilova, «Заявки на точки») "
          "…\n🅱️ **ProTarget** …")


class Base(TestCase):
    def setUp(self):
        dep = Department.objects.create(name="IT")
        self.pt = Member.objects.create(name="Pro-target", role="ProTarget", department=dep, is_team=True, level="EXT")
        self.guzel = TeamContact.objects.create(member=self.pt, name="Guzel Taipova", telegram="Guzel_Taipova")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1",
                                          telegram="StargroupSaid")
        self.xus = Member.objects.create(name="Xusniddin", role="IT operator", department=dep, level="L1",
                                         telegram="ganiyevxusniddin")
        s = Settings.load()
        # prod sozlamasi (29.11) + yangi «price» toifasi
        s.category_owners = {"promo": self.said.pk, "price": self.said.pk, "sync": self.pt.pk, "client": self.pt.pk,
                             "login": self.xus.pk, "prbc_outlet": self.xus.pk, "order": self.pt.pk}
        s.save()
        self.sync = Entry.objects.create(
            kind=Entry.FAQ, status=Entry.APPROVED, responsible=self.pt, answer=SYNC, answer_ru=SYNC_RU,
            title="ProTarget: sinxronizatsiya qotib qoldi yoki ilova sekin ishlayapti",
            questions=["программа секин ишлаяпти куриб беринг", "не работает приложение",
                       "программа не работает про таргет почему", "Долго грузит и выдает ошибку", "programma sekin"])
        self.promo = Entry.objects.create(
            kind=Entry.FAQ, status=Entry.APPROVED, responsible=self.said, answer=PROMO, answer_ru=PROMO_RU,
            creates_task=True, title="Aksiya yoki skidka chiqmayapti / ishlamayapti — tez-tez uchraydigan sabablar",
            questions=["скидка не выходит", "skidka chiqmayapti", "На подарочную милку скидка не выходит"])
        self.outlet = Entry.objects.create(
            kind=Entry.FAQ, status=Entry.APPROVED, responsible=self.xus, answer=OUTLET,
            title="Yangi nuqta (magazin) qo'sha olmayapman — PRBC «Заявки на точки» yoki ProTarget",
            questions=["magazin dabavit qilolmayapmiz", "tochka qosha olmayapman", "yangi magazin qo'shilmayapti"])
        self.price = Entry.objects.create(  # KB #2436 — Saidabror tasdiqlamagan: bot bermaydi, faqat mas'ul
            kind=Entry.FAQ, status=Entry.REVIEW, responsible=self.said, answer="Narxlar 1C'da o'zgargach…",
            title="Narx o'zgardi — 1C / ProTarget'da yangilash (sinxron)", questions=["изменения в ценах"])

    def decide(self, text):
        with engine.no_ai():
            return engine.decide(text, engine.detect_lang(text), text=text)

    def owner(self, d):
        return d.responsible[0]["name"] if d.responsible else ""


class SamplesTests(Base):
    def test_a_app_slow_is_sync_standard(self):
        d = self.decide("Sr.1 bukhara программа секин ишлаяпти")
        self.assertEqual((d.entry, d.needs_human, self.owner(d)), (self.sync, False, "Pro-target"))

    def test_b_app_not_working_reverse_order(self):
        self.assertEqual(systems.detect("Navoi sr1 не работает приложение")["category"], "sync")
        d = self.decide("Navoi sr1 не работает приложение")
        self.assertEqual((d.entry, d.needs_human, self.owner(d)), (self.sync, False, "Pro-target"))
        self.assertNotIn("Supervayzer", d.text)

    def test_c_price_change_goes_to_saidabror(self):
        text = "Коллеги изменения в ценах. Сделайте синхрон в 1С"
        self.assertEqual(systems.detect(text)["category"], "price")  # «синхрон» bo'lsa ham sync (Pro-target) emas
        d = self.decide(text)
        self.assertTrue(d.needs_human)  # standart Saidabror tasdig'ini kutmoqda — o'ylab topilgan javob yo'q
        self.assertEqual(self.owner(d), "Saidabror")

    def test_d_gift_discount_promo_standard(self):
        d = self.decide("На подарочную милку скидка не выходит")
        self.assertEqual((d.entry, self.owner(d)), (self.promo, "Saidabror"))

    def test_e_add_shop_without_app_asks_which_app(self):
        d = self.decide("Samarqand SR 4 magazin dabavit qilolmayapmiz")
        self.assertEqual((d.entry, self.owner(d)), (self.outlet, "Xusniddin"))
        self.assertIn("Qaysi ilovada", d.text)

    def test_f_enable_discount_is_promo(self):
        self.assertEqual(systems.detect("Tekshirberilar zakaz urushim kere apteka skidka xam yoqberilar")["category"],
                         "promo")


class CategoryTests(TestCase):
    def test_app_symptom_any_order(self):
        for text in ["Фергана к2 не работает приложение", "долго грузит программа", "ilova ishlamayapti",
                     "prgramma ishlamayapti", "Protarget ishlamayapti"]:
            self.assertEqual(systems.detect(text)["category"], "sync", text)

    def test_price_only_from_question_text(self):
        self.assertEqual(systems.detect("narx eski chiqyapti")["category"], "price")
        self.assertEqual(systems.detect("цены не обновились")["category"], "price")
        self.assertEqual(systems.detect("aksiya narxi chiqmayapti")["category"], "promo")  # aksiya ustun
        # savatcha skrinshotidagi «Цена» — narx savoli emas
        self.assertNotEqual(systems.detect("", "Корзина Цена 12 000 Сумма Оформить заказ")["category"], "price")
        self.assertEqual(systems.detect("оценка визита")["category"], "visit")  # «оценка» ≠ «цена»

    def test_price_listed(self):
        self.assertIn("price", systems.CATEGORIES)


class TeamNameTests(Base):
    def test_ai_text_uses_team_name(self):
        out = engine.team_names("Вопросы по изменению цен решает **Guzel Taipova**. Guzel ответит.")
        self.assertEqual(out, "Вопросы по изменению цен решает **Pro-target**. Pro-target ответит.")

    def test_username_and_internal_staff_unchanged(self):
        self.assertEqual(engine.team_names("@Guzel_Taipova, Saidabror"), "@Guzel_Taipova, Saidabror")

    def test_ext_contact_owner_shown_as_team(self):
        Settings.objects.update(category_owners={"login": f"c:{self.guzel.pk}"})
        d = self.decide("login ishlamayapti parol xato")
        self.assertEqual(self.owner(d), "Pro-target")
        self.assertEqual(d.responsible[0]["telegram"][0], "Guzel_Taipova")  # belgilash o'sha odamga boradi
