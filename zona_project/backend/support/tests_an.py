"""PM avto-nazorat (KOORDINATSIYA AN1–AN8, 30.11) — regressiya testlari."""
from django.test import TestCase
from django.utils import timezone

from . import systems
from .models import Message
from .tests import group_msg
from .tests_v21 import ThreadBase


class ClosedReplyNewIssueTests(ThreadBase):
    """AN1: yopilgan / eski savolga (bot javobiga) reply qilingan yangi muammo — yangi savol, jim yutilmaydi."""

    def closed(self, mid=10, hours=23):
        q = self.escalated(mid)
        Message.objects.filter(pk=q.pk).update(bot_reply_id=5000 + mid, resolution=Message.YES,
                                               resolved_at=timezone.now() - timezone.timedelta(hours=hours - 1),
                                               created_at=timezone.now() - timezone.timedelta(hours=hours))
        q.refresh_from_db()
        return q

    def test_reply_to_closed_answer_with_new_problem_is_a_new_question(self):
        q = self.closed()
        self.h().handle(group_msg(20, 1, "Надо поменять этому клиенту рассрочка причисление UZ-00064898", reply_to=q.bot_reply_id,
                                  photo=True))
        new = Message.objects.filter(kind=Message.QUESTION, message_id=20).first()
        self.assertIsNotNone(new)  # 28561: avval kind=info bo'lib yutilardi
        self.assertFalse(Message.objects.filter(kind=Message.INFO, message_id=20).exists())
        self.assertEqual(systems.detect(new.text)["category"], "payment")

    def test_thanks_to_closed_answer_is_not_a_new_question(self):
        q = self.closed(11)
        self.h().handle(group_msg(21, 1, "Ҳал қилдик, раҳмат!", reply_to=q.bot_reply_id))
        self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=21).exists())

    def test_thanks_sentence_to_closed_answer_is_not_new(self):  # 28472
        q = self.closed(15)
        self.h().handle(group_msg(25, 1, "Видимо вы отвязали у агента вышло правильно  Спасибо большое", reply_to=q.bot_reply_id))
        self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=25).exists())

    def test_answer_to_bot_ask_stays_info(self):
        q = self.escalated(12)
        Message.objects.filter(pk=q.pk).update(bot_reply_id=6012, stage="ask", status=Message.NEW,
                                               created_at=timezone.now() - timezone.timedelta(hours=2))
        self.h().handle(group_msg(22, 1, "UZ-00012345 klient, vizit ochilmayapti", reply_to=6012))
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=22, question=q).exists())
        self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=22).exists())

    def test_fresh_open_question_reply_stays_info(self):
        q = self.escalated(13)
        Message.objects.filter(pk=q.pk).update(bot_reply_id=6013)  # ochiq, yangi — odatdagidek davom
        self.h().handle(group_msg(23, 1, "yana shu xato chiqyapti, nima qilay", reply_to=6013))
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=23, question=q).exists())

    def test_payment_category_words(self):
        for t in ("Надо поменять этому клиенту рассрочка причисление", "rassrochka qilib bering klientga",
                  "клиенту нужно перечисление"):
            self.assertEqual(systems.detect(t)["category"], "payment", t)

    def test_control_report_lists_unanswered_info_after_close(self):
        from . import control_report
        q = self.closed(14, hours=5)
        Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=24, user=q.user, kind=Message.INFO,
                               question=q, text="yana chiqmayapti", status=Message.CLOSED)
        start = timezone.now() - timezone.timedelta(hours=1)
        lines = control_report._closed_reply_lines(start, timezone.now() + timezone.timedelta(minutes=1))
        self.assertTrue(lines and "javobsiz xabarlar:</b> 1" in lines[0], lines)


class ThanksAndStaffReplyTests(ThreadBase):
    """AN2 (a, b): rahmat / yopuvchi gap va xodim javobiga reply — yangi savol ham, vazifa ham emas."""

    def test_thanks_without_open_question_is_attached_not_new(self):
        q = self.escalated(30)
        Message.objects.filter(pk=q.pk).update(resolution=Message.YES, resolved_at=timezone.now())
        self.h().handle(group_msg(31, 1, "Спасибо. Следующим заказом проверим"))
        self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=31).exists())
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=31, question=q).exists())

    def test_reply_to_staff_answer_joins_the_conversation(self):
        q = self.escalated(32)
        Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=33, user=self.staff_user(),
                               kind=Message.STAFF, question=q, text="Qayta yuboring, endi ishlaydi", status=Message.CLOSED)
        self.h().handle(group_msg(34, 1, "Уже заказ пробит, накладные вышли", reply_to=33))
        self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=34).exists())
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=34, question=q).exists())

    def test_reply_to_staff_with_question_mark_is_not_swallowed(self):
        q = self.escalated(35)
        Message.objects.filter(pk=q.pk).update(resolution=Message.YES, resolved_at=timezone.now(),
                                               created_at=timezone.now() - timezone.timedelta(hours=3))
        Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=36, user=self.staff_user(),
                               kind=Message.STAFF, question=q, text="Qayta yuboring", status=Message.CLOSED)
        self.h().handle(group_msg(37, 1, "Boshqa nuqtada ham shunday, UZ-00099999 nima qilay?", reply_to=36))
        self.assertFalse(Message.objects.filter(kind=Message.INFO, message_id=37, question=q).exists())
        self.assertTrue(Message.objects.filter(kind=Message.QUESTION, message_id=37).exists())  # yangi muammo — savol

    def staff_user(self):
        from zona.models import Department, Member

        from .models import TgUser
        dep = Department.objects.first() or Department.objects.create(name="IT")
        m = Member.objects.create(name="Eldar", role="r", department=dep)
        return TgUser.objects.get_or_create(tg_id=777, defaults={"name": "Eldar", "member": m})[0]


