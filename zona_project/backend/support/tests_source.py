"""AI javobi yorlig'i va mas'uli (KOORDINATSIYA 0q, 2026-11-28).

28558: rasm + «Aksiya qushilmayapti» — AI aksiya standartini berdi, lekin yorliq FAQ topgan PRBC «Данные контрагента не
получены» (#389) bo'lib qoldi -> toifa «client» -> Pro-target (EXT) -> vazifa ochilmadi. Endi: yorliq — AI javobi
tuzilgan yozuv; toifa egasi tashqi jamoa bo'lsa, yozuv mas'uli yoki javobda aytilgan ichki xodim ustun."""
from unittest import mock

from django.test import TestCase

from zona.models import Department, Member, TeamContact

from . import engine, tasks
from .models import Entry, Message, Settings

PROMO = ("🎁 Aksiya yoki skidka chiqmayapti. Ko'pincha sababi quyidagilardan biri: 1. Limit tugagan — aksiya limiti tugagan "
         "bo'lsa, buyurtmada chiqmaydi. 2. Mexanika sharti bajarilmagan (kerakli miqdor yoki tovarlar to'plami yetmagan). "
         "3. Bonus tovar skladda qolmagan. 4. Bu tovarga aksiya yoki skidka yo'q. 5. Boshqa promo-variant tanlangan. "
         "6. Aksiya hozir faol emas. Tekshirish uchun nuqta kodi (UZ-…), tovar nomi va miqdorini yozing.")
PROMO_AI = ("🎁 Aksiya yoki skidka chiqmayapti. Ko'pincha sababi: 1. Limit tugagan. 2. Mexanika sharti bajarilmagan (kerakli "
            "miqdor yoki tovarlar to'plami yetmagan). 3. Bonus tovar skladda qolmagan. 4. Bu tovarga aksiya/skidka yo'q. "
            "5. Boshqa promo-variant tanlangan. 6. Aksiya hozir faol emas. Tekshirish uchun nuqta kodi (UZ-…), tovar nomi va "
            "miqdorini yozing — Saidabror ko'rib chiqadi.")
CONTRAGENT = ("⚠️ 1C'dan kontragent ma'lumoti kelmadi, shuning uchun saqlanmadi. 1. INN/PINFL to'g'ri kiritilganini "
              "tekshiring (INN — 9 raqam, PINFL — 14 raqam). 2. Internet barqarorligini tekshiring. 3. 1–2 daqiqadan keyin "
              "«Отправить в 1C» ni qayta bosing (yoki «Сохранить черновик» — keyin davom ettirasiz).")


class Base(TestCase):
    def setUp(self):
        dep = Department.objects.create(name="IT")
        self.pt = Member.objects.create(name="Pro-target", role="ProTarget", department=dep, is_team=True, level="EXT")
        TeamContact.objects.create(member=self.pt, name="Guzel Taipova", telegram="Guzel_Taipova")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1",
                                          telegram="StargroupSaid")
        self.xus = Member.objects.create(name="Xusniddin", role="IT operator", department=dep, level="L1",
                                         telegram="ganiyevxusniddin")
        s = Settings.load()
        s.tasks_enabled, s.task_all_escalated, s.task_default_assignee = True, True, "default_op"
        s.category_owners = {"promo": self.said.pk, "client": self.pt.pk, "visit": self.pt.pk}
        s.save()
        self.contr = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, responsible=self.xus,
                                          title="PRBC: «Данные контрагента не получены. Сохранение отменено»",
                                          answer=CONTRAGENT)
        self.promo = Entry.objects.create(kind=Entry.FAQ, title="Aksiya yoki skidka chiqmayapti / ishlamayapti",
                                          answer=PROMO, status=Entry.APPROVED, responsible=self.said, creates_task=True)


class SourceTests(Base):
    def test_mismatched_faq_label_replaced_by_source(self):
        self.assertEqual(engine.ai_source(PROMO_AI, [self.contr, self.promo], keep=self.contr), self.promo)

    def test_faq_label_kept_when_ai_follows_it(self):
        ai = ("1C'dan kontragent ma'lumoti kelmagani uchun saqlanmadi. INN/PINFL to'g'ri kiritilganini tekshiring, "
              "internet barqarorligini tekshiring va 1–2 daqiqadan keyin «Отправить в 1C» ni qayta bosing.")
        self.assertEqual(engine.ai_source(ai, [self.contr, self.promo], keep=self.contr), self.contr)

    def test_no_source_for_unrelated_or_short_answer(self):
        self.assertIsNone(engine.ai_source("Yaxshi, sog' bo'ling!", [self.promo]))
        other = "Vizitni yopish uchun ilovaga qayta kiring, keyin tashrif sahifasida «Завершить» tugmasini bosing va kuting."
        self.assertIsNone(engine.ai_source(other, [self.contr, self.promo], keep=self.contr))

    def test_decide_labels_ai_answer_and_task_goes_to_saidabror(self):
        # 28558 qayta: FAQ qidiruvi (xom OCR) kontragent yozuvini topadi, AI esa aksiya javobini yozadi
        Settings.objects.update(ai_enabled=True, ai_primary=True, ai_primary_below=95, faq_threshold=50)
        fake = {"text": PROMO_AI, "confidence": 90, "needs_human": False, "reason": "aksiya", "meta": {}}
        with mock.patch.object(engine, "ai_answer", return_value=fake), \
                mock.patch.object(engine, "match_faq", return_value=(self.contr, 70)):
            d = engine.decide("Aksiya qushilmayapti (Magic Retouch)", "uz", text="Aksiya qushilmayapti (Magic Retouch)")
        self.assertEqual((d.stage, d.entry), ("ai", self.promo))
        self.assertEqual(d.responsible[0]["name"], "Saidabror")
        q = Message(kind=Message.QUESTION, text="Aksiya qushilmayapti (Magic Retouch)", status=Message.ANSWERED)
        self.assertEqual(tasks.decide_task(q, d)[:2], (True, "StargroupSaid"))


