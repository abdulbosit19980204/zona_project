"""Rus klaviaturasida yozilgan o'zbekcha (ў/қ/ғ/ҳ siz) — o'zbekcha javob; faqat skrinshot — savol beruvchining tili."""
from django.test import TestCase

from . import engine
from .models import Bot, Group, Message, TgUser


class UzCyrillicTests(TestCase):
    def test_detect(self):
        uz = ["бошка клиентларга ишлаяпти битта Юксалиш супермакетга ишламаяпти", "Уз00034771 скидка чикмаяпти",
              "Ассалому алайкум. Хозир шу дуконни добавить килдим подключенияда чикмаябди", "aksiya chiqmayapti",
              "Акция танласам хато беряпти"]
        ru = ["Добрый день сделал маршрут агенту сегодня у агента должно быть 19 точек", "В 1с промо не отображаются",
              "Здравствуйте! Поставьте пожалуйта скидку", "Товар на складе,в программе нету его", "Скидка не выходит на стронг"]
        for t in uz:
            self.assertEqual(engine.detect_lang(t), "uz", t)
        for t in ru:
            self.assertEqual(engine.detect_lang(t), "ru", t)

    def test_screenshot_only_uses_askers_language(self):
        bot = Bot.objects.create(name="b")
        g = Group.objects.create(bot=bot, chat_id=-1, title="g")
        u = TgUser.objects.create(tg_id=5, name="a")
        Message.objects.create(bot=bot, group=g, chat_id=-1, message_id=1, user=u, kind=Message.QUESTION,
                               text="бошка клиентларга скидка ишламаяпти нима килай")
        q = Message.objects.create(bot=bot, group=g, chat_id=-1, message_id=2, user=u, kind=Message.QUESTION, text="",
                                   ocr_text="Выбор акции На некоторые товары в корзине имеются пересекающиеся акции")
        self.assertEqual(engine.lang_for(q), "uz")  # ekran ruscha, agent o'zbek
        u2 = TgUser.objects.create(tg_id=6, name="b")
        q2 = Message.objects.create(bot=bot, group=g, chat_id=-1, message_id=3, user=u2, kind=Message.QUESTION, text="")
        self.assertEqual(engine.lang_for(q2), "uz")  # tarix yo'q — o'zbekcha
        Message.objects.create(bot=bot, group=g, chat_id=-1, message_id=4, user=u2, kind=Message.QUESTION,
                               text="Здравствуйте, почему не выходит скидка на эту точку?")
        q3 = Message.objects.create(bot=bot, group=g, chat_id=-1, message_id=5, user=u2, kind=Message.QUESTION, text="К6")
        self.assertEqual(engine.lang_for(q3), "ru")


class GenericAskScreenTests(TestCase):
    def test_generic_question_lets_screen_template_decide(self):
        from .models import Entry
        sel = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, title="Выбор акции — kesishgan aksiyalar",
                                   triggers=["пересекающиеся акции", "выбранная акция недоступна"], answer="bittasini tanlang")
        Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, title="Товары в подарок",
                             triggers=["товары в подарок"], answer="sovg'a tanlang")
        ocr = "Выбор акции На некоторые товары в корзине имеются пересекающиеся акции. Выбранная акция недоступна"
        for text in ("бу нима дегани килолмаяпман", "что это значит", "tushunmadim"):
            d = engine.decide(text + "\n" + ocr, "uz", text=text, ocr=ocr)
            self.assertEqual(d.entry.pk if d.entry else None, sel.pk, text)
