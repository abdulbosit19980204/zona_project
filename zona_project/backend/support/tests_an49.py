"""AN49 (PM 04.12 10:00): 29347 (BIC-SILVER, «доставленые заказы отображаются собран но не доставлен») — bot 2430 standartini
berdi (mas'uli Pro-target), lekin «delivery» toifasi egasi (Saidabror) standart mas'ulidan ustun kelib TASK-3565 Said'ga ochildi;
javobni Eldar (EXT) yozgan. Endi: EXT mas'ulli standart + agentda 1C tomoni dalili yo'q — mas'ul Pro-target, vazifa yo'q.
ONEC_SIDE_RX — faqat bot kartasidagi 1C izohi (qavsdagi belgi), standart matnining shartli jumlasi emas."""
from django.test import TestCase

from zona.models import Member

from . import engine, tasks
from .engine import Decision
from .models import Entry, Message, Settings

T29347 = "Sr-10\nЗдравствуйте, почему в протаргет доставленые заказы отображаются собран но не доставлен?"
A2430_UZ = ("Zakaz 1C da noto'g'ri holatda (masalan, «отменен») bo'lsa — zakaz raqami va nuqta kodini (UZ-…) yozing, "
            "1C tomonini Saidabror tekshiradi.")
A2430_RU = "Если заказ в 1С в неверном статусе — напишите номер заказа и код точки (UZ-…), сторону 1С проверит Saidabror."


class OnecSideMarkTests(TestCase):
    def test_only_card_note_matches(self):
        for card in ("🔴 ProTarget: **Xato**\n   kartada kamchilik bor (1C tomoni)",
                     "🟡 ProTarget: **Qisman**\n   nuqta turi 1C'da to'liq belgilanmagan (1C tomoni)",
                     "тип точки не полностью задан в 1С (сторона 1С)", "Нет кода в СоответствиеТиповТРТ_Протаргет"):
            self.assertTrue(engine.ONEC_SIDE_RX.search(card), card)
        for std in (A2430_UZ, A2430_RU):
            self.assertIsNone(engine.ONEC_SIDE_RX.search(std), std)

    def test_onec_evidence(self):
        self.assertFalse(engine.onec_evidence(T29347))
        self.assertTrue(engine.onec_evidence("Заказ №393942 в 1С отменен, статус не меняется"))
        self.assertFalse(engine.onec_evidence("Заказ №393942 не доставлен"))   # raqam bor, 1C holati yo'q


class ExtStandardOwnerTests(TestCase):
    def setUp(self):
        self.said = Member.objects.create(name="Saidabror", role="Operator", level="L1", telegram="StargroupSaid")
        self.pt = Member.objects.create(name="Pro-target", role="ProTarget", level="EXT", is_team=True)
        Settings.load()
        Settings.objects.update(category_owners={"delivery": self.said.pk, "order": self.pt.pk}, tasks_enabled=True)
        self.e2430 = Entry.objects.create(kind=Entry.FAQ, title="Zakaz statusi o'zgarmayapti (yetkazildi deb chiqmayapti)",
                                          answer=A2430_UZ, answer_ru=A2430_RU, status=Entry.APPROVED, responsible=self.pt)
        self.e2371 = Entry.objects.create(kind=Entry.TEMPLATE, title="Nuqta uchun yetkazib berish marshruti topilmadi",
                                          answer="Marshrut 1C'da biriktirilmagan.", status=Entry.APPROVED, responsible=self.said)

    def decide(self, text, entry, stage="ai"):
        d = Decision(stage, entry, 85, A2430_RU, False, [])
        engine.apply_owner(d, text)
        return d

    def test_29347_no_task(self):
        d = self.decide(T29347, self.e2430)
        self.assertEqual(d.responsible[0]["name"], "Pro-target")
        q = Message(kind=Message.QUESTION, text=T29347, status=Message.ANSWERED, category="delivery")
        self.assertEqual(tasks.decide_task(q, d), (False, "", "ext"))

    def test_order_number_with_1c_state_goes_to_said(self):
        d = self.decide("Заказ №393942 доставлен, но в 1С отменен — статус не меняется", self.e2430)
        self.assertEqual(d.responsible[0]["name"], "Saidabror")

    def test_29202_internal_standard_unchanged(self):
        d = self.decide("Для данной ТТ не найдены активные маршруты доставки", self.e2371, stage="template")
        self.assertEqual(d.responsible[0]["name"], "Saidabror")
