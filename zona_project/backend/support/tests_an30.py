"""AN30 (PM 02.12 11:00): bot so'ragan ma'lumot (rasm) kelsa — yangi savol va yangi vazifa emas (28858 → TASK-3453, 28859 → TASK-3454).
BIC-SILVER, Doston: 10:06 «…магазин не могу добавить» → bot: «…напишите код территории, ФИО, позывной и скриншот» → 10:10 izohsiz skrin
(PRBC, «Ваш доступ», Employee) — o'sha savolga qo'shimcha: fayl va izoh mavjud vazifaga. Bot rasm so'ramagan bo'lsa — skrin matni o'sha
toifa oilasida (PRBC yangi nuqta ↔ kirish / dostup) bo'lsa ham qo'shimcha. Boshqa obyekt (UZ-kod), boshqa mavzu, 30 daqiqadan keyin —
avvalgidek yangi savol. Vazifa sarlavhasi hech qachon «Rasmli savol (…)» emas."""
from unittest import mock

from django.utils import timezone

from .adminmsg import media_of
from .models import Group, Media, Message, Settings, SupportTask, TgUser
from .tasks import photo_title, problem_text
from .tests import group_msg
from .tests_v6 import FlowBase

ASK = ("Ва алейкум ассалам! Добавляете точку в PRBC («Заявки на точки»)?\n1. Полностью закройте PRBC и откройте снова из Telegram.\n"
       "2. «Заявки на точки» → вверху выберите свою базу → добавьте точку через «+».\n"
       "3. Если нет «+» или базы — напишите код территории (Samarqand SR4), ФИО, позывной и скриншот: доступ исправит Xusniddin (IT support).")
NO_ASK = "Ва алейкум ассалам! «Заявки на точки» → вверху выберите свою базу → добавьте точку через «+»."
OCR_ACCESS = "10:09 4 № Б.А 70\nЗадачи Электронные\nдокументы\nРуководства\nВаш доступ\ntg_7430486533\n@Bicsam700\nEmployee"
FEATS = {"width": 576, "height": 1280, "dhash": "0f0f0f0f0f0f0f0f", "dhash_mid": "0f0f0f0f0f0f0f0f"}
TOPIC = 29


class Base(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.load()
        Settings.objects.update(thread_window=2, merge_window=0, ocr_enabled=True)
        self.h().handle(group_msg(1, 999, "salom"))
        self.group = Group.objects.get(chat_id=-100)
        self.doston = TgUser.objects.get_or_create(tg_id=551, defaults={"name": "Doston"})[0]

    def root(self, answer=ASK, text="Ассаламу алэйкум я из самарканда sr4 магазин не могу добавить.", category="prbc_outlet",
             task=True, minutes=4, **kw):
        q = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=633, user=self.doston, kind=Message.QUESTION,
                                   text=text, stage="ai", status=Message.ANSWERED, answered_by="bot", answer_text=answer,
                                   category=category, reply_to_id=TOPIC, bot_reply_id=634, **kw)
        Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timezone.timedelta(minutes=minutes))
        if task:
            SupportTask.objects.create(message=q, assignee="ganiyevxusniddin", title="Yangi nuqta qo'sha olmayapman")
        q.refresh_from_db()
        return q

    def photo(self, mid=635, text="", reply_to=TOPIC, ocr=OCR_ACCESS):
        with mock.patch("support.runner.ocr.read_text", return_value=ocr), \
                mock.patch("support.vision.features", return_value=FEATS), \
                mock.patch("support.runner.vision.match", return_value=(None, 99, None)):
            self.h().handle(group_msg(mid, 551, text, photo=True, reply_to=reply_to))
        return Message.objects.get(message_id=mid)


