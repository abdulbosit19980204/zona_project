"""AN17 (d), PM 01.12 14:45 — 28812 «Новая чихмаяпти»: bot ishonmagan (AI qoralamasi yuborilmagan), savol toifasiz va egasiz uzatilgan;
Xusniddin aniqlashtirgan, IT SUPPORT bajargan — vazifa yo'q edi. (1) toifasiz savolga ichki xodim javobi — Done vazifa;
(2) qoralama tasdiqlangan yozuvdan bo'lsa — yozuv, toifa va egasi bog'lanadi. Va'da belgilari (14:45 maydalari)."""
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase

from support import engine
from support.models import Entry, Message, Settings, SupportTask, TgUser
from support.tests import group_msg
from support.tests_v21 import ThreadBase
from zona.models import Department, Member, TeamContact

from . import control, tasks
from .models import Task
from .tests_an9b import FixBase

TEXT = "Новая чихмаяпти"
DRAFT = ("🏪 **Yangi nuqta chiqmayapti**\n\n1. PRBC'ni to'liq yopib qayta oching (Telegram'dan) — rollar yangilanadi.\n"
         "2. «Заявки на точки» → yuqorida o'z bazangizni tanlang → «+» orqali nuqta qo'shing.\n3. «+» yoki baza chiqmasa — hudud "
         "kodingizni, F.I.Sh. va skrinshotni yozing — **IT support (Xusniddin)** to'g'rilaydi.")
KB = ("🏪 **Yangi nuqta qo'sha olmayapman**\n\nQaysi ilovada qo'shyapsiz?\n\n🅰️ **PRBC** (mini-ilova, «Заявки на точки»):\n"
      "1. PRBC'ni to'liq yopib qayta oching (Telegram'dan) — rollar yangilanadi.\n2. «Заявки на точки» → yuqorida o'z bazangizni "
      "(masalan, nonfood) tanlang → «+» orqali nuqta qo'shing.\n3. «+» yoki baza chiqmasa — dostup yoki savdo vakili biriktirilmagan: "
      "hudud kodingizni (masalan, «Samarqand SR4»), F.I.Sh. va skrinshotni yozing — **IT support (Xusniddin)** to'g'rilaydi.")


class Team:
    def team(self):
        dep = Department.objects.get_or_create(name="IT")[0]
        self.xus = Member.objects.create(name="Xusniddin", role="IT", department=dep, level="L1", telegram="ganiyevxusniddin")
        it = Member.objects.create(name="IT support (umumiy akkaunt)", role="IT", department=dep, level="L1", is_team=True)
        acc = TeamContact.objects.create(member=it, name="STAR GROUP | IT SUPPORT", telegram="IT_StarGroup", operator=self.xus)
        self.u_it = TgUser.objects.create(tg_id=8300, name="STAR GROUP | IT SUPPORT", username="IT_StarGroup", contact=acc)
        self.u_xus = TgUser.objects.create(tg_id=8301, name="Xusniddin", username="ganiyevxusniddin", member=self.xus)


