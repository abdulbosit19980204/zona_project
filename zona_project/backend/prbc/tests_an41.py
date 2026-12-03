"""AN41 (PM 03.12 10:40): yo'naltirish «ish» deb sanalmasin — 28978 (Said «Обратитесь к супервайзеру») «Vazifasiz ichki ish: Saidabror»
bo'lib chiqqan; TASK-3485 (29015) — bog'lanmagan @stargroupUlugbek («Buni buxalteriyaga berish kerak») ishi Xusniddinga tushgan.
Yo'naltirish — vazifa emas; @ichki xodim ko'rsatilsa — unga staff-mention; bog'lanmagan xodim javobi — vazifa boshqaga tushirilmaydi,
hisobotda «PRBC'da bog'lanmagan ijrochi» qatorida."""
from datetime import timedelta

from django.utils import timezone

from support import control_report
from support import tasks as st_tasks
from support.models import Message, SupportTask, TgUser
from zona.models import Member, TeamContact

from .tests_an35 import Base


class RedirectTests(Base):
    def setUp(self):
        super().setUp()
        dev = Member.objects.create(name="Dasturchilar jamoasi", role="T", department=self.said.department, level="L3", is_team=True)
        self.u_ulug = TgUser.objects.create(tg_id=8110, name="Ulug'bek", username="stargroupUlugbek",
                                            contact=TeamContact.objects.create(member=dev, name="Ulug'bek", telegram="stargroupUlugbek"))

    def test_reply_kind_redirects(self):
        for t in ("Обратитесь к супервайзеру", "bu savol manga tegishli emas", "Supervayzeringizga murojaat qiling", "это не ко мне",
                  "Не по адресу", "Обращайтесь в бухгалтерию", "Buni buxalteriyaga berish kerak", "Saidabrorga yozing",
                  "Kilent malumotlari bilan detalni @StargroupSaid ga yozing"):
            self.assertEqual(st_tasks.reply_kind(t), "", t)
        for t in ("Проверьте", "☑️", "✅✅✅ chiqib qayta kriing", "Супервайзер меняет день визита в 1С, агент сам не может"):
            self.assertEqual(st_tasks.reply_kind(t), "done", t)

    def test_28978_redirect_no_task_and_not_in_report(self):
        q = self.bot_answered("Здравствуйте нужно удалить точку sr2 Urgench", resolution=Message.YES)
        self.assertIsNone(self.say(q, self.u_said, "Обратитесь к супервайзеру"))
        now = timezone.now()
        self.assertNotIn(q.pk, [x.pk for x, _w in control_report.taskless_inner(now - timedelta(hours=1), now + timedelta(hours=1))])

    def test_redirect_with_internal_mention_goes_to_mentioned(self):
        q = self.bot_answered("Klient ma'lumotlari noto'g'ri, qayta ulash kerak")
        st = self.say(q, self.u_it, "Kilent malumotlari bilan detalni @StargroupSaid ga yozing")
        self.assertEqual((st.assignee, st.reason), ("StargroupSaid", "staff-mention:Saidabror"))  # Xusniddinga Done yo'q

    def test_29015_unbound_staff_no_task_but_reported(self):
        q = self.question("Akt sverka 1C da chiqmayapti")                                  # toifasiz — avval Xusniddinga tushardi
        self.assertIsNone(self.say(q, self.u_ulug, "Buni buxalteriyaga berish kerak"))
        q2 = self.bot_answered("1C da hujjat o'tmayapti", category="")
        self.assertIsNone(self.say(q2, self.u_ulug, "Hujjatni qayta o'tkazdim, endi chiqadi"))
        self.assertFalse(SupportTask.objects.exists())
        self.assertTrue(st_tasks.unbound_staff(self.u_ulug))
        self.assertFalse(st_tasks.unbound_staff(self.u_it))                                # operatori bor
        self.assertFalse(st_tasks.unbound_staff(self.u_guzel))                             # tashqi jamoa
        now = timezone.now()
        lines = control_report._unbound_lines(now - timedelta(hours=1), now + timedelta(hours=1))
        self.assertIn("@stargroupUlugbek — 1 savolga javob (vazifasiz)", lines[0])         # yo'naltirish sanalmaydi
