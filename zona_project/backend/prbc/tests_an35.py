"""AN35 (PM 02.12 17:30): bot javob bergan (yoki EXT toifali) savolni ichki xodim yopadi, lekin vazifa ochilmaydi — 28926 (COSMOPROF,
@IT_StarGroup «✅✅✅ chiqib qayta kriing»), 28870 (Said «Проверьте»), 28970 (Said «☑️»), 29017 (@IT_StarGroup javob, «hal bo'lmadi»),
28889 (agent «@ganiyevxusniddin»). Ijrochi — ishni qilgan xodim (umumiy akkauntda — operator), toifa egasi emas. Aniqlashtirish
(«Toliq yozing»), faqat salom, «ok / + / 👍», EXT javobi (Guzel «отвязала») — vazifa yo'q. Ertalabki hisobotdagi «vazifasiz ish» ham
shu qoida bilan."""
from datetime import timedelta
from unittest import mock

from django.utils import timezone

from support import control_report
from support import tasks as st_tasks
from support.models import Message, Settings, SupportTask, TgUser
from support.runner import Handler, not_solved_task
from zona.models import Department, Member, TeamContact

from . import control, tasks
from .tests_an9b import FixBase

BOT_ANSWER = "Здравствуйте! Вижу, что вы в PRBC (роль Employee). Полностью закройте PRBC и откройте снова из Telegram."


class Base(FixBase):
    def setUp(self):
        super().setUp()
        dep = Department.objects.get(name="IT")
        self.xus = Member.objects.create(name="Xusniddin", role="Operator", department=dep, level="L1", telegram="ganiyevxusniddin")
        it_team = Member.objects.create(name="IT support", role="T", department=dep, level="L1", is_team=True)
        it = TeamContact.objects.create(member=it_team, name="STAR GROUP | IT SUPPORT", telegram="IT_StarGroup", operator=self.xus)
        self.u_it = TgUser.objects.create(tg_id=8103, name="STAR GROUP | IT SUPPORT", username="IT_StarGroup", contact=it)
        self.u_xus = TgUser.objects.create(tg_id=8104, name="Xusniddin", username="ganiyevxusniddin", member=self.xus)
        guzel = TeamContact.objects.create(member=self.pt, name="Guzel Taipova", telegram="Guzel_Taipova")
        self.u_guzel = TgUser.objects.create(tg_id=8105, name="Guzel", username="Guzel_Taipova", contact=guzel)
        Settings.objects.update(category_owners={"promo": self.said.pk, "client": self.pt.pk, "login": self.xus.pk})
        self.h = Handler(self.bot, self.tg)

    def bot_answered(self, text="Не могу зарегистрировать торговую точку", category="client", **kw):
        q = self.question(text, category=category, **{"answered_by": "bot", "stage": "ai", "answer_text": BOT_ANSWER,
                                                      "bot_reply_id": 9000, **kw})
        Message.objects.filter(pk=q.pk).update(status=Message.ANSWERED)
        q.refresh_from_db()
        return q

    def say(self, q, user, text, reply_to=None):
        mid = 7000 + Message.objects.count()
        msg = {"message_id": mid, "chat": {"id": -300, "type": "supergroup"}, "from": {"id": user.tg_id}, "text": text,
               "date": int(timezone.now().timestamp())}
        with mock.patch.object(Handler, "_bg"):
            self.h.on_staff(msg, self.group, user, text, reply_to or q.message_id)
        q.refresh_from_db()
        return SupportTask.objects.filter(message=q).first()


