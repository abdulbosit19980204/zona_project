"""AN63 (PM 11.12 17:00): 30146 (J&J, Adilova Umida) — «Bot ishlamayabdi» + «Ошибка. Не удалось загрузить PRBC. net::ERR_QUIC_PROTOCOL_ERROR»
→ entry 300 «Server ishlamayapti yoki javob bermayapti» (faq, 80) → TASK-3816 egasiga (@uzdev7). Endi: PRBC mini-ilova xatosi — kirish toifasi
(Xusniddin), 300 emas; «1C server ishlamayapti» (matn) — 300 avvalgidek."""
from unittest import mock

from zona.models import Member

from . import engine, systems
from .models import Entry, Message, Settings, SupportTask
from .tests import group_msg
from .tests_v6 import FlowBase

OCR = "Ошибка\nНе удалось загрузить PRBC.\nnet::ERR_QUIC_PROTOCOL_ERROR\nПовторить"


class PrbcLoadErrorTests(FlowBase):
    def setUp(self):
        super().setUp()
        self.xus = Member.objects.create(name="Xusniddin", role="IT", level="L1", telegram="ganiyevxusniddin")
        owner = Member.objects.create(name="Abdulbosit", role="Dev", level="L2", telegram="uzdev7")
        self.e300 = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Server ishlamayapti yoki javob bermayapti",
                                         questions=["Server ishlamayapti", "1C server ishlamayapti", "Bot ishlamayabdi"],
                                         answer="Server tekshiriladi.", responsible=owner, creates_task=True)
        s = Settings.load()
        s.ai_enabled = s.ai_primary = False
        s.tasks_enabled, s.task_all_escalated, s.task_mode, s.merge_window = True, True, "api", 0
        s.category_owners = {"login": self.xus.pk, "prbc_outlet": self.xus.pk}
        s.save()

    def test_detect_and_decide(self):
        self.assertEqual(systems.outage_key(OCR), "prbc_load")
        d = engine.decide("Bot ishlamayabdi\n" + OCR, "uz", text="Bot ishlamayabdi", ocr=OCR)
        self.assertNotEqual(d.entry, self.e300)
        self.assertEqual([r["name"] for r in d.responsible], ["Xusniddin"])
        self.assertTrue(engine.symptom_only("Bot ishlamayabdi"))

    def test_30146_flow_task_to_xusniddin(self):
        with mock.patch("support.runner.ocr.read_text", return_value=OCR), mock.patch("support.runner.ocr.red_text", return_value=""):
            self.h().handle(group_msg(1, 701, "Bot ishlamayabdi", photo=True))
        q = Message.objects.get(message_id=1, chat_id=-100)
        self.assertNotEqual(q.entry_id, self.e300.pk)
        self.assertEqual(SupportTask.objects.get(message=q).assignee, "ganiyevxusniddin")

    def test_server_text_keeps_300(self):
        d = engine.decide("1C server ishlamayapti", "uz", text="1C server ishlamayapti")
        self.assertEqual(d.entry, self.e300)
