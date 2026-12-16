import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from zona.models import Profile

from . import services, views
from .models import ClaudeAccount, Device, UsageHour, UsageSlice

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
        # shu soat log ham kelsa — bitta, to'liqroq manba olinadi (ikki marta sanalmaydi: 999, 1149 emas)
        h = timezone.now().replace(minute=0, second=0, microsecond=0)
        self.post("/api/aiusage/ingest/", token, {"rows": [{"hour": h.isoformat(), "model": "claude-sonnet-5-5", "account": ACC, "output": 999}]})
        s = self.admin.get("/api/aiusage/summary/?period=day").data
        self.assertEqual(s["total"]["output"], 999)
        self.assertEqual(self.c.post("/api/aiusage/otlp/v1/metrics", b"\x00", content_type="application/x-protobuf",
                                     HTTP_AUTHORIZATION=f"Bearer {token}").status_code, 415)

    def test_panel_access(self):
        self.enroll()
        self.assertIsNone(Device.objects.get().inv_item_id)  # inventarga bog'lanmaydi
        viewer = get_user_model().objects.create_user("v", password="x")
        c = APIClient()
        c.force_authenticate(viewer)
        self.assertEqual(c.get("/api/aiusage/devices/").status_code, 403)
        self.assertEqual(self.c.get("/api/aiusage/devices/").status_code, 401)

    def register(self, **kw):
        from django.core.cache import cache
        cache.clear()
        body = {"first_name": "Ali", "last_name": "Valiyev", "email": "Ali.V@StarGroup.uz", "telegram": "@ali_valiyev", "password": "Kuchli-parol-2026"} | kw
        return self.c.post("/api/aiusage/register/", body, format="json")

    def test_register_and_only_own_devices(self):
        r = self.register(email="ali@gmail.com")
        self.assertIn("email", r.data)
        self.assertIn("telegram", self.register(telegram="ab").data)
        r = self.register()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["user"]["role"], "aiusage")
        self.assertEqual(self.register(telegram="@boshqa_user").status_code, 400)  # email band
        me = get_user_model().objects.get(username="ali.v@stargroup.uz")
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        # o'zi kod oladi -> qurilma unga tegishli
        code = c.post("/api/aiusage/me/enroll-codes/", {"platform": "windows"}, format="json").data["code"]
        tok = self.c.post("/api/aiusage/enroll/", json.dumps({"code": code, "hostname": "ALI-PC"}), content_type="application/json").data["token"]
        _, other = self.enroll()  # administrator ulagan boshqa qurilma
        for t, out in ((tok, 5), (other, 7)):
            self.post("/api/aiusage/ingest/", t, {"rows": [{"hour": hour(2).isoformat(), "model": "claude-opus-5-5", "account": ACC, "output": out}]})
        mine = c.get("/api/aiusage/me/devices/").data
        self.assertEqual([d["hostname"] for d in mine], ["ALI-PC"])
        self.assertEqual(mine[0]["account"]["email"], "ali@star.uz")
        self.assertNotIn("last_ip", mine[0])
        self.assertEqual([p["output"] for p in c.get("/api/aiusage/me/timeseries/?days=2").data["points"]], [5])
        self.assertEqual(c.get("/api/aiusage/me/summary/?period=week").data["total"]["output"], 5)
        self.assertEqual(len(c.get("/api/aiusage/me/accounts/").data), 1)
        theirs = Device.objects.exclude(owner=me).get()
        self.assertEqual(c.delete(f"/api/aiusage/me/devices/{theirs.pk}/").status_code, 404)
        # boshqa modullar yopiq
        for url in ("/api/aiusage/devices/", "/api/aiusage/summary/", "/api/aiusage/users/", "/api/members/", "/api/home/", "/api/inventory/items/", "/api/inventory/bootstrap/", "/api/prbc/tasks/", "/api/nsi/bootstrap/",
                    "/api/support/stats/"):
            self.assertEqual(c.get(url).status_code, 403, url)
        self.assertEqual(c.get("/api/state/").json()["members"], [])  # Mas'uliyat tuzilmasi berilmaydi
        self.assertEqual(c.delete(f"/api/aiusage/me/devices/{Device.objects.get(owner=me).pk}/").status_code, 200)

    def test_account_switch_not_double_counted(self):
        _, token = self.enroll()
        row = {"hour": hour(1).isoformat(), "model": "claude-opus-5-5", "account": ACC, "output": 10}
        self.post("/api/aiusage/ingest/", token, {"rows": [row]})
        self.post("/api/aiusage/ingest/", token, {"rows": [row | {"output": 15, "account": {"email": "b@star.uz"}}]})
        self.assertEqual(list(UsageHour.objects.values_list("output", flat=True)), [15])
        self.post("/api/aiusage/heartbeat/", token, {"account": {"email": "c@star.uz", "account_uuid": "acc-c"}})
        self.assertEqual(Device.objects.get().account.email, "c@star.uz")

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

    def test_slices_limits_breakdown_planning_and_reinstall(self):
        _, token = self.enroll(machine_guid="G-1", os_user="ali")
        h = hour(2).isoformat()
        sl = [{"hour": h, "dim": "project", "key": "zona_project", "model": "claude-opus-5-5", "output": 100, "input": 10},
              {"hour": h, "dim": "tool", "key": "skill:dataviz", "model": "claude-opus-5-5", "output": 40},
              {"hour": h, "dim": "bad", "key": "x", "model": "m", "output": 1}]
        r = self.post("/api/aiusage/ingest/", token, {"slices": sl})
        self.assertEqual(r.data["slices"], 2)
        self.post("/api/aiusage/ingest/", token, {"slices": sl[:1]})  # qayta yuborish — ustidan yoziladi
        self.assertEqual(UsageSlice.objects.count(), 2)
        bd = self.admin.get("/api/aiusage/breakdown/?dim=project&days=2").data["items"]
        self.assertEqual((bd[0]["key"], bd[0]["new_tokens"]), ("zona_project", 110))
        # limit: status satri ma'lumoti heartbeat bilan
        now = int(timezone.now().timestamp())
        lim = {"seven_day": {"used_percentage": 84.2, "resets_at": now + 3 * 86400}, "five_hour": {"used_percentage": 21, "resets_at": now + 3600},
               "captured_at": now}
        self.post("/api/aiusage/heartbeat/", token, {"account": ACC, "limits": lim})
        a = ClaudeAccount.objects.get()
        self.assertEqual((a.week_pct, a.five_pct), (84.2, 21.0))
        acc = [x for x in self.admin.get("/api/aiusage/limits/").data if x["email"] == "ali@star.uz"][0]
        self.assertEqual((acc["limits"]["pct"], acc["limits"]["pct_source"]), (84.2, "real"))
        self.assertEqual(acc["limits"]["five_pct"], 21.0)
        old = {**lim, "captured_at": now - 86400}  # eski ma'lumot yangisini bosmaydi
        self.post("/api/aiusage/heartbeat/", token, {"account": ACC, "limits": old})
        self.assertEqual(ClaudeAccount.objects.get().week_pct, 84.2)
        self.post("/api/aiusage/ingest/", token, {"rows": [{"hour": h, "model": "claude-opus-5-5", "account": ACC, "output": 500}]})
        ClaudeAccount.objects.update(plan="max")
        self.assertGreater(services.calibrate(ClaudeAccount.objects.get()), 0)  # limit = sarf / haqiqiy foiz
        plan = self.admin.get("/api/aiusage/planning/").data
        self.assertEqual(plan["people"][0]["this_week"], 500)
        self.assertIn(plan["people"][0]["suggest"], plan["limits"])
        # shu kompyuter qayta ulansa — yangi yozuv qo'shilmaydi, ikki marta sanalmaydi
        _, token2 = self.enroll(machine_guid="G-1", os_user="ali")
        self.post("/api/aiusage/ingest/", token2, {"rows": [{"hour": h, "model": "claude-opus-5-5", "account": ACC, "output": 500}]})
        self.assertEqual(Device.objects.count(), 1)
        self.assertEqual(sum(UsageHour.objects.values_list("output", flat=True)), 500)
        self.assertEqual(self.post("/api/aiusage/heartbeat/", token, {}).status_code, 401)
        self.assertEqual(self.post("/api/aiusage/heartbeat/", token2, {}).data["agent"], views.AGENT_VERSION)
        # agent o'z-o'zini tekshiruvi: faqat ma'lum kalitlar saqlanadi
        self.post("/api/aiusage/heartbeat/", token2, {"diag": {"stage": "crash", "oauth": False, "jsonl": "12", "error": "x @5", "path": "C:/Users/secret"}})
        dg = Device.objects.get().diag
        self.assertEqual((dg["stage"], dg["oauth"], dg["jsonl"], dg["error"]), ("crash", False, 12, "x @5"))
        self.assertNotIn("path", dg)

    def test_one_machine_one_record_owner_change_dedupe_and_analytics(self):
        U = get_user_model()
        a, b = U.objects.create_user("a@stargroup.uz"), U.objects.create_user("b@stargroup.uz")
        ca, cb = APIClient(), APIClient()
        ca.force_authenticate(a)
        cb.force_authenticate(b)

        def enroll_as(c, **kw):
            code = c.post("/api/aiusage/me/enroll-codes/", {}, format="json").data["code"]
            return self.c.post("/api/aiusage/enroll/", json.dumps({"code": code, "hostname": "PC-9", "machine_guid": "G-9", **kw}),
                               content_type="application/json").data
        r1 = enroll_as(ca)
        self.assertFalse(r1["existing"])
        r2 = enroll_as(ca, os_user="boshqa")  # o'sha egasi, boshqa Windows foydalanuvchisi ham — bitta yozuv
        self.assertTrue(r2["existing"])
        self.assertFalse(r2["owner_conflict"])
        self.assertEqual(Device.objects.count(), 1)
        r3 = enroll_as(cb)  # boshqa xodim: egasi darhol almashmaydi, taklif
        self.assertTrue(r3["owner_conflict"])
        d = Device.objects.get()
        self.assertEqual((d.owner_id, d.pending_owner_id), (a.pk, b.pk))
        self.assertEqual(cb.get("/api/aiusage/me/devices/").data[0]["pending_owner"]["id"], b.pk)
        self.assertIsNone(cb.get("/api/aiusage/me/devices/").data[0]["usage"])  # tasdiqlanmaguncha sarf ko'rinmaydi
        self.assertEqual(ca.post(f"/api/aiusage/me/devices/{d.pk}/owner/", {"action": "accept"}, format="json").status_code, 400)
        self.assertEqual(cb.post(f"/api/aiusage/me/devices/{d.pk}/owner/", {"action": "accept"}, format="json").status_code, 200)
        d.refresh_from_db()
        self.assertEqual((d.owner_id, d.pending_owner_id), (b.pk, None))
        # eski dublikatlar (oldingi versiya): birlashtiriladi, soat ikki marta sanalmaydi
        h = hour(3)
        for i in range(2):
            x = Device.objects.create(hostname="OLD", machine_guid="G-OLD", status="revoked" if i == 0 else "active")
            UsageHour.objects.create(device=x, hour=h, model="m", source="log", output=100, cost_usd=1)
        UsageHour.objects.create(device=x, hour=hour(4), model="m", source="log", output=50, cost_usd=1)
        self.assertEqual(services.dedupe_all(), 1)
        self.assertEqual(Device.objects.filter(machine_guid="G-OLD").count(), 1)
        self.assertEqual(sum(UsageHour.objects.filter(device__machine_guid="G-OLD").values_list("output", flat=True)), 150)
        # erkin analitika
        r = self.admin.get("/api/aiusage/analytics/?step=hour&group=device&metric=output&from=" + (timezone.now() - timedelta(hours=6)).date().isoformat())
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["total"]["output"], 150)
        self.assertEqual(sum(sum(v) for v in r.data["data"].values()), 150)
        self.assertEqual(self.admin.get("/api/aiusage/analytics/?step=week&group=project").status_code, 200)
        self.assertEqual(cb.get("/api/aiusage/me/analytics/").data["total"]["output"], 0)
        # qo'lda haqiqiy foiz (claude.ai) → kalibrovka
        acc = ClaudeAccount.objects.create(email="x@y.z", plan="pro")
        UsageHour.objects.filter(device__machine_guid="G-OLD").update(account=acc)
        resets = (timezone.now() + timedelta(days=2)).isoformat()
        r = self.admin.patch(f"/api/aiusage/accounts/{acc.pk}/", {"real_week_pct": 50, "real_week_resets_at": resets}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["limits"]["limit_usd"], 4.0)  # $2 sarf / 50%
        self.assertEqual(r.data["limits"]["pct"], 50)

    def test_two_accounts_sessions_inventory_and_usage_cache(self):
        _, token = self.enroll(machine_guid="G-7")
        h = hour(2).isoformat()
        b = {"email": "work@team.uz", "account_uuid": "acc-2", "organization_name": "Team"}
        # bitta soatda ikki akkaunt (almashtirib ishlatilgan) — ikkalasi alohida saqlanadi
        rows = [{"hour": h, "model": "claude-opus-5-5", "account": ACC, "output": 100}, {"hour": h, "model": "claude-opus-5-5", "account": b, "output": 40}]
        self.post("/api/aiusage/ingest/", token, {"rows": rows, "complete": True})
        self.assertEqual(sorted(UsageHour.objects.values_list("output", flat=True)), [40, 100])
        self.post("/api/aiusage/ingest/", token, {"rows": rows[:1], "complete": True})  # soat qayta hisoblandi: b qatori endi yo'q
        self.assertEqual(list(UsageHour.objects.values_list("output", flat=True)), [100])
        # sessiyalar
        s = {"id": "s-1", "project": "zona_project", "account": b, "first": h, "last": h, "requests": 3, "output": 50, "input": 5,
             "models": {"claude-opus-5-5": 55}, "tools": {"chat": 55}, "entrypoint": "claude-desktop"}
        self.assertEqual(self.post("/api/aiusage/ingest/", token, {"sessions": [s]}).data["sessions"], 1)
        self.post("/api/aiusage/ingest/", token, {"sessions": [s | {"output": 70}]})
        from .models import ClaudeSession, DeviceInventory
        self.assertEqual(ClaudeSession.objects.get().output, 70)
        # inventar: faqat o'zgargan bo'limlar; sir nomli maydonlar tashlanadi
        inv = {"skills": [{"name": "dataviz", "uses": 3}], "mcp": [{"name": "browser", "type": "http", "env": {"API_KEY": "x"}, "token": "y"}]}
        r = self.post("/api/aiusage/inventory/", token, {"sections": inv, "hashes": {"skills": "h1", "mcp": "h2", "plugins": "h3"}})
        self.assertEqual(r.data["resend"], ["plugins"])
        self.assertEqual(DeviceInventory.objects.get().sections["mcp"], [{"name": "browser", "type": "http"}])
        r = self.post("/api/aiusage/inventory/", token, {"sections": {}, "hashes": {"skills": "h1", "mcp": "h2"}})
        self.assertEqual(r.data["resend"], [])
        dev = Device.objects.get()
        p = self.admin.get(f"/api/aiusage/profile/?device={dev.pk}").data
        self.assertEqual(p["devices"][0]["inventory"]["skills"][0]["name"], "dataviz")
        self.assertEqual(p["sessions"][0]["account"], "work@team.uz")
        self.assertEqual(self.admin.get("/api/aiusage/people/").data[0]["skills"], 1)
        # Claude Code keshidagi haqiqiy foiz — account_uuid bo'yicha to'g'ri akkauntga; tarif o'zi aniqlanadi
        now = timezone.now()
        cache_ = {"account_uuid": "acc-2", "fetched_at": int(now.timestamp() * 1000), "seven_day": {"utilization": 25, "resets_at": (now + timedelta(days=2)).isoformat()},
                  "breakdown": [{"key": "claude_code", "percent": 90, "percent_of_limit": 22}]}
        self.post("/api/aiusage/heartbeat/", token, {"account": b, "usage_cache": cache_, "plan_info": {"organization_type": "claude_max", "rate_tier": "default_claude_max_20x"}})
        w = ClaudeAccount.objects.get(account_uuid="acc-2")
        self.assertEqual((w.week_pct, w.limits_source, w.plan, w.rate_tier), (25.0, "cache", "max", "default_claude_max_20x"))
        self.assertEqual(w.usage_breakdown[0]["key"], "claude_code")
        self.assertIsNone(ClaudeAccount.objects.get(account_uuid="acc-1").week_pct)

    def test_desktop_app_sessions_joined_with_usage(self):
        """1.5.0: Claude desktop ilovasi — sozlamalar va sessiyalar; token / $ Claude Code logidan (cli id), akkaunt uuid bo'yicha."""
        _, token = self.enroll(machine_guid="G-D")
        h = hour(2).isoformat()
        self.post("/api/aiusage/ingest/", token, {"rows": [{"hour": h, "model": "claude-opus-5-5", "account": ACC, "output": 10}], "complete": True})
        self.post("/api/aiusage/ingest/", token, {"sessions": [{"id": "cli-1", "project": "zona_project", "account": ACC, "first": h, "last": h,
                                                                "requests": 4, "output": 300, "input": 20, "models": {"claude-opus-5-5": 320}}]})
        now_ms = int(timezone.now().timestamp() * 1000)
        app = {"version": "19.9903.1", "locale": "en-US", "prefs": {"ccdScheduledTasksEnabled": True}, "connectors": ["PRBC", "Gmail"], "scheduled": []}
        ds = [{"id": "local_a", "cli": "cli-1", "acct": "acc-1", "title": "Hisobot", "model": "claude-opus-5-5", "turns": 12, "last": now_ms, "created": now_ms - 60000,
               "sched": "foydali-tungi-qabul", "status": "completed", "conn_used": [{"name": "PRBC", "calls": 3}], "token_cache": "x"},
              {"id": "local_b", "cli": "cli-x", "acct": "acc-zzz", "title": "Limit", "error": "You've hit your weekly limit", "last": now_ms - 3600000},
              {"id": "local_old", "cli": "", "acct": "acc-1", "title": "Eski", "last": now_ms - 40 * 86400000}]
        r = self.post("/api/aiusage/inventory/", token, {"sections": {"desktop": app, "desktop_sessions": ds}, "hashes": {"desktop": "d1", "desktop_sessions": "d2"}})
        self.assertEqual(r.data["resend"], [])
        dev = Device.objects.get()
        p = self.admin.get(f"/api/aiusage/profile/?device={dev.pk}").data
        inv = p["devices"][0]["inventory"]
        self.assertEqual(inv["desktop"]["connectors"], ["PRBC", "Gmail"])
        self.assertNotIn("desktop_sessions", inv)  # alohida ro'yxatda (token bilan)
        d = {x["id"]: x for x in p["desktop"]}
        self.assertEqual(list(d), ["local_a", "local_b"])  # 30 kundan eskisi chiqmaydi, oxirgisi tepada
        a = d["local_a"]
        self.assertEqual((a["account"], a["requests"], a["new_tokens"], a["turns"], a["sched"]), ("ali@star.uz", 4, 320, 12, "foydali-tungi-qabul"))
        self.assertGreater(a["cost_usd"], 0)
        self.assertNotIn("token_cache", a)
        self.assertEqual((d["local_b"]["account"], d["local_b"]["requests"], d["local_b"]["error"]), (None, None, "You've hit your weekly limit"))
        self.assertEqual(self.admin.get("/api/aiusage/people/").data[0]["desktop_7d"], 2)

    def test_owner_suggestion_assign_and_account_week_by_device(self):
        from django.contrib.auth import get_user_model
        _, t1 = self.enroll(machine_guid="G-A", hostname="BLACKTIGER", os_user="BlackTiger", serial="S-A")
        _, t2 = self.enroll(machine_guid="G-B", hostname="BLACKTIGER-PC", os_user="BlackTiger", serial="S-B")
        d1, d2 = Device.objects.get(machine_guid="G-A"), Device.objects.get(machine_guid="G-B")
        boss = get_user_model().objects.create_user("emp", "emp@stargroup.uz", "x", first_name="Emp")
        d1.owner = boss
        d1.save()
        # egasiz qurilmaga taklif: shu Windows foydalanuvchisi egasining boshqa qurilmasi
        rows = {r["id"]: r for r in self.admin.get("/api/aiusage/devices/").data}
        self.assertEqual(rows[d2.pk]["owner_suggest"]["id"], boss.pk)
        self.assertNotIn("owner_suggest", rows[d1.pk])
        self.assertEqual(self.admin.patch(f"/api/aiusage/devices/{d2.pk}/", {"owner": boss.pk}, format="json").status_code, 200)
        # bitta akkaunt ikki qurilmada: akkaunt haftasi = qurilmalar yig'indisi; xodim profili ikkala qurilma va analitikasi bilan
        h = hour(1).isoformat()
        self.post("/api/aiusage/ingest/", t1, {"rows": [{"hour": h, "model": "claude-opus-5-5", "account": ACC, "output": 1000}], "complete": True})
        self.post("/api/aiusage/ingest/", t2, {"rows": [{"hour": h, "model": "claude-opus-5-5", "account": ACC, "output": 3000}], "complete": True})
        acc = ClaudeAccount.objects.get()
        acc.week_pct, acc.week_resets_at, acc.limits_at, acc.limits_source = 10, timezone.now() + timedelta(days=3), timezone.now(), "cache"
        acc.save()
        p = self.admin.get(f"/api/aiusage/profile/?owner={boss.pk}").data
        self.assertEqual(len(p["devices"]), 2)
        a = p["accounts"][0]
        self.assertAlmostEqual(sum(x["cost_usd"] for x in a["week_devices"]), a["limits"]["used_usd"], places=1)
        self.assertEqual([x["new_tokens"] for x in a["week_devices"]], [3000, 1000])
        an = self.admin.get(f"/api/aiusage/analytics/?owner={boss.pk}&group=device&step=day&from={hour(48).isoformat()}").data
        self.assertEqual(an["total"]["new_tokens"], 4000)
        self.assertEqual(self.admin.get("/api/aiusage/analytics/?owner=none").data["total"]["new_tokens"], 0)

    def test_revoked_device_kept_and_leadership_report(self):
        _, tok = self.enroll(machine_guid="G-R")
        h = hour(1).isoformat()
        self.post("/api/aiusage/ingest/", tok, {"rows": [{"hour": h, "model": "claude-opus-5-5", "account": ACC, "output": 500}], "complete": True,
                                                "slices": [{"hour": h, "dim": "tool", "key": "dataviz", "model": "claude-opus-5-5", "output": 500}]})
        d = Device.objects.get()
        self.admin.delete(f"/api/aiusage/devices/{d.pk}/")
        d.refresh_from_db()
        self.assertEqual(d.status, Device.REVOKED)
        self.assertEqual(UsageHour.objects.filter(device=d).count(), 1)  # tarix o'chmaydi
        self.assertEqual(self.admin.get(f"/api/aiusage/profile/?device={d.pk}").data["devices"][0]["status"], Device.REVOKED)
        pp = self.admin.get("/api/aiusage/people/").data[0]
        self.assertTrue(pp["devices"][0]["revoked"])
        self.assertEqual(pp["week"]["new_tokens"], 500)
        f = (timezone.localdate() - timedelta(days=2)).isoformat()
        r = self.admin.get(f"/api/aiusage/report/?from={f}").data
        self.assertEqual(r["total"]["new_tokens"], 500)
        self.assertTrue(r["devices"][0]["revoked"])
        self.assertEqual(r["people"][0]["devices"][0]["revoked"], True)
        self.assertEqual(r["months"][-1]["new_tokens"], 500)
        x = self.admin.get(f"/api/aiusage/report/?from={f}&export=xlsx")
        self.assertEqual(x.status_code, 200)
        self.assertTrue(x.content[:2] == b"PK")

    def test_manual_account_holder_and_phone_share(self):
        from django.contrib.auth import get_user_model
        emp = get_user_model().objects.create_user("emp2", "e2@stargroup.uz", "x")
        r = self.admin.post("/api/aiusage/accounts/", {"email": "Test@Team.uz", "plan": "max", "stage": "test", "holder": emp.pk}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.data["stage"], r.data["holder"]["id"], r.data["manual"]), ("test", emp.pk, True))
        self.assertEqual(self.admin.post("/api/aiusage/accounts/", {"email": "test@team.uz"}, format="json").status_code, 400)
        acc_id = r.data["id"]
        # agent shu emailni ko'rsa — shu yozuvga yozadi
        _, tok = self.enroll(machine_guid="G-M")
        h = hour(1).isoformat()
        self.post("/api/aiusage/ingest/", tok, {"rows": [{"hour": h, "model": "claude-opus-5-5", "account": {"email": "test@team.uz", "account_uuid": "u-m"}, "output": 2000}], "complete": True})
        self.assertEqual(ClaudeAccount.objects.count(), 1)
        acc = ClaudeAccount.objects.get(pk=acc_id)
        # haqiqiy 30% = Claude Code 20% + telefon / chat 10%: limit faqat Claude Code qismidan kalibrlanadi
        now = timezone.now()
        acc.week_pct, acc.week_resets_at, acc.limits_at, acc.limits_source = 30, now + timedelta(days=3), now, "cache"
        acc.usage_breakdown = [{"key": "claude_code", "percent": 66.7, "of_limit": 20}, {"key": "chat", "percent": 33.3, "of_limit": 10}]
        acc.save()
        services.calibrate(acc)
        acc.refresh_from_db()
        usd, _ = services.account_usage(acc, services.week_window(acc, now)[0], now)
        self.assertAlmostEqual(acc.week_limit_usd, usd / 0.20, places=3)
        acc.limits_at = now - timedelta(hours=1)  # real foiz eskirdi: hisoblangan = Claude Code + telefon qismi
        acc.save()
        w = services.live_week(acc)
        self.assertEqual((w["pct_source"], w["other_pct"], w["code_pct"]), ("calibrated", 10.0, 20.0))
        self.assertEqual(w["pct"], 30.0)
        # xodim o'ziga berilgan akkauntni ko'radi; tarixi bor akkaunt o'chirilmaydi — yopiladi
        c = APIClient()
        c.force_authenticate(emp)
        self.assertIn(acc_id, [x["id"] for x in c.get("/api/aiusage/me/accounts/").data])
        self.assertEqual(self.admin.delete(f"/api/aiusage/accounts/{acc_id}/").data["stage"], "closed")
        r2 = self.admin.post("/api/aiusage/accounts/", {"email": "new@x.uz"}, format="json")
        self.assertEqual(self.admin.delete(f"/api/aiusage/accounts/{r2.data['id']}/").status_code, 204)

    def test_estimate_anchored_on_last_real_and_manual_shares(self):
        """claude.ai: 86% umumiy, Claude Code 86% / Cowork 14% ulush → limit faqat Claude Code qismidan; keyingi sarf shu nuqtaga qo'shiladi."""
        acc = ClaudeAccount.objects.create(email="u@x.uz", plan="ultra")
        dev = Device.objects.create(hostname="H", machine_guid="G-A", account=acc)
        now = timezone.now()
        UsageHour.objects.create(device=dev, account=acc, hour=hour(3), model="m", source="log", output=1, cost_usd=740)
        resets = (now + timedelta(days=2)).isoformat()
        bad_ = self.admin.patch(f"/api/aiusage/accounts/{acc.pk}/", {"real_week_pct": 86, "real_week_resets_at": resets, "real_shares": {"claude_code": 50, "cowork": 10}}, format="json")
        self.assertEqual(bad_.status_code, 400)
        r = self.admin.patch(f"/api/aiusage/accounts/{acc.pk}/", {"real_week_pct": 86, "real_week_resets_at": resets,
                                                                  "real_shares": {"claude_code": 86, "chat": 0, "cowork": 14, "other": 0}}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        acc.refresh_from_db()
        self.assertAlmostEqual(acc.week_limit_usd, 740 / 0.74, places=2)  # 86% × 86% = 74% Claude Code
        # bir soatdan keyin: yana $100 Claude Code sarfi → 86 + 100/1000×100 = 96%
        acc.limits_at = now - timedelta(hours=2)
        acc.save()
        UsageHour.objects.create(device=dev, account=acc, hour=hour(0), model="m", source="log", output=1, cost_usd=100)
        w = services.live_week(acc)
        self.assertEqual((w["pct_source"], w["pct"], w["other_pct"], w["since_real_usd"]), ("calibrated", 96.0, 12.0, 100.0))
        self.assertEqual(w["code_pct"], 84.0)

    def test_partial_otel_does_not_hide_log_unknown_model_and_cap(self):
        """Qisman OTel (faol vaqt + kichik sarf) shu soatdagi to'liq jurnalni yashirmaydi; modelsiz qator — shu soat modeliga; foiz ≤ 100."""
        acc = ClaudeAccount.objects.create(email="c@x.uz", plan="max")
        dev = Device.objects.create(hostname="H2", machine_guid="G-C", account=acc)
        h = hour(2)
        UsageHour.objects.create(device=dev, account=acc, hour=h, model="claude-opus-5-5", source="log", output=5000, cost_usd=50)
        UsageHour.objects.create(device=dev, account=acc, hour=h, model="claude-opus-5-5", source="otel", output=100, cost_usd=1)
        UsageHour.objects.create(device=dev, account=acc, hour=h, model="unknown", source="otel", active_seconds=600)
        rows = views.effective(UsageHour.objects.filter(device=dev))
        self.assertEqual({r["model"] for r in rows}, {"claude-opus-5-5"})
        self.assertEqual((sum(r["output"] for r in rows), sum(r["active_seconds"] for r in rows)), (5000, 600))
        self.assertEqual(round(services.account_usage(acc, h, timezone.now())[0]), 50)
        r = self.admin.get("/api/aiusage/analytics/?step=day&group=model&metric=output")
        self.assertNotIn("unknown", r.data["data"])
        now = timezone.now()
        acc.week_pct, acc.week_resets_at, acc.limits_at, acc.limits_source, acc.week_limit_usd = 90, now + timedelta(days=2), now - timedelta(hours=3), "manual", 100
        acc.save()
        UsageHour.objects.create(device=dev, account=acc, hour=hour(0), model="claude-opus-5-5", source="log", output=1, cost_usd=40)
        self.assertEqual(services.live_week(acc)["pct"], 100.0)

    def test_account_backups_and_used_by(self):
        """Bitta akkaunt: asosiy egasi + zaxiralar; zaxira ham o'z akkauntlarida ko'radi; ishlatganlar — qurilma egalari bo'yicha."""
        from django.contrib.auth import get_user_model
        U = get_user_model()
        main, b1, b2 = (U.objects.create_user(n, f"{n}@x.uz", "x") for n in ("m1", "b1", "b2"))
        acc = ClaudeAccount.objects.create(email="shared@x.uz", plan="max", holder=main)
        r = self.admin.patch(f"/api/aiusage/accounts/{acc.pk}/", {"backups": [b1.pk, b2.pk, main.pk]}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(sorted(u["id"] for u in r.data["backups"]), sorted([b1.pk, b2.pk]))  # asosiy egasi zaxira bo'lmaydi
        dev = Device.objects.create(hostname="MAC", machine_guid="G-MAC", account=acc, owner=b1)
        UsageHour.objects.create(device=dev, account=acc, hour=hour(2), model="claude-opus-5-5", source="log", output=10, cost_usd=3)
        r = self.admin.get("/api/aiusage/accounts/")
        row = next(x for x in r.data if x["id"] == acc.pk)
        self.assertEqual([(u["id"], u["cost_usd"]) for u in row["used_by"]], [(b1.pk, 3.0)])
        c = APIClient()
        c.force_authenticate(b2)
        self.assertIn(acc.pk, [x["id"] for x in c.get("/api/aiusage/me/accounts/").data])

    def test_plan_prices_vat_and_project_owners(self):
        r = self.admin.get("/api/aiusage/plans/").data
        p = {x["key"]: x for x in r["plans"]}
        self.assertEqual((p["max"]["monthly_usd"], p["ultra"]["monthly_usd"], r["vat_pct"]), (100.0, 200.0, 12.0))
        self.assertEqual(p["ultra"]["price_gross"], 224.0)
        r = self.admin.patch("/api/aiusage/plans/", {"vat_pct": 15, "plans": [{"key": "ultra", "monthly_usd": 210}]}, format="json").data
        self.assertEqual({x["key"]: x for x in r["plans"]}["ultra"]["price_gross"], 241.5)
        self.assertEqual(self.admin.patch("/api/aiusage/plans/", {"vat_pct": 99}, format="json").status_code, 400)
        # akkaunt obunasi: o'z narxi bo'lmasa — katalog + NDS
        _, tok = self.enroll(machine_guid="G-P")
        h = hour(1).isoformat()
        self.post("/api/aiusage/ingest/", tok, {"rows": [{"hour": h, "model": "claude-opus-5-5", "account": ACC, "output": 10}],
                                                "slices": [{"hour": h, "dim": "project", "key": "zona_project", "model": "claude-opus-5-5", "output": 10}]})
        acc = ClaudeAccount.objects.get()
        acc.plan = "ultra"
        acc.save()
        a = self.admin.get("/api/aiusage/accounts/").data[0]
        self.assertEqual((a["sub_net"], a["sub_gross"]), (210.0, 241.5))
        # bir xil loyiha nomi — egasi ko'rsatiladi
        from django.contrib.auth import get_user_model
        u = get_user_model().objects.create_user("own", first_name="Ali", last_name="Valiyev")
        Device.objects.update(owner=u)
        an = self.admin.get(f"/api/aiusage/analytics/?group=project&from={hour(30).isoformat()}").data
        self.assertEqual(an["series"][0]["owners"], ["Ali Valiyev"])
