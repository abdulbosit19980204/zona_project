"""L1/L2 o'lchovi (KOORDINATSIYA L1-1): L1 — ma'lumot / tekshiruv bilan yopiladi, L2 — xodim amali kerak; panel va ertalabki
hisobotda «L1: bot o'zi X%, xodimga ketgan L1: N ta» — har biri sababi bilan."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from zona.crypto import encrypt

from . import control_report, levels
from .models import Bot, Entry, Group, Message, Settings, TgUser
from .tests_controls import ControlsBase


class LevelsTests(TestCase):
    def setUp(self):
        Settings.load()
        self.bot = Bot.objects.create(name="S", token_enc=encrypt("1:x"), admin_chat_id=555)
        self.g = Group.objects.create(bot=self.bot, chat_id=-100123, title="Samarqand SR")
        self.staff = TgUser.objects.create(tg_id=900, name="Xodim")
        self.n = 0

    def q(self, text, answer=None, **kw):
        self.n += 1
        u = TgUser.objects.get_or_create(tg_id=100 + self.n, defaults={"name": f"Agent {self.n}"})[0]
        m = Message.objects.create(bot=self.bot, group=self.g, chat_id=self.g.chat_id, message_id=self.n, user=u, text=text,
                                   kind=Message.QUESTION, status=kw.pop("status", Message.ESCALATED), **kw)
        if answer:
            self.n += 1
            Message.objects.create(bot=self.bot, group=self.g, chat_id=self.g.chat_id, message_id=self.n, user=self.staff,
                                   kind=Message.STAFF, text=answer, question=m)
        return m

    def staff_ask(self, mid, text):
        return Message.objects.create(bot=self.bot, group=self.g, chat_id=self.g.chat_id, message_id=mid, user=self.staff,
                                      kind=Message.STAFF, text=text)

    def test_level_rules(self):
        self.assertEqual(levels.level(self.q("Vizit boshlanmayapti nima qilay")), "L1")
        self.assertEqual(levels.level(self.q("UZ-00012345 ga skidka yoqib bering")), "L2")  # amal so'rovi
        self.assertEqual(levels.level(self.q("Отвяжите номер пожалуйста")), "L2")
        self.assertEqual(levels.level(self.q("ТТ переехала, поменяйте пожалуйста локацию")), "L2")
        self.assertEqual(levels.level(self.q("Кушиб беринг илтимос")), "L2")
        self.assertEqual(levels.level(self.q("Zakaz ketmayapti", "✅✅ Qayta jonating endi")), "L2")  # xodim tuzatdi
        self.assertEqual(levels.level(self.q("Klient chiqmayapti", "Qo'shdim, tekshirib ko'ring")), "L2")  # xodim bajardi
        self.assertEqual(levels.level(self.q("Номер занят", "Отвязала, попробуйте снова")), "L2")
        self.assertEqual(levels.level(self.q("Zakaz ketmayapti", "Sinxronizatsiya tugmasini bosing, keyin qayta yuboring")), "L1")
        task = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Lokatsiya", answer="x", creates_task=True)
        self.assertEqual(levels.level(self.q("Lokatsiya noto'g'ri", entry=task)), "L2")  # odam harakati kerak turidagi yozuv

    def test_reasons(self):
        self.assertEqual(levels.reason(self.q("@Guzel_Taipova")), "kontekst")
        self.assertEqual(levels.reason(self.q("Salom aleykum")), "kontekst")
        self.assertEqual(levels.reason(self.q("Самарканд Sr 4", category="promo")), "kontekst")
        self.assertEqual(levels.reason(self.q("Vizit uchun ruxsat yo'q", stage="ask", status=Message.NEW)), "kontekst")
        self.assertEqual(levels.reason(self.q("Zakaz 364350 qayerda, yetkazilmadi", category="order")), "tekshiruv yo'q")
        self.assertEqual(levels.reason(self.q("Ilovada yangi bo'lim ko'rinmayapti nima qilish kerak",
                                              error="AI: Gemini 429 limit")), "AI yo'q")
        self.assertEqual(levels.reason(self.q("Ilovada yangi bo'lim ko'rinmayapti nima qilish kerak")), "standart yo'q")

    def test_not_question_excluded_from_l1(self):
        """M3: rahmat / xodimga shaxsiy gap / so'rovga javob — savol emas; haqiqiy so'rov bo'lsa chiqarilmaydi."""
        self.assertEqual(levels.not_question(self.q("Ishladi katta raxmat")), "rahmat")
        self.assertEqual(levels.not_question(self.q("@StargroupSaid в какое время тебе будет удобно? желательно до обеда")), "xodimga")
        self.staff_ask(31, "Фасада магазина нужно фото")  # xodim so'radi
        self.assertEqual(levels.not_question(self.q("Фасад магазина", photo_file_id="f1", reply_to_id=31)), "javob")
        # forum mavzusi ildiziga reply (so'rov emas) — javob emas, savol (28652 «Yana shuqa bolyapti»)
        for real in ("Yana shuqa bolyapti", "Безнал", "Скидка 15%", "Новый магазин"):
            self.assertEqual(levels.not_question(self.q(real, photo_file_id="p", reply_to_id=999)), "", real)
        # so'rov belgisi rahmatdan oldin
        for real in ("Рахмат, текшириб беринг", "Спасибо, проверьте ещё раз", "агент ждёт уже час, можете решить",
                     "@Said подскажите актуальные акции", "@Said акцию будете запускать?", "@Said посмотрите"):
            self.assertEqual(levels.not_question(self.q(real)), "", real)
        for real in ("Rahmat, lekin hali ham chiqmayapti", "Спасибо, а почему нет скидки?", "@StargroupSaid Namangan Sr 1 johnson",
                     "Salom aleykum Samarqand SR 4 magazin dabavit qilolmayapmiz", "@Said_Abror skidka yoqib bering", "Nma boldi"):
            self.assertEqual(levels.not_question(self.q(real)), "", real)
        # rasm-reply + qisqa matn, lekin so'rov / muammo / salom / savol so'zi bor — savol (prod 30.11 dagi xatolar)
        for real in ("Шунихам кушип беринг", "Oʻtkazib bering", "Beznal qoyomayaman", "Tekshirberilar", "Vizit yopilmayabdi",
                     "Ассалому алейкум", "@StargroupSaid нима бовоти"):
            self.assertEqual(levels.not_question(self.q(real, photo_file_id="p", reply_to_id=7)), "", real)
        self.assertEqual(levels.not_question(self.q("Кошилди рахмат", photo_file_id="p", reply_to_id=7)), "rahmat")
        Message.objects.all().delete()
        self.q("Ilovada yangi bo'lim ko'rinmayapti nima qilish kerak", "Sozlamalardan keshni tozalab qayta kiring")
        self.q("Ishladi katta raxmat", "👍")
        self.staff_ask(40, "Фото фасада магазина скиньте")
        self.q("Фасад магазина", photo_file_id="f2", reply_to_id=40)
        s = levels.summary(Message.objects.filter(kind=Message.QUESTION))
        self.assertEqual((s["l1"], s["l1_staff"], s["not_q"]), (1, 1, 2))
        self.assertEqual(s["not_q_by"], {"rahmat": 1, "javob": 1})

    def test_summary_and_report(self):
        self.q("Vizit boshlanmayapti nima qilay", stage="faq", status=Message.ANSWERED)
        self.q("Zakaz ketmayapti, nima qilish kerak", stage="template", status=Message.ANSWERED)
        self.q("Ilovada yangi bo'lim ko'rinmayapti nima qilish kerak", "Sozlamalardan keshni tozalab qayta kiring")
        self.q("UZ-00012345 ga skidka yoqib bering", "Yoqdim")
        s = levels.summary(Message.objects.filter(kind=Message.QUESTION))
        self.assertEqual((s["l1"], s["l2"], s["l1_bot"], s["l1_bot_pct"], s["l1_staff"]), (3, 1, 2, 67, 1))
        self.assertEqual(s["reasons"]["standart yo'q"], 1)
        self.assertEqual(s["items"][0]["reason"], "standart yo'q")
        yday = timezone.localtime(timezone.now(), control_report._tz()).date() - timedelta(days=1)
        start, _end = control_report.day_bounds(yday)
        Message.objects.update(created_at=start + timedelta(hours=12))
        text = control_report.build(day=yday)
        self.assertIn("bot o'zi 2/3 (67%), maqsad 90%", text)
        self.assertIn("xodimga ketgan L1: 1 — standart yo'q 1", text)
        self.assertIn('href="https://t.me/c/123/', text)


