"""AN40 (3) (PM 04.12 10:00 — taklif «HA»): getUpdates «read operation timed out» 03.12 17:56 dan ~73 marta, har biri aynan 13,04–13,11 s
(long-poll 8 s + 5 s HTTP chegarasi). Endi HTTP chegarasi 8 + 20 s — Telegram kech javob beradimi yoki ulanish osiladimi, farqlanadi;
long-poll'dan 2 s dan kech kelgan javob jurnalga «tg getUpdates kech»."""
import time
from unittest import mock

from django.test import SimpleTestCase

from . import telegram


class GetUpdatesTimeoutTests(SimpleTestCase):
    def test_http_timeout_is_poll_plus_4(self):
        # AN40 (4), PM 10.12: + 20 s o'lchov uchun edi (sababi IPv6 — AN40 (1), (2)); endi 8 + 4 s
        c = telegram.Client("1:x")
        with mock.patch.object(c, "call", return_value=[]) as call:
            c.get_updates(1)  # offset; long-poll — standart 8 s
        self.assertEqual((call.call_args.kwargs["timeout"], call.call_args.args[1]["timeout"]), (12, 8))
        self.assertEqual(telegram.GETUPDATES_SLACK, 4)

    def test_late_answer_logged_normal_poll_not(self):
        with self.assertLogs("support", level="WARNING") as logs:
            telegram._slow("getUpdates", time.monotonic() - 11.5, 0, 8)
            telegram._slow("getUpdates", time.monotonic() - 8.2, 0, 8)      # odatiy long-poll — yozilmaydi
            telegram._slow("sendMessage", time.monotonic() - 2.5, 0)
        self.assertEqual(len(logs.output), 2)
        self.assertIn("getUpdates kech", logs.output[0])
