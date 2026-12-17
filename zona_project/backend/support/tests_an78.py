"""PM 15.12 17:00 — AN78 (mas'ulsiz uzatilgan savol 30 ish daqiqasidan keyin) va AN67 (d) (yopilgan vazifadan keyingi qayta murojaat).

AN78: 30518 «Valixodjayev avaz adilovich - shu klent programmada yöq böpqibti» — `escalated`, toifasiz, handler'siz, javobsiz 5 soat turdi.
Endi: toifa qayta aniqlanadi; ichki egasi — vazifa; tashqi (EXT) — vazifa yo'q, guruhda @ bilan eslatma + admin kartasi; egasi yo'q —
navbatchiga (birinchi liniya) `orphan:` vazifa. Bir marta.
AN67 (d): 30457 → TASK-3924 bajarildi → 30649 (shu muallif, «К4 Фаргона Офис точкам …») ga bot faq 74 bergan edi. Endi: ko'rsatma yo'q,
savol TASK-3924 ga takror (qayta ochiladi); vazifa bajarilganda muallifning keyingi javobsiz savoli (30464) ham tasdiqqa olinadi."""
from datetime import datetime, timedelta, timezone as dt_tz
from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from prbc.control import _dup_again
from prbc.models import Connection, Task as PrbcTask
from prbc.tasks import _close_support
from zona.models import Member, TeamContact

from . import runner, tasks
from .models import Bot, Group, Message, Settings, SupportTask, TgUser
from .tests import group_msg
from .tests_v6 import FlowBase

NOW = datetime(2026, 12, 16, 7, 0, tzinfo=dt_tz.utc)  # chorshanba 12:00 Toshkent — ish vaqti
T30518 = "Valixodjayev avaz adilovich - shu klent programmada yöq böpqibti"


class OrphanTests(TestCase):
    def setUp(self):
        cache.clear()
        self.bot = Bot.objects.create(name="S", admin_chat_id=-999)
        self.group = Group.objects.create(bot=self.bot, chat_id=-100, title="BIC-SILVER-СХЗ ROP")
        self.xus = Member.objects.create(name="Xusniddin", role="Operator", level="L1", telegram="xusniddin_it")
        team = Member.objects.create(name="IT support", role="Jamoa", level="L1", is_team=True)
        TeamContact.objects.create(member=team, name="IT support", telegram="IT_StarGroup", operator=self.xus)
        s = Settings.load()
        s.tasks_enabled, s.task_mode = True, "api"
        s.category_owners = {}
        s.save()
        self.user = TgUser.objects.create(tg_id=259, name="Agent")
        self.tg = mock.Mock()

    def q(self, text=T30518, minutes=45, **kw):
        m = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=kw.pop("mid", 1), kind=Message.QUESTION,
                                   status=Message.ESCALATED, user=self.user, text=text, **kw)
        Message.objects.filter(pk=m.pk).update(created_at=NOW - timedelta(minutes=minutes))
        m.refresh_from_db()
        return m

    def test_no_owner_goes_to_duty(self):
        """Qabul mezoni: 30518 — `orphan:Xusniddin` vazifa (toifa qayta aniqlanadi), EXT vazifa 0."""
        q = self.q()
        out = tasks.orphans_due(self.tg, NOW)
        self.assertEqual(len(out), 1)
        st = SupportTask.objects.get(message=q)
        self.assertTrue(st.reason.startswith("orphan"), st.reason)
        self.assertIn("Xusniddin", st.reason)
        self.assertEqual(tasks.orphans_due(self.tg, NOW), [])  # bir marta

    def test_ext_owner_reminder_without_task(self):
        ext = Member.objects.create(name="Pro-target", role="Jamoa", level="EXT", telegram="protarget_uz")
        q = self.q(category="client")
        Settings.objects.update(category_owners={"client": ext.pk})
        out = tasks.orphans_due(self.tg, NOW)
        self.assertEqual(out[0][0].pk, q.pk)
        self.assertFalse(SupportTask.objects.exists())  # EXT — vazifa yo'q
        chats = [c.args[0] for c in self.tg.send.call_args_list]
        self.assertIn(-100, chats)  # guruhda eslatma
        self.assertIn(-999, chats)  # admin kartasi
        self.assertIn("@protarget_uz", self.tg.send.call_args_list[0].args[1])

    def test_skips_answered_fresh_and_test_group(self):
        q = self.q()
        Message.objects.create(bot=self.bot, chat_id=-100, message_id=2, kind=Message.STAFF, question=q, text="Ko'raman")
        self.q(mid=3, minutes=10)  # 30 daqiqa bo'lmagan
        Group.objects.filter(pk=self.group.pk).update(is_test=False)
        self.assertEqual(tasks.orphans_due(self.tg, NOW), [])
        g2 = Group.objects.create(bot=self.bot, chat_id=-200, title="Test", is_test=True)
        m = Message.objects.create(bot=self.bot, group=g2, chat_id=-200, message_id=4, kind=Message.QUESTION, status=Message.ESCALATED,
                                   user=self.user, text=T30518)
        Message.objects.filter(pk=m.pk).update(created_at=NOW - timedelta(minutes=60))
        self.assertEqual(tasks.orphans_due(self.tg, NOW), [])

    def test_before_start_untouched(self):
        self.q(minutes=60 * 24)  # 15.12 07:00 UTC — 18:00 dan oldin: orqaga tegilmaydi
        self.assertEqual(tasks.orphans_due(self.tg, NOW), [])