class WaitingListTests(TestCase):
    """AN8: /support «Javob kutmoqda» — kartadagi son va ro'yxat bir xil doirada (7 kun, jonli, testsiz, «hal bo'ldi» siz)."""

    def setUp(self):
        from django.contrib.auth.models import User
        from rest_framework.test import APIClient

        from zona.crypto import encrypt

        from .models import Bot, Group
        bot = Bot.objects.create(name="S", token_enc=encrypt("1:x"))
        self.rop = Group.objects.create(bot=bot, chat_id=-1, title="ROP")
        self.test = Group.objects.create(bot=bot, chat_id=-2, title="VAZIFALAR", is_test=True)
        self.bot, self.n = bot, 0
        self.api = APIClient()
        self.api.force_authenticate(User.objects.create_superuser("adm", "a@x.uz", "x"))

    def q(self, group, status=Message.ESCALATED, resolution="", days=0):
        self.n += 1
        m = Message.objects.create(bot=self.bot, group=group, chat_id=group.chat_id, message_id=self.n, kind=Message.QUESTION,
                                   text=f"savol {self.n}", status=status, resolution=resolution)
        if days:
            Message.objects.filter(pk=m.pk).update(created_at=timezone.now() - timezone.timedelta(days=days))
        return m

    def test_card_count_equals_list(self):
        keep = [self.q(self.rop), self.q(self.rop, Message.DRAFTED), self.q(self.rop, Message.NEW, Message.ASKED)]
        self.q(self.test)  # test guruh
        self.q(self.rop, resolution=Message.YES)  # hal bo'lgan
        self.q(self.rop, days=20)  # davrdan tashqari
        self.q(self.rop, Message.ANSWERED)
        w = self.api.get("/api/support/stats/", {"days": 7}).json()["waiting"]
        self.assertEqual(sum(w.values()), 3)
        rows = self.api.get("/api/support/messages/", {"status": "escalated,drafted,new", "waiting": 1, "days": 7}).json()
        rows = rows["results"] if isinstance(rows, dict) else rows
        self.assertEqual(sorted(r["id"] for r in rows), sorted(m.pk for m in keep))
        # filtrsiz (eski) so'rov o'zgarmagan
        old = self.api.get("/api/support/messages/", {"status": "escalated,drafted,new"}).json()
        old = old["results"] if isinstance(old, dict) else old
        self.assertEqual(len(old), 6)


class PmSmallFixesTests(TestCase):
    """PM 30.11 14:15 mayda bandlar: OCR axlati nuqta nomida (28673), «Ассалому алайкум» — o'zbekcha (28069, 28046)."""

    def test_outlet_name_junk_removed(self):
        from . import engine
        self.assertEqual(engine.clean_field("| © Торговая точка Optovik Qorasuv"), "Optovik Qorasuv")
        self.assertEqual(engine.clean_field('"TEST SAVDO" MCHJ'), '"TEST SAVDO" MCHJ')
        self.assertEqual(engine.clean_field("Mubin Market"), "Mubin Market")

    def test_uzbek_cyrillic_greeting_is_uzbek_even_if_previous_questions_russian(self):
        from . import engine
        from .models import Bot, TgUser
        bot = Bot.objects.create(name="S")
        u = TgUser.objects.create(tg_id=4401, name="Agent")
        Message.objects.create(bot=bot, chat_id=-1, message_id=1, user=u, kind=Message.QUESTION,
                               text="Здравствуйте, не проходит заказ по точке, что делать?")
        for i, t in enumerate(("Ассалому алайкум", "Ассалому алейкум")):
            q = Message.objects.create(bot=bot, chat_id=-1, message_id=10 + i, user=u, kind=Message.QUESTION, text=t)
            self.assertEqual(engine.lang_for(q), "uz", t)
        q = Message.objects.create(bot=bot, chat_id=-1, message_id=3, user=u, kind=Message.QUESTION, text="Добрый день")
        self.assertEqual(engine.lang_for(q), "ru")

    def test_name_phone_note_not_learnable(self):
        from . import engine
        self.assertFalse(engine.learnable_question("Lapasova Oygul Xayrullo qizi Д4 агент  +998501075740"))
        self.assertTrue(engine.personal_note("Karimov Anvar Aliyevich +998 90 123 45 67"))
        self.assertFalse(engine.personal_note("+998901234567 raqamga sms kelmayapti"))  # muammo bor — savol
        self.assertTrue(engine.learnable_question("Klientga aksiya chiqmayapti nima qilish kerak"))

    def test_repeat_same_standard_short_then_staff(self):
        """M8: 28628 → 28652 → 28675 — bir kunda 3 marta moderatsiya matni: 2-marta qisqa holat, 3-marta mas'ulga."""
        from . import engine
        from .models import Bot, Entry, TgUser
        from .runner import repeat_complaint
        bot = Bot.objects.create(name="S")
        u = TgUser.objects.create(tg_id=4402, name="Agent")
        e = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, title="Moderatsiya", answer="Moderatsiyada")
        full = "Nuqta moderatsiyaga yuborildi — bu odatiy holat." + chr(10) + "Muddat: 5-10 daqiqa."

        def ask(mid, text, user=u):
            return Message.objects.create(bot=bot, chat_id=-1, message_id=mid, user=user, kind=Message.QUESTION, text=text)

        def dec():
            return engine.Decision("image", e, 95, full, False, [])
        first = ask(1, "Yana shuqa bolib qolyaptiku")
        self.assertEqual(repeat_complaint(first, dec()).text, full)  # birinchi marta — to'liq
        Message.objects.filter(pk=first.pk).update(entry=e, stage="image", status=Message.ANSWERED, answered_by="bot")
        second = ask(2, "Yana shuqa bolyapti")
        d = repeat_complaint(second, dec())
        self.assertFalse(d.needs_human)
        self.assertIn("yuqoridagi holatning o'zi", d.text)
        self.assertIn("Nuqta moderatsiyaga yuborildi", d.text)
        self.assertNotIn("Muddat", d.text)
        self.assertEqual(engine.vary(d, "uz", type("S", (), {"answer_variety": True})()), d.text)
        Message.objects.filter(pk=second.pk).update(entry=e, stage="image", status=Message.ANSWERED, answered_by="bot")
        third = ask(3, "Nimaga shuqa kop bolyapti")
        d = repeat_complaint(third, dec())
        self.assertTrue(d.needs_human)
        self.assertIn("2 marta", d.note)
        other = TgUser.objects.create(tg_id=4403, name="Boshqa")
        self.assertEqual(repeat_complaint(ask(4, "Yana chiqdi", other), dec()).text, full)  # boshqa odam — to'liq


