"""Haftalik standart taklifi (KOORDINATSIYA T14): o'tgan 7 kunda odamga uzatilgan, xodim mazmunli javob bergan savollar ->
klaster -> mavjud standartga ibora taklifi (pending) yoki yangi qoralama (REVIEW); eval matni so'zma-so'z qo'shilmaydi;
dushanba 08:00 dan keyin haftada bir marta; admin chatiga «N ta qoralama — tasdiqlang»."""
from datetime import datetime, time as dtime, timedelta

from django.test import TestCase
from django.utils import timezone

from zona.crypto import encrypt

from . import weekly_drafts as W
from .models import Bot, Entry, Group, Message, Settings, TgUser
from .resolution import TZ

PROMO_ANS = "Promo tovarlar ko'rinishi uchun ilovada «Синхронизировать» tugmasini bosing va 5 daqiqa kuting, keyin qayta oching."


class WeeklyDraftsTests(TestCase):
    def setUp(self):
        Settings.load()
        self.bot = Bot.objects.create(name="S", token_enc=encrypt("1:x"), admin_chat_id=555)
        self.g = Group.objects.create(bot=self.bot, chat_id=-100123, title="Samarqand SR")
        self.test = Group.objects.create(bot=self.bot, chat_id=-100999, title="VAZIFALAR", is_test=True)
        self.staff = TgUser.objects.create(tg_id=900, name="Xodim")
        self.n = 0

    def q(self, text, answer=None, group=None, days_ago=1, **kw):
        self.n += 1
        g = group or self.g
        u = TgUser.objects.get_or_create(tg_id=100 + self.n, defaults={"name": f"Agent {self.n}"})[0]
        m = Message.objects.create(bot=self.bot, group=g, chat_id=g.chat_id, message_id=self.n, user=u, text=text,
                                   kind=Message.QUESTION, status=kw.pop("status", Message.ESCALATED), **kw)
        Message.objects.filter(pk=m.pk).update(created_at=timezone.now() - timedelta(days=days_ago))
        if answer:
            self.n += 1
            Message.objects.create(bot=self.bot, group=g, chat_id=g.chat_id, message_id=self.n, user=self.staff,
                                   kind=Message.STAFF, text=answer, question=m)
        return m

    def test_phrase_is_generalized_not_verbatim(self):
        p = W.phrase("Assalomu alaykum, Samarqand Sr4 UZ-00012345 klientga promo tovarlar ko'rinmayapti")
        self.assertIn("promo tovarlar", p)
        for bit in ("UZ-", "Sr4", "Assalomu", "Samarqand"):
            self.assertNotIn(bit, p)
        self.assertEqual(W.phrase("promo tovarlar umuman ko'rinmayapti"), "")  # umumlashtirilmagan — asl matnning o'zi
        self.assertEqual(W.phrase("@Said_Abror илтимос шуни тезлаштириб куриб беринг"), "")  # mazmunli so'z kam

    def test_candidates_filter(self):
        self.q("Assalomu alaykum Sr4 UZ-00012345 promo tovarlar ko'rinmayapti nima qilay", PROMO_ANS)
        self.q("Sr5 UZ-00054321 promo tovarlar ko'rinmayapti", "Ko'raman")  # mazmunsiz javob
        self.q("Sr6 UZ-00011111 promo tovarlar ko'rinmayapti", "Qaysi klient? STIR raqamini yuboring")  # aniqlashtirish
        self.q("Sr7 UZ-00022222 promo tovarlar ko'rinmayapti", PROMO_ANS, group=self.test)  # test guruh
        self.q("Sr8 UZ-00033333 promo tovarlar ko'rinmayapti", PROMO_ANS, days_ago=9)  # haftadan eski
        self.q("Sr9 UZ-00044444 promo tovarlar ko'rinmayapti", PROMO_ANS, stage="faq", status=Message.ANSWERED)  # bot javobi
        got = W.candidates()
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0][3])

    def test_run_creates_review_draft_once_and_message(self):
        self.q("Assalomu alaykum Sr4 UZ-00012345 promo tovarlar ko'rinmayapti nima qilay", PROMO_ANS)
        self.q("Sr2 UZ-00054321 klientda promo tovarlar ko'rinmayapti", PROMO_ANS)
        savat = ("Savat bo'sh bo'lsa — ilovani yangilang (Обновить), keshni tozalang va qayta kiring — tovarlar qaytadan "
                 "saqlanadi.")
        self.q("K3 UZ-00077777 savatga tovar qo'shsam savat bo'sh bo'lib qolyapti", savat)
        self.q("Sr1 UZ-00088888 savatga tovar qo'shsam savat bo'sh bo'lib qolyapti yana", savat)
        res = W.run(use_ai=False)
        self.assertEqual((res["candidates"], res["clusters"], res["drafts"], res["phrases"]), (4, 2, 2, 0))
        drafts = Entry.objects.filter(status=Entry.REVIEW, author=W.AUTHOR)
        self.assertEqual(drafts.count(), 2)
        promo = drafts.get(questions__icontains="promo")
        self.assertEqual(promo.answer, PROMO_ANS)
        self.assertEqual(len(promo.sources), 2)
        for qtext in Message.objects.filter(kind=Message.QUESTION).values_list("text", flat=True):
            self.assertNotIn(qtext, promo.questions)  # eval matni so'zma-so'z emas
        text = W.message(res)
        self.assertIn("2 ta qoralama — tasdiqlang", text)
        W.run(use_ai=False)  # qayta — takror qoralama ochilmaydi
        self.assertEqual(Entry.objects.filter(status=Entry.REVIEW, author=W.AUTHOR).count(), 2)
        # mavjud qoralamaga qo'shilgan mavzu — «yangi qoralama» deb sanalmaydi (PM 14:15)
        more = {"candidates": 3, "clusters": 1, "drafts": 0, "draft_plus": 1, "phrases": 0, "items": [("draft+", 7, "Savat", 3, 1)]}
        text = W.message(more)
        self.assertIn("yangi qoralama 0, mavjud qoralamaga ibora 1", text)
        self.assertIn("#7 Savat — 3 savol, qoralamaga +1", text)

    def test_single_question_topic_is_not_a_draft(self):
        q = self.q("Sr4 UZ-00012345 hisobotda rejadagi summa noto'g'ri chiqyapti", PROMO_ANS)
        g = {"key": "hisobot", "cat": "", "items": [(q, q.text, PROMO_ANS, W.phrase(q.text))]}
        self.assertEqual(W.propose(g), ("skip", None, 0))
        self.assertFalse(Entry.objects.exists())

    def test_close_approved_standard_gets_pending_phrases(self):
        std = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Promo tovarlar ko'rinmayapti",
                                   questions=["promo tovarlar ko'rinmayapti"], answer="x")
        q = self.q("Sr4 UZ-00012345 klientda promo tovarlar ko'rinmayapti ilovada", PROMO_ANS)
        g = {"key": "promo", "cat": "", "items": [(q, q.text, PROMO_ANS, W.phrase(q.text))]}
        kind, e, added = W.propose(g)
        self.assertEqual((kind, e, added), ("phrases", std, 1))
        std.refresh_from_db()
        self.assertEqual(std.questions, ["promo tovarlar ko'rinmayapti"])  # tasdiqlanmaguncha o'zgarmaydi
        self.assertIn("klientda promo tovarlar ko'rinmayapti ilovada", std.pending["questions"])
        self.assertEqual(std.pending["by"], W.AUTHOR)

    def test_tick_monday_once_a_week(self):
        store, started = {}, []
        kw = {"get": store.get, "put": store.__setitem__, "start": started.append}
        today = datetime.now(TZ).date()
        monday = today - timedelta(days=today.weekday())
        at = lambda d, h: datetime.combine(d, dtime(h, 30), tzinfo=TZ)  # noqa: E731
        self.assertFalse(W.tick(print, now=at(monday, 7), **kw))
        self.assertTrue(W.tick(print, now=at(monday, 8), **kw))
        self.assertFalse(W.tick(print, now=at(monday, 15), **kw))
        self.assertFalse(W.tick(print, now=at(monday + timedelta(days=1), 9), **kw))
        self.assertTrue(W.tick(print, now=at(monday + timedelta(days=7), 8), **kw))
        self.assertEqual(len(started), 2)

    def test_l1_review_proposals_trend_and_file(self):
        """L1-3: xodimga ketgan L1 ning haftalik tahlili — har biriga taklif, o'tgan hafta bilan, PM uchun fayl."""
        import tempfile
        from unittest import mock
        self.q("Assalomu alaykum Sr4 UZ-00012345 promo tovarlar ko'rinmayapti nima qilay", PROMO_ANS)
        self.q("Sr2 UZ-00054321 klientda promo tovarlar ko'rinmayapti", PROMO_ANS)
        self.q("Ilovada hisobot bo'limi umuman ochilmayapti nima qilish kerak", "Ilovani yangilang, keyin qayta kiring.")
        self.q("Sr-7", None)  # kontekst
        self.q("Ilovada xarita bo'limi ochilmayapti nima qilish kerak", "Yangilang.", days_ago=9)  # o'tgan hafta
        with tempfile.TemporaryDirectory() as d, mock.patch("support.evaluate.EVAL_DIR", d):
            res = W.run(use_ai=False)
            l1 = res["l1"]
            self.assertEqual((l1["cur"]["l1_staff"], l1["prev"]["l1_staff"]), (4, 1))
            props = {r["text"][:20]: r["proposal"] for r in l1["rows"]}
            self.assertTrue(any(p.startswith("qoralama #") for p in props.values()))  # promo mavzusi — qoralama
            # M1: hozirgi dvigatelda qayta tekshiruv — «Sr-7» ga endi aniqlovchi savol beriladi; «yangi standart» — faqat javobsizlarga
            self.assertEqual(props["Sr-7"], "hozir aniqlovchi savol beradi")
            self.assertIn("yangi standart kerak", props.values())
            rows = {r["text"][:20]: r for r in l1["rows"]}
            self.assertEqual(rows["Sr-7"]["now"], "aniqlovchi")
            self.assertEqual(rows["Ilovada hisobot bo'l"]["now"], "yo'q")
            rc = l1["recheck"]
            self.assertEqual(rc["answered"] + rc["left"] + rc["unknown"], 4)
            self.assertGreaterEqual(rc["by"].get("aniqlovchi", 0), 1)
            with open(res["l1_file"], encoding="utf-8") as f:
                body = f.read()
            self.assertIn("xodimga ketgan L1: **4 / 4 (100%)** (o'tgan hafta 1 / 1 (100%), o'zgarmadi)", body)
            self.assertIn("Hozirgi dvigatelda (AI'siz): 4 tadan hozir javob beradi", body)
            self.assertIn("| Hozir |", body)
        text = W.message(res)
        self.assertIn("L1 xodimga ketgan:</b> 4 / 4 (100%) — o'tgan hafta 1 / 1 (100%), o'zgarmadi", text)
        self.assertEqual(W.l1_trend({"l1": 10, "l1_staff": 3}, {"l1": 4, "l1_staff": 2}), ", ▼ 20 p.p.")  # ulush bo'yicha
        self.assertIn("taklif:", text)
        self.assertIn("tadan hozir javob beradi", text)

    def test_m2_distinct_askers_window_and_singles(self):
        """M2: MIN_NEW = 2 qoladi, lekin bir odamning takrori 1 ta; oyna 28 kun; yakka mavzu — xabarda ro'yxat."""
        self.assertEqual((W.MIN_NEW, W.DRAFT_DAYS), (2, 28))
        a = self.q("Assalomu alaykum Sr4 UZ-00012345 promo tovarlar ko'rinmayapti nima qilay", PROMO_ANS)
        b = self.q("Sr2 UZ-00054321 klientda promo tovarlar ko'rinmayapti", PROMO_ANS)
        Message.objects.filter(pk=b.pk).update(user=a.user)  # bir odamning takrori — 1 ta
        savat = "Savat bo'sh bo'lsa — ilovani yangilang (Обновить), keshni tozalang va qayta kiring."
        old = self.q("K3 UZ-00077777 savatga tovar qo'shsam savat bo'sh bo'lib qolyapti", savat, days_ago=20)  # 20 kun oldin
        res = W.run(use_ai=False, dry=True)
        self.assertEqual(res["candidates"], 3)  # 28 kunlik oyna: 20 kun oldingisi ham nomzod
        self.assertEqual(res["drafts"], 0)  # promo — bir odam, savat — yakka: qoralama yo'q
        ids = {x["id"] for x in res["singles"]}
        self.assertIn(old.pk, ids)
        self.assertIn(a.pk, ids)
        self.assertIn("Yakka mavzular (2", W.message(res))
