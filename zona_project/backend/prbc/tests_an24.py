"""AN24 / AN27 / AN28 (PM 01.12 17:25): xodim @ qilgan odamning o'zi ijrochi, PRBC'ga bog'lanmagani jim standartga tushmaydi, ikkinchi
skrinshot — o'sha vazifaga; «Тушунмадим?» yangi vazifa ochmaydi, «Ish boshlandi» da EXT ismi yo'q; salom + hudud bo'lagi."""
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.utils import timezone

from support import control_report, conversation, engine
from support import tasks as st_tasks
from support.models import Entry, Message, Settings, SupportTask, TgUser
from support.runner import Handler
from support.tests import group_msg
from support.tests_v21 import ThreadBase
from zona.models import Department, Member, TeamContact

from . import control, tasks
from .models import Person, Task
from .tests_an9b import FixBase


class MentionAssigneeTests(FixBase):
    def setUp(self):
        super().setUp()
        self.devs = Member.objects.create(name="Dasturchilar jamoasi", role="Dev", department=self.said.department, level="L3", is_team=True)
        TeamContact.objects.create(member=self.devs, name="Ulug'bek", telegram="stargroupUlugbek", order=1)
        self.alisher = TeamContact.objects.create(member=self.devs, name="Alisher Xidirov", telegram="Alisher_1c_prog", order=2)
        Settings.objects.update(task_default_assignee="", category_owners={"order": self.pt.pk}, task_all_escalated=True)

    def h(self):
        h = Handler.__new__(Handler)
        h.tg, h.bot, h.history, h.executor, h.settings = self.tg, self.bot, False, None, Settings.load()
        return h

    def test_mentioned_contact_is_assignee(self):
        p = st_tasks.mentioned_person("@Alisher_1c_prog")
        self.assertEqual((p.contact_id, p.telegram), (self.alisher.pk, "Alisher_1c_prog"))
        self.assertEqual(st_tasks.mentioned_person("@StargroupSaid ga yozing"), self.said)
        self.assertIsNone(st_tasks.mentioned_person("@anarbekoov"))              # EXT
        q = self.question("В базе Nonfood выходят заказы всех регионов", category="order")
        self.h()._mention_task(q, "@Alisher_1c_prog")
        st = SupportTask.objects.get(message=q)
        self.assertEqual((st.assignee, st.reason), ("Alisher_1c_prog", "staff-mention:Alisher Xidirov"))

    def test_unbound_assignee_is_said_and_synced(self):
        q = self.question("В базе Nonfood выходят заказы всех регионов")
        self.h()._mention_task(q, "@Alisher_1c_prog")
        Person.objects.create(prbc_user=410, full_name="Ganiyev Xusniddin", name_key="x", tg_user=TgUser.objects.create(tg_id=8400, username="ganiyevxusniddin"))
        self.conn.task_default_assignees = [410]
        self.conn.assignee_map = {}
        self.conn.save()
        tasks.process_support_queue(self.conn, self.fake)
        st = SupportTask.objects.get(message=q)
        t = Task.objects.get(support_task=st)
        self.assertEqual(t.sync.get("unbound"), "Alisher_1c_prog")
        self.assertEqual(st.assignee, "ganiyevxusniddin")                        # PRBC'dagi haqiqiy ijrochi
        self.assertIn("@Alisher_1c_prog PRBC'da bog'lanmagan", st.reply)
        self.assertIn("@Alisher_1c_prog PRBC'da bog'lanmagan", str(self.fake.created[-1]))
        start, end = timezone.now() - timedelta(hours=1), timezone.now() + timedelta(minutes=1)
        self.assertIn("@Alisher_1c_prog — 1 vazifa", control_report._unbound_lines(start, end)[0])

    def test_bound_assignee_has_no_warning(self):
        Person.objects.create(prbc_user=52, full_name="Alisher", name_key="a", tg_user=TgUser.objects.create(tg_id=8401, username="Alisher_1c_prog"))
        q = self.question("В базе Nonfood выходят заказы всех регионов")
        self.h()._mention_task(q, "@Alisher_1c_prog")
        tasks.process_support_queue(self.conn, self.fake)
        st = SupportTask.objects.get(message=q)
        self.assertEqual(st.assignee, "Alisher_1c_prog")
        self.assertNotIn("bog'lanmagan", st.reply)
        self.assertNotIn("unbound", Task.objects.get(support_task=st).sync)

    def test_second_screen_joins_task(self):
        """28824: o'sha odam, 7 daqiqada ikkinchi skrinshot, mas'ul EXT — vazifa yo'q, lekin birinchi vazifaga izoh."""
        q = self.question("В базе Nonfood выходят заказы всех регионов", category="order")
        self.h()._mention_task(q, "@Alisher_1c_prog")
        st = SupportTask.objects.get(message=q)
        q2 = self.question("База Food Самарканд. Для сравнения. Выходят заказы только нашего филиала", category="order")
        d = engine.Decision("", None, 0, "", True, [engine._person(self.pt)], owner=True)
        self.assertIsNone(st_tasks.maybe_create(q2, d, self.tg))
        st.refresh_from_db()
        self.assertEqual(st.duplicates, [q2.pk])
        q3 = self.question("UZ-00012345 skidka chiqmayapti", category="promo")   # boshqa toifa — ulanmaydi
        st_tasks.maybe_create(q3, d, self.tg)
        st.refresh_from_db()
        self.assertEqual(st.duplicates, [q2.pk])

    def test_started_note_has_no_ext_name(self):
        q = self.question("ProTarget kirish oynasi 400")
        t = self.open_task(q)
        self.staff(q, "Вопрос решен", self.u_eldar)
        Message.objects.filter(pk=q.pk).update(answered_by="Eldar", handler=self.u_said)
        q.refresh_from_db()
        self.assertNotIn("Eldar", control._started_by(q, t))
        self.assertIn("Said", control._started_by(q, t))
        self.staff(q, "Parolni yangiladim, qayta kiring", self.u_said)
        self.assertIn("Said", control._started_by(q, t))