class M9Tests(ThreadBase):
    """M9: «тадбиркорлиги ўзгарибди» — Saidabror toifasi (payment); kutayotgan agentning «Ответьте … до сих пор» — eslatma."""

    def setUp(self):
        super().setUp()
        from django.core.cache import cache
        cache.clear()

    def test_tadbirkor_is_payment(self):
        t = "Ассалому алайкум, менда 1 трт тадбиркорлиги узгарибди шуни узгартириб берилар илтимос"
        self.assertEqual(systems.detect(t)["category"], "payment")

    def test_waiting_agent_nudge_reminds_staff_once(self):
        q = self.escalated(30)
        n = len(self.tg.sent)
        h = self.h()
        h.handle(group_msg(31, 1, "Ответьте пожалуйста я тут стою до сих пор"))
        self.assertEqual(len(self.tg.sent), n + 1)
        self.assertIn("javob kutyapti", self.tg.sent[-1][1] if isinstance(self.tg.sent[-1], tuple) else str(self.tg.sent[-1]))
        h.handle(group_msg(32, 1, "Ответьте пожалуйста"))
        self.assertEqual(len(self.tg.sent), n + 1)  # 30 daqiqada bir marta
        self.assertEqual(Message.objects.filter(kind=Message.QUESTION).count(), 1)
        Message.objects.filter(pk=q.pk).update(resolution=Message.YES)


class PM1645Tests(ThreadBase):
    """PM 30.11 16:45 qaytarishlari: AN1 (xodim aniqlashtirishiga javob), AN2 (a) rahmat + so'rov, AN2 (b) xodim javobiga reply."""

    staff_user = ThanksAndStaffReplyTests.staff_user

    def clarify(self, q, mid, text="Qaysi biri ?"):
        return Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=mid, user=self.staff_user(),
                                      kind=Message.CLARIFY, question=q, text=text, status=Message.CLOSED)

    def old(self, q, closed=False):
        upd = {"created_at": timezone.now() - timezone.timedelta(hours=3)}
        if closed:
            upd.update(resolution=Message.YES, resolved_at=timezone.now() - timezone.timedelta(hours=2))
        Message.objects.filter(pk=q.pk).update(**upd)

    def test_answers_to_staff_clarify_stay_info(self):
        """28252 «Qaysi biri ?» → kod, 28410 «Qaysi agentsz ?» → «Sr navoi 2», 28434 «TT kodini bering» → rasm,
        28731 «2marta tekshirib qayta kiritim barbir ham bolmadi» (savol ochiq) — qo'shimcha, yangi savol emas."""
        cases = [("UZ-00048318", False, False), ("Sr navoi 2", False, True), ("", True, True),
                 ("2marta yekshirib qayta kiritim barbir ham bolmadi", False, False), ("минуту", False, True)]
        for i, (text, photo, closed) in enumerate(cases):
            q = self.escalated(100 + i * 10, uid=50 + i)
            self.old(q, closed=closed)
            self.clarify(q, 101 + i * 10)
            self.h().handle(group_msg(102 + i * 10, 50 + i, text, reply_to=101 + i * 10, photo=photo))
            self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=102 + i * 10, question=q).exists(), text)
            self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=102 + i * 10).exists(), text)

    def test_new_problem_to_closed_clarify_and_other_agent_is_new_question(self):
        q = self.escalated(200, uid=60)
        self.old(q, closed=True)
        self.clarify(q, 201, "Inn ni tekshirib qayta kiriting")
        self.h().handle(group_msg(202, 60, "Теперь скидка не применяется у другого клиента", reply_to=201))
        self.assertTrue(Message.objects.filter(kind=Message.QUESTION, message_id=202).exists())
        # 28467: boshqa agentning savolidagi xodim aniqlashtirishiga reply — o'z savoli
        q2 = self.escalated(210, uid=61)
        self.clarify(q2, 211, "оба кода в подключениях, не перепутайте)")
        self.h().handle(group_msg(212, 62, "Здравствуйте А у Sr 3 выходит адрес шейх как это изменить?", reply_to=211))
        self.assertTrue(Message.objects.filter(kind=Message.QUESTION, message_id=212).exists())

    def test_reply_to_staff_answer_with_problem_reopens_or_new(self):
        """AN2 (b): «Нет все равно локация…», «Точка коринмади», «Нету. Не добавился», «Чикмаяпти» — ochiq savol qayta ochiladi
        (jim qo'shimcha emas); yopilgan savolda yangi muammo — yangi savol; «Уже заказ пробит… проверю» — qo'shimcha."""
        for i, text in enumerate(["Нет все равно локация отправляет на другой район", "Точка коринмади", "Нету. Не добавился",
                                  "Чикмаяпти", "не выходит", "iwlamadi", "не поменялось"]):
            q = self.escalated(300 + i * 10, uid=70 + i)
            Message.objects.filter(pk=q.pk).update(status=Message.ANSWERED, answered_by="staff")
            Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=301 + i * 10, user=self.staff_user(),
                                   kind=Message.STAFF, question=q, text="Qayta ulang, endi chiqadi", status=Message.CLOSED)
            self.h().handle(group_msg(302 + i * 10, 70 + i, text, reply_to=301 + i * 10))
            q.refresh_from_db()
            self.assertEqual(q.status, Message.ESCALATED, text)  # qayta ochildi (REOPEN)
        q = self.escalated(400, uid=90)
        self.old(q, closed=True)
        Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=401, user=self.staff_user(),
                               kind=Message.STAFF, question=q, text="Добрый день! Исправил, пробейте заказ заново", status=Message.CLOSED)
        self.h().handle(group_msg(402, 90, "Уже заказ пробит накладные вышли. В следующий раз проверю.", reply_to=401))
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=402, question=q).exists())  # 28642
        self.h().handle(group_msg(403, 90, "Теперь скидка не применяется у другого клиента", reply_to=401))
        self.assertTrue(Message.objects.filter(kind=Message.QUESTION, message_id=403).exists())  # yopilgan — yangi muammo

    def test_thanks_with_request_or_problem_is_not_yes(self):
        from . import resolution
        for t in ("Рахмат, текшириб беринг", "Спасибо, проверьте ещё раз", "Rahmat endi login ishlamay qoldi",
                  "Вчера работает сегодня нет визита", "Nma boldi", "Программа медленно работает",
                  "Можете подтвердить точку Спасибо"):
            self.assertNotEqual(resolution.feedback_kind(t), "yes", t)
        for t in ("Рахмат", "Спасибо, всё работает", "Ishladi rahmat", "Ҳал қилдик, раҳмат!"):
            self.assertEqual(resolution.feedback_kind(t), "yes", t)


