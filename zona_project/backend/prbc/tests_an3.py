"""AN3: PRBC «Done» ≠ hal bo'ldi — ijrochi guruhda mazmunli javob / PRBC'da izoh qoldirmagan bo'lsa savol egasidan
«hal bo'ldimi?» so'raladi, YES faqat savol egasidan yoki muddat o'tgach; takroriy mijoz kodi — vazifada «🔁 takroriy»."""
from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from zona.crypto import encrypt

from . import tasks
from .models import Connection, Person, Task
from .tests import FakePrbc, FakeTg


class SilentPrbc(FakePrbc):
    """Ijrochi PRBC'da izoh yozmagan: tarixda faqat «Done» (28633 / TASK-3308 kabi)."""

    def pages(self, path, params=None, max_pages=200, stop=None):
        if path.endswith("/activity/"):
            yield {"verb": "status_changed", "actor": {"id": 51, "full_name": "Said Abror"},
                   "metadata": {"to": "Done", "from": "New", "to_category": "done"}, "created_at": timezone.now().isoformat()}
            return
        if path == "/task-comments/":
            return
        yield from super().pages(path, params, max_pages, stop)


class Base(TestCase):
    def setUp(self):
        from support.models import MODE_LIVE, Bot, Group, Settings, TgUser
        from zona.models import Member
        self.tg = FakeTg()
        self.tg.deleted = []
        self.tg.delete = lambda chat_id, mid: self.tg.deleted.append(mid)
        for target, value in ((tasks, "_bot_client"), ):
            p = mock.patch.object(target, value, lambda q: self.tg)
            p.start()
            self.addCleanup(p.stop)
        for name, value in (("support.resolution.WORK_HOURS", (0, 24)), ("support.workload.is_day_off", lambda now: False)):
            p = mock.patch(name, value)
            p.start()
            self.addCleanup(p.stop)
        self.conn = Connection.get()
        self.conn.task_project, self.conn.task_default_assignees, self.conn.notify_done = 15, [48], False
        self.conn.save()
        s = Settings.load()
        s.task_mode = "api"
        s.save()
        Member.objects.create(name="Said Abror", role="IT", telegram="StargroupSaid")
        Person.objects.create(prbc_user=51, full_name="Said Abror", name_key="abror said", in_roster=True)
        self.bot = Bot.objects.create(name="S", token_enc=encrypt("1:x"), mode=MODE_LIVE)
        self.group = Group.objects.create(bot=self.bot, chat_id=-300, title="ROP Toshkent")
        self.user = TgUser.objects.create(tg_id=991, name="Muxayyo SR3")
        self.staff = TgUser.objects.create(tg_id=992, name="Said")
        self.n = 0

    def msg(self, kind="question", text="", question=None, user=None, at=None, **kw):
        from support.models import Message
        self.n += 1
        m = Message.objects.create(bot=self.bot, group=self.group, chat_id=-300, message_id=100 + self.n, kind=kind,
                                   user=user or self.user, text=text, question=question, **kw)
        if at is not None:
            Message.objects.filter(pk=m.pk).update(created_at=at)
            m.refresh_from_db()
        return m

    def done(self, q, dups=(), fake=None, before_done=None):
        """Vazifa ochiladi va PRBC'da «Done» bo'ladi (poll)."""
        from support.models import SupportTask
        fake = fake or SilentPrbc()
        st = SupportTask.objects.create(message=q, assignee="StargroupSaid", title="Zakaz", text="Savol",
                                        duplicates=list(dups), status=SupportTask.QUEUED)
        tasks.process_support_queue(self.conn, fake)
        if before_done:
            before_done()
        fake.task_status[9000] = {"name": "Done", "category": "done"}
        tasks.poll(self.conn, fake)
        return Task.objects.get(support_task=st)