class TitleTests(FixBase):
    def test_title_has_no_mail_or_browser_ocr(self):
        q = self.question("Parol ishlamayapti karamatdinovadilbar681@gmail.com admin.pro-target.uz/ru/login?redirect=%2Fru kira olmayapman")
        title = st_tasks.problem_text(q, "x")
        self.assertNotIn("gmail", title)
        self.assertNotIn("pro-target.uz/", title)
        self.assertIn("Parol ishlamayapti", title)


class SameCaseTests(ThreadBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        Handler._fragments.clear()
        dep = Department.objects.create(name="IT")
        self.xus = Member.objects.create(name="Xusniddin", role="IT", department=dep, level="L1", telegram="ganiyevxusniddin")
        Settings.objects.update(tasks_enabled=True, task_mode="api", task_all_escalated=True, category_owners={"login": self.xus.pk})

    def closed(self, mid=800, uid=11, minutes=8):
        q = self.escalated(mid, uid=uid)
        Message.objects.filter(pk=q.pk).update(status=Message.ANSWERED, answered_by="bot", stage="template", resolution=Message.YES, category="login",
                                               resolved_by="savol egasi (👍/👎)", resolved_at=timezone.now(), answered_at=timezone.now(),
                                               created_at=timezone.now() - timedelta(minutes=minutes), next_ask_at=None)
        q.refresh_from_db()
        return q

    def test_28843_confused_reopens_closed_question(self):
        q = self.closed()
        n, tasks_n = self.questions(), SupportTask.objects.count()
        self.h().handle(group_msg(801, 11, "Тушунмадим?"))
        q.refresh_from_db()
        self.assertEqual(self.questions(), n)
        self.assertEqual((q.resolution, q.status), (Message.NO, Message.ESCALATED))
        self.assertLessEqual(SupportTask.objects.count(), tasks_n + 1)           # ikkinchi vazifa emas: bitta savol — ko'pi bilan bitta
        self.assertEqual(Message.objects.get(message_id=801).question_id, q.pk)

    def test_other_person_old_or_new_object_is_separate(self):
        q = self.closed()
        self.assertIsNone(conversation.same_case_root(q.bot, q.chat_id, TgUser.objects.create(tg_id=99, name="x"), "Тушунмадим?"))
        self.assertIsNone(conversation.same_case_root(q.bot, q.chat_id, q.user, "Qanday qilib UZ-00012345 ga skidka qo'shaman"))
        self.assertIsNone(conversation.same_case_root(q.bot, q.chat_id, q.user, "Klient qo'shishda STIR xato chiqyapti"))
        for t in ("parolni unutdim qanday tiklayman", "qanday qilib zakaz beraman", "Как добавить клиента"):
            self.assertIsNone(conversation.same_case_root(q.bot, q.chat_id, q.user, t), t)
        for t in ("Тушунмадим?", "не понял", "qanday?", "qaerdan olaman"):
            self.assertEqual(conversation.same_case_root(q.bot, q.chat_id, q.user, t), q, t)
        Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timedelta(hours=3))
        self.assertIsNone(conversation.same_case_root(q.bot, q.chat_id, q.user, "Тушунмадим?"))

    def test_28812_short_repeat_of_open_question(self):
        q = self.escalated(820, uid=12)
        Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timedelta(minutes=52), answered_by="IT", stage="react")
        i = Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=821, user=q.user, kind=Message.INFO, question=q,
                                   text="+новая не выходит", status=Message.CLOSED)
        Message.objects.filter(pk=i.pk).update(created_at=timezone.now() - timedelta(minutes=29))
        n = self.questions()
        self.h().handle(group_msg(822, 12, "Новая чихмаяпти"))
        self.assertEqual(self.questions(), n)
        self.assertEqual(Message.objects.get(message_id=822).question_id, q.pk)
        for t in ("UZ-00012345 klientga skidka chiqmayapti", "Vizit boshlanmayapti buyam", "Rahmat katta"):
            self.assertIsNone(conversation.same_case_root(q.bot, q.chat_id, q.user, t), t)

    def test_greeting_region_waits_for_next_message(self):
        n = self.questions()
        self.h().handle(group_msg(840, 13, "Ассалому алайкум.\nСамарканд к33."))
        self.assertEqual(self.questions(), n)                                    # kutilmoqda — savol ham, javob ham yo'q
        self.h().handle(group_msg(841, 13, "Klient qo'shishda STIR xato deb chiqyapti nima qilay"))
        q = Message.objects.get(message_id=841)
        self.assertEqual(self.questions(), n + 1)
        self.assertIn("Самарканд к33", q.text)
        self.assertFalse(Handler._fragments)

    def test_fragment_without_continuation_is_processed(self):
        h = self.h()
        h.handle(group_msg(850, 14, "Здравствуйте, самарканд к66"))
        key, got = next(iter(Handler._fragments.items()))
        h._fragment_timeout(key, got["at"], group_msg(850, 14, "Здравствуйте, самарканд к66"))
        self.assertTrue(Message.objects.filter(message_id=850, kind=Message.QUESTION).exists())
        self.assertFalse(Handler._fragments)

    def test_bare_code_is_not_held(self):
        self.h().handle(group_msg(860, 15, "Sr-7 ko'rib bering?"))
        self.assertTrue(Message.objects.filter(message_id=860, kind=Message.QUESTION).exists())


class FollowupEntryTests(ThreadBase):
    def test_followup_sees_first_entry(self):
        e = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="ProTarget paroli", questions=["parol"], answer="Pro-target parolni yangilaydi.")
        for i in range(8):
            Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title=f"Tushunmadim {i}", questions=[f"tushunmadim {i} bu nima"], answer=f"Javob {i}")
        Settings.objects.update(ai_enabled=True)
        with mock.patch.object(engine, "ai_answer", return_value=None) as ai:
            engine.followup("Tushunmadim bu nima", "uz", "", entry=e)
        self.assertEqual(ai.call_args.args[2][0], e)