class AN15Tests(TestCase):
    """AN15: bazada yo'q xatoga AI ijrochi / tizim to'qimasin (28727) — aniqlovchi savol va mas'ulga."""

    def test_ungrounded_owner_claim_is_not_sent(self):
        from unittest import mock

        from zona.models import Department, Member

        from . import engine
        dep = Department.objects.create(name="IT")
        Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1", telegram="StargroupSaid")
        fake = {"text": "Bu xato odatda 1C dagi ma'lumotlar bilan bog'liq va Saidabror tomonidan hal qilinadi.",
                "confidence": 90, "needs_human": False, "reason": "", "meta": {}}
        from .models import Settings
        Settings.objects.update(ai_enabled=True, ai_primary=True)
        with mock.patch.object(engine, "ai_answer", return_value=fake):
            d = engine.decide("Введённые данные некорректны", "ru", text="Введённые данные некорректны")
        self.assertTrue(d.needs_human)
        self.assertIn("AN15", d.note)
        self.assertTrue(engine.ungrounded_owner("Обратитесь в Pro-target, они проверят", "Ошибка при входе"))
        self.assertFalse(engine.ungrounded_owner("Перезапустите приложение и повторите попытку", "Ошибка при входе"))
        self.assertFalse(engine.ungrounded_owner("Saidabror tekshiradi", "aksiya chiqmayapti"))  # toifa bor (promo)


class PM2002Tests(ThreadBase):
    """PM 30.11 20:02: AN2 (a) — rahmat + ot / o'tgan zamon — «hal bo'ldi»; buyruq fe'li / muammo — yo'q. 28472 — boshqa agentning
    minnatdorchiligi qo'shimcha. M9 — yalang'och «ЯТТ / YaTT» (nuqta nomi) payment emas, faqat o'zgarish so'zi bilan."""

    staff_user = ThanksAndStaffReplyTests.staff_user

    def test_thanks_with_nouns_and_past_tense_are_yes(self):
        from . import resolution
        for t in ("Rahmat parol keldi", "Спасибо, доступ открыли", "Рахмат безнал очилди", "Безнал чиқди рахмат", "Доступ есть, спасибо",
                  "Спасибо, пароль получила", "Спасибо что открыли точку", "Маршрут очилди рахмат", "Rahmat ochib berdilar",
                  "Rahmat parolni oldim", "Aksiya qushildi raxmat", "Все решилось спасибо", "Спасибо. Следующим заказом проверим"):
            self.assertEqual(resolution.feedback_kind(t), "yes", t)
        for t in ("Рахмат, текшириб беринг", "Спасибо, проверьте ещё раз", "Rahmat endi login ishlamay qoldi",
                  "Вчера работает сегодня нет визита", "Nma boldi", "Программа медленно работает", "Можете подтвердить точку Спасибо",
                  "Рахмат, безнал очинг", "Спасибо, дайте доступ"):
            self.assertNotEqual(resolution.feedback_kind(t), "yes", t)

    def test_other_agent_thanks_to_clarify_is_info(self):
        q = self.escalated(500, uid=80)
        Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=501, user=self.staff_user(),
                               kind=Message.CLARIFY, question=q, text="оба кода в подключениях, не перепутайте)", status=Message.CLOSED)
        self.h().handle(group_msg(502, 81, "Видимо вы отвязали у агента вышло правильно  Спасибо большое", reply_to=501))
        self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=502).exists())
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=502, question=q).exists())

    def test_yatt_only_with_change_word(self):
        for t in ("Ассалому алайкум, менда 1 трт тадбиркорлиги узгарибди шуни узгартириб берилар илтимос", "Клиент сменил ЯТТ на МЧЖ",
                  "YaTT'dan MCHJ'ga o'tdi"):
            self.assertEqual(systems.detect(t)["category"], "payment", t)
        self.assertNotEqual(systems.detect("откройте магазин пожалуйста Ятт Мамараимов")["category"], "payment")
        self.assertEqual(systems.detect("YATT skitka bermayapdi skidka")["category"], "promo")
        self.assertNotEqual(systems.detect("", "Визиты ЯТТ Каримов ЯТТ Алиев ЯТТ Тошматов")["category"], "payment")  # 25012 OCR
        from . import engine
        self.assertNotEqual(engine.other_intent("YaTT Karimov tochkasini qo'shdim, vizitda chiqmayapti"), "payment")