class BareTaskTests(Team, FixBase):
    def setUp(self):
        super().setUp()
        self.team()
        Settings.objects.update(category_owners={"promo": self.said.pk, "client": self.pt.pk}, task_all_escalated=True)

    def reply(self, q, user, text):
        from support.runner import Handler
        h = Handler.__new__(Handler)
        h.tg, h.bot, h.history, h.executor, h.settings = self.tg, self.bot, False, None, Settings.load()
        h._answered_task(q, user, text)
        return SupportTask.objects.filter(message=q).first()

    def test_28812_clarifier_owns_done_task(self):
        q = self.question(TEXT)
        self.staff(q, "qaysi region sr nechisiz", self.u_xus, Message.CLARIFY)
        st = self.reply(q, self.u_it, "endi tekshirib koring")
        self.assertEqual((st.assignee, st.reason), ("ganiyevxusniddin", "answered:Xusniddin"))
        self.staff(q, "endi tekshirib koring", self.u_it)
        tasks.process_support_queue(self.conn, self.fake)
        control.push_status(self.conn, self.fake)
        t = Task.objects.get(support_task=st)
        self.assertEqual(t.status_category, "done")
        self.assertIn("endi tekshirib koring", self.fake.comments[-1][1])

    def test_owner_is_clarifier_or_it_operator(self):
        q = self.question("Ishlamayapti bugun hech narsa")
        self.staff(q, "qaysi bo'limda?", self.u_said, Message.CLARIFY)
        self.assertEqual(self.reply(q, self.u_it, "Endi qayta kirib ko'ring").reason, "answered:Saidabror")
        q = self.question("Yana ishlamayapti ertalabdan beri")                       # AN73: o'zi javob bergan ichki xodim — o'zi
        self.assertEqual(self.reply(q, self.u_said, "Qayta kirib ko'ring, ochildi").reason, "answered:Saidabror")
        q = self.question("Yana ochilmayapti kechqurundan beri")                     # umumiy akkaunt, aniqlashtirish yo'q — IT operatori
        self.assertEqual(self.reply(q, self.u_it, "Qayta kirib ko'ring, ochildi").reason, "answered:Xusniddin")
        q = self.question("Printer omborda ulanmadi kecha kechqurun")                 # aniqlashtirgan — tashqi jamoa
        self.staff(q, "skrinshot bormi?", self.u_eldar, Message.CLARIFY)
        self.assertEqual(self.reply(q, self.u_it, "Endi qayta kirib ko'ring").reason, "answered:Xusniddin")

    def test_ext_clarify_short_closed_test_group_do_not_open(self):
        for user, text in ((self.u_eldar, "Вы фотографируете дорогу, переснимите"), (self.u_it, "ok"), (self.u_it, "Qaysi nuqta?"),
                           (self.u_it, "rahmat"), (self.u_it, "Спасибо"), (self.u_it, "Salom"), (self.u_it, "tushundim")):
            q = self.question("savol " + text[:10])
            self.assertIsNone(self.reply(q, user, text), text)
        q = self.question("hal bo'lgan savol")
        Message.objects.filter(pk=q.pk).update(resolution=Message.YES)
        q.refresh_from_db()
        self.assertIsNone(self.reply(q, self.u_it, "Yaxshi, ishlaringizga omad"))
        q.refresh_from_db()
        self.assertEqual(q.resolution, Message.YES)                                  # qayta ochilmaydi
        self.group.is_test = True
        self.group.save()
        self.assertIsNone(self.reply(self.question("test guruh savoli"), self.u_it, "Endi qayta kirib ko'ring"))

    def test_category_or_entry_rule_is_unchanged(self):
        q = self.question("klient chiqmayapti", category="client")                   # 28781: mas'ul — Pro-target
        # AN35 (PM 02.12 17:30): ishni ichki xodim qilyapti — ijrochi o'sha xodim (umumiy akkauntda — operator), toifa egasi emas
        self.assertEqual(self.reply(q, self.u_it, "Hozir to'g'rilab qo'yaman, kuting").reason, "answered:Xusniddin")
        q = self.question("skidka chiqmayapti", category="promo")                    # 28743
        self.assertEqual(self.reply(q, self.u_said, "Пролонгация Ноября на Декабрь до 06.12.2026").reason, "answered:Saidabror")