class AskedPhotoTests(Base):
    def test_28859_joins_28858_and_its_task(self):
        q = self.root()
        sent = len(self.tg.sent)
        m = self.photo()
        self.assertEqual((m.kind, m.question_id), (Message.INFO, q.pk))
        self.assertIn("Ваш доступ", m.ocr_text)                                       # skrin matni o'qildi (vazifa izohiga boradi)
        self.assertEqual(Message.objects.filter(kind=Message.QUESTION).exclude(pk=q.pk).exclude(message_id=1).count(), 0)
        self.assertEqual(SupportTask.objects.count(), 1)                                # yangi vazifa yo'q
        self.assertTrue(any(x.message_id == m.pk for x in media_of(q)))                 # fayl vazifaga (PRBC sinxroni media_of)
        self.assertEqual(len(self.tg.sent), sent)                                       # guruhga qayta javob yo'q

    def test_short_caption_also_joins(self):
        q = self.root()
        self.assertEqual(self.photo(text="вот").question_id, q.pk)

    def test_other_outlet_code_is_new_question(self):
        q = self.root(text="UZ-00011111 магазин не могу добавить")
        m = self.photo(ocr="Код учетной системы: UZ-00022222\nВаш доступ")
        self.assertEqual(m.kind, Message.QUESTION)
        self.assertNotEqual(m.question_id, q.pk)

    def test_other_topic_or_late_or_long_question_is_new(self):
        self.root()
        self.assertEqual(self.photo(mid=640, reply_to=TOPIC + 33).kind, Message.QUESTION)     # boshqa mavzu (forum topic)
        Message.objects.all().exclude(message_id=1).delete()
        self.root(minutes=31)
        self.assertEqual(self.photo(mid=641).kind, Message.QUESTION)                           # 30 daqiqadan keyin
        Message.objects.all().exclude(message_id=1).delete()
        self.root()
        self.assertEqual(self.photo(mid=642, text="Ассалому алайкум бу ерда ҳам нуқта қўша олмаяпман нима қилай?").kind,
                         Message.QUESTION)                                                     # to'liq yangi savol

    def test_closed_or_staff_handled_question_is_not_root(self):
        q = self.root()
        Message.objects.filter(pk=q.pk).update(resolution=Message.YES)
        self.assertEqual(self.photo(mid=650).kind, Message.QUESTION)

    def test_no_task_bot_reanswers_with_screenshot(self):
        q = self.root(task=False)
        with mock.patch("support.runner.Handler._reanswer", return_value=None) as re_:
            m = self.photo()
        self.assertEqual(m.question_id, q.pk)
        re_.assert_called_once_with(q.pk, m.pk)


class FamilyPhotoTests(Base):
    def test_same_family_screenshot_joins_even_if_not_asked(self):
        q = self.root(answer=NO_ASK)
        m = self.photo()
        self.assertEqual((m.kind, m.question_id, m.stage), (Message.INFO, q.pk, "thread"))
        self.assertIn("Ваш доступ", m.ocr_text)
        self.assertEqual(SupportTask.objects.count(), 1)
        self.assertTrue(Media.objects.filter(message=m).exists())

    def test_other_family_screenshot_stays_new_question(self):
        self.root(answer="Aksiya 1C da sozlangan.", text="Aksiya chiqmayapti", category="promo")
        m = self.photo(ocr="Визиты\nПлан Посещено\nUZ-00033937\nКОЗИТАРНОВ 2 ТОР")
        self.assertEqual(m.kind, Message.QUESTION)

    def test_unreadable_screenshot_stays_new_question(self):
        self.root(answer=NO_ASK)
        self.assertEqual(self.photo(ocr="").kind, Message.QUESTION)