class InnerOwnerTests(Base):
    def test_ext_category_owner_yields_to_internal_entry_owner(self):
        d = engine.Decision("", self.contr, 80, "", True, [engine._person(self.xus)])
        engine.apply_owner(d, "Данные контрагента не получены, клиент не сохраняется")
        self.assertEqual(d.responsible[0]["name"], "Xusniddin")
        self.assertFalse(tasks.is_external(d))
        q = Message(kind=Message.QUESTION, text="Данные контрагента не получены, клиент не сохраняется",
                    status=Message.ESCALATED)
        self.assertEqual(tasks.decide_task(q, d)[:2], (True, "ganiyevxusniddin"))

    def test_answer_text_names_internal_owner(self):
        d = engine.Decision("ai", None, 90, "Klientga aksiya qo'shish uchun UZ-kodni yozing — Saidabror ko'rib chiqadi.",
                            False, [])
        engine.apply_owner(d, "klient ma'lumoti chiqmayapti")
        self.assertEqual(d.responsible[0]["name"], "Saidabror")

    def test_lokatsiya_far_stays_with_pro_target_and_opens_no_task(self):
        d = engine.Decision("", None, 0, "", True, [])
        engine.apply_owner(d, "lokatsiya uzoq deyapti vizit ochilmayapti")
        self.assertEqual(d.responsible[0]["name"], "Pro-target")
        q = Message(kind=Message.QUESTION, text="lokatsiya uzoq deyapti vizit ochilmayapti", status=Message.ESCALATED)
        self.assertEqual(tasks.decide_task(q, d), (False, "", "ext"))

    def test_two_names_in_answer_is_ambiguous(self):
        self.assertIsNone(engine.named_staff("Saidabror yoki Xusniddin tekshiradi"))
        self.assertEqual(engine.named_staff("Bu savolni Xusniddin hal qiladi"), self.xus)


class TextOwnerAN2Tests(InnerOwnerTests):
    """AN2 (c): javob matnida tashqi jamoa ham aytilsa yoki ism «X tekshiradi» shaklida bo'lmasa — ichki xodim tanlanmaydi."""

    def test_pro_target_mentioned_keeps_ext(self):
        self.assertIsNone(engine.text_owner("Статус заказа можно уточнить через Saidabror или команду Pro-target."))
        d = engine.Decision("ai", None, 90, "Статус заказа можно уточнить через Saidabror или команду Pro-target.", False, [])
        engine.apply_owner(d, "klient ma'lumoti chiqmayapti")  # client -> Pro-target (EXT)
        self.assertEqual(d.responsible[0]["name"], "Pro-target")

    def test_name_without_action_is_not_owner(self):
        self.assertIsNone(engine.text_owner("Saidabror bilan gaplashib ko'ring"))

    def test_action_form_still_selects_internal(self):  # 28633: «Saidabror tekshiradi» — o'zgarmaydi
        self.assertEqual(engine.text_owner("UZ-kod va zakaz raqamini yozing — Saidabror tekshiradi."), self.said)
        self.assertEqual(engine.text_owner("Bu savolni Xusniddin hal qiladi"), self.xus)
        self.assertEqual(engine.text_owner("Этот вопрос решает **Xusniddin** — опишите подробно"), self.xus)

    def test_app_name_is_not_team_and_write_to_name(self):
        """PM 16:45: ilova nomi («ProTarget ilovasida», «В ProTarget») — jamoa emas; «Напишите … (Хусниддин)» — Xusniddin (28657)."""
        self.assertEqual(engine.text_owner("ProTarget ilovasida aksiya chiqmasa — Saidabror tekshiradi."), self.said)
        self.assertEqual(engine.text_owner("В ProTarget не отображается скидка, Saidabror проверит."), self.said)
        self.assertEqual(engine.text_owner("1. Напишите IT-специалисту (Хусниддин) ФИО агента и филиал для открытия доступа в ProTarget."),
                         self.xus)
        self.assertIsNone(engine.text_owner("Pro-target jamoasi ko'radi, Saidabror ham tekshiradi"))  # jamoa aytilgan
        self.assertIsNone(engine.text_owner("Если клиент есть в базе, но не отображается в приложении, обратитесь к Saidabror."))
