"""AN64 (PM 12.12): 30225 (11.12 19:48, ish vaqtidan keyin, «Aksiya / skidka chiqmayapti» + katalog) — bot hudud va pozivnoy so'radi, agent
javob bermadi; 12.12 10:14 da hamon `new` / `ask`, vazifa yo'q. Talab: `ask_timeout` o'tgach (ish vaqtidan tashqarida — keyingi ish boshidan)
savol `escalated` va toifa egasiga (ichki) bitta vazifa; EXT toifada — vazifasiz."""
from datetime import datetime
from unittest import mock

from django.utils import timezone

from . import clarify, workload
from .models import Message, Settings, SupportTask
from .tests_an21 import Base, OCR28851, T28851

TZ = workload.TZ


class AfterHoursAskTests(Base):
    def setUp(self):
        super().setUp()
        Settings.objects.update(work_from=9, work_to=18, work_days="0,1,2,3,4")
        workload._HOURS["key"] = None

    def test_30225_evening_ask_times_out_next_morning(self):
        eve = datetime(2026, 12, 10, 19, 48, tzinfo=TZ)        # payshanba kechqurun
        with mock.patch("django.utils.timezone.now", return_value=eve):
            q = self.ask(T28851, ocr=OCR28851)
        self.assertEqual((q.stage, q.status), ("ask", Message.NEW))
        self.assertEqual(timezone.localtime(q.next_ask_at).date(), datetime(2026, 12, 11).date())
        self.assertEqual(timezone.localtime(q.next_ask_at).hour, 9)
        night = datetime(2026, 12, 11, 2, 0, tzinfo=TZ)
        with mock.patch("django.utils.timezone.now", return_value=night):
            self.assertEqual(clarify.timeouts(self.h()), 0)                    # tunda — hali muddat emas
        morning = datetime(2026, 12, 11, 9, 20, tzinfo=TZ)
        with mock.patch("django.utils.timezone.now", return_value=morning):
            self.assertEqual(clarify.timeouts(self.h()), 1)
        q.refresh_from_db()
        st = SupportTask.objects.get(message=q)
        self.assertEqual((q.status, st.assignee), (Message.ESCALATED, "StargroupSaid"))
        self.assertIn("Bot so'radi, agent javob bermadi", st.text)
