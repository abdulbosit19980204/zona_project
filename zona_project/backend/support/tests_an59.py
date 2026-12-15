"""AN59 / AN53 (PM 09.12, 10.12; P1): rasm yuklash va OCR muddatsiz edi — 30037 `media` 25,1 s, 30068 `ocr` 25,3 s (reply 62,4 s),
29805 ocr 18,1 s + media 11,8 s; 30323 `d_ai` 9,8 s (model 4,5 s). Prod 15.12 (5 kun): media > 8 s — 9, ocr > 8 s — 6, d_ai > 8,5 s — 1,
reply > 20 s — 9. Endi: yuklash jami 8 s (aniq matnli savol) / 20 s (rasmsiz javob bo'lmaydi), izohsiz rasmda OCR ko'pi bilan 10 s
(tanilgan ekran yoki matn + qizil yozuv bo'lsa — usiz javob, OCR keyin); nima sekinligi — timing.m_* va d_ai_ex / d_ai_run."""
import time
from unittest import mock

from django.test import SimpleTestCase, TestCase

from . import engine, stopwatch, telegram
from .models import Message, Settings
from .runner import MODE_LIVE, MEDIA_PHOTO_SECONDS, MEDIA_TEXT_SECONDS
from .tests import FakeClient, group_msg
from .tests_v6 import FlowBase


class DownloadDeadlineTests(SimpleTestCase):
    def test_deadline_stops_retries(self):
        c = telegram.Client("1:x")
        info = {"file_size": 10, "file_path": "photos/a.jpg"}
        with mock.patch.object(c, "call", return_value=info), \
                mock.patch("support.telegram.urllib.request.urlopen", side_effect=TimeoutError("timed out")) as op:
            t = time.monotonic()
            with self.assertRaises(telegram.TelegramError) as e:
                c.download("f", deadline=1.2)
            self.assertLess(time.monotonic() - t, 1.5)
        self.assertIn("muddat", str(e.exception))
        self.assertLessEqual(max(x.kwargs["timeout"] for x in op.call_args_list), 1.2)
        st = c.last_download()
        self.assertEqual((st.get("late"), st.get("tries")), (1, 1))

    def test_no_deadline_unchanged(self):
        c = telegram.Client("1:x")
        ok = mock.MagicMock()
        ok.__enter__.return_value.read.return_value = b"0123456789"
        with mock.patch.object(c, "call", return_value={"file_size": 10, "file_path": "a.jpg"}) as call, \
                mock.patch("support.telegram.urllib.request.urlopen", return_value=ok) as op:
            self.assertEqual(c.download("f"), b"0123456789")
        self.assertEqual((call.call_args.kwargs["timeout"], call.call_args.kwargs["retries"]), (8, 3))
        self.assertEqual(op.call_args.kwargs["timeout"], 10)
        self.assertEqual(c.last_download().get("tries"), 1)


class DlTg(FakeClient):
    def __init__(self):
        super().__init__()
        self.deadlines = []

    def download(self, file_id, max_bytes=0, **kw):
        self.deadlines.append(kw.get("deadline"))
        return super().download(file_id, max_bytes)

    def last_download(self):
        return {"file": 120, "dl": 340, "tries": 1}