class AnsweredByStaffTests(Base):
    def test_28926_it_account_final_answer_done_for_operator(self):
        q = self.bot_answered()
        self.assertIsNone(self.say(q, self.u_it, "Toliq yozing"))                       # aniqlashtirish — vazifa yo'q
        self.assertEqual(Message.objects.get(text="Toliq yozing").kind, Message.CLARIFY)
        st = self.say(q, self.u_it, "✅✅✅ chiqib qayta kriing")
        self.assertEqual((st.assignee, st.reason), ("ganiyevxusniddin", "answered:Xusniddin"))  # toifa egasi Pro-target emas

    def test_28870_proverte_and_28970_check_mark_done_for_saidabror(self):
        for text in ("Проверьте", "☑️", "✔️ tayyor"):
            q = self.bot_answered(f"Kumushbonu farm {text}")
            SupportTask.objects.all().delete()  # bir agentning oldingi vazifasiga takror bo'lib qo'shilmasin (_same_topic)
            st = self.say(q, self.u_said, text)
            self.assertEqual((st.assignee, st.reason), ("StargroupSaid", "answered:Saidabror"), text)

    def test_done_task_closes_in_prbc(self):
        q = self.bot_answered()
        st = self.say(q, self.u_said, "Проверьте")
        tasks.process_support_queue(self.conn, self.fake)
        self.assertEqual(control.push_status(self.conn, self.fake), 1)
        from .models import Task
        self.assertEqual(Task.objects.get(support_task=st).status_category, "done")

    def test_29017_escalated_answered_then_not_solved_stays_open(self):
        q = self.question("Когда добавляю точку, не могу изменить торгового представителя", category="client")
        st = self.say(q, self.u_it, "Только агент создает себе клиента, а если клиент уже создан заранее, он добавляет его в свой маршрут")
        self.assertEqual((st.assignee, st.reason), ("ganiyevxusniddin", "answered:Xusniddin"))
        from support import resolution
        resolution.mark(q, Message.NO, "savol egasi")
        tasks.process_support_queue(self.conn, self.fake)
        control.push_status(self.conn, self.fake)
        from .models import Task
        self.assertNotEqual(Task.objects.get(support_task=st).status_category, "done")  # «hal bo'lmadi» — ochiq qoladi

    def test_promise_opens_task_that_stays_open(self):
        q = self.bot_answered()
        st = self.say(q, self.u_said, "Hozir tekshiraman")
        self.assertEqual(st.reason, "answered:Saidabror")
        self.staff(q, "Hozir tekshiraman")
        tasks.process_support_queue(self.conn, self.fake)
        control.push_status(self.conn, self.fake)
        from .models import Task
        self.assertNotEqual(Task.objects.get(support_task=st).status_category, "done")  # va'da — «Natijasi kutilmoqda»

    def test_not_work_replies_no_task(self):
        for i, (user, text) in enumerate(((self.u_it, "Assalomu alaykum"), (self.u_said, "ok"), (self.u_said, "+"), (self.u_said, "👍"),
                                          (self.u_said, "rahmat"), (self.u_guzel, "отвязала"),
                                          (self.u_guzel, "В уведомлениях что написано? Там причина почему отклонена"))):
            q = self.bot_answered(f"Savol {i} klient qo'shilmayapti")
            self.assertIsNone(self.say(q, user, text), text)

    def test_resolved_question_not_reopened_by_answered_task(self):
        q = self.bot_answered(resolution=Message.YES)
        st = self.say(q, self.u_said, "Проверьте")
        self.assertIsNotNone(st)
        q.refresh_from_db()
        self.assertEqual(q.resolution, Message.YES)