T30457 = "К4 Фаргона \nОфис точкам чикмаяти"
T30464 = "Офис точка чикмаяпти \nКориб берилар"
T30649 = "К4 Фаргона \nОфис точкам тро таргетта чикме колди"


class ClosedTaskFollowupTests(FlowBase):
    def setUp(self):
        super().setUp()
        self.said = Member.objects.create(name="Saidabror", role="Operator", level="L1", telegram="StargroupSaid")
        s = Settings.load()
        s.ai_enabled = s.ai_primary = False
        s.tasks_enabled, s.task_all_escalated, s.task_mode, s.merge_window = True, True, "api", 0
        s.save()
        self.user = TgUser.objects.create(tg_id=94, name="U94")
        self.group = Group.objects.create(bot=self.bot, chat_id=-100, title="MDLZ ROP")
        self.root = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=10, kind=Message.QUESTION, status=Message.ESCALATED,
                                           user=self.user, text=T30457, category="client")
        Message.objects.filter(pk=self.root.pk).update(created_at=timezone.now() - timedelta(hours=22))
        self.root.refresh_from_db()
        self.st = SupportTask.objects.create(message=self.root, assignee="StargroupSaid", title="Офис точка", status=SupportTask.DONE,
                                             reason="responsible:Saidabror")
        self.t = PrbcTask.objects.create(prbc_id=3924, code="TASK-3924", title="x", kind=PrbcTask.OURS, status_category="done",
                                         completed_at=timezone.now() - timedelta(hours=4), support_task=self.st, assignee="Said Abror")

    def test_reopen_instead_of_instruction(self):
        """Qabul mezoni: 30649 — faq 74 yo'q, savol TASK-3924 ga takror va u qayta ochiladi (_dup_again)."""
        runner.Handler._answered.clear()
        self.h().handle(group_msg(20, 94, T30649))
        q = Message.objects.get(message_id=20, chat_id=-100)
        self.assertIn("TASK-3924", q.answer_text)
        self.assertIn("🔁", q.answer_text)  # «TASK-… qayta ochildi / снова открыта — mas'ul …»
        self.assertIn("Saidabror", q.answer_text)
        self.assertNotEqual(q.stage, "faq")
        self.st.refresh_from_db()
        self.assertIn(q.pk, self.st.duplicates)
        self.assertEqual(SupportTask.objects.count(), 1)
        self.assertEqual(_dup_again(self.t).pk, q.pk)

    def test_other_author_not_linked(self):
        runner.Handler._answered.clear()
        self.h().handle(group_msg(21, 95, T30649))
        q = Message.objects.get(message_id=21, chat_id=-100)
        self.assertNotIn("TASK-3924", q.answer_text)

    def test_followups_taken_on_done(self):
        """Qabul mezoni: 30464 (TASK-3924 ochiq paytida yozilgan, vazifasiz) — Done bo'lganda vazifa bilan birga tasdiqqa olinadi."""
        PrbcTask.objects.filter(pk=self.t.pk).update(status_category="in_progress", completed_at=None)
        SupportTask.objects.filter(pk=self.st.pk).update(status=SupportTask.SENT)
        f = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=11, kind=Message.QUESTION, status=Message.ESCALATED,
                                   user=self.user, text=T30464, category="client", resolution=Message.ASKED)
        Message.objects.filter(pk=f.pk).update(created_at=timezone.now() - timedelta(hours=20))
        PrbcTask.objects.filter(pk=self.t.pk).update(status_category="done", completed_at=timezone.now())
        self.t.refresh_from_db()
        conn = Connection.get()
        conn.notify_done = False
        conn.save()
        with mock.patch("prbc.tasks.await_agent"):
            _close_support(conn, self.t)
        self.st.refresh_from_db()
        self.assertIn(f.pk, self.st.duplicates)
        self.t.refresh_from_db()
        self.assertIn(f.pk, (self.t.sync or {}).get("await", {}).get("q", []))  # isbotsiz — savol egasidan tasdiq so'raladi


