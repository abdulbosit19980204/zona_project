"""Egasi 09.12: akkaunt almashish to'liq tarixi (qachon, qaysi qurilmada, qaysi akkaunt), akkaunt bo'yicha va umumiy statistika;
Claude desktop ilovasining haqiqiy limit foizi xodim ishtirokisiz (agent 1.4.0)."""
import json
from datetime import timedelta, timezone as dt_tz

dt_utc = dt_tz.utc

from django.test import TestCase
from django.utils import timezone

from . import services
from .models import AccountSpan, ClaudeAccount, Device, LimitSample, UsageHour
from . import tests as base

A = {"email": "a@star.uz", "account_uuid": "uuid-a", "organization_uuid": "org-a", "organization_name": "Star"}
B = {"email": "b@star.uz", "account_uuid": "uuid-b", "organization_uuid": "org-b", "organization_name": "Star B"}


def iso(t):
    return t.astimezone(dt_utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class AccountHistoryTests(TestCase):
    setUp, enroll, post = base.AiUsageTests.setUp, base.AiUsageTests.enroll, base.AiUsageTests.post  # yordamchilar (u yerdagi testlar qayta ishlamasin)

    def test_timeline_builds_switch_history_and_heartbeat_extends(self):
        _, token = self.enroll()
        now = timezone.now()
        t1, t2, t3 = now - timedelta(days=3), now - timedelta(days=2), now - timedelta(hours=5)
        body = {"agent_version": "1.4.0", "account": A,
                "timeline": [[iso(t1), "uuid-a"], [iso(t2), "uuid-b"], [iso(t3), "uuid-a"]],
                "accts": {"uuid-a": A, "uuid-b": B}}
        r = self.post("/api/aiusage/heartbeat/", token, body)
        self.assertEqual((r.status_code, r.data["timeline"], r.data["agent"]), (200, 3, "1.4.0"))
        spans = list(AccountSpan.objects.order_by("start"))
        self.assertEqual([s.account.email for s in spans], ["a@star.uz", "b@star.uz", "a@star.uz"])
        self.assertEqual((spans[0].end, spans[1].end), (spans[1].start, spans[2].start))        # davr keyingisigacha
        self.post("/api/aiusage/heartbeat/", token, body)                                           # qayta — takror yo'q
        self.assertEqual(AccountSpan.objects.count(), 3)
        self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.0", "account": B})      # almashdi → yangi davr
        self.assertEqual(AccountSpan.objects.order_by("-start").first().account.email, "b@star.uz")
        self.assertEqual(AccountSpan.objects.count(), 4)

    def test_old_agent_heartbeat_tracks_switches(self):
        _, token = self.enroll()
        for acc in (A, A, B):
            self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.3.1", "account": acc})
        self.assertEqual([s.account.email for s in AccountSpan.objects.order_by("start")], ["a@star.uz", "b@star.uz"])

    def test_desktop_plan_samples_set_real_percent(self):
        _, token = self.enroll()
        self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.0", "account": A})
        now = timezone.now()
        samples = [{"t": int((now - timedelta(hours=3)).timestamp() * 1000), "acct": "uuid-a", "org": "org-a", "sd": 12, "fh": 40},
                   {"t": int((now - timedelta(hours=1)).timestamp() * 1000), "acct": "uuid-a", "org": "org-a", "sd": 15},
                   {"t": int((now - timedelta(hours=1)).timestamp() * 1000), "acct": "", "org": "org-zzz", "sd": 99}]   # noma'lum — tashlanadi
        r = self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.0", "account": A, "plan_samples": samples})
        self.assertEqual(r.data["plan_samples"], 2)
        a = ClaudeAccount.objects.get(email="a@star.uz")
        self.assertEqual((a.week_pct, a.limits_source), (15, "desktop"))
        self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.0", "account": A, "plan_samples": samples})
        self.assertEqual(LimitSample.objects.filter(account=a).count(), 2)                          # takror yo'q
        ClaudeAccount.objects.filter(pk=a.pk).update(limits_at=now, week_pct=20, limits_source="status")  # yangiroq status satri
        old = [{"t": int((now - timedelta(minutes=30)).timestamp() * 1000), "acct": "uuid-a", "org": "org-a", "sd": 16}]
        self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.0", "account": A, "plan_samples": old})
        self.assertEqual(ClaudeAccount.objects.get(pk=a.pk).week_pct, 20)

    def test_history_and_stats_api(self):
        _, token = self.enroll()
        now = timezone.now()
        h_a, h_b = (now - timedelta(hours=30)).replace(minute=0, second=0, microsecond=0), (now - timedelta(hours=3)).replace(minute=0, second=0, microsecond=0)
        self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.0", "account": B, "accts": {"uuid-a": A, "uuid-b": B},
                                                     "timeline": [[iso(h_a - timedelta(hours=1)), "uuid-a"], [iso(h_b - timedelta(hours=1)), "uuid-b"]]})
        rows = [{"hour": h_a.isoformat(), "model": "claude-sonnet-5-5", "account": A, "input": 100, "output": 1000, "cache_write": 0,
                 "cache_read": 0, "requests": 2},
                {"hour": h_b.isoformat(), "model": "claude-sonnet-5-5", "account": B, "input": 10, "output": 500, "cache_write": 0,
                 "cache_read": 0, "requests": 1}]
        self.assertEqual(self.post("/api/aiusage/ingest/", token, {"rows": rows, "complete": True}).data["saved"], 2)
        r = self.admin.get("/api/aiusage/account-history/", {"days": 7})
        self.assertEqual(r.status_code, 200, r.content)
        items = r.data["items"]
        self.assertEqual([i["account"]["email"] for i in items], ["b@star.uz", "a@star.uz"])
        self.assertEqual((items[0]["switched_from"]["email"], items[0]["new_tokens"], items[1]["new_tokens"]), ("a@star.uz", 510, 1100))
        s = self.admin.get("/api/aiusage/account-stats/", {"days": 7}).data
        by = {x["account"]["email"]: x for x in s["accounts"]}
        self.assertEqual((by["a@star.uz"]["new_tokens"], by["a@star.uz"]["active_hours"], by["b@star.uz"]["switches"]), (1100, 1, 1))
        self.assertEqual((s["total"]["new_tokens"], s["total"]["accounts"], s["total"]["devices"]), (1610, 2, 1))
        viewer = self.c
        self.assertIn(viewer.get("/api/aiusage/account-stats/").status_code, (401, 403))