class PM2002NextTests(ThreadBase):
    """PM 20:02: AN2 (b) qolgani — yopilgan savolda REOPEN → «hal bo'lmadi»; «Надо поменять …» + rasm xodim javobiga — yangi savol;
    «Хозир текшираман» — qo'shimcha. M8 — boshqa nuqta (OCR nomi) va shikoyatsiz — oddiy standart."""

    staff_user = ThanksAndStaffReplyTests.staff_user

    def closed_with(self, mid, uid, kind=Message.STAFF):
        q = self.escalated(mid, uid=uid)
        Message.objects.filter(pk=q.pk).update(status=Message.ANSWERED, answered_by="staff", resolution=Message.YES,
                                               resolved_at=timezone.now() - timezone.timedelta(minutes=50),
                                               created_at=timezone.now() - timezone.timedelta(hours=1))
        Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=mid + 1, user=self.staff_user(),
                               kind=kind, question=q, text="Qayta ulang", status=Message.CLOSED)
        return q

    def test_reopen_closed_sets_not_solved(self):
        q = self.closed_with(600, 91)
        self.h().handle(group_msg(602, 91, "Чикмаяпти", reply_to=601))
        q.refresh_from_db()
        self.assertEqual((q.status, q.resolution), (Message.ESCALATED, Message.NO))

    def test_change_request_with_photo_and_self_check(self):
        for i, kind in enumerate((Message.STAFF, Message.CLARIFY)):
            self.closed_with(700 + i * 10, 92 + i, kind=kind)
            self.h().handle(group_msg(702 + i * 10, 92 + i, "Надо поменять этому клиенту рассрочка причисление",
                                      reply_to=701 + i * 10, photo=True))
            self.assertTrue(Message.objects.filter(kind=Message.QUESTION, message_id=702 + i * 10).exists(), kind)
        q = self.closed_with(800, 95)
        self.h().handle(group_msg(802, 95, "Хозир текшираман", reply_to=801))
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=802, question=q).exists())

    def test_m8_other_outlet_not_repeat(self):
        from . import engine
        from .models import Bot, Entry, TgUser
        from .runner import repeat_complaint
        bot = Bot.objects.create(name="S2")
        u = TgUser.objects.create(tg_id=4602, name="Agent")
        e = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, title="Moderatsiya", answer="Kuting",
                                 extract=[r"Торговая точка\s+(?P<nom>[^\n]{3,60})\n"])
        full = "Nuqta moderatsiyaga yuborildi."

        def ask(mid, text, ocr, answered=False):
            m = Message.objects.create(bot=bot, chat_id=-9, message_id=mid, user=u, kind=Message.QUESTION, text=text, ocr_text=ocr)
            if answered:
                Message.objects.filter(pk=m.pk).update(entry=e, stage="image", status=Message.ANSWERED, answered_by="bot")
            return m
        ask(1, "", "Торговая точка Mubin Market\nотправлена на модерацию", answered=True)
        d = repeat_complaint(ask(2, "", "Торговая точка ILHOM MARKET\nотправлена на модерацию"),
                             engine.Decision("image", e, 95, full, False, []))
        self.assertEqual((d.text, d.needs_human), (full, False))  # boshqa nuqta — oddiy standart, «та же ситуация» yo'q
        d = repeat_complaint(ask(3, "", "Торговая точка Mubin Market\nотправлена на модерацию"),
                             engine.Decision("image", e, 95, full, False, []))
        self.assertIn("yuqoridagi holatning o'zi", d.text)  # xuddi shu nuqta — qisqa holat


