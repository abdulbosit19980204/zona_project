"""AN71 (PM 14.12 17:00 / 15.12 10:00): 30445 (Мария, «Vivienne sabo SR9 не выходит акция … 9+1») — 16:22 / 16:24 da BOSHQA agent («М»,
tg user 570) bot javobiga reply qilib moderatsiya skrinshotini yubordi: rasm aksiya savoliga `info` bo'lib qo'shildi, OCR bo'yicha entry 3
(«ma'lumot xabari») bilan savol yopildi; 30461 da «М» ning rasmi TASK-3927 ga «Savol egasidan qo'shimcha» bo'lib tushdi.
Endi: (a) begona muallifning reply rasmi — alohida savol; (b) matnda boshqa toifa (aksiya) aniq — moderatsiya ekrani savolni yopmaydi;
(d) vazifaga faqat savol muallifining qo'shimchalari."""
from unittest import mock

from django.test import TestCase

from prbc import tasks as prbc_tasks

from . import engine
from .models import Entry, Message, Settings
from .tests import group_msg
from .tests_v6 import FlowBase

PROMO = "Vivienne sabo SR9 не выходит акция на тональный крем 9+1"
MODER_OCR = "Новая торговая точка\nТорговая точка MAXMUDOVA GULBAXOR NABIYEVNA отправлена на\nмодерацию!\nПосле прохождения модерации вы сможете делать заказы"


class ForeignPhotoTests(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.load()
        Settings.objects.update(merge_window=0)

    def test_foreign_reply_photo_is_own_question(self):
        self.h().handle(group_msg(1, 475, PROMO))
        a = Message.objects.get(message_id=1, chat_id=-100)
        Message.objects.filter(pk=a.pk).update(bot_reply_id=900)
        with mock.patch("support.runner.ocr.read_text", return_value=MODER_OCR), mock.patch("support.runner.ocr.red_text", return_value=""):
            self.h().handle(group_msg(2, 570, "", photo=True, reply_to=900))
        m = Message.objects.get(message_id=2, chat_id=-100)
        self.assertNotEqual((m.kind, m.question_id), (Message.INFO, a.pk))
        self.assertFalse(Message.objects.filter(question=a, user__tg_id=570).exists())
        a.refresh_from_db()
        self.assertNotEqual(a.resolved_by, "avto: ma'lumot xabari")

    def test_foreign_reply_to_info_is_own_question(self):
        self.h().handle(group_msg(1, 475, PROMO))
        a = Message.objects.get(message_id=1, chat_id=-100)
        Message.objects.create(bot=self.bot, group=a.group, chat_id=-100, message_id=3, user=a.user, kind=Message.INFO, question=a,
                               text="Бухара E Sr1", status=Message.CLOSED)
        with mock.patch("support.runner.ocr.read_text", return_value=MODER_OCR), mock.patch("support.runner.ocr.red_text", return_value=""):
            self.h().handle(group_msg(4, 570, "", photo=True, reply_to=3))
        self.assertFalse(Message.objects.filter(question=a, user__tg_id=570).exists())

    def test_own_reply_photo_still_attaches(self):
        self.h().handle(group_msg(1, 475, PROMO))
        a = Message.objects.get(message_id=1, chat_id=-100)
        Message.objects.filter(pk=a.pk).update(bot_reply_id=900)
        with mock.patch("support.runner.ocr.read_text", return_value="Акция 9+1"), mock.patch("support.runner.ocr.red_text", return_value=""):
            self.h().handle(group_msg(5, 475, "", photo=True, reply_to=900))
        self.assertTrue(Message.objects.filter(question=a, message_id=5, kind=Message.INFO).exists())

    def test_task_info_only_from_asker(self):
        self.h().handle(group_msg(1, 475, PROMO))
        a = Message.objects.get(message_id=1, chat_id=-100)
        own = Message.objects.create(bot=self.bot, group=a.group, chat_id=-100, message_id=6, user=a.user, kind=Message.INFO, question=a, text="SR1")
        other = Message.objects.create(bot=self.bot, group=a.group, chat_id=-100, message_id=7, kind=Message.INFO, question=a, photo_file_id="x",
                                       user=type(a.user).objects.create(tg_id=570, name="М"))
        self.assertEqual([m.pk for m in prbc_tasks._info(a)], [own.pk])
        self.assertNotIn(other.pk, [m.pk for m in prbc_tasks._info(a)])


class PromoTextNotClosedByModerationTests(TestCase):
    def setUp(self):
        Settings.load()
        Settings.objects.update(ai_enabled=False, ai_primary=False, faq_threshold=60)
        self.moder = Entry.objects.create(
            kind=Entry.TEMPLATE, title="ProTarget: yangi nuqta moderatsiyaga yuborilgan", status=Entry.APPROVED, auto_close=30,
            triggers=["на модерацию", "отправлена на модерацию", "moderatsiyaga"],
            answer="Nuqta moderatsiyaga yuborilgan — bu normal holat.", answer_ru="Точка отправлена на модерацию — это нормально.")

    def test_promo_text_wins_over_moderation_screen(self):
        d = engine.decide(PROMO + "\n" + MODER_OCR, "ru", text=PROMO, ocr=MODER_OCR)
        self.assertNotEqual(d.entry, self.moder)

    def test_request_caption_still_gets_moderation(self):
        d = engine.decide("Кушиб беринг Навоий СРЗ\n" + MODER_OCR, "ru", text="Кушиб беринг Навоий СРЗ", ocr=MODER_OCR)
        self.assertEqual(d.entry, self.moder)


class PromoImageOnlyTests(TestCase):
    """AN68 (c) (PM 14.12 17:00, 3-marta): «Визиты» ro'yxati ekrani matnsiz → rasm o'xshashligi bo'yicha 121 «Klientga aksiya qo'shish»
    → Saidabrorga noto'g'ri vazifa (TASK-3863, 3873, 3879). Aksiya / to'lov yozuvi faqat rasm bilan tanlanmaydi."""

    def setUp(self):
        Settings.load()
        Settings.objects.update(ai_enabled=False, ai_primary=False)
        self.promo = Entry.objects.create(kind=Entry.FAQ, title="Klientga aksiya qo'shish", status=Entry.APPROVED,
                                          questions=["aksiya qo'shib bering"], answer="Aksiyani Saidabror qo'shadi.")

    def test_visits_screen_without_text_not_promo(self):
        ocr = "Визиты\nСегодня\nМаршрут\nOOO SAMIR TRADE\nНачать визит"
        d = engine.decide(ocr, "ru", text="", ocr=ocr, images=[(self.promo, 76, 0)])
        self.assertTrue(d is None or d.entry != self.promo)

    def test_promo_text_with_image_keeps_entry(self):
        d = engine.decide("aksiya chiqmayapti", "uz", text="aksiya chiqmayapti", ocr="", images=[(self.promo, 88, 0)])
        self.assertEqual(d.entry, self.promo)