class BareFlowTests(Team, ThreadBase):
    """Guruhdagi to'liq yo'l: savol → aniqlashtirish → agent → xodim javobi."""

    def setUp(self):
        super().setUp()
        cache.clear()
        self.team()
        self.kb = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, answer=KB, responsible=self.xus, creates_task=True,
                                       task_assignee="ganiyevxusniddin", questions=["Манда точка кошелигог чикмаяпти"],
                                       title="Yangi nuqta (magazin) qo'sha olmayapman — PRBC «Заявки на точки» yoki ProTarget «Подключения»")
        Settings.objects.update(tasks_enabled=True, task_mode="api", task_all_escalated=True, ai_enabled=True, ai_primary=True,
                                category_owners={"prbc_outlet": self.xus.pk})

    def ask(self, mid, ai, text=TEXT):
        with mock.patch.object(engine, "ai_answer", return_value=ai):
            self.h().handle(group_msg(mid, 1, text))
        return Message.objects.get(message_id=mid)

    @staticmethod
    def ai(text, conf=40, needs=True):
        return {"text": text, "confidence": conf, "needs_human": needs, "reason": "aniq emas", "meta": {}}

    def test_staff_answer_without_ask_opens_task(self):
        q = self.ask(500, None)
        self.assertEqual((q.status, q.stage, q.category, q.entry_id), (Message.ESCALATED, "", "", None))
        self.h().handle(group_msg(502, 8301, "qaysi region sr nechisiz?", "ganiyevxusniddin", reply_to=500))
        self.h().handle(group_msg(503, 1, "Samarqand 1", reply_to=502))
        self.assertFalse(SupportTask.objects.filter(message=q).exists())
        self.h().handle(group_msg(504, 8300, "endi tekshirib koring", "IT_StarGroup", reply_to=503))
        st = SupportTask.objects.get(message=q)
        self.assertEqual((st.assignee, st.reason), ("ganiyevxusniddin", "answered:Xusniddin"))
        self.h().handle(group_msg(505, 8300, "yana bir marta tekshirib koring", "IT_StarGroup", reply_to=500))
        self.assertEqual(SupportTask.objects.filter(message=q).count(), 1)

    def test_draft_from_approved_entry_links_owner_and_task(self):
        q = self.ask(520, self.ai(DRAFT))
        self.assertEqual((q.status, q.entry, q.category), (Message.ESCALATED, self.kb, "prbc_outlet"))
        st = SupportTask.objects.get(message=q)
        self.assertEqual((st.assignee, st.reason), ("ganiyevxusniddin", "entry"))
        self.kb.refresh_from_db()
        self.assertEqual(self.kb.uses, 0)                                            # yuborilmagan javob — ishlatilgan emas

    def test_draft_is_not_duplicate_of_sent_answer(self):
        q = self.ask(540, self.ai(KB, 95, False))
        self.assertEqual((q.status, q.entry), (Message.ANSWERED, self.kb))
        m = self.ask(541, self.ai(DRAFT), "Новая барибир чикмаяпти эртадан бери")
        self.assertNotEqual(m.stage, "dup")

    def test_draft_source_limits(self):
        ai = self.ai(DRAFT)
        self.assertEqual(engine.draft_source(ai, [self.kb], TEXT), self.kb)
        self.assertIsNone(engine.draft_source(ai, [self.kb], "ko'rib bering"))       # mazmunsiz — avval clarify
        self.assertIsNone(engine.draft_source(ai, [self.kb], "Skidka chiqmayapti bugun"))  # toifasi matndan ma'lum
        self.assertIsNone(engine.draft_source(self.ai("Bu savol bo'yicha aniq ma'lumot yo'q, mutaxassis tekshirib javob beradi."), [self.kb], TEXT))
        self.assertIsNone(engine.draft_source(None, [self.kb], TEXT))
        ext = Member.objects.create(name="Pro-target", role="P", department=self.xus.department, level="EXT", is_team=True)
        Entry.objects.filter(pk=self.kb.pk).update(responsible=ext)
        self.kb.refresh_from_db()
        self.assertIsNone(engine.draft_source(ai, [self.kb], TEXT))                  # tashqi jamoa — vazifa yo'qolmasin

    def test_live_card_over_draft_is_not_the_entry(self):
        d = engine.Decision("", self.kb, 0, DRAFT, True, [engine._person(self.xus)], draft=True)
        card = self.h()._with_card(d, "Karta", "1C")
        self.assertEqual((card.stage, card.entry, card.needs_human), ("prbc", None, False))

    def test_followup_answer_keeps_its_entry(self):
        with mock.patch.object(engine, "ai_answer", return_value=self.ai(KB, 95, False)):
            d = engine.followup(TEXT, "uz", "")
        self.assertEqual((d.stage, d.entry), ("ai", self.kb))


class NeutralNameTests(Team, FixBase):
    def test_cyrillic_uzbek_answer_to_russian_question(self):
        """PM 14:45: «Саидаброрга мурожаат килинг» (savol ruscha) — «ответственного сотрудника мурожаат килинг» emas."""
        self.assertEqual(engine.drop_names("Саидаброрга мурожаат килинг", "ru", "не работает"), "масъул ходимга мурожаат килинг")
        self.assertIn("ответственн", engine.drop_names("Обратитесь к Саидаброру", "ru", "не работает"))
        self.assertEqual(engine.drop_names("Saidabrorga murojaat qiling", "ru", "не работает"), "mas'ul xodimga murojaat qiling")


class PromiseWordsTests(SimpleTestCase):
    def test_promise(self):
        for t in ("tekshirib ko'ramiz", "to'g'rilab qo'yaman", "to‘g‘rilab qo‘yaman", "tekshiryapman", "текширяпман", "Tawiman keyinroq",
                  "tayyor bolishi bilan sizga yozib yuboraman", "5-10 минут", "5 minutda tayyor bo'ladi", "Подождите 5 минут", "Kuting",
                  "Skrinshot yuboring, hozir tekshiraman", "Skrinshot tashlaysiz, hozir tekshiramiz", "Сейчас исправим", "Hozir to'g'rilab qo'yaman, kuting",
                  "Ждите", "Через час будет готово", "Передал разработчикам, ждём", "Pro-targetga yubordim, javob kutyapmiz"):
            self.assertTrue(tasks.promise(t), t)

    def test_answer_is_not_promise(self):
        for t in ("Сейчас проверьте", "Сейчас проверить", "проверьте сейчас", "Hozir tekshirib ko'ring", "Hozir qo'shib qo'ydim",
                  "Kilentni oziz qoshasiz biz dostuplarni togrilab beramiz", "endi tekshirib koring", "tayyor, qayta kiring",
                  "kuting pro targetdan tasdiqlashdan otgandan keyin pro-targetda podklyuchit qilsez boladi", "Tayyor bo'ldi",
                  "Да, сейчас так получилось из-за того, что я писал вопросы только на узбекском", "Сейчас всё работает, проверьте"):
            self.assertFalse(tasks.promise(t), t)