class PM2300Tests(ThreadBase):
    """PM 30.11 23:00: AN2 (a) umumiy buyruq, AN2 (b) CLARIFY ga qisqa shikoyat, AN15 qolgani."""

    staff_user = ThanksAndStaffReplyTests.staff_user
    closed_with = PM2002NextTests.closed_with

    def test_thanks_with_any_request_is_not_yes(self):
        from . import resolution
        for t in ("Спасибо, добавьте ещё одну точку", "Спасибо, удалите", "Спасибо, скиньте пароль",
                  "Спасибо, подтвердите вторую точку", "Спасибо, перенесите", "Спасибо, когда привезут", "Спасибо, как добавить",
                  "Рахмат, буни ҳам қўшиб қўйинг", "Rahmat, parol yuboring", "Rahmat, yana bitta nuqtani tasdiqlang",
                  "Rahmat, lokatsiyani o'zgartiring", "Rahmat, qanday qo'shaman", "Рахмат, скидка қачон чиқади"):
            self.assertNotEqual(resolution.feedback_kind(t), "yes", t)
        for t in ("Rahmat parol keldi", "Спасибо, доступ открыли", "Рахмат безнал очилди", "Безнал чиқди рахмат", "Доступ есть, спасибо",
                  "Спасибо, пароль получила", "Спасибо что открыли точку", "Маршрут очилди рахмат", "Rahmat ochib berdilar",
                  "Rahmat parolni oldim", "Aksiya qushildi raxmat", "Все решилось спасибо", "Спасибо. Следующим заказом проверим",
                  "Rahmat, sog' bo'ling", "Рахмат, соғ бўлинг", "Raxmat baraka toping", "Ming rahmat", "Минг рахмат",
                  "Спасибо, извините за беспокойство", "Спасибо, в визите появилось", "Rahmat charchamang", "Rahmat omon bo'ling",
                  "Zo'r qilding rahmat", "Спасибо, как всегда быстро", "Aksiyaning o'zi chiqdi rahmat", "Спасибо, заработало когда перезашёл"):
            self.assertEqual(resolution.feedback_kind(t), "yes", t)

    def test_short_complaint_to_clarify_reopens_closed(self):
        for i, text in enumerate(("Чикмаяпти", "не выходит", "iwlamadi", "не поменялось")):
            q = self.closed_with(1000 + i * 10, 300 + i, kind=Message.CLARIFY)
            self.h().handle(group_msg(1002 + i * 10, 300 + i, text, reply_to=1001 + i * 10))
            q.refresh_from_db()
            self.assertEqual((q.status, q.resolution), (Message.ESCALATED, Message.NO), text)
            self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=1002 + i * 10).exists(), text)

    def team(self):
        from zona.models import Department, Member, TeamContact

        from .models import Settings
        dep = Department.objects.create(name="IT")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1", telegram="StargroupSaid")
        self.xus = Member.objects.create(name="Xusniddin", role="IT", department=dep, level="L1", telegram="ganiyevxusniddin")
        pt = Member.objects.create(name="Pro-target", role="ProTarget", department=dep, level="EXT", is_team=True)
        it = Member.objects.create(name="IT support (umumiy akkaunt)", role="IT", department=dep, level="L1", is_team=True)
        TeamContact.objects.create(member=pt, name="Guzel Taipova", telegram="Guzel_Taipova")
        TeamContact.objects.create(member=it, name="STAR GROUP | IT SUPPORT", telegram="IT_StarGroup", operator=self.xus)
        Settings.objects.update(ai_enabled=True, ai_primary=True, task_all_escalated=True, tasks_enabled=True,
                                category_owners={"promo": self.said.pk, "client": pt.pk})

    def ai(self, text):
        return {"text": text, "confidence": 90, "needs_human": False, "reason": "", "meta": {}}

    def test_names_mentions_and_system_cause(self):
        from . import engine
        self.team()
        for t in ("Guzel Taipova tekshiradi", "Гузель проверит", "@StargroupSaid ga yozing", "Saidabror yoki Xusniddin ko'radi",
                  "Bu xato 1C tizimidagi ma'lumotlar bilan bog'liq", "Ошибка связана с данными в 1С",
                  "mas'ullar (Pro-target jamoasi yoki Saidabror) muammoni tekshirib berishadi"):
            self.assertTrue(engine.ungrounded_owner(t, "Введённые данные некорректны"), t)
        for t in ("Ilovani qayta ishga tushiring va ma'lumotlarni tekshirib kiriting", "В ProTarget нажмите «Синхронизировать»",
                  "Star Group ilovasida qayta urinib ko'ring"):
            self.assertFalse(engine.ungrounded_owner(t, "Введённые данные некорректны"), t)

    def test_followup_is_guarded(self):
        """28731 «2marta tekshirib qayta kiritim barbir ham bolmadi» — davom xabarida ham AI ijrochi to'qimaydi."""
        from unittest import mock

        from . import engine
        self.team()
        raw = "2marta yekshirib qayta kiritim barbir ham bolmadi"
        with mock.patch.object(engine, "ai_answer", return_value=self.ai(
                "Ma'lumotlarni yuborsangiz, mas'ullar (Pro-target jamoasi yoki Saidabror) muammoni tekshirib berishadi.")):
            d = engine.followup(raw, "uz", "Mijoz: Введённые данные некорректны")
            self.assertEqual((d.needs_human, d.text, d.note), (True, "", engine.UNGROUNDED_NOTE))
            self.assertEqual(d.responsible[0]["name"], "Xusniddin")  # birinchi liniya
            known = engine.followup(raw, "uz", "", ocr="Торговая точка отправлена на модерацию")  # toifa aniq (client) — to'silmaydi
            self.assertEqual(known.stage, "ai")

    def test_text_question_gets_clarify_then_owner_and_task(self):
        from unittest import mock

        from . import clarify, engine, tasks
        self.team()
        q = self.escalated(1200, uid=400)
        Message.objects.filter(pk=q.pk).update(text="Введённые данные некорректны", status=Message.NEW, entry=None, stage="",
                                               next_ask_at=None)
        q.refresh_from_db()
        with mock.patch.object(engine, "ai_answer", return_value=self.ai("Bu xato odatda 1C bilan bog'liq, Saidabror hal qiladi.")):
            d = engine.decide(q.text, "ru", text=q.text)
        self.assertEqual((d.needs_human, d.note), (True, engine.UNGROUNDED_NOTE))
        self.assertTrue(clarify.needed(q, d))                       # 1) aniqlovchi savol
        q.stage, q.next_ask_at = "ask", timezone.now()
        self.assertFalse(clarify.needed(q, d))                      # bir marta
        q.stage, q.status = "", Message.ESCALATED
        self.assertEqual(d.responsible[0]["telegram"], ["ganiyevxusniddin"])  # 2) mas'ul
        self.assertEqual(tasks.decide_task(q, d)[:2], (True, "ganiyevxusniddin"))  # 3) vazifa

    def test_cyrillic_promo_is_promo(self):
        from . import engine
        self.team()
        t = "Добрый день промо на подарочные милка не срабатывает"
        self.assertEqual(systems.detect(t)["category"], "promo")  # 28648
        self.assertFalse(engine.ungrounded_owner("Saidabror проверит лимит", t))
        self.assertNotEqual(systems.detect("", "Каталог Промо Корзина Заказ")["category"], "promo")  # skrinshotdagi bo'lim nomi


