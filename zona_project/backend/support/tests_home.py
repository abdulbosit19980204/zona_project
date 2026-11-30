"""Bosh sahifa — bot tahlili (KOORDINATSIYA K-1 / N8-3): bitta so'rovda hamma bo'lim; biri yiqilsa — qolgani ishlaydi."""
from unittest import mock

from django.test import TransactionTestCase

from .models import Message, Settings
from .tests_controls import ControlsBase


class HomeTests(ControlsBase):
    def test_home_payload_sections(self):
        Settings.load()
        Message.objects.create(bot=self.bot, chat_id=-1, message_id=1, kind=Message.QUESTION, stage="faq",
                               status=Message.ANSWERED, text="Vizit boshlanmayapti nima qilay")
        Message.objects.create(bot=self.bot, chat_id=-1, message_id=2, kind=Message.QUESTION, status=Message.ESCALATED,
                               text="Ilovada yangi bo'lim ko'rinmayapti nima qilish kerak")
        self.login("viewer")
        r = self.call("get", "support/home/?days=7")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        for k in ("questions", "levels", "staff", "prbc", "approvals", "ai", "connections"):
            self.assertIn(k, d)
        self.assertEqual((d["questions"]["total"], d["questions"]["bot"], d["questions"]["bot_pct"]), (2, 1, 50))
        self.assertEqual((d["levels"]["l1"], d["levels"]["l1_staff"]), (2, 1))
        self.assertEqual(d["connections"]["bots"][0]["name"], self.bot.name)
        self.assertIn("by_assignee", d["prbc"])

    def test_one_section_failing_does_not_break_page(self):
        self.login("viewer")
        with mock.patch("support.home.staff_block", side_effect=RuntimeError("x")):
            d = self.call("get", "support/home/").json()
        self.assertIsNone(d["staff"])
        self.assertIsNotNone(d["questions"])

    def test_anonymous_rejected(self):
        self.assertEqual(self.client.get("/api/support/home/").status_code, 401)


class HomeAnalyticsTests(ControlsBase):
    """H: GET /api/home/?from=&to= — davr, oldingi teng davr bilan farq, biznes foydasi, qatorlar, «+» / «−»."""

    def _q(self, n, days_ago=0, **kw):
        from datetime import timedelta

        from django.utils import timezone
        m = Message.objects.create(bot=self.bot, chat_id=-1, message_id=n, kind=Message.QUESTION, text=f"Savol {n} vizit ochilmayapti", **kw)
        if days_ago:
            Message.objects.filter(pk=m.pk).update(created_at=timezone.now() - timedelta(days=days_ago))
        return m

    def test_period_prev_and_business(self):
        from django.core.cache import cache
        cache.clear()
        Settings.load()
        self._q(1, stage="faq", status=Message.ANSWERED)
        self._q(2, stage="faq", status=Message.ANSWERED)
        self._q(3, status=Message.ESCALATED)
        self._q(4, days_ago=1, stage="faq", status=Message.ANSWERED)
        self._q(5, days_ago=1, status=Message.ESCALATED, resolution=Message.YES)
        self.login("viewer")
        r = self.call("get", "home/")  # standart — bugun; oldingi teng davr — kecha
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        self.assertTrue(d["period"]["hourly"])
        self.assertEqual(d["period"]["from"], d["period"]["to"])
        self.assertEqual((d["summary"]["total"], d["summary"]["bot"], d["summary"]["open"]), (3, 2, 1))
        self.assertEqual((d["prev_summary"]["total"], d["prev_summary"]["bot"], d["prev_summary"]["open"]), (2, 1, 0))
        self.assertEqual(d["business"]["bot_solved"]["value"], 2)
        self.assertEqual(d["business"]["bot_solved"]["prev"], 1)
        self.assertEqual(len(d["series"]), 24)
        self.assertEqual(sum(p["bot"] for p in d["series"]), 2)
        ch = {c["key"]: c for c in d["changes"]}
        self.assertEqual(ch["open"]["sign"], "-")  # ochiq 0 → 1 — yomon
        self.assertEqual(ch["questions"]["sign"], "~")  # savollar soni — betaraf
        for k in ("support", "prbc", "checks", "inventory", "ai"):
            self.assertIn(k, d["system"])
        self.assertIn("saved", d["formulas"])
        # eski bloklar ham shu davr uchun
        self.assertEqual(d["questions"]["total"], 3)

    def test_custom_range_daily_series(self):
        from django.utils import timezone
        self.login("viewer")
        today = timezone.localtime().date()
        frm = (today - __import__("datetime").timedelta(days=6)).isoformat()
        d = self.call("get", f"home/?from={frm}&to={today.isoformat()}").json()
        self.assertFalse(d["period"]["hourly"])
        self.assertEqual(d["period"]["days"], 7)
        self.assertEqual(len(d["series"]), 7)
        self.assertEqual(len(d["gaps"]["trend"]), 4)

    def test_hour_cost_gives_sum(self):
        from django.core.cache import cache
        cache.clear()
        s = Settings.load()
        s.hour_cost = 50000
        s.save()
        self._q(1, stage="faq", status=Message.ANSWERED)
        self.login("viewer")
        d = self.call("get", "home/").json()
        self.assertEqual(d["business"]["saved"]["hour_cost"], 50000)


