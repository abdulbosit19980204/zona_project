import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from zona.models import Profile

from . import services
from .models import ClaudeAccount, Device, UsageHour

ACC = {"email": "Ali@Star.uz", "account_uuid": "acc-1", "organization_uuid": "org-1", "organization_name": "StarGroup"}


def hour(h_ago=1):
    return (timezone.now() - timedelta(hours=h_ago)).replace(minute=0, second=0, microsecond=0)


class AiUsageTests(TestCase):
    def setUp(self):
        u = get_user_model().objects.create_user("boss", password="x")
        Profile.objects.update_or_create(user=u, defaults={"role": Profile.ADMIN})
        self.admin = APIClient()
        self.admin.force_authenticate(u)
        self.c = APIClient()

    def enroll(self, **extra):
        code = self.admin.post("/api/aiusage/enroll-codes/", {"platform": "windows"}, format="json").data["code"]
        r = self.c.post("/api/aiusage/enroll/", json.dumps({"code": code, "hostname": "PC-1", "os_user": "ali", "os": "Windows 11",
                                                            "platform": "windows", "serial": "SN12345", **extra}), content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        return code, r.data["token"]

    def post(self, url, token, body):
        return self.c.post(url, json.dumps(body), content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}")

    def test_enroll_code_once_and_revoked_token(self):
        code, token = self.enroll()
        r = self.c.post("/api/aiusage/enroll/", json.dumps({"code": code}), content_type="application/json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.post("/api/aiusage/heartbeat/", token, {"agent_version": "1.0"}).status_code, 200)
        d = Device.objects.get()
        self.assertNotIn(token, d.token_hash)
        self.admin.delete(f"/api/aiusage/devices/{d.pk}/")
        self.assertEqual(self.post("/api/aiusage/heartbeat/", token, {}).status_code, 401)
        self.assertEqual(self.post("/api/aiusage/heartbeat/", "yolgon", {}).status_code, 401)

    def test_log_ingest_idempotent_and_no_text(self):
        _, token = self.enroll()
        row = {"hour": hour().isoformat(), "model": "claude-opus-5-5", "account": ACC, "input": 10, "output": 1000, "cache_write": 2000,
               "cache_write_1h": 500, "cache_read": 1_000_000, "requests": 3, "content": "maxfiy matn", "prompt": "yo'q"}
        for _ in range(2):
            self.assertEqual(self.post("/api/aiusage/ingest/", token, {"rows": [row]}).data["saved"], 1)
        u = UsageHour.objects.get()
        self.assertEqual((u.output, u.cache_read, u.requests, u.source), (1000, 1_000_000, 3, "log"))
        # 10*4 + 1000*20 + 1500*5 + 500*8 + 1e6*0.2 = 231 540 → $0.23154
        self.assertEqual(str(u.cost_usd), "0.231540")
        a = ClaudeAccount.objects.get()
        self.assertEqual((a.email, a.organization_name), ("ali@star.uz", "StarGroup"))
        self.assertFalse(any("maxfiy" in str(v) for v in UsageHour.objects.values().first().values()))

    def test_old_and_future_rows_rejected(self):
        _, token = self.enroll()
        rows = [{"hour": (timezone.now() + timedelta(days=1)).isoformat(), "model": "m", "output": 1},
                {"hour": (timezone.now() - timedelta(days=10)).isoformat(), "model": "m", "output": 1}]
        self.assertEqual(self.post("/api/aiusage/ingest/", token, {"rows": rows}).data, {"saved": 0, "skipped": 2})
        self.assertEqual(self.post("/api/aiusage/ingest/", token, {"rows": rows[1:], "backfill": True}).data["saved"], 1)

    def otlp(self, value, temporality=1, typ="output", start="1"):
        t = int(timezone.now().timestamp() * 1e9)
        return {"resourceMetrics": [{"resource": {"attributes": [{"key": "device.id", "value": {"stringValue": "x"}}]}, "scopeMetrics": [{"metrics": [
            {"name": "claude_code.token.usage", "unit": "tokens", "sum": {"aggregationTemporality": temporality, "dataPoints": [
                {"attributes": [{"key": "type", "value": {"stringValue": typ}}, {"key": "model", "value": {"stringValue": "claude-sonnet-5-5"}},
                                {"key": "user.email", "value": {"stringValue": "ali@star.uz"}}, {"key": "session.id", "value": {"stringValue": "s1"}}],
                 "startTimeUnixNano": start, "timeUnixNano": str(t), "asDouble": value}]}},
            {"name": "claude_code.lines_of_code.count", "sum": {"dataPoints": []}}]}]}]}

    def test_otlp_delta_cumulative_and_precedence(self):
        _, token = self.enroll()
        self.post("/api/aiusage/otlp/v1/metrics", token, self.otlp(100))
        self.post("/api/aiusage/otlp/v1/metrics", token, self.otlp(50))
        self.assertEqual(UsageHour.objects.get(source="otel").output, 150)
        for v in (200, 260):  # cumulative: 200, keyin +60
            self.post("/api/aiusage/otlp/v1/metrics", token, self.otlp(v, temporality=2, typ="input"))
        self.assertEqual(UsageHour.objects.get(source="otel").input, 260)
        self.assertTrue(Device.objects.get().otel_enabled)
        # shu soat log ham kelsa — hisobotda faqat OTel (ikki marta sanalmaydi)
        h = timezone.now().replace(minute=0, second=0, microsecond=0)
        self.post("/api/aiusage/ingest/", token, {"rows": [{"hour": h.isoformat(), "model": "claude-sonnet-5-5", "account": ACC, "output": 999}]})
        s = self.admin.get("/api/aiusage/summary/?period=day").data
        self.assertEqual(s["total"]["output"], 150)
        self.assertEqual(self.c.post("/api/aiusage/otlp/v1/metrics", b"\x00", content_type="application/x-protobuf",
                                     HTTP_AUTHORIZATION=f"Bearer {token}").status_code, 415)

    def test_inventory_match_and_panel_access(self):
        from inventory.models import Branch, DeviceType, Item
        b = Branch.objects.create(code="AIU", name="AI test filiali")
        t = DeviceType.objects.create(name="AI test noutbuk")
        it = Item.objects.create(inv_number="INV-1", branch=b, device_type=t, serial="SN12345")
        self.enroll()
        self.assertEqual(Device.objects.get().inv_item_id, it.pk)
        viewer = get_user_model().objects.create_user("v", password="x")
        c = APIClient()
        c.force_authenticate(viewer)
        self.assertEqual(c.get("/api/aiusage/devices/").status_code, 403)
        self.assertEqual(self.c.get("/api/aiusage/devices/").status_code, 401)

    def test_scripts_and_rate_limit(self):
        r = self.c.get("/api/aiusage/install.ps1", HTTP_HOST="foydali.xisobchim.uz", secure=True)
        body = r.content.decode("utf-8")
        self.assertNotEqual(body[:1], chr(0xFEFF))  # scriptblock sifatida ishlaydi — BOM bo'lmasin
        self.assertEqual(self.c.get("/api/aiusage/agent.ps1").content.decode("utf-8")[:1], chr(0xFEFF))  # faylga yoziladi — BOM kerak
        self.assertIn("$Base = 'https://foydali.xisobchim.uz'", body)
        self.assertNotIn("__BASE__", self.c.get("/api/aiusage/install.sh").content.decode())
        self.assertEqual(self.c.get("/api/aiusage/agent.js").status_code, 200)
        from django.core.cache import cache
        cache.clear()
        _, token = self.enroll()
        codes = [self.post("/api/aiusage/heartbeat/", token, {}).status_code for _ in range(32)]
        self.assertEqual(codes.count(429), 2)

    def test_timeseries(self):
        _, token = self.enroll()
        self.post("/api/aiusage/ingest/", token, {"rows": [{"hour": hour(2).isoformat(), "model": "claude-opus-5-5", "account": ACC, "output": 5},
                                                           {"hour": hour(3).isoformat(), "model": "claude-haiku-5-5", "account": ACC, "output": 7}]})
        pts = self.admin.get("/api/aiusage/timeseries/?days=2&step=hour").data["points"]
        self.assertEqual(sorted(p["output"] for p in pts), [5, 7])
        self.assertEqual(services.cost("claude-haiku-5-5", output=1_000_000), services.cost("haiku", output=1_000_000))
