"""Egasi 09.12: akkaunt almashish to'liq tarixi (qachon, qaysi qurilmada, qaysi akkaunt), akkaunt bo'yicha va umumiy statistika;
Claude desktop ilovasining haqiqiy limit foizi xodim ishtirokisiz (agent 1.4.0)."""
import json
from datetime import timedelta, timezone as dt_tz

dt_utc = dt_tz.utc

from django.test import TestCase
from django.utils import timezone

from . import services
from .models import AccountSpan, ClaudeAccount, Device, LimitSample, UsageHour
from . import tests as base, views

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
        self.assertEqual((r.status_code, r.data["timeline"], r.data["agent"]), (200, 3, views.AGENT_VERSION))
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


class DesktopAccountTests(TestCase):
    """Jahongir (09.12): Claude Code'ga kirilmagan, faqat desktop ilova — qurilma akkaunti desktop'dagi uuid'dan; administrator uni
    qo'lda qo'shilgan korporativ yozuvga (claude@ / pro2.claude@) birlashtiradi — sarf, tarix, foiz o'sha yozuvga o'tadi."""
    setUp, enroll, post = base.AiUsageTests.setUp, base.AiUsageTests.enroll, base.AiUsageTests.post

    def test_desktop_only_device_gets_account_and_merge(self):
        _, token = self.enroll()
        desk = {"account_uuid": "uuid-desk", "organization_uuid": "org-team"}
        r = self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.1", "account": {}, "desktop_account": desk,
                                                         "plan_samples": [{"t": int(timezone.now().timestamp() * 1000) - 60000, "acct": "uuid-desk",
                                                                           "org": "org-team", "sd": 33}]})
        self.assertEqual(r.status_code, 200, r.content)
        ph = ClaudeAccount.objects.get(account_uuid="uuid-desk")
        self.assertEqual((ph.email, Device.objects.get().account_id, ph.week_pct), ("uuid:uuid-desk", ph.pk, 33))
        h = timezone.now().replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
        UsageHour.objects.create(device=Device.objects.get(), account=ph, hour=h, model="claude-sonnet-5-5", source="log", output=100)
        corp = ClaudeAccount.objects.create(email="claude@stargroup.uz", manual=True, plan="team_standard")
        r = self.admin.post(f"/api/aiusage/accounts/{ph.pk}/merge/", {"into": corp.pk}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        corp.refresh_from_db()
        self.assertEqual((corp.account_uuid, corp.organization_uuid, corp.week_pct), ("uuid-desk", "org-team", 33))
        self.assertFalse(ClaudeAccount.objects.filter(email="uuid:uuid-desk").exists())
        self.assertEqual((UsageHour.objects.get().account_id, Device.objects.get().account_id, AccountSpan.objects.get().account_id), (corp.pk, corp.pk, corp.pk))
        self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.1", "account": {}, "desktop_account": desk})   # keyingi signal
        self.assertEqual(ClaudeAccount.objects.filter(account_uuid="uuid-desk").count(), 1)                          # yangi «uuid:» yo'q


class DesktopBesideCliTests(TestCase):
    """Ulug'bek (09.12): Claude Code'da shaxsiy akkaunt, desktop ilovada boshqa (korporativ) — ikkalasi ko'rinsin."""
    setUp, enroll, post = base.AiUsageTests.setUp, base.AiUsageTests.enroll, base.AiUsageTests.post

    def test_desktop_account_recorded_in_diag(self):
        _, token = self.enroll()
        self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.1", "account": A, "diag": {"stage": "done"},
                                                     "desktop_account": {"account_uuid": "uuid-corp", "organization_uuid": "org-team"}})
        d = Device.objects.get()
        self.assertEqual((d.account.email, d.diag.get("desktop_account")), ("a@star.uz", "uuid:uuid-corp"))
        ClaudeAccount.objects.filter(account_uuid="uuid-corp").update(email="pro2.claude@stargroup.uz")
        self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.1", "account": A, "diag": {"stage": "done"},
                                                     "desktop_account": {"account_uuid": "uuid-corp", "organization_uuid": "org-team"}})
        self.assertEqual(Device.objects.get().diag.get("desktop_account"), "pro2.claude@stargroup.uz")


