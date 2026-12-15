"""Aksiya / skidka so'rovi (KOORDINATSIYA 3c): ma'lumot yetmasa — bot faqat yetishmayotganini so'raydi; to'liq bo'lsa —
nima qabul qilinganini aytib, Saidabror'ga shu ma'lumot bilan vazifa. Iboralar — prod'dagi haqiqiy savollar (28.11)."""
from types import SimpleNamespace

from django.test import SimpleTestCase

from zona.models import Department, Member

from . import promo
from .models import Entry, Message, Settings, SupportTask
from .tests import group_msg
from .tests_controls import ControlsBase

REAL = [  # (savol, skrinshot bormi, kutilgan: None — aksiya so'rovi emas, aks holda yetishmaydiganlar)
    ("Здравствуйте скидку можно sr2 Urgench", True, ["promo"]),
    ("На подарочную милку скидка не выходит", True, ["promo", "territory"]),
    ("Самарканд Sr 4 При оформлении заказа в т.т. не выходит 13% скидка . Т т подключенна , как стронг", True, []),
    ("Андижон ср2 Элит точкага скидка очилмаяпти", True, []),
    ("Шу клент га зажигалка га 25 % скидка бермитти", True, ["territory"]),
    ("Jizzax Sr 1 - skidka yoqib bering @StargroupSaid", False, ["outlet", "promo"]),
    ("Skidka ochib bering", True, ["promo", "territory"]),
    ("25 % бермитти куриб берасилами", True, ["territory"]),
    ("Aksiya shartlari qanday?", False, None),
    ("Yangi aksiya kerak", False, None),
    ("Коллеги изменения в ценах Сделайте синхрон в 1С", True, None),
]


class AnalyseTests(ControlsBase):
    def test_real_questions(self):
        for text, photo, want in REAL:
            info = promo.analyse(text, "", photo)
            self.assertEqual(None if info is None else info.missing, want, text)

    def test_fields_extracted(self):
        i = promo.analyse("Klientga UZ-00049130 «Max Fun 26+4» aksiyasini qoshib bering Navoiy SR1")
        self.assertEqual((i.intent, i.outlet, i.promo, i.territory, i.missing),
                         ("add", "UZ-00049130", "Max Fun 26+4", "Navoiy SR1", []))
        i = promo.analyse("Самарканд Sr 4 не выходит 13% скидка как стронг", "", True)
        self.assertEqual((i.intent, i.promo, i.territory, i.product), ("broken", "13% Strong", "Самарканд SR 4", "skrinshot"))  # AN77: hudud agent yozganidek

    def test_territory_from_agent_card_but_not_supervisor(self):
        agent = SimpleNamespace(staff_person_id=1, staff_person=SimpleNamespace(territory="Samarqand SR4", role="TP"))
        self.assertEqual(promo.analyse("Skidka ochib bering", "", True, agent).missing, ["promo"])
        sv = SimpleNamespace(staff_person_id=1, staff_person=SimpleNamespace(territory="Samarqand", role="SVR"))
        self.assertIn("territory", promo.analyse("Skidka ochib bering", "", True, sv).missing)

    def test_texts(self):
        i = promo.analyse("Skidka ochib bering")
        ask = promo.ask_text(i, "uz", "Saidabror")
        self.assertIn("1. Nuqta kodi", ask)
        self.assertIn("Saidabror tekshiradi", ask)
        self.assertNotIn("tovar", ask.lower())  # «yoqib bering» — tovar so'ralmaydi
        self.assertIn("Код точки", promo.ask_text(i, "ru"))
        s = promo.summary_text(promo.analyse("Самарканд Sr 4 не выходит 13% скидка как стронг", "", True), "uz")
        self.assertIn("Aksiya: 13% Strong", s)
        self.assertIn("Tovar: skrinshot", s)


