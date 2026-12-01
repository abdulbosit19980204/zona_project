"""AN25 / AN26 (PM 01.12 17:25): skrinshotdan soxta STIR (kalendar, klaviatura, summa, tovar kodi) olinmaydi; o'zbekcha kirill —
o'zbekcha javob (28851 …), faqat ot («Скидка», «Локация») yozilgan xabar ruscha deb olinmaydi."""
from django.test import SimpleTestCase, TestCase

from prbc.outlets import find_ids

from . import engine, promo
from .models import Bot, Group, Message, TgUser


class FakeInnTests(SimpleTestCase):
    def test_ocr_noise_is_not_stir(self):
        for ocr in ("Визиты 29.11 30.11 112 212 342 Вт План",                   # 28788 — kalendar
                    "bilolbek Bill bipolar > 112131415] 6171 81910 qiwleliritiyluli",  # 28840 — klaviatура
                    "Артикул: 4314394 Код: Е000001179 EDI) нет данных", "№ MDLZ-Y000000007 Торговая точка", "000191009 000006664",
                    "МАКОМ MEGA MARKET - 972 000 125 SANFOR Общая сумма 17 113 000 025 Количество 519",  # 194 — summa
                    "Итого 247 320 125", "138 560 125 DIROL Bubble", "Ваш доступ tg_836651028 @Zulaykhobux", "155000975 110600025",
                    "ПИНФЛ = 12345678901234 14 цифр — для физлица"):
            self.assertEqual(find_ids("", ocr), [], ocr)
        self.assertEqual(find_ids("клиент 116000025"), [])                       # 28786 — matnga qo'shilgan OCR

    def test_real_ids_stay(self):
        for ocr, want in (("Контрагент ИНН 310371508 ПИНФЛ = Наименование", ["310371508"]), ("MCHJ (INN 312 260 042) ва 20208", ["312260042"]),
                          ("qisqartirilgan nomi 313 318 386 Soliq to'lovch", ["313318386"]), ("STIR/JSHSHR 311081614", ["311081614"]),
                          ("Код клиента в1С 31302966579486 UZ-00026219", ["UZ-00026219", "31302966579486"]), ("пинел* 32510854170059 5)", ["32510854170059"])):
            self.assertEqual(find_ids("", ocr), want, ocr)
        self.assertEqual(find_ids("STIR 309 035 202"), ["309035202"])            # matnda yozilgani — avvalgidek
        self.assertEqual(find_ids("клиент 309 035 202 qo'shib bering"), ["309035202"])

    def test_promo_card_outlet(self):
        info = promo.analyse("аптека бу скидка йокиб беринг", "29.11 30.11 112 212 342 UZ-00067950", True, None)
        self.assertEqual(info.outlet, "UZ-00067950")


class UzCyrillicTests(TestCase):
    UZ = ("Аптекага скидка йокиб беринг, Johnson масла", "Шунихам кушип беринг", "Салом алейкум шуни кушип беринг", "Торговый точка очиб берилар",
          "Кушиб беринг\nНавоий СР3", "Шуни визитга кушип беринг", "Ассалом алейкум \nСкидка куйиб берин", "JN NAVOIY SR 1 \nАкция кушиб Беринг",
          "UZ-00062652 шуни тахлаб беринг", "Парол берин к6 Фергана", "Манда скидка чикмайобти янги точкалада", "Куриб берила", "Битта куриб беринг",
          "Акцияга улаб беринг", "Дукон олдида турибман", "Лимит тугадими шунда", "КАЙСИ АГЕНТСИЗ", "Шуни тугирлаб беринг", "Ассаламу алейкум\nКуриб берин",
          "Шунга 10шт акция булиш кере")
    RU = ("Здравствуйте! Поставьте пожалуйта скидку", "Товар на складе,в программе нету его", "Скидка не выходит на стронг", "Добавьте точку в маршрут",
          "Почему акция не применяется в заказе", "Можно открыть доступ новому агенту", "Обновите цены в базе", "Включите акцию на шампунь")

    def test_detect(self):
        for t in self.UZ:
            self.assertEqual(engine.detect_lang(t), "uz", t)
        for t in self.RU:
            self.assertEqual(engine.detect_lang(t), "ru", t)
            self.assertTrue(engine.ru_sure(t), t)
        for t in ("Скидка", "Точка UZ-00012345", "Локация Самарканд к33"):
            self.assertFalse(engine.ru_sure(t), t)

    def test_nouns_only_follow_asker_language(self):
        bot = Bot.objects.create(name="b")
        g = Group.objects.create(bot=bot, chat_id=-1, title="g")
        u = TgUser.objects.create(tg_id=5, name="a")
        Message.objects.create(bot=bot, group=g, chat_id=-1, message_id=1, user=u, kind=Message.QUESTION, text="Ассаламу алейкум шуни куриб беринг скидка чикмаяпти")
        q = Message.objects.create(bot=bot, group=g, chat_id=-1, message_id=2, user=u, kind=Message.QUESTION, text="Локация Самарканд к33 точка UZ-00012345")
        self.assertEqual(engine.lang_for(q), "uz")
        u2 = TgUser.objects.create(tg_id=6, name="b")
        Message.objects.create(bot=bot, group=g, chat_id=-1, message_id=3, user=u2, kind=Message.QUESTION, text="Здравствуйте, почему не выходит скидка?")
        q2 = Message.objects.create(bot=bot, group=g, chat_id=-1, message_id=4, user=u2, kind=Message.QUESTION, text="Локация Самарканд к33 точка UZ-00012345")
        self.assertEqual(engine.lang_for(q2), "ru")