class DoneWithoutProofTests(Base):
    def test_28633_question_mark_only_asks_owner_then_timeout_yes(self):
        from support.models import Message
        q = self.msg(text="В пятницу переподключила Muxayyo, заказ не проходит")
        self.msg(kind=Message.STAFF, text="@StargroupSaid", question=q, user=self.staff)
        self.msg(kind=Message.CLARIFY, text="?", question=q, user=self.staff)
        t = self.done(q)
        q.refresh_from_db()
        self.assertEqual(q.resolution, Message.ASKED)  # YES emas — savol egasidan so'raldi
        self.assertIsNone(q.next_ask_at)  # xodim «bajarildimi?» bilan eslatilmaydi — u Done qilgan
        ask = self.tg.sent[-1]
        self.assertEqual(ask[2], q.message_id)
        self.assertIn("TASK-9000 bajarildi deb belgilandi", ask[1])
        self.assertIn("hal bo'ldimi", ask[1])
        self.assertEqual(q.confirm_msg_id, 900 + len(self.tg.sent))
        t.refresh_from_db()
        self.assertTrue(t.sync["await"]["asked"])
        # muddat o'tmagan — hech narsa o'zgarmaydi, qayta so'ralmaydi
        n = len(self.tg.sent)
        tasks.await_agent(self.conn, now=timezone.now() + timedelta(hours=1))
        q.refresh_from_db()
        self.assertEqual((q.resolution, len(self.tg.sent)), (Message.ASKED, n))
        # DONE_WAIT_HOURS da javob yo'q — hal bo'ldi (muddat), so'rov xabari yopiladi
        tasks.await_agent(self.conn, now=timezone.now() + timedelta(hours=tasks.DONE_WAIT_HOURS, minutes=1))
        q.refresh_from_db()
        self.assertEqual(q.resolution, Message.YES)
        self.assertIn("TASK-9000 bajarildi", q.resolved_by)
        self.assertIn("javob bermadi", q.resolved_by)
        self.assertIn("Javob bo'lmadi", self.tg.edited[-1][2])
        t.refresh_from_db()
        self.assertEqual((t.sync["await"]["closed"], t.sync["await"]["outcome"]), (True, "timeout"))

    def test_owner_yes_closes_duplicates_owner_no_keeps_open(self):
        from support.models import Message
        from support.resolution import NO, YES, mark
        q = self.msg(text="Skidka chiqmayapti")
        dup = self.msg(text="Skidka hali ham chiqmayapti")
        self.done(q, dups=[dup.pk])
        q.refresh_from_db()
        dup.refresh_from_db()
        self.assertEqual((q.resolution, dup.resolution), (Message.ASKED, ""))
        self.assertEqual(sum(1 for s in self.tg.sent if "hal bo'ldimi" in s[1]), 1)  # faqat asosiy savolda
        mark(q, YES, "savol egasi")  # «✅ Ha, hal bo'ldi» tugmasi
        tasks.await_agent(self.conn)
        dup.refresh_from_db()
        self.assertEqual(dup.resolution, YES)
        self.assertEqual(Task.objects.get(prbc_id=9000).sync["await"]["outcome"], "yes")

        q2 = self.msg(text="Marshrut chiqmayapti")
        dup2 = self.msg(text="Marshrut hali yo'q")
        from support.models import SupportTask
        st = SupportTask.objects.create(message=q2, assignee="StargroupSaid", title="Marshrut", duplicates=[dup2.pk],
                                        status=SupportTask.QUEUED)
        fake = SilentPrbc()
        fake.created = [{"id": 9000}]  # ikkinchi vazifa 9001 bo'lsin
        tasks.process_support_queue(self.conn, fake)
        fake.task_status[9001] = {"name": "Done", "category": "done"}
        tasks.poll(self.conn, fake)
        q2.refresh_from_db()
        self.assertEqual(q2.resolution, Message.ASKED)
        mark(q2, NO, "savol egasi")  # «❌ Yo'q» — ish davom etadi
        tasks.await_agent(self.conn, now=timezone.now() + timedelta(hours=30))
        dup2.refresh_from_db()
        q2.refresh_from_db()
        self.assertEqual((q2.resolution, dup2.resolution), (NO, ""))
        self.assertEqual(Task.objects.get(support_task=st).sync["await"]["outcome"], "stop")

    def test_meaningful_staff_reply_or_comment_or_panel_closes_at_once(self):
        from support.models import Message
        q = self.msg(text="Zakaz o'tmayapti")
        self.msg(kind=Message.STAFF, text="Исправил, пробейте пожалуйста заказ заново", question=q, user=self.staff)
        self.done(q)
        q.refresh_from_db()
        self.assertEqual(q.resolution, Message.YES)
        self.assertFalse(any("hal bo'ldimi" in s[1] for s in self.tg.sent))
        # PRBC'dagi inson izohi (FakePrbc: «Kartrij almashtirildi») — dalil
        Task.objects.all().delete()
        q2 = self.msg(text="Printer ishlamayapti")
        from support.models import SupportTask
        SupportTask.objects.all().delete()
        self.done(q2, fake=FakePrbc())
        q2.refresh_from_db()
        self.assertEqual(q2.resolution, Message.YES)

    def test_panel_done_is_admin_decision(self):
        from support.models import Message
        q = self.msg(text="Aksiya chiqmayapti")

        def panel():
            Task.objects.filter(prbc_id=9000).update(sync={"panel_done": "admin"})
        self.done(q, before_done=panel)
        q.refresh_from_db()
        self.assertEqual(q.resolution, Message.YES)

    def test_refusal_is_not_proof_and_night_waits_then_closes(self):
        from support.models import Message
        q = self.msg(text="STAR DISTRIBUTION ni Farg'onaga o'zgartirib bering")
        self.msg(kind=Message.STAFF, text="Uni iloji yoq", question=q, user=self.staff)
        with mock.patch("support.resolution.WORK_HOURS", (0, 0)):  # kechasi — so'ralmaydi
            t = self.done(q)
            q.refresh_from_db()
            self.assertEqual(q.resolution, "")
            self.assertFalse(any("hal bo'ldimi" in s[1] for s in self.tg.sent))
            tasks.await_agent(self.conn, now=timezone.now() + timedelta(hours=tasks.DONE_ASK_HOURS + 1))
        q.refresh_from_db()
        self.assertEqual(q.resolution, Message.YES)
        t.refresh_from_db()
        self.assertEqual(t.sync["await"]["outcome"], "timeout")

    def test_staff_or_test_group_question_closes_as_before(self):
        from support.models import Message
        self.group.is_test = True
        self.group.save()
        q = self.msg(text="Test savol")
        self.done(q)
        q.refresh_from_db()
        self.assertEqual(q.resolution, Message.YES)

    def test_meaningful(self):
        for t in ("?", "@StargroupSaid", "+", "ok", "manga emas bu", "Uni iloji yoq", "Qaysi tt ?", "https://t.me/+abc"):
            self.assertFalse(tasks.meaningful(t), t)
        for t in ("Ознакомьтесь с товарами которые попали на промо и сделайте синхронизацию", "Qo'shildi",
                  "Исправил, пробейте пожалуйста заказ заново", "Готово"):
            self.assertTrue(tasks.meaningful(t), t)


