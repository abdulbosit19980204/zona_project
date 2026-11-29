"""support_eval PM qoidasi bo'yicha (KOORDINATSIYA T6, 2026-11-29): ikki raqam — «hammasi» va «mustaqil savollar»
(0e davom xabari ildiz savoli bilan bitta holat); aksiya / 1C / PRBC bloklari faqat aniq karta yoki to'g'ri so'rash bo'lsa
qamrovga, «karta + uzatish» va vazifa bilan uzatish — faqat mas'ul."""
import json
import os
import tempfile
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.utils import timezone

from zona.models import Department, Member, TeamContact

from . import evaluate
from .models import Entry, Message, Settings, TgUser
from .tests_controls import ControlsBase


class EvalT6Tests(ControlsBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        Settings.load()
        Settings.objects.update(ai_enabled=False, thread_window=15)
        dep = Department.objects.create(name="IT")
        self.pt = Member.objects.create(name="Pro-target", role="PT", department=dep, is_team=True, level="EXT")
        g = TeamContact.objects.create(member=self.pt, name="Guzel Taipova", telegram="Guzel_Taipova")
        self.guzel = TgUser.objects.create(tg_id=5, username="Guzel_Taipova", name="Guzel", contact=g)
        self.agent = TgUser.objects.create(tg_id=900, username="agent", name="Agent")
        Entry.objects.create(kind=Entry.FAQ, title="Aktiv vizit bor", questions=["aktiv vizit bor deyapti vizit ochilmayapti"],
                             answer="Ochiq vizitni «Магазин закрыт» bilan yoping.", status=Entry.APPROVED)
        self.n = 0
        self.t0 = timezone.now() - timedelta(hours=2)

    def pair(self, q_text, a_text, minutes=0, user=None):
        self.n += 1
        q = Message.objects.create(bot=self.bot, chat_id=-1, message_id=self.n, kind=Message.QUESTION, text=q_text,
                                   user=user or self.agent, source="live")
        Message.objects.filter(pk=q.pk).update(created_at=self.t0 + timedelta(minutes=minutes))
        self.n += 1
        Message.objects.create(bot=self.bot, chat_id=-1, message_id=self.n, kind=Message.STAFF, question=q,
                               user=self.guzel, text=a_text)
        return q

    def run_eval(self, blocks=None):
        with mock.patch.object(evaluate, "blocks", side_effect=blocks or (lambda *a, **k: None)):
            return evaluate.run(days=30, limit=20, use_judge=False)

    def test_two_numbers_follow_up_joins_root(self):
        root = self.pair("aktiv vizit bor deyapti vizit ochilmayapti", "Eski vizitni «Магазин закрыт» qilib yoping", 0)
        # 5 daqiqadan keyin shu agent: mazmunsiz davom («hali ham shunday») — 0e bo'yicha shu holat
        cont = self.pair("hali ham shunday turibdi, iltimos qarab bering", "Ilovani yopib qayta kiring, keyin vizitni yoping", 5)
        other = self.pair("Tashrif vaqti noto'g'ri ko'rsatilyapti nima qilay", "Ilovani Play Marketdan yangilang", 60,
                          user=TgUser.objects.create(tg_id=901, name="Boshqa"))
        summ, rows = self.run_eval()
        by = {r["id"]: r for r in rows}
        self.assertEqual(by[cont.pk]["root"], root.pk)
        self.assertIsNone(by[other.pk]["root"])
        self.assertEqual(summ["questions"], 3)                 # hammasi: har savol alohida
        ind = summ["independent"]
        self.assertEqual((ind["cases"], ind["merged"]), (2, 1))  # mustaqil: davom ildiz bilan bitta holat
        self.assertEqual(ind["covered"], 1)                    # ildiz+davom holatini bot standart bilan yopadi
        self.assertIn("Mustaqil savollar", evaluate.markdown(summ, rows))

    def test_blocks_card_and_ask_cover_handoff_does_not(self):
        q1 = self.pair("Zakaz №363686 отменен deyapti", "1C'da zakaz yetkazilgan, ilovadagi xabar eski", 0)
        q2 = self.pair("Klientga strong aksiya yoqib bering iltimos", "Aksiya 1C'da klientga biriktirildi, sinxronlab zakazni qayta qiling",
                       30, user=TgUser.objects.create(tg_id=902, name="B"))
        q3 = self.pair("Strong skidka UZ-00011111 Samarqand SR4", "Strong aksiya klient turiga qarab ishlaydi, turi Elit qilib qo'yildi, sinxronlang", 60, user=TgUser.objects.create(tg_id=903, name="C"))

        def fake(q, text, ocr, lang, d):
            return {q1.pk: ("card", "📦 1C: zakaz №363686 — yetkazildi", "1c.orders"),
                    q2.pk: ("ask", "Nuqta kodi (UZ-…) va aksiya nomini yozing", "promo"),
                    q3.pk: ("handoff", "🎁 Aksiya so'rovi — 1C'da tekshiriladi", "promo")}.get(q.pk)
        summ, rows = self.run_eval(fake)
        by = {r["id"]: r for r in rows}
        self.assertTrue(by[q1.pk]["covered"])
        self.assertTrue(by[q2.pk]["covered"])
        self.assertFalse(by[q3.pk]["covered"])                 # vazifa bilan uzatish — qamrov emas
        self.assertEqual(summ["covered"], 2)
        self.assertEqual(summ["bot_answered"], 0)              # bilim bazasi javobi alohida raqam
        self.assertEqual(summ["blocks"], {"card": 1, "ask": 1, "handoff": 1})

    def test_judge_wrong_block_not_covered(self):
        q = self.pair("Zakaz №363686 отменен deyapti", "Bu zakaz boshqa agentniki", 0)
        with mock.patch.object(evaluate, "blocks", return_value=("card", "1C: yetkazildi", "1c.orders")), \
                mock.patch.object(evaluate, "judge", return_value=("wrong", "zid")):
            summ, rows = evaluate.run(days=30, limit=20, use_judge=True)
        r = next(x for x in rows if x["id"] == q.pk)
        self.assertEqual((r["covered"], r["block_verdict"]), (False, "wrong"))

    def test_latest_for_panel(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(evaluate.latest(d))
            with open(os.path.join(d, "eval_20261129_1200.json"), "w", encoding="utf-8") as f:
                json.dump({"at": "2026-11-29T12:00:00", "days": 30, "summary": {
                    "questions": 39, "covered": 22, "coverage_all_pct": 56, "bot_answered": 20, "coverage_pct": 51,
                    "independent": {"cases": 31, "covered": 20, "coverage_pct": 65, "merged": 8}}}, f)
            got = evaluate.latest(d)
        self.assertEqual((got["coverage_pct"], got["independent"]["coverage_pct"]), (56, 65))

    def test_real_blocks_offline_promo_asks_and_cache(self):
        from . import engine
        q = self.pair("Klientga aksiya yoqib bering iltimos", "Aksiya biriktirildi, sinxronlab zakazni qayta rasmiylashtiring", 0)
        d = engine.Decision("", None, 0, "", True, [])
        r = evaluate.blocks(q, q.text, "", "uz", d)              # PRBC / 1C ulanmagan — faqat aksiya bloki
        self.assertEqual((r[0], r[2]), ("ask", "promo"))
        with mock.patch.object(evaluate, "_blocks") as inner:  # 1 soat keshda — qayta so'ralmaydi
            self.assertEqual(evaluate.blocks(q, q.text, "", "uz", d), r)
            self.assertFalse(inner.called)
        self.assertIsNone(evaluate.blocks(self.pair("Vizit vaqti noto'g'ri chiqyapti nima qilay", "Play Marketdan yangilang", 30),
                                          "Vizit vaqti noto'g'ri chiqyapti nima qilay", "", "uz", d))

    def test_reply_rules_follow_live_bot(self):
        Settings.objects.update(thread_window=2)  # prod: 2 daqiqa — davom asosan reply orqali
        root = self.pair("aktiv vizit bor deyapti vizit ochilmayapti", "Eski vizitni «Магазин закрыт» qilib yoping", 0)
        Message.objects.filter(pk=root.pk).update(bot_reply_id=777)
        # 20 daqiqadan keyin botning javobiga reply — o'sha savolning davomi (oyna tashqarisida ham)
        self.n += 1
        cont = Message.objects.create(bot=self.bot, chat_id=-1, message_id=self.n, kind=Message.QUESTION, user=self.agent,
                                      text="@Guzel_Taipova", reply_to_id=777, source="live")
        Message.objects.filter(pk=cont.pk).update(created_at=self.t0 + timedelta(minutes=20))
        # boshqa odamning savoliga reply — o'zining mustaqil savoli
        other_user = TgUser.objects.create(tg_id=904, name="D")
        self.n += 1
        oth = Message.objects.create(bot=self.bot, chat_id=-1, message_id=self.n, kind=Message.QUESTION, user=other_user,
                                     text="Вот такая же история у меня", reply_to_id=root.message_id, source="live")
        memo = {}
        cont.refresh_from_db()
        oth.refresh_from_db()
        self.assertEqual(evaluate.root_of(cont, 2, memo), root)
        self.assertIsNone(evaluate.root_of(oth, 2, memo))


class BlockValidT10Tests(ControlsBase):
    """T10: karta faqat savoldagi identifikator kartadagi bilan mos bo'lsa; xodim rad etgan bo'lsa — qamrovga kirmaydi."""

    def test_rules(self):
        card = ("card", "📋 PRBC'dagi holat: UZ-00069329 — 1C da yaratildi", "prbc.outlets")
        self.assertEqual(evaluate.block_valid(card, "Buyam qo'shildimi?", "Заявки на точки UZ-00069329", "Ha, bor")[0], True)
        self.assertEqual(evaluate.block_valid(card, "Nma bo'ldi", "Заявки на точки UZ-00011111", "Tekshiraman"),
                         (False, "kartadagi identifikator savolda yo'q"))
        self.assertEqual(evaluate.block_valid(card, "UZ-00069329 qo'shildimi", "", "Это не тот случай"),
                         (False, "xodim rad etdi"))
        ask = ("ask", "Nuqta kodini yozing", "promo")
        self.assertEqual(evaluate.block_valid(ask, "skidka yoqing", "", "Bu boshqa holat, supervayzerga yozing")[0], False)
        stock = ("card", "📦 Master FRESH — omborda 5 dona", "1c.stock")  # identifikatorsiz karta — mos kelmaslik yo'q
        self.assertEqual(evaluate.block_valid(stock, "Nima kam", "", "Ostatka yetmayapti")[0], True)
        self.assertEqual(evaluate.block_valid(("handoff", "x", "promo"), "a", "", "b")[0], False)