class TitleTests(Base):
    def test_photo_question_title_is_never_rasmli_savol(self):
        q = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=700, user=self.doston, kind=Message.QUESTION,
                                   text="", photo_file_id="big", ocr_text=OCR_ACCESS, category="login")
        self.assertEqual(photo_title(q), "Kirish / akkaunt")
        self.assertEqual(problem_text(q, "x"), "Kirish / akkaunt (Doston)")
        Message.objects.filter(pk=q.pk).update(category="", ocr_text="")
        q.refresh_from_db()
        self.assertEqual(problem_text(q, "x"), "Skrinshot: Support (Doston)")
        self.assertNotIn("Rasmli savol", problem_text(q, "x"))

    def test_greeting_variants_and_mention_not_in_title(self):
        """PM 02.12 14:31 (P3): TASK 117 (28941) sarlavhasi «Assalamu alekum urganch k3 korib bering @anarbekoov» bo'lib qolgan edi."""
        from .tasks import strip_greeting
        q = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=701, user=self.doston, kind=Message.QUESTION,
                                   text="Assalamu alekum urganch k3 korib bering @anarbekoov")
        t = problem_text(q, q.text)                                      # SupportTask.title — xom matnning birinchi qatori
        self.assertTrue(t.startswith("urganch k3 korib bering"), t)
        self.assertNotIn("@anarbekoov", t)
        q.text = "Man klent qoshib bilmin duribman Urganch k3 @"                          # TASK 116: yolg'iz «@» qolmasin
        self.assertNotIn("@", problem_text(q, q.text))
        for raw, want in (("Ассаламу алэйкум я из самарканда", "я из самарканда"), ("Asalomu alekum test", "test"),
                          ("Assalomu aleykum, Said aka, aksiya", "aksiya"), ("Salom aka, test", "test"), ("Салом алейкум Фаргона", "Фаргона"),
                          ("Aksiya chiqmayapti", "Aksiya chiqmayapti"), ("Salomatlik kitobi", "Salomatlik kitobi"),
                          # PM 02.12 16:55 (3): «hammaga / всем» ham salom qismi
                          ("Asalomu aleykum hammaga, aksiya chiqmayapti", "aksiya chiqmayapti"),
                          ("Всем добрый день! Акция не работает", "Акция не работает"), ("Здравствуйте всем, тт не видно", "тт не видно"),
                          ("Hammaga salom. Zakaz ketmadi", "Zakaz ketmadi"), ("Hammaga rahmat", "Hammaga rahmat")):
            self.assertEqual(strip_greeting(raw), want, raw)

    def test_short_mention_removed(self):
        """PM 02.12 16:55 (1): yolg'iz «@» va 1–2 harfli «@ab» ham sarlavhada qolmaydi."""
        q = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=703, user=self.doston, kind=Message.QUESTION,
                                   text="Zakaz 1C ga tushmadi @ab")
        self.assertEqual(problem_text(q, q.text), "Zakaz 1C ga tushmadi (Doston)")
        q.text = "Pochta ali@mail.uz ga keldi, zakaz yo'q"
        self.assertNotIn("@", problem_text(q, q.text))                    # pochta manzili sarlavhaga tushmaydi (oldingi qoida)

    def test_territory_code_kept_in_title(self):
        """PM 02.12 16:55 (2): 117 — «urganch k3 korib bering» mazmunsiz, sarlavha keyingi xabardan; hudud kodi qavsda qolsin."""
        from .tasks import territory_tag
        q = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=702, user=self.doston, kind=Message.QUESTION,
                                   text="Assalamu alekum urganch k3 korib bering @anarbekoov")
        Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=704, user=self.doston, kind=Message.INFO,
                               question=q, text="Boshqasina qoshilib ketdi shekilli")
        self.assertEqual(problem_text(q, q.text), "Boshqasina qoshilib ketdi shekilli (Urganch K3, Doston)")
        for raw, body, want in (("я из самарканда sr4 магазин не могу добавить", "", "Samarkand SR4"),
                                ("По Нигоре тошкент мр2 тт не исправлены", "", "Toshkent MR2"),
                                ("Andijonda D19 agentda zakaz ketmayapti", "", "Andijon D19"),
                                ("SR 1 da aksiya yo'q", "", "SR1"),
                                ("urganch k3 da klient yo'q", "urganch k3 da klient yo'q", ""),    # sarlavhada bor — takrorlanmaydi
                                ("3 ta zakaz, k 3 kun", "", ""), ("TASK-3470 UZ-00012345", "", ""), ("Fargona", "", "")):
            self.assertEqual(territory_tag(raw, body), want, raw)