class RepeatCodeTests(Base):
    def test_same_client_code_within_7_days_marked_in_task_text(self):
        from support.models import Message
        from support.tasks import build_text, client_codes
        self.assertEqual(client_codes("Uz-00062753, Уз00034771 va 00069341; tel 998901234567"),
                         ["UZ-00062753", "UZ-00034771", "UZ-00069341"])
        old = self.msg(text="Uz-00069341 marshrut chiqmayapti", at=timezone.now() - timedelta(days=3))
        self.msg(text="UZ-00069341 juda eski", at=timezone.now() - timedelta(days=9))
        q = self.msg(text="00069341 zakaz o'tmayapti")
        text, _ = build_text(q, "Zakaz", "StargroupSaid")
        self.assertIn("🔁 takroriy, oldingisi: UZ-00069341", text)
        self.assertIn(f"{timezone.localtime(old.created_at):%d.%m %H:%M}", text)
        self.assertIn("marshrut chiqmayapti", text)
        self.assertNotIn("juda eski", text)
        # kodi boshqa — takroriy emas; o'z qo'shimchasi ham hisobga olinmaydi
        q2 = self.msg(text="UZ-00011111 skidka")
        self.msg(kind=Message.INFO, text="UZ-00011111", question=q2)
        self.assertNotIn("takroriy", build_text(q2, "Skidka", "StargroupSaid")[0])

    def test_code_sent_later_as_info_adds_repeat_comment(self):
        from support.models import Message, SupportTask
        self.msg(text="Muxayyo trade Uz-00062753 lokatsiya", at=timezone.now() - timedelta(days=2))
        q = self.msg(text="Muxayyo zakaz o'tmayapti")
        SupportTask.objects.create(message=q, assignee="StargroupSaid", title="Zakaz", status=SupportTask.QUEUED)
        fake = SilentPrbc()
        tasks.process_support_queue(self.conn, fake)
        t = Task.objects.get(prbc_id=9000)
        self.assertFalse(any("takroriy" in c[1] for c in fake.comments))
        self.msg(kind=Message.INFO, text="00062753", question=q)
        tasks.poll(self.conn, fake)
        reps = [c[1] for c in fake.comments if c[1].startswith("🔁 takroriy")]
        self.assertEqual(len(reps), 1)
        self.assertIn("UZ-00062753", reps[0])
        tasks.poll(self.conn, fake)  # takrorlanmaydi
        self.assertEqual(len([c for c in fake.comments if c[1].startswith("🔁 takroriy")]), 1)
        t.refresh_from_db()
        self.assertIn("UZ-00062753", t.sync["repeat_codes"])
