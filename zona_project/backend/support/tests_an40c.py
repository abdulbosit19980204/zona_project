"""AN40 (3) / (4) (PM 10.12 17:00, P1): to'liq kunda send > 5 s — 2 (30068 — 28 680 ms, 30063 — 5 918 ms), «getUpdates kech» soatiga
≈ 5,7 (12–28 s). Kerak: (3) guruhga javob — qisqa muddat (5 s) + 1 qayta urinish, `timing.send_tries`; (4) getUpdates 8 + 4 s.
Prod o'lchovi (15.12, 5 kun): send > 5 s — 11 ta, ularning ko'pida Telegram sekin emas — «send» ichida PRBC / 1C tekshiruvlari
ham bor edi; endi ular alohida `timing.acc`."""
from unittest import mock

from django.test import SimpleTestCase

from . import engine, telegram
from .models import Bot, Message
from .runner import Progress
from .tests import FakeClient, group_msg
from .tests_v6 import FlowBase


class ClientTimeoutTests(SimpleTestCase):
    def test_final_edit_and_frame_are_short(self):
        c = telegram.Client("1:x")
        with mock.patch.object(c, "call", return_value={"message_id": 5}) as call:
            c.edit_text(-1, 5, "javob")
            c.edit_text(-1, 5, "kadr", quiet=True)
        final, frame = call.call_args_list
        self.assertEqual((final.kwargs["timeout"], final.kwargs["retries"]), (5, 1))
        self.assertEqual((frame.kwargs["timeout"], frame.kwargs["retries"]), (5, 0))

    def test_tries_are_counted(self):
        c = telegram.Client("1:x")
        ok = mock.MagicMock()
        ok.__enter__.return_value.read.return_value = b'{"ok": true, "result": {"message_id": 7}}'
        with mock.patch("support.telegram.urllib.request.urlopen", side_effect=[TimeoutError("timed out"), ok]), \
                mock.patch("support.telegram.time.sleep"), self.assertLogs("support", level="WARNING"):
            self.assertEqual(c.call("sendMessage", {"chat_id": 1}, timeout=5, retries=1), {"message_id": 7})
        self.assertEqual(c.last_tries(), 2)

    def test_lock_wait_is_short(self):
        self.assertLessEqual(Progress.LOCK_WAIT, 2.0)


class NetTg(FakeClient):
    """Tarmoq modeli: birinchi `fail` ta sendMessage chaqiruvi uziladi (Client.call ichidagi barcha urinishlar bilan)."""

    def __init__(self, fail=0, code=0):
        super().__init__()
        self.fail, self.code, self.calls, self._tries = fail, code, [], 0

    def send(self, chat_id, text, reply_to=None, buttons=None, html=True, timeout=None, retries=2, **kw):
        self.calls.append((timeout, retries))
        self._tries = retries + 1 if self.fail else 1
        if self.fail:
            self.fail -= 1
            raise telegram.TelegramError("Tarmoq xatosi: timed out", self.code)
        return super().send(chat_id, text, reply_to=reply_to, buttons=buttons, html=html, **kw)

    def edit_text(self, *a, **k):
        self._tries = 1
        return super().edit_text(*a, **k)

    def last_tries(self):
        return self._tries


class SafeSendTests(FlowBase):
    def handler(self, tg):
        h = self.h()
        h.tg = tg
        h._t_reply, h._send_tries = None, 0
        return h

    def test_default_is_short_with_one_retry(self):
        h = self.handler(NetTg())
        self.assertTrue(h._safe_send(-100, "javob", reply_to=5))
        self.assertEqual(h.tg.calls, [(5, 1)])
        self.assertEqual(h._send_tries, 1)

    def test_two_short_tries_fail_then_last_chance(self):
        h = self.handler(NetTg(fail=1))
        with self.assertLogs("support", level="WARNING") as logs:
            self.assertTrue(h._safe_send(-100, "javob", reply_to=5))
        self.assertEqual(h.tg.calls, [(5, 1), (12, 0)])  # javob yo'qolmaydi: oxirgi urinish uzunroq
        self.assertEqual(h._send_tries, 3)
        self.assertIn("oxirgi urinish", logs.output[0])

    def test_api_error_no_last_chance(self):
        h = self.handler(NetTg(fail=1, code=400))
        with self.assertLogs("support", level="WARNING"):
            self.assertIsNone(h._safe_send(-100, "javob", reply_to=5))
        self.assertEqual(h.tg.calls, [(5, 1)])
        self.assertIn("sendMessage", Bot.objects.get(pk=self.bot.pk).last_error)

    def test_explicit_short_ack_keeps_its_limit(self):
        h = self.handler(NetTg(fail=1))
        with self.assertLogs("support", level="WARNING"):
            self.assertIsNone(h._safe_send(-100, "qabul qilindi", reply_to=5, timeout=5, retries=1))
        self.assertEqual(h.tg.calls, [(5, 1)])


class TimingTests(FlowBase):
    def test_timing_has_acc_and_send_tries(self):
        self.tg = NetTg()

        def fake(*a, **k):
            return engine.Decision("ai", None, 80, "Ilovani qayta oching.", False, [])
        with mock.patch("support.runner.engine.decide", side_effect=fake):
            self.h().handle(group_msg(1, 701, "Ilova ochilmayapti nima qilay"))
        t = Message.objects.get(message_id=1, chat_id=-100).timing
        self.assertIn("acc", t)  # PRBC / 1C tekshiruvlari alohida
        self.assertIn("send", t)
        self.assertEqual(t.get("send_tries"), 1)