class LevelsPanelTests(ControlsBase):
    def test_stats_panel_has_levels(self):
        Settings.load()
        Message.objects.create(bot=self.bot, chat_id=-1, message_id=1, kind=Message.QUESTION, text="Vizit boshlanmayapti nima qilay",
                               stage="faq", status=Message.ANSWERED)
        Message.objects.create(bot=self.bot, chat_id=-1, message_id=2, kind=Message.QUESTION, status=Message.ESCALATED,
                               text="Ilovada yangi bo'lim ko'rinmayapti nima qilish kerak")
        self.login("viewer")
        lv = self.call("get", "support/stats/?days=7").json()["panel"]["levels"]
        self.assertEqual((lv["l1"], lv["l1_bot"], lv["l1_bot_pct"], lv["l1_staff"], lv["target"]), (2, 1, 50, 1, 90))
        self.assertEqual(lv["items"][0]["reason"], "standart yo'q")


class M3SmallTests(TestCase):
    """PM 16:45 (M3 mayda): rahmat + so'rov va @xodim + so'rov — savol emas emas."""

    def test_thanks_or_mention_with_request_stays_question(self):
        from . import levels
        from .models import Message
        for t in ("Спасибо, дайте доступ", "Рахмат, безнал очинг", "@Said parolni yangilang"):
            self.assertEqual(levels.not_question(Message(kind=Message.QUESTION, text=t)), "", t)
        self.assertEqual(levels.not_question(Message(kind=Message.QUESTION, text="Katta rahmat")), "rahmat")