class MentionAndHandlerTests(Base):
    def test_28889_agent_mentions_internal_staff(self):
        q = self.bot_answered("Как мне добавить моих ребят", category="")
        self.assertIsNone(self.say(q, self.u_it, "Assalomu alaykum"))
        msg = {"message_id": 7900, "chat": {"id": -300, "type": "supergroup"}, "from": {"id": self.user.tg_id}, "text": "@ganiyevxusniddin",
               "date": int(timezone.now().timestamp())}
        with mock.patch.object(Handler, "_bg"):
            self.h.on_info(msg, self.group, self.user, "@ganiyevxusniddin", "", q, "live")
        st = SupportTask.objects.get(message=q)
        self.assertEqual((st.assignee, st.reason), ("ganiyevxusniddin", "staff-mention:Xusniddin"))

    def test_agent_mentions_ext_no_task(self):
        q = self.bot_answered("Klient boshqa agentda")
        msg = {"message_id": 7901, "chat": {"id": -300, "type": "supergroup"}, "from": {"id": self.user.tg_id}, "text": "@Guzel_Taipova",
               "date": int(timezone.now().timestamp())}
        with mock.patch.object(Handler, "_bg"):
            self.h.on_info(msg, self.group, self.user, "@Guzel_Taipova", "", q, "live")
        self.assertFalse(SupportTask.objects.filter(message=q).exists())

    def test_not_solved_task_shared_handler_goes_to_operator(self):
        q = self.question("Klient qo'shilmayapti", category="client", handler=self.u_it, resolution=Message.NO)
        st = not_solved_task(q)
        self.assertEqual((st.assignee, st.reason), ("ganiyevxusniddin", "not-solved:Xusniddin"))


class TasklessReportTests(Base):
    def test_closed_by_staff_without_task_listed_with_doer(self):
        a = self.bot_answered("Kumushbonu farm skidka", resolution=Message.YES)
        self.staff(a, "Проверьте")
        b = self.bot_answered("Registratsiya qilolmayapman", resolution=Message.YES)
        self.staff(b, "✅✅✅ chiqib qayta kriing", user=self.u_it)
        c = self.bot_answered("Klient boshqa agentda", resolution=Message.YES)
        self.staff(c, "отвязала", user=self.u_guzel)                                      # EXT — ro'yxatda yo'q
        d = self.bot_answered("Как мне добавить моих ребят", category="", resolution=Message.YES)
        self.staff(d, "Assalomu alaykum", user=self.u_it)
        self.staff(d, "@ganiyevxusniddin", user=self.user, kind=Message.INFO)            # agent chaqirgan ichki xodim
        e = self.bot_answered("Toliq javob kerak", resolution=Message.YES)
        self.staff(e, "Toliq yozing", user=self.u_it)                                    # aniqlashtirish — ish emas
        now = timezone.now()
        rows = {q.pk: who for q, who in control_report.taskless_inner(now - timedelta(hours=1), now + timedelta(hours=1))}
        self.assertEqual(rows, {a.pk: "Saidabror", b.pk: "Xusniddin", d.pk: "Xusniddin"})

    def test_reply_kind(self):
        for t in ("☑️", "✅✅✅ chiqib qayta kriing", "Проверьте", "Готово", "Tayyor", "Это меняется через Telegram-аккаунт."):
            self.assertEqual(st_tasks.reply_kind(t), "done", t)
        for t in ("Assalomu alaykum", "Toliq yozing", "ism familya tel nomer qaysi rayon sr?", "ok", "+", "👍", "rahmat", "Принято"):
            self.assertEqual(st_tasks.reply_kind(t), "", t)


class DuplicateNotTasklessTests(Base):
    def test_29161_duplicate_of_other_task_not_listed(self):
        """PM 03.12 16:35: 29161 — agentning oldingi vazifasiga (143) takror bo'lib qo'shilgan; «vazifasiz ish» da chiqmasin."""
        first = self.bot_answered("Rol Employee, kira olmayapman", category="login")
        st = SupportTask.objects.create(message=first, assignee="ganiyevxusniddin", title="Kirish")
        dup = self.bot_answered("Мен ёзганларни учирворяпсилар жавоб бермасдан", category="login", resolution=Message.YES)
        self.staff(dup, "✅✅ Chiqib qayta kiring", user=self.u_it)
        SupportTask.objects.filter(pk=st.pk).update(duplicates=[dup.pk])
        now = timezone.now()
        self.assertNotIn(dup.pk, [x.pk for x, _w in control_report.taskless_inner(now - timedelta(hours=1), now + timedelta(hours=1))])