class SwrTests(ControlsBase):
    def test_stale_value_returned_and_refreshed(self):
        import time

        from django.core.cache import cache

        from . import swr
        cache.clear()
        calls = []
        self.assertEqual(swr.get("t:k", lambda: calls.append(1) or "v1", fresh=60), "v1")
        self.assertEqual(swr.get("t:k", lambda: calls.append(1) or "v2", fresh=60), "v1")  # yangi — qayta hisoblanmaydi
        cache.set("t:k", {"at": time.time() - 120, "val": "old"}, 600)
        self.assertEqual(swr.get("t:k", lambda: "v3", fresh=60), "v3")  # test tranzaksiyasida — darhol
        self.assertEqual(len(calls), 1)

    def test_response_has_time_and_refreshing_flag(self):
        from django.core.cache import cache
        cache.clear()
        self.login("viewer")
        d = self.call("get", "home/").json()
        self.assertIn("generated_at", d)
        self.assertFalse(d["refreshing"])
        self.assertIn("cases_at", d["questions"])

    def test_warm_fills_today_and_week(self):
        from django.core.cache import cache

        from . import home, swr
        cache.clear()
        keys = home.warm()
        self.assertEqual(len(keys), 2)
        for k in keys:
            got = {}
            swr.get(k, lambda: self.fail("kesh bo'sh"), fresh=60, info=got)
            self.assertFalse(got["refreshing"])

    def test_warm_only_in_work_time(self):
        from datetime import datetime

        from . import home, workload
        workload._HOURS["key"] = None
        Settings.load()
        Settings.objects.update(work_from=9, work_to=18, work_days="0,1,2,3,4")
        at = lambda d, h: datetime(2026, 12, d, h, 30, tzinfo=workload.TZ)  # noqa: E731
        got = [home.warm_due(at(1, 8)), home.warm_due(at(1, 17)), home.warm_due(at(1, 18)), home.warm_due(at(1, 3)), home.warm_due(at(5, 12))]
        workload._HOURS["key"] = None
        self.assertEqual(got, [True, True, False, False, False])  # 05.12 — shanba


class SwrBackgroundTests(TransactionTestCase):
    """AN14: fon shoxi — tranzaksiyadan tashqarida eski qiymat darhol qaytadi, yangisi fon oqimida yoziladi."""

    def wait(self, name):
        import threading
        for t in threading.enumerate():
            if t.name == name:
                t.join(10)

    def test_stale_value_returned_then_refreshed_in_background(self):
        import time

        from django.core.cache import cache

        from . import swr
        cache.clear()
        cache.set("t:bg", {"at": time.time() - 13 * 3600, "val": "kechagi"}, swr.KEEP)
        info, calls = {}, []
        self.assertEqual(swr.get("t:bg", lambda: calls.append(1) or "yangi", fresh=60, info=info), "kechagi")  # kutmaydi
        self.assertTrue(info["refreshing"])
        self.wait("swr")
        info = {}
        self.assertEqual(swr.get("t:bg", lambda: self.fail("qayta hisob"), fresh=60, info=info), "yangi")
        self.assertEqual((calls, info["refreshing"]), ([1], False))
        self.assertGreaterEqual(swr.KEEP, 12 * 3600)

    def test_background_error_keeps_old_value_and_releases_lock(self):
        import time

        from django.core.cache import cache

        from . import swr
        cache.clear()
        cache.set("t:err", {"at": time.time() - 120, "val": "eski"}, 600)

        def boom():
            raise RuntimeError("x")
        with self.assertLogs("support", "ERROR"):
            self.assertEqual(swr.get("t:err", boom), "eski")
            self.wait("swr")
        self.assertIsNone(cache.get("t:err:lock"))
        self.assertEqual(cache.get("t:err")["val"], "eski")

    def test_cases_background_with_time(self):
        import time

        from django.core.cache import cache

        from . import cases
        from .models import Message
        cache.clear()
        info = {}
        qs = Message.objects.filter(kind=Message.QUESTION)
        self.assertIsNone(cases.cached(qs, "t", info=info))      # birinchi marta — kutmaydi
        self.assertTrue(info["refreshing"])
        self.wait("cases-count")
        info = {}
        self.assertEqual(cases.cached(qs, "t", info=info), (0, 0))
        self.assertFalse(info["refreshing"])
        self.assertLess(abs(info["at"] - time.time()), 30)