class MediaDeadlineTests(FlowBase):
    def test_deadline_by_text(self):
        h = self.h()
        q = Message(text="Tochka moderatsiyadan o'tmayapti, Navoiy SR3 da ID 5521")
        self.assertEqual(h._media_deadline(q, MODE_LIVE), MEDIA_TEXT_SECONDS)
        self.assertEqual(h._media_deadline(Message(text=""), MODE_LIVE), MEDIA_PHOTO_SECONDS)
        self.assertEqual(h._media_deadline(Message(text="Ishlamayapti"), MODE_LIVE), MEDIA_PHOTO_SECONDS)  # faqat alomat — rasm kerak
        h.history = True
        self.assertIsNone(h._media_deadline(q, MODE_LIVE))

    def test_flow_passes_deadline_and_records_parts(self):
        Settings.objects.update(merge_window=0)
        self.tg = DlTg()
        with mock.patch("support.runner.ocr.read_text", return_value="Нет в маршруте"), \
                mock.patch("support.runner.ocr.red_text", return_value=""), \
                mock.patch("support.runner.vision.match", return_value=(None, 64, None)):
            self.h().handle(group_msg(611, 3470, "", photo=True))
        q = Message.objects.get(message_id=611, chat_id=-100)
        self.assertEqual(self.tg.deadlines, [MEDIA_PHOTO_SECONDS])
        t = q.timing or {}
        self.assertEqual((t.get("m_file"), t.get("m_dl"), t.get("m_tries")), (120, 340, 1))
        self.assertIn("m_match", t)


class PhotoOcrWaitTests(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.load()
        Settings.objects.update(merge_window=0)

    def slow_ocr(self, data):
        time.sleep(1.2)
        return "Ошибка 95 Недостаточно покрытия склада"

    def test_alert_and_short_text_do_not_wait_full_ocr(self):
        h = self.h()
        h.bg_ocr = True
        with mock.patch("support.runner.ocr.read_text", side_effect=self.slow_ocr), \
                mock.patch("support.runner.ocr.red_text", return_value="Ошибка 95"), \
                mock.patch("support.runner.OCR_PHOTO_WAIT", 0.3), \
                mock.patch("support.runner.engine.decide", return_value=engine.Decision("ai", None, 0, "", True, [])), \
                mock.patch("support.runner.vision.match", return_value=(None, 64, None)), self.assertLogs("support", level="WARNING") as logs:
            h.handle(group_msg(612, 3471, "??", photo=True))
        q = Message.objects.get(message_id=612, chat_id=-100)
        t = q.timing or {}
        self.assertEqual(t.get("ocr_late"), 1)
        self.assertLess(t.get("ocr", 0), 1000)                      # javobdan oldin to'liq OCR (1,2 s) kutilmadi
        self.assertEqual(q.ocr_text, "Ошибка 95 Недостаточно покрытия склада")  # keyin o'qildi
        self.assertTrue(any("OCR" in x and "tugamadi" in x for x in logs.output))

    def test_photo_without_anything_still_waits(self):
        h = self.h()
        h.bg_ocr = True
        with mock.patch("support.runner.ocr.read_text", side_effect=self.slow_ocr), \
                mock.patch("support.runner.ocr.red_text", return_value=""), \
                mock.patch("support.runner.OCR_PHOTO_WAIT", 0.3), \
                mock.patch("support.runner.vision.match", return_value=(None, 64, None)):
            h.handle(group_msg(613, 3472, "", photo=True))
        q = Message.objects.get(message_id=613, chat_id=-100)
        self.assertNotIn("ocr_late", q.timing or {})
        self.assertEqual(q.ocr_text, "Ошибка 95 Недостаточно покрытия склада")  # savol bo'sh qolmadi — OCR kutildi


class AiSpanTests(TestCase):
    def test_ai_parts_are_measured(self):
        s = mock.Mock(ai_enabled=True)
        with stopwatch.collect() as spans, mock.patch.object(engine, "ai_quota_left", return_value=5), \
                mock.patch.object(engine, "staff_examples", wraps=lambda q: []), \
                mock.patch("zona.ai.service.run", return_value=({"answer": "Ilovani yangilang", "confidence": 0.9}, {})), \
                mock.patch.object(engine, "operators_now", return_value=False), mock.patch.object(engine, "owner_line", return_value=""):
            out = engine.ai_answer("Ilova ochilmayapti", "uz", [], None, s)
        self.assertEqual(out["text"][:8], "Ilovani ")
        self.assertIn("ai", spans)
        self.assertIn("ai_run", spans)
        self.assertLessEqual(spans["ai_run"], spans["ai"])
