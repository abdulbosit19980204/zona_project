"""PM 15.12 17:00 savollari: (1) «send» ichidagi Telegram vaqti alohida (s_net / s_wait / s_calls), rasmli javob tahririga qisqa
muddat va «sekin» yozuvi; (2) xodim javoblari namunalari keshi yangi javobda to'liq qayta qurilmaydi (30634: d_ai_ex 2,7 s)."""
import io
import json
from unittest import mock

from django.test import TestCase

from . import engine, telegram
from .models import Bot, Group, Message, TgUser


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TgStatsTests(TestCase):
    def test_stats_and_media_timeouts(self):
        tg = telegram.Client("x")
        seen = []

        def fake_open(req, timeout=None):
            seen.append((req.full_url.rsplit("/", 1)[-1], timeout))
            return _Resp(json.dumps({"ok": True, "result": {"message_id": 1}}).encode())
        with mock.patch("urllib.request.urlopen", fake_open):
            tg.stats_begin()
            tg.edit_media(-1, 5, {"kind": "photo", "file_id": "F"}, "cap")
            tg.edit_media(-1, 5, {"kind": "photo", "data": b"123", "name": "a.jpg"}, "cap")
            st = tg.stats_end()
        self.assertEqual(seen, [("editMessageMedia", telegram.ANSWER_TIMEOUT), ("editMessageMedia", telegram.ANSWER_MEDIA_TIMEOUT)])
        self.assertEqual(st["calls"], 2)
        self.assertIn("net", st)
        self.assertEqual(tg.stats_end(), {})  # yopilgan — keyingi chaqiruvlar yig'ilmaydi


class StaffExamplesCacheTests(TestCase):
    def setUp(self):
        engine._STAFF.update(key=None, rows=[], max=0, built=0)
        bot = Bot.objects.create(name="b")
        self.g = Group.objects.create(bot=bot, chat_id=-1, title="ROP", mode="live")
        self.u = TgUser.objects.create(tg_id=5, name="Agent")
        self.n = 0

    def pair(self, q_text, a_text):
        self.n += 1
        q = Message.objects.create(bot=self.g.bot, group=self.g, chat_id=-1, message_id=self.n * 2, user=self.u,
                                   kind=Message.QUESTION, text=q_text)
        Message.objects.create(bot=self.g.bot, group=self.g, chat_id=-1, message_id=self.n * 2 + 1, user=self.u,
                               kind=Message.STAFF, text=a_text, question=q)

    def test_new_answer_added_without_full_rebuild(self):
        self.pair("aksiya chiqmayapti alpen gold", "Limit tugagan, ertaga yangilanadi albatta")
        self.assertTrue(engine.staff_examples("aksiya chiqmayapti alpen gold"))
        built = engine._STAFF["built"]
        self.pair("marshrut bo'sh chiqyapti bugun", "Marshrutni supervayzer qayta biriktiradi")
        got = engine.staff_examples("marshrut bo'sh chiqyapti bugun")
        self.assertEqual(engine._STAFF["built"], built)  # to'liq qayta qurilmadi
        self.assertEqual(len(engine._STAFF["rows"]), 2)
        self.assertEqual(got[0][1], "Marshrutni supervayzer qayta biriktiradi")