class PM0941Tests(ThreadBase):
    """PM 01.12 09:41: AN2 (a) yopilgan savolda xodimga reply; AN15 ism toifa egasiga zid, bot javobiga reply qilingan shikoyat."""

    staff_user = ThanksAndStaffReplyTests.staff_user
    closed_with = PM2002NextTests.closed_with
    team, ai = PM2300Tests.team, PM2300Tests.ai

    ASKS = ("Спасибо, добавьте ещё одну точку", "Спасибо, удалите", "Спасибо, скиньте пароль", "Спасибо, подтвердите вторую точку",
            "Спасибо, перенесите", "Спасибо, когда привезут", "Спасибо, как добавить", "Рахмат, буни ҳам қўшиб қўйинг",
            "Rahmat, parol yuboring", "Rahmat, yana bitta nuqtani tasdiqlang", "Rahmat, lokatsiyani o'zgartiring",
            "Rahmat, qanday qo'shaman", "Рахмат, скидка қачон чиқади")

    def test_request_reply_to_staff_on_closed_question_is_not_swallowed(self):
        n = 2000
        for kind in (Message.STAFF, Message.CLARIFY):
            for text in self.ASKS:
                n += 10
                q = self.closed_with(n, 5000 + n, kind=kind)
                self.h().handle(group_msg(n + 2, 5000 + n, text, reply_to=n + 1))
                q.refresh_from_db()
                fresh = Message.objects.filter(kind=Message.QUESTION, message_id=n + 2).exists()
                self.assertTrue(fresh or (q.status, q.resolution) == (Message.ESCALATED, Message.NO), (kind, text, q.status, q.resolution))

    def test_thanks_reply_to_staff_keeps_closed(self):
        n = 4000
        for kind in (Message.STAFF, Message.CLARIFY):
            for text in ("Рахмат", "Спасибо, доступ открыли", "Rahmat parol keldi", "Rahmat, sog' bo'ling", "Хозир текшираман",
                         "Спасибо, поняла как добавить", "Спасибо, получилось как вы сказали", "Спасибо, Samsung заработал"):
                n += 10
                q = self.closed_with(n, 5000 + n, kind=kind)
                self.h().handle(group_msg(n + 2, 5000 + n, text, reply_to=n + 1))
                q.refresh_from_db()
                self.assertEqual(q.resolution, Message.YES, (kind, text))
                self.assertFalse(Message.objects.filter(kind=Message.QUESTION, message_id=n + 2).exists(), (kind, text))

    def test_polite_request_is_not_yes(self):
        from . import resolution
        for t in ("Rahmat, yana qo'shib bersangiz", "Рахмат, паролни юборсангиз"):
            self.assertNotEqual(resolution.feedback_kind(t), "yes", t)
        for t in ("Спасибо, поняла как добавить", "Спасибо, получилось как вы сказали", "Rahmat Samsung ishladi"):
            self.assertEqual(resolution.feedback_kind(t), "yes", t)

    def test_ai_name_against_category_owner_is_neutral(self):
        from unittest import mock

        from . import engine
        from .models import Entry
        self.team()
        q = "Yangi klient ProTarget'da chiqmayapti"
        self.assertEqual(systems.detect(q)["category"], "client")  # egasi — Pro-target
        txt = "Nuqta kodini yozing. Bu masalani **Saidabror** hal qiladi, @StargroupSaid ga ham yozing yoki Xusniddinga murojaat qiling."
        with mock.patch.object(engine, "ai_answer", return_value=self.ai(txt)):
            d = engine.decide(q, "uz", text=q)
        self.assertEqual(d.stage, "ai")
        for w in ("Saidabror", "StargroupSaid", "Xusniddin"):
            self.assertNotIn(w, d.text)
        self.assertIn("**mas'ul xodim** hal qiladi", d.text)
        self.assertIn("mas'ul xodimga murojaat", d.text)
        self.assertIn("mas'ul xodimga ham yozing", d.text)  # «@StargroupSaid ga»
        self.assertEqual(d.responsible[0]["name"], "Pro-target")      # ish toifa egasida — Saidabror'ga vazifa ochilmaydi
        ru = engine.drop_names("Этот вопрос решает **Guzel Taipova**. Напишите IT-специалисту (Хусниддин) и Саидаброру.", "ru", "скидка не выходит")
        self.assertEqual(ru, "Этот вопрос решает **ответственный сотрудник**. Напишите IT-специалисту и Саидаброру.")  # promo — Saidabror egasi
        for src, want in (
                ("Пожалуйста, обратитесь к **Xusniddin**, описав ситуацию", "Пожалуйста, обратитесь к **ответственному сотруднику**, описав ситуацию"),
                ("определить причину через Xusniddin или команду Pro-target", "определить причину через ответственного сотрудника или команду Pro-target"),
                ("Передаёт Разработчикам. Ответственный: **Xusniddin**", "Передаёт Разработчикам.")):
            self.assertEqual(engine.drop_names(src, "ru", "скидка не выходит"), want)
        # ism AI ko'rgan, javobga mos yozuvda bor — qoladi (28657: yangi agent — Xusniddin)
        e = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Yangi agent",
                                 answer="Yangi agent uchun ismi, filiali va telefon raqamini yozing — Xusniddin dostup ochadi.")
        ok = "Yangi agent uchun ismi va filiali, telefon raqamini yozing, Xusniddin dostup ochadi va klient chiqadi."
        self.assertEqual(engine.drop_names(ok, "uz", q, "", [e]), ok)
        self.assertNotIn("Xusniddin", engine.drop_names(ok, "uz", q, "", []))

    def test_new_agent_access_is_login(self):
        """28657 / 24250: yangi agentga ruxsat — login (Xusniddin), «подключать точки» bo'lsa ham; oddiy savol o'zgarmaydi."""
        self.assertEqual(systems.detect("Здравствуйте. Д4 новый агент +998 50 107 57 40 ее номер она не может подключать точки")["category"], "login")
        self.assertEqual(systems.detect("Assalomu alaykum man yangi agentiman do'kon qo'shish uchun registratsiya qilib bering")["category"], "login")
        self.assertEqual(systems.detect("Новый агент не видит точку")["category"], "client")

    def test_complaint_reply_to_bot_answer_is_reanswered(self):
        from unittest import mock
        q = self.escalated(6000, uid=900)
        Message.objects.filter(pk=q.pk).update(status=Message.ANSWERED, answered_by="bot", stage="ai", answer_text="INN ni tekshiring",
                                               answered_at=timezone.now(), bot_reply_id=6001, resolution="", next_ask_at=None)
        h = self.h()
        with mock.patch.object(type(h), "_reanswer") as re_:
            h.handle(group_msg(6002, 900, "2marta yekshirib qayta kiritim barbir ham bolmadi", reply_to=6001))
        self.assertEqual(re_.call_count, 1)
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=6002, question=q).exists())
        with mock.patch.object(type(h), "_reanswer") as re_:
            h.handle(group_msg(6003, 900, "Sr navoi 2", reply_to=6001))  # ma'lumot — avvalgidek qo'shimcha
        self.assertEqual(re_.call_count, 0)
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=6003, question=q).exists())