class FollowupWhoTests(ClosedTaskFollowupTests):
    """16.12 jonli qabul: 30727 → TASK-3931 «mas'ul Pro-target (@ganiyevxusniddin)» — nom yangi savol yozuvining mas'ulidan olingan edi;
    30707 (ProTarget «Новая торговая точка … отправлена на модерацию» skrinshoti) kechagi zakaz vazifasi TASK-3938 ga bog'langan edi."""

    OCR_30707 = ("08:134 al! LTE GD Новая торговая точка Торговая точка Nogdrang Food Trading отправлена на модерацию! "
                 "После прохождения модерации вы сможете делать заказы для точки.")

    def test_who_is_task_assignee(self):
        from types import SimpleNamespace
        q = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=30, kind=Message.QUESTION,
                                   status=Message.NEW, user=self.user, text=T30649, category="client")
        d = SimpleNamespace(mass=0, live=False, text="", needs_human=True, repeat=0, stage="faq", note="", followup="",
                            entry=SimpleNamespace(responsible_id=1, responsible=SimpleNamespace(name="Pro-target")))
        d = runner.task_followup(q, d)
        self.assertEqual(d.mass, self.st.pk)
        self.assertIn("Saidabror (@StargroupSaid)", d.text)
        self.assertNotIn("Pro-target", d.text)

    def test_moderation_screen_not_order(self):
        from . import systems
        from .conversation import topic_match
        self.assertEqual(systems.detect("", self.OCR_30707)["category"], "client")
        self.assertEqual(systems.detect("заказ не проходит", self.OCR_30707)["category"], "order")  # matn ustun
        root = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=31, kind=Message.QUESTION,
                                      user=self.user, text="визит ёпилватганда бошқа нуқта чиқвати", category="order")
        q = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=32, kind=Message.QUESTION,
                                   user=self.user, text="", ocr_text=self.OCR_30707)
        self.assertFalse(topic_match(q, root))

    def test_promo_typo_card(self):
        """30728 «Котта акция чкмиябти манда корб берила» — «чкмиябти» aksiya chiqmayapti; karta: Alpen Gold (OCR «АЛЪПЕН ГОЛЬД»)."""
        from . import promo
        ocr = "Итог Проверьте товары в корзине перед оформлением заказа. АЛЪПЕН ГОЛЬД шоколад молочный А 24x80rp Со скидкой: 200 упак"
        info = promo.analyse("Котта акция чкмиябти манда корб берила", ocr, True, None)
        self.assertEqual(info.intent, "broken")
        self.assertIn("Alpen Gold", promo.card_line(info))

    def test_skidka_spellings_are_promo(self):
        """17.12, 30883 «kursanda sikidka bormmi ?» + «Zakaz ursak sikidka bermayapdi» — «order» emas, aksiya (60 kunda 8 ta shunday)."""
        from . import promo, systems
        for t in ("Assalomu alaykum  kursanda sikidka bormmi ?", "Zakaz ursak sikidka bermayapdi", "Скитка бермаябти",
                  "Namangan sr1 jonson\nApteka skitka yoqib bering", "aptek skitkasi", "Кукон к5 скиткаси бермаябти",
                  "8 донага скидга бермати", "skidka chiqmayapti", "скидку дайте"):
            self.assertEqual(systems.detect(t)["category"], "promo", t)
        self.assertEqual(promo.analyse("Zakaz ursak sikidka bermayapdi", "", False, None).intent, "broken")
        self.assertEqual(promo.analyse("Apteka skitka yoqib bering", "", False, None).intent, "add")
        self.assertEqual(promo.analyse("8 донага скидга бермати", "", False, None).intent, "broken")
        for t in ("заказ не проходит", "отписки нет", "Ski Ski", "Zakaz ursak chiqmayapti"):
            self.assertNotEqual(systems.detect(t)["category"], "promo", t)