class FlowTests(ControlsBase):
    def setUp(self):
        super().setUp()
        dep, _ = Department.objects.get_or_create(name="Savdo")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1",
                                          telegram="StargroupSaid")
        s = Settings.load()
        s.category_owners = {"promo": self.said.pk}
        s.tasks_enabled, s.task_all_escalated, s.task_mode = True, True, "api"
        s.ai_enabled, s.ai_primary = False, False
        s.save()
        self.e = Entry.objects.create(kind=Entry.FAQ, title="Aksiya yoki skidka chiqmayapti", status=Entry.APPROVED,
                                      answer="Ko'pincha sababi: limit tugagan.", responsible=self.said, creates_task=True,
                                      questions=["skidka chiqmayapti", "skidka ochib bering", "aksiya yoqib bering"])

    def test_asks_missing_then_hands_over_with_details(self):
        h = self.handler()
        h.handle(group_msg(1, 10, "Skidka ochib bering"))
        ask = self.tg.sent[-1]["text"]
        self.assertIn("Nuqta kodi", ask)
        self.assertIn("Qaysi aksiya", ask)
        self.assertIn("Hududingiz", ask)
        q = Message.objects.get(message_id=1)
        self.assertEqual(q.stage, "ask")
        self.assertFalse(SupportTask.objects.exists())  # ma'lumot kelguncha vazifa yo'q
        h.handle(group_msg(2, 10, "UZ-00049130 Strong 13% Samarqand SR4", reply_to=q.bot_reply_id))
        out = self.tg.sent[-1]["text"]
        self.assertIn("Aksiya so‘rovi", out)
        self.assertIn("UZ-00049130", out)
        self.assertIn("Samarqand SR4", out)
        self.assertIn("StargroupSaid", out)  # javob beradi: @mas'ul
        q.refresh_from_db()
        self.assertEqual((q.status, q.stage), (Message.ESCALATED, "promo"))
        st = SupportTask.objects.get(message=q)
        self.assertEqual(st.assignee, "StargroupSaid")
        self.assertIn("Bot javobi: 🎁", st.text)

    def test_complete_at_once_no_question(self):
        h = self.handler()
        h.handle(group_msg(1, 10, "Klientga UZ-00049130 «Max Fun 26+4» aksiyasini qoshib bering Navoiy SR1"))
        from .tests import visible
        texts = [m["text"] for m in visible(self.tg)]  # AN10 (1): oraliq xabar o'chadi, uzatish xabari alohida yuboriladi
        self.assertFalse(any("Nuqta kodi" in t for t in texts))  # hech narsa so'ralmadi
        self.assertIn("Max Fun 26+4", texts[0])  # guruhga — xulosa (keyingisi — admin chatiga «odamga uzatildi»)
        q = Message.objects.get(message_id=1)
        self.assertEqual(q.stage, "promo")
        self.assertEqual(SupportTask.objects.get(message=q).assignee, "StargroupSaid")

    def test_specific_standard_is_not_replaced(self):
        Entry.objects.create(kind=Entry.FAQ, title="Bir zakazda ikki aksiya birga ishlamayapti", status=Entry.APPROVED,
                             answer="Bir zakazda faqat bitta aksiya ishlaydi.", creates_task=False,
                             questions=["ikki aksiya birga ishlamayapti"])
        h = self.handler()
        h.handle(group_msg(1, 10, "ikki aksiya birga ishlamayapti"))
        self.assertIn("faqat bitta aksiya", self.tg.sent[-1]["text"])
        self.assertNotEqual(Message.objects.get(message_id=1).stage, "ask")

    def test_switch_off(self):
        Settings.objects.update(ask_first_prompt=False)
        h = self.handler()
        h.handle(group_msg(1, 10, "Skidka ochib bering"))
        self.assertNotEqual(Message.objects.get(message_id=1).stage, "ask")


class CyrillicKindTests(SimpleTestCase):
    """T9 (28015): kirillcha aksiya turi («соответствующую стронгу», «элит», «лояльный») taniladi — «qaysi aksiya» so'ralmaydi."""

    def test_28015_strong_in_cyrillic(self):
        from . import promo
        info = promo.analyse("Здравствуйте! Самарканд Sr4 Поставьте пожалуйта скидку соответствующую стронгу @StargroupSaid")
        self.assertEqual(info.promo, "Strong")
        self.assertNotIn("promo", info.missing)

    def test_other_kinds_and_false_vip(self):
        from . import promo
        self.assertEqual(promo.analyse("Бу точка элит эди 15% скидка чикмаяпти").promo, "15% Elit")
        self.assertEqual(promo.analyse("лояльный клиент скидка йокиб беринг UZ-00011111").promo, "Loyal")
        self.assertIn("promo", promo.analyse("выписка скидка не выходит").missing)  # «vipiska» — VIP emas
        self.assertEqual(promo.kind_name("strongu"), "Strong")