class PM1152Tests(ThreadBase):
    """PM 01.12 11:52: AN15 mayda — nuqta nomi xodim ismi bilan bir xil, kelishik; 3636 — rasmli shikoyat bot javobiga reply."""

    team, ai = PM2300Tests.team, PM2300Tests.ai

    def test_outlet_named_like_staff_is_kept(self):
        from . import engine
        self.team()
        q = "Yangi klient ProTarget'da chiqmayapti"
        for t in ("Saidabror market nuqtasi moderatsiyada, kuting", "ЯТТ Xusniddin Savdo hali tasdiqlanmagan", "«Saidabror» nuqtasi yo'q"):
            self.assertEqual(engine.drop_names(t, "uz", q), t)
        kept = "Saidabror nuqtasi moderatsiyada"
        self.assertEqual(engine.drop_names(kept, "uz", "Saidabror degan klient chiqmayapti"), kept)          # ism savolda — nuqta
        self.assertEqual(engine.drop_names(kept, "uz", q, "Торговая точка SAIDABROR отправлена"), kept)      # ism OCR'da
        for asked in ("Saidabror aka klient chiqmayapti", "@StargroupSaid klient chiqmayapti"):              # murojaat — nuqta emas
            self.assertNotIn("Saidabror", engine.drop_names("Saidabror tekshiradi", "uz", asked), asked)

    def test_russian_cases_and_aka(self):
        from . import engine
        self.team()
        for src, want in (
                ("обратитесь к Xusniddin или Guzel Taipova", "обратитесь к ответственному сотруднику"),
                ("Мы передадим информацию **Xusniddin**.", "Мы передадим информацию **ответственному сотруднику**.")):
            self.assertEqual(engine.drop_names(src, "ru", "скидка не выходит"), want)
        self.assertEqual(engine.drop_names("Xusniddin aka tekshiradi", "uz", "skidka chiqmayapti"), "mas'ul xodim tekshiradi")

    def test_photo_complaint_reply_to_bot_is_new_question(self):
        q = self.escalated(7000, uid=950)
        Message.objects.filter(pk=q.pk).update(status=Message.ANSWERED, answered_by="bot", stage="ai", category="promo", bot_reply_id=7001,
                                               answered_at=timezone.now(), resolution="", next_ask_at=None)
        self.h().handle(group_msg(7002, 950, "При оформлении заказа в т.т. не выходит скидка на шампуни", reply_to=7001, photo=True))
        self.assertTrue(Message.objects.filter(kind=Message.QUESTION, message_id=7002).exists())  # 3636
        self.h().handle(group_msg(7003, 950, "", reply_to=7001, photo=True))
        self.assertTrue(Message.objects.filter(kind=Message.INFO, message_id=7003).exists())      # izohsiz rasm — qo'shimcha