class ClarifyInfoTests(FlowBase):
    """AN54 (i): 30688 «311730201\\nFast muno» — xodim aniqlashtirishidan 5 daqiqa keyin; 30570 — ST348 ga takror (ikkinchi vazifa yo'q)."""

    def setUp(self):
        super().setUp()
        s = Settings.load()
        s.ai_enabled = s.ai_primary = False
        s.tasks_enabled, s.task_all_escalated, s.task_mode, s.merge_window = True, True, "api", 0
        s.save()
        self.group = Group.objects.create(bot=self.bot, chat_id=-100, title="LOREAL ROP")
        self.agent = TgUser.objects.create(tg_id=381, name="U381")
        self.other = TgUser.objects.create(tg_id=378, name="U378")
        said = Member.objects.create(name="Saidabror", role="Operator", level="L1", telegram="StargroupSaid")
        self.staff = TgUser.objects.create(tg_id=7, name="Said", member=said)

    def question(self, mid, user, text, minutes, status=Message.ESCALATED, task=None):
        m = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=mid, kind=Message.QUESTION, status=status,
                                   user=user, text=text, category="client")
        Message.objects.filter(pk=m.pk).update(created_at=timezone.now() - timedelta(minutes=minutes))
        if task:
            st = SupportTask.objects.create(message=m, assignee="StargroupSaid", title="x", status=SupportTask.SENT)
            PrbcTask.objects.create(prbc_id=task, code=f"TASK-{task}", title="x", kind=PrbcTask.OURS, status_category="in_progress",
                                    support_task=st)
            return m, st
        return m, None

    def test_info_after_clarify_attaches_to_own_case(self):
        q570, _st = self.question(5, self.agent, "Сейчас проблема в том, что новые точки исчезли", 180, task=3955)
        q634, _ = self.question(6, self.other, "В подключение выходят старые название , а у нас новые исчезли", 80, Message.ANSWERED)
        c = Message.objects.create(bot=self.bot, chat_id=-100, message_id=7, kind=Message.CLARIFY, question=q634, user=self.staff,
                                   text="Можете дать инн который новый добавили")
        Message.objects.filter(pk=c.pk).update(created_at=timezone.now() - timedelta(minutes=5))
        runner.Handler._answered.clear()
        self.h().handle(group_msg(30, 381, "311730201\nFast muno"))
        m = Message.objects.get(message_id=30, chat_id=-100)
        self.assertEqual((m.kind, m.question_id), (Message.INFO, q570.pk))
        self.assertEqual(Message.objects.filter(kind=Message.QUESTION).count(), 2)

    def test_no_clarify_is_question(self):
        self.question(5, self.agent, "Сейчас проблема в том, что новые точки исчезли", 180, task=3955)
        self.assertIsNone(runner.conversation.clarify_info_root(self.bot, -100, self.agent, "311730201\nFast muno"))

    def test_same_category_open_task_is_duplicate(self):
        q528, st = self.question(5, self.agent, "В подключении появились точки, которые давно переименовались", 77, task=3950)
        runner.Handler._answered.clear()
        self.h().handle(group_msg(31, 381, "Сейчас проблема в том, что новые точки исчезли"))
        m = Message.objects.get(message_id=31, chat_id=-100)
        st.refresh_from_db()
        self.assertTrue(m.pk in st.duplicates or m.question_id == q528.pk, (m.kind, m.question_id, st.duplicates, m.answer_text))
        self.assertEqual(SupportTask.objects.count(), 1)