class EmailCollisionTests(TestCase):
    """13.12 10:30 dan 488 ta 500 (UNIQUE aiusage_claudeaccount.email): Ulug'bekning desktop akkaunti uuid:c361f9bb… bo'lib qolgan,
    keyin Claude Code'da o'sha akkaunt email bilan keldi — email esa qo'lda qo'shilgan pro2.claude@ yozuvida. Endi birlashadi."""
    setUp, enroll, post = base.AiUsageTests.setUp, base.AiUsageTests.enroll, base.AiUsageTests.post

    def test_placeholder_merges_into_manual_email_account(self):
        _, token = self.enroll()
        self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.1", "account": {}, "diag": {"stage": "done"},
                                                     "desktop_account": {"account_uuid": "uuid-c361", "organization_uuid": "org-team"}})
        corp = ClaudeAccount.objects.create(email="pro2.claude@stargroup.uz", manual=True, plan="team_premium")
        acc = {"email": "PRO2.claude@stargroup.uz", "account_uuid": "uuid-c361", "organization_uuid": "org-team", "organization_name": "Stargroup"}
        r = self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.1", "account": acc, "timeline": [[iso(timezone.now()), "uuid-c361"]],
                                                         "accts": {"uuid-c361": acc}})
        self.assertEqual(r.status_code, 200, r.content)
        h = (timezone.now() - timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        r = self.post("/api/aiusage/ingest/", token, {"rows": [{"hour": h.isoformat(), "model": "claude-sonnet-5-5", "account": acc, "output": 50}],
                                                      "complete": True})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(ClaudeAccount.objects.filter(email__startswith="uuid:").exists())
        corp.refresh_from_db()
        self.assertEqual((corp.account_uuid, Device.objects.get().account_id, UsageHour.objects.get().account_id), ("uuid-c361", corp.pk, corp.pk))

    def test_email_taken_by_other_real_account_no_crash(self):
        """uuid bo'yicha boshqa (haqiqiy) akkaunt, email esa boshqa yozuvda — xato yo'q, uuid bo'yicha yozuv qoladi, email o'zgarmaydi."""
        ClaudeAccount.objects.create(email="x@star.uz", account_uuid="uuid-1")
        ClaudeAccount.objects.create(email="y@star.uz", account_uuid="uuid-2")
        b = services.account_for("x@star.uz", "uuid-2")
        self.assertEqual((b.email, ClaudeAccount.objects.count()), ("y@star.uz", 2))


class AccountSeenTests(TestCase):
    """Egasi 14.12: noma'lum akkaunt qayerda ko'ringani — qurilma, egasi, manba, IP; emailni administrator o'zi yozishi mumkin."""
    setUp, enroll, post = base.AiUsageTests.setUp, base.AiUsageTests.enroll, base.AiUsageTests.post

    def test_seen_recorded_and_email_set_directly(self):
        _, token = self.enroll()
        desk = {"account_uuid": "uuid-j", "organization_uuid": "org-team"}
        for _ in range(2):
            self.c.post("/api/aiusage/heartbeat/", json.dumps({"agent_version": "1.4.1", "account": A, "diag": {"stage": "done"},
                                                                "desktop_account": desk}),
                        content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}", REMOTE_ADDR="194.93.24.90")
        from .models import AccountSeen
        ph = ClaudeAccount.objects.get(account_uuid="uuid-j")
        row = AccountSeen.objects.get(account=ph)
        self.assertEqual((row.source, row.ip, row.count, row.device.hostname), ("desktop", "194.93.24.90", 2, "PC-1"))
        self.assertTrue(AccountSeen.objects.filter(account__email="a@star.uz", source="cli").exists())
        lim = self.admin.get("/api/aiusage/limits/").data
        item = next(x for x in lim if x["id"] == ph.pk)
        self.assertEqual((item["seen"][0]["source"], item["seen"][0]["ip"]), ("desktop", "194.93.24.90"))
        r = self.admin.post(f"/api/aiusage/accounts/{ph.pk}/merge/", {"email": "Jahongir.Claude@stargroup.uz"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(ClaudeAccount.objects.get(pk=ph.pk).email, "jahongir.claude@stargroup.uz")
        self.assertEqual(self.admin.post(f"/api/aiusage/accounts/{ph.pk}/merge/", {"email": "boshqa@stargroup.uz"}, format="json").status_code, 400)

    def test_merge_moves_seen_rows(self):
        _, token = self.enroll()
        self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.4.1", "account": {}, "desktop_account": {"account_uuid": "uuid-u"}, "diag": {}})
        ph = ClaudeAccount.objects.get(account_uuid="uuid-u")
        corp = ClaudeAccount.objects.create(email="pro2.claude@stargroup.uz", manual=True)
        self.admin.post(f"/api/aiusage/accounts/{ph.pk}/merge/", {"into": corp.pk}, format="json")
        from .models import AccountSeen
        self.assertEqual(set(AccountSeen.objects.values_list("account__email", flat=True)), {"pro2.claude@stargroup.uz"})
