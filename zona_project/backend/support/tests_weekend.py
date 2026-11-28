"""Dam olish kuni (28.11, egasi): odamga uzatilgan savolga qisqa xabar; mutaxassis dam kuni bezovta qilinmaydi, keyingi
ish kuni ertalab guruhda eslatiladi («dam olish kunida tushgan»)."""
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

from django.test import TestCase

from . import resolution, workload
from .models import Settings

TZ = ZoneInfo("Asia/Tashkent")
SAT = datetime(2026, 11, 28, 18, 0, tzinfo=TZ)   # shanba
SUN = datetime(2026, 11, 29, 11, 0, tzinfo=TZ)
MON = datetime(2026, 11, 30, 10, 0, tzinfo=TZ)


class WeekendTests(TestCase):
    def setUp(self):
        s = Settings.load()
        s.work_days, s.work_from, s.work_to = "0,1,2,3,4", 9, 19
        s.save()
        workload._HOURS["key"] = None

    def test_day_off_and_next_start(self):
        self.assertTrue(workload.is_day_off(SAT))
        self.assertTrue(workload.is_day_off(SUN))
        self.assertFalse(workload.is_day_off(MON))
        nxt = workload.next_work_start(SAT)
        self.assertEqual((nxt.weekday(), nxt.hour), (0, 9))
        self.assertEqual(workload.day_name(nxt), "dushanba")

    def test_offday_ack_short_and_clear(self):
        with mock.patch("support.workload.timezone.now", return_value=SAT):
            uz = workload.offday_ack("uz", "@StargroupSaid")
            ru = workload.offday_ack("ru", "")
        self.assertIn("dam olish kuni", uz)
        self.assertIn("o'zim qidirdim", uz)
        self.assertIn("dushanba kuni ertalab @StargroupSaid ga qayta eslataman", uz)
        self.assertIn("в понедельник утром напомню ответственному", ru)
        self.assertLess(len(uz), 260)

    def test_followups_silent_on_day_off(self):
        tg = mock.Mock()
        with mock.patch.object(resolution.Message.objects, "filter", side_effect=AssertionError("dam kuni so'ralmasin")):
            self.assertEqual(resolution.followups(tg, now=SUN), 0)