class ReaskTests(FlowBase):
    """16.12 jonli qabul: savol zanjiriga reply qilingan qayta murojaat yangi savol («savolingiz aniq emas») va yangi vazifa bo'lib
    ketgan — 30867 (Татьяна → Irinaning 30850 qo'shimchasi, TASK-4018 ochiq), 30779 (Татьяна → Еленаning 30778 qo'shimchasi),
    30844 (A'zam → botning saqlanmagan 1603-xabari, SHAVKATning 30766 savoli), 30838 (Vassiliy → botning 1383-xabari, 30785)."""

    def setUp(self):
        super().setUp()
        s = Settings.load()
        s.ai_enabled = s.ai_primary = False
        s.tasks_enabled, s.task_all_escalated, s.task_mode, s.merge_window = True, True, "api", 0
        s.save()
        Member.objects.create(name="Saidabror", role="Operator", level="L1", telegram="StargroupSaid")
        self.group = Group.objects.create(bot=self.bot, chat_id=-100, title="BIC-SILVER-СХЗ ROP")
        self.irina = TgUser.objects.create(tg_id=501, name="Irina")
        self.tanya = TgUser.objects.create(tg_id=502, name="Татьяна")
        cache.clear()
        self.addCleanup(cache.clear)  # tg:re / support:nudge kalitlari boshqa testlarga o'tmasin

    def root(self, text="Здравствуйте безналичными не могу указать", minutes=100, task=None, mid=1097):
        q = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=mid, kind=Message.QUESTION, user=self.irina,
                                   status=Message.ESCALATED, text=text, category="payment", bot_reply_id=mid + 2)
        Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timedelta(minutes=minutes))
        q.refresh_from_db()
        st = None
        if task:
            st = SupportTask.objects.create(message=q, assignee="StargroupSaid", title="Безналичными", status=SupportTask.SENT,
                                            reason="entry")
            PrbcTask.objects.create(prbc_id=task, code=f"TASK-{task}", title="x", kind=PrbcTask.OURS, status_category="in_progress",
                                    support_task=st, assignee="Said Abror")
        info = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=mid + 4, kind=Message.INFO, user=self.irina,
                                      question=q, status=Message.CLOSED, text="Не могу закрыть визит")
        return q, st, info

    def send(self, mid, uid, text, reply_to, reply_from=None):
        msg = group_msg(mid, uid, text, reply_to=reply_to)
        if reply_from:
            msg["message"]["reply_to_message"]["from"] = reply_from
        runner.Handler._answered.clear()
        self.h().handle(msg)
        return Message.objects.get(message_id=mid, chat_id=-100)

    def test_30867_other_agent_reask_goes_to_open_task(self):
        q, st, info = self.root(task=4018)
        m = self.send(1109, 502, "До сих пор не решили проблему", reply_to=info.message_id, reply_from={"id": 501, "first_name": "Irina"})
        self.assertEqual((m.kind, m.question_id), (Message.INFO, q.pk))
        self.assertEqual(SupportTask.objects.count(), 1)                                  # yangi vazifa yo'q
        self.assertEqual(Message.objects.filter(kind=Message.QUESTION).count(), 1)        # yangi savol yo'q
        self.assertFalse(any("аниқ эмас" in (x.get("text") or "") or "aniq emas" in (x.get("text") or "") for x in self.tg.sent))

    def test_30779_reask_to_info_without_task(self):
        q, _st, info = self.root(text="Клиент не выходит в 1С, не могу оформить заказ", minutes=300)
        m = self.send(1059, 502, "Здравствуйте \nКто то может это решить?\nЭтот вопрос весит с утра", reply_to=info.message_id,
                      reply_from={"id": 501, "first_name": "Irina"})
        self.assertEqual((m.kind, m.question_id), (Message.INFO, q.pk))
        q.refresh_from_db()
        self.assertEqual(q.status, Message.ESCALATED)

    def test_30844_reply_to_unsaved_bot_message(self):
        q, _st, _info = self.root(text="Shu tochkaga zakaz urganman aperatorga boshqa nom bilan korinvoti qaraberila", mid=1597)
        cache.set("tg:re:-100:1603", 1597, 600)                                           # botning 1603-xabari 1597 ga javob
        m = self.send(1617, 503, "Shu savol javobsiz qoldi, hal qiberila", reply_to=1603, reply_from={"id": 9136836377, "is_bot": True})
        self.assertEqual((m.kind, m.question_id), (Message.INFO, q.pk))

    def test_30838_check_your_side_to_bot_reply(self):
        q, _st, _info = self.root(text="Здравствуйте \nНе могу добавить новую точку", mid=1356)
        cache.set("tg:re:-100:1383", 1356, 600)
        m = self.send(1384, 504, "Дд! Это вопрос на стороне ДМС, к нему не уходит запрос. Проверьте со своей стороны", reply_to=1383,
                      reply_from={"id": 9136836377, "is_bot": True})
        self.assertEqual((m.kind, m.question_id), (Message.INFO, q.pk))

    def test_own_problem_or_new_object_stays_question(self):
        q, _st, info = self.root(task=4018)
        m = self.send(1110, 502, "У меня тоже до сих пор не выходит безналичная оплата", reply_to=info.message_id,
                      reply_from={"id": 501, "first_name": "Irina"})
        self.assertNotEqual(m.question_id, q.pk)
        h = self.h()
        self.assertIsNone(runner.Handler._reask_root(h, -100, self.tanya, info, info.message_id, "UZ-00077777 до сих пор не решили", None,
                                                     runner.MODE_LIVE))                   # boshqa nuqta — yangi holat
        self.assertEqual(runner.Handler._reask_root(h, -100, self.tanya, info, info.message_id, "До сих пор не решили", None,
                                                    runner.MODE_LIVE), q)
        self.assertIsNone(runner.Handler._reask_root(h, -100, self.tanya, info, info.message_id, "До сих пор не решили", "ph",
                                                     runner.MODE_LIVE))                   # rasm — avvalgi yo'l
        self.assertIsNone(runner.Handler._reask_root(self.h(), -100, self.tanya, info, info.message_id, "Не могу закрыть визит", None,
                                                     runner.MODE_LIVE))


