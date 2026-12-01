"""AN10 qo'shimcha (PM 01.12): qizil yozuv (alert) javobni 5 s dan ortiq to'smaydi; decide bosqichlari vaqti timing'da."""
import time
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from django.test import TestCase

from . import engine, runner, stopwatch
from .models import Bot, Message, Settings


class AlertLimitTests(TestCase):
    def handler(self, executor):
        h = runner.Handler.__new__(runner.Handler)
        h.executor, h.history, h.settings, h.timing = executor, False, Settings.load(), {}
        h._media_bytes = lambda q, m: b"x"
        return h

    def test_alert_does_not_block_answer(self):
        bot = Bot.objects.create(name="A")
        q = Message.objects.create(bot=bot, chat_id=-1, message_id=1, kind=Message.QUESTION, text="x")
        with ThreadPoolExecutor(1) as pool, mock.patch.object(runner, "ALERT_SECONDS", 0.2), \
                mock.patch.object(runner.ocr, "red_text", side_effect=lambda d, timeout=15: time.sleep(1) or "Ошибка"):
            h = self.handler(pool)
            t = time.monotonic()
            h._alert(q, mock.Mock(prev_alert=None))
            self.assertLess(time.monotonic() - t, 0.8)
            self.assertEqual((q.alert_text, h.timing.get("alert_late")), ("", 1))

    def test_alert_in_time(self):
        q = mock.Mock(alert_text="")
        with ThreadPoolExecutor(1) as pool, mock.patch.object(runner.ocr, "red_text", return_value="Ошибка") as rt:
            self.handler(pool)._alert(q, mock.Mock(prev_alert=None))
        self.assertEqual(q.alert_text, "Ошибка")
        self.assertEqual(rt.call_args.kwargs["timeout"], runner.ALERT_SECONDS)


class StopwatchTests(TestCase):
    def test_spans_are_collected(self):
        with stopwatch.collect() as d:
            engine.match_faq("vizit boshlanmayapti", [])
            stopwatch.add("ai", 12)
        self.assertEqual(set(d), {"faq", "ai"})
        engine.match_faq("vizit", [])  # yig'ilmayotganda — xatosiz
