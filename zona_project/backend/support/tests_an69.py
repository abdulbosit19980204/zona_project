"""AN69 (PM 14.12 10:00): 30307 (COSMOPROF, Валихан) — «Не могу добавить новую точку» + PRBC «Заполните профиль … Выполнено 0 из 2 … Номер
телефона … E-mail» → umumiy FAQ 2435 («qaysi ilovada qo'shyapsiz?») va TASK-3871 Xusniddinga. Endi: triggerida «Заполните профиль» bo'lgan
standart bo'lsa — u, vazifa yo'q; agent «to'ldirdim, baribir ochilmadi» desa — Xusniddinga vazifa. Standart yo'q bo'lsa — avvalgidek."""
from unittest import mock

from zona.models import Member

from . import engine, systems
from .models import Entry, Message, Settings, SupportTask
from .tests import group_msg
from .tests_v6 import FlowBase

OCR = ("PRBC\nЗаполните профиль\nВыполнено 0 из 2\nНомер телефона\nПривяжите номер через Telegram\nE-mail\nВведите e-mail\n"
       "Сохранить e-mail")
TEXT = "Не могу добавить новую точку"


class ProfileFillTests(FlowBase):
    def setUp(self):
        super().setUp()
        self.xus = Member.objects.create(name="Xusniddin", role="IT", level="L1", telegram="ganiyevxusniddin")
        self.faq = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Yangi nuqta qo'sha olmayapman",
                                        questions=["Не могу добавить новую точку", "yangi nuqta qo'sholmayapman"],
                                        answer="Qaysi ilovada qo'shyapsiz?", responsible=self.xus, creates_task=True)
        s = Settings.load()
        s.ai_enabled = s.ai_primary = False
        s.tasks_enabled, s.task_all_escalated, s.task_mode, s.merge_window = True, True, "api", 0
        s.category_owners = {"prbc_outlet": self.xus.pk, "login": self.xus.pk}
        s.save()

    def standard(self):
        return Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, title="PRBC: profilni to'ldiring",
                                    triggers=["Заполните профиль"], answer="Profilingizni to'ldiring: telefon va e-mail.",
                                    responsible=self.xus, creates_task=False)

    def ask(self, mid, text, ocr, reply_to=None):
        with mock.patch("support.runner.ocr.read_text", return_value=ocr), mock.patch("support.runner.ocr.red_text", return_value=""):
            self.h().handle(group_msg(mid, 701, text, photo=bool(ocr), reply_to=reply_to))
        return Message.objects.filter(message_id=mid, chat_id=-100).first()

    def test_detect(self):
        self.assertTrue(systems.profile_fill(OCR))
        self.assertFalse(systems.profile_fill("Заполните профиль"))  # hisobsiz — boshqa ekran bo'lishi mumkin

    def test_30307_standard_no_task(self):
        st = self.standard()
        d = engine.decide(TEXT + "\n" + OCR, "ru", text=TEXT, ocr=OCR)
        self.assertEqual((d.entry, d.needs_human), (st, False))
        q = self.ask(1, TEXT, OCR)
        self.assertEqual(q.entry_id, st.pk)
        self.assertFalse(SupportTask.objects.exists())

    def test_filled_but_still_fails_goes_to_xusniddin(self):
        self.standard()
        q = self.ask(1, TEXT, OCR)
        q.refresh_from_db()
        self.ask(2, "To'ldirdim, baribir qo'sha olmayapman", "", reply_to=q.bot_reply_id)
        st = SupportTask.objects.get(message=q)
        self.assertEqual(st.assignee, "ganiyevxusniddin")

    def test_without_standard_as_before(self):
        d = engine.decide(TEXT + "\n" + OCR, "ru", text=TEXT, ocr=OCR)
        self.assertNotEqual(getattr(d.entry, "title", ""), "PRBC: profilni to'ldiring")