class PendingPleaTests(FlowBase):
    """17.12: 30964 «Мани саволим нима булди?» (← 30885, escalated) va 30915 «Нима килиш керак айтинг лар??» (← 30900, escalated) —
    bot «savolingiz mazmuni ko'rinmayapti» deb so'ragan, sarlavhasi shikoyat matni bo'lgan orphan vazifa (TASK-4072 / 4051) ochilgan."""

    def setUp(self):
        super().setUp()
        s = Settings.load()
        s.ai_enabled = s.ai_primary = False
        s.tasks_enabled, s.task_all_escalated, s.task_mode, s.merge_window = True, True, "api", 0
        s.save()
        self.group = Group.objects.create(bot=self.bot, chat_id=-100, title="LOREAL ROP")
        self.user = TgUser.objects.create(tg_id=601, name="Nurullaeva")
        cache.clear()
        self.addCleanup(cache.clear)

    def root(self, text="Активный клиентларни точкаси йуколиб колаяпти нега? Самарканд ср 2", minutes=120):
        q = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=1544, kind=Message.QUESTION,
                                   user=self.user, text=text, status=Message.ESCALATED, source="live", category="client")
        Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timedelta(minutes=minutes))
        q.refresh_from_db()
        return q

    def test_plea_goes_to_open_question(self):
        from .conversation import pending_root
        q = self.root()
        for t in ("Мани саволим нима булди?", "Нима килиш керак айтинг лар??", "savolim nima bo'ldi", "Что с моим вопросом?",
                  "И что мне делать?", "nima qilish kerak?"):
            self.assertEqual(pending_root(self.bot, -100, self.user, t), q, t)
        for t in ("Нима килиш керак клиент чикмаяпти", "Что делать если заказ не проходит", "Мани саволим"):
            self.assertIsNone(pending_root(self.bot, -100, self.user, t), t)

    def test_30964_flow_no_new_task(self):
        q = self.root()
        msg = group_msg(1589, 601, "Мани саволим нима булди?")
        runner.Handler._answered.clear()
        self.h().handle(msg)
        m = Message.objects.get(message_id=1589, chat_id=-100)
        self.assertNotEqual(m.kind, Message.QUESTION)
        self.assertEqual(m.question_id, q.pk)
        self.assertFalse(SupportTask.objects.filter(message=m).exists())
        self.assertFalse(any("ko'rinmayapti" in (x.get("text") or "") or "не видно" in (x.get("text") or "") for x in self.tg.sent))

    def test_iwlamayapti_is_broken_promo(self):
        from . import promo
        info = promo.analyse("Alpen gold skidka iwlamayapti namangan k3", "", False, None)
        self.assertEqual(info.intent, "broken")
        self.assertIn("Alpen Gold", promo.card_line(info))
