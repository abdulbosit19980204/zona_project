"""AN58 (a) (PM 10.12 13:00): 29995 (LOREAL) «Удалит килиш керак Андижон ср2» + nuqta kartasi («Информация UZ-00053842») — rasm
o'xshashligi bo'yicha 2372 «Aksiya yoki skidka chiqmayapti» (faq, 95), Saidabrorga TASK-3764; rasm ham bot tomonidan 2372 ga o'rgatildi
(media 9202 label 2372, label_by bot). Endi: izohda o'chirish / olib tashlash so'ralsa — javob rasm turidan emas, rasm o'rgatilmaydi;
«Nuqtani o'chirish» standarti tasdiqlanguncha — uzatish, vazifasiz."""
from unittest import mock

from django.test import SimpleTestCase

from . import engine, tasks, vision
from .models import Entry, Media, Message, Settings
from .runner import outlet_remove
from .tests import group_msg
from .tests_images import FakeClientMedia, screen
from .tests_v6 import FlowBase

TEXT = "Удалит килиш керак\nАндижон ср2"
OCR = "\"AZIZ\" MCHJ\nИнформация\nUZ-00053842 | Andijon sh., Universitet ko'chasi, 121 a-uy"


class RegexTests(SimpleTestCase):
    def test_requests_and_complaints(self):
        for t in (TEXT, "удалите точку", "Удалить ТТ из маршрута", "Здравствуйте нужно удалить точку sr2 Urgench Акбар Корейский", "o'chirib bering", "ўчириб беринг", "marshrutdan olib tashlang",
                  "уберите из маршрута", "udalit qilib bering"):
            self.assertTrue(outlet_remove(t), t)
        for t in ("Не удалось загрузить PRBC", "Заказ удалился", "tochka o'chirildi", "tochkani o'chirib qo'yishibdi", "o'chiribdi",
                  "ochilmayapti", "kechirasiz", "zakazni o'chirib bering",  # zakaz — AN65 yo'li
                  # 30459: o'chira olmaslik — muammo, so'rov emas
                  "Ассалому алейкум шу чикиб турибди кириб булмаяпти бошка магазин кушиб билмаяпман учириб хам  билмаяпман",
                  "tochkani o'chirib bo'lmayapti", "удалить не могу"):
            self.assertFalse(outlet_remove(t), t)


class RemoveRequestFlowTests(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.objects.update(merge_window=0)
        self.promo = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Aksiya yoki skidka chiqmayapti / ishlamayapti",
                                          answer="Aksiya chiqmasa: klient kodi va tovarni yozing — operator tekshiradi.",
                                          triggers=["aksiya chiqmayapti", "скидка не работает"])
        ex = vision.store(screen(kind="prbc", name="BRAND"), source="seed")  # nuqta kartasi namunasi aksiyaga o'rgatilgan (2372 kabi)
        vision.label([ex], self.promo, "test")

    def run_q(self, mid, text):
        seen = []
        self.tg = FakeClientMedia(screen(kind="prbc", name="AZIZ"))
        with mock.patch("support.runner.ocr.read_text", return_value=OCR), mock.patch("support.runner.ocr.red_text", return_value=""), \
                mock.patch.object(tasks, "maybe_create", side_effect=lambda q, d, tg=None, force=None: seen.append(d)):
            self.h().handle(group_msg(mid, 3580, text, photo=True))
        return Message.objects.get(message_id=mid, chat_id=-100), seen

    def test_29995_image_type_not_used_and_no_task(self):
        q, seen = self.run_q(801, TEXT)
        self.assertNotEqual(q.entry_id, self.promo.pk)                  # rasm o'xshashligi bo'yicha aksiya standarti emas
        self.assertEqual(q.status, Message.ESCALATED)                    # uzatildi
        self.assertTrue(seen and seen[-1].no_task)                       # vazifa ochilmaydi
        self.assertFalse(Media.objects.filter(message=q, label=self.promo).exists())  # rasm aksiyaga o'rgatilmadi
        self.assertEqual((q.timing or {}).get("remove"), 1)

    def test_same_image_without_remove_text_unchanged(self):
        q, seen = self.run_q(802, "Aksiya chiqmayapti, skidka ishlamayapti")
        self.assertEqual(q.entry_id, self.promo.pk)
        self.assertFalse(seen and seen[-1].no_task)


class DecideTaskTests(SimpleTestCase):
    def test_no_task_flag(self):
        d = engine.Decision("", None, 0, "", True, [])
        d.no_task = True
        q = Message(kind=Message.QUESTION, text="Удалите точку")
        with mock.patch.object(tasks.Settings, "load", return_value=mock.Mock(tasks_enabled=True)):
            self.assertEqual(tasks.decide_task(q, d), (False, "", "no-task"))
