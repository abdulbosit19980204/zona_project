"""Haqiqiy AI limitlari: model kunlik limiti, kunlik kvota 429 dan keyin tiklanishgacha chaqirilmaydi, $ byudjet, hisobot."""
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from zona.ai import budget, service
from zona.ai.providers import AIError
from zona.models import AIProvider, AITaskConfig, AIUsage

from . import ai_watch


class _Res:
    text = '{"answer": "ok"}'
    input_tokens, output_tokens, cached_tokens = 100, 50, 0


class AIBudgetTests(TestCase):
    def setUp(self):
        cache.clear()
        ai_watch._mem.clear()
        self.gem = AIProvider.objects.create(name="Gemini", kind="gemini", api_key_enc="x", limits={
            "reset_tz": "America/Los_Angeles", "daily_requests": 250, "daily_tokens": 750000,
            "models": {"gemini-2.5-flash": {"rpd": 2}, "gemini-flash-latest": {"rpd": 0}}})
        self.claude = AIProvider.objects.create(name="Claude", kind="anthropic", api_key_enc="x", limits={
            "monthly_usd": 200, "price_in": 2.0, "price_out": 10.0, "price_cache": 0.10})

    def use(self, p, model, n=1, i=2112, o=681):
        for _ in range(n):
            AIUsage.objects.create(task="support", provider=p.name, model=model, ok=True, input_tokens=i, output_tokens=o)

    def test_model_rpd_and_zero_quota(self):
        self.assertEqual(budget.blocked(self.gem, "gemini-2.5-flash"), "")
        self.use(self.gem, "gemini-2.5-flash", 2)
        cache.clear()
        self.assertIn("kunlik limiti", budget.blocked(self.gem, "gemini-2.5-flash"))
        self.assertIn("kunlik limiti", budget.blocked(self.gem, "gemini-flash-latest"))  # rpd 0 — kvota yo'q
        self.assertEqual(budget.blocked(self.gem, "gemini-flash-lite-latest"), "")   # limiti yozilmagan model

    def test_monthly_usd_budget_and_report(self):
        r = budget.report(self.claude)
        # o'rtacha so'rov 2112/681 token: $0.011 → $200 ≈ 18 000 so'rov/oy
        self.assertTrue(17000 < r["monthly_request_budget"] < 19000, r["monthly_request_budget"])
        self.assertTrue(48_000_000 < r["monthly_token_budget"] < 53_000_000, r["monthly_token_budget"])
        self.use(self.claude, "claude-sonnet-5-5", 1, i=10_000_000, o=18_000_000)  # $20 + $180 = $200
        self.assertIn("oylik byudjet", budget.blocked(self.claude, "claude-sonnet-5-5"))

    def test_no_limits_means_unchanged_behaviour(self):
        p = AIProvider.objects.create(name="Free", kind="groq", api_key_enc="x")
        self.assertEqual(budget.blocked(p, "x"), "")

    def test_daily_429_skips_until_reset_and_fails_fast(self):
        AITaskConfig.objects.update_or_create(task=AITaskConfig.SUPPORT, defaults=dict(
            enabled=True, provider=self.gem, model="gemini-2.5-flash", fallback_provider=None, fallback_model=""))
        err = AIError("429 You exceeded your current quota: GenerateRequestsPerDayPerProjectPerModel-FreeTier")
        err.status = 429
        calls = []

        def fake_call(provider, model, *a, **k):
            calls.append(model)
            raise err
        with mock.patch.object(service, "_ready", return_value=True), \
                mock.patch.object(service, "AUTO_BACKUP", {"gemini": []}), \
                mock.patch.object(service.providers, "call", side_effect=fake_call):
            with self.assertRaises(Exception):
                service.run("support", None, "t", "sys", "msg", None)
            self.assertEqual(calls, ["gemini-2.5-flash"])
            self.assertIn("tiklanishgacha", budget.blocked(self.gem, "gemini-2.5-flash"))
            with self.assertRaises(service.AIUnavailable):  # endi chaqirilmaydi — darhol «limit tugagan»
                service.run("support", None, "t", "sys", "msg", None)
            self.assertEqual(calls, ["gemini-2.5-flash"])

    def test_summary_and_alert_use_real_budgets(self):
        self.use(self.gem, "gemini-flash-lite-latest", 1, i=600_000, o=0)
        text = ai_watch.summary()
        self.assertIn("Haqiqiy limitlar", text)
        self.assertIn("Gemini", text)
        sent = []
        ai_watch.check(sent.append)
        self.assertTrue(any("kunlik token limiti" in s and "80%" in s for s in sent), sent)


class QuotaCountsSuccessTests(TestCase):
    def test_failed_attempts_do_not_use_internal_limit(self):
        from support import engine
        from support.models import Settings
        s = Settings.load()
        s.ai_daily_limit = 3
        s.save()
        for _ in range(10):
            AIUsage.objects.create(task="support", provider="G", model="m", ok=False, error="429")
        AIUsage.objects.create(task="support", provider="G", model="m", ok=True)
        self.assertEqual(engine.ai_quota_left(Settings.load()), 2)
        self.assertEqual(ai_watch.daily_use()[0], 1)


class LearnAndListTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_new_key_listed_and_capacity_learned(self):
        p = AIProvider.objects.create(name="Gemini-PRO", kind="gemini", api_key_enc="x")  # limitsiz yangi kalit
        names = [r["name"] for r in ai_watch._budgets()]
        self.assertIn("Gemini-PRO", names)
        self.assertTrue(any("hali o'lchanmagan" in x for x in ai_watch.budget_lines()))
        for _ in range(5):
            AIUsage.objects.create(task="support", provider=p.name, model="gemini-3-flash-preview", ok=True)
        budget.learn(p, "gemini-3-flash-preview")
        p.refresh_from_db()
        self.assertEqual(p.limits["models"]["gemini-3-flash-preview"]["rpd_seen"], 5)
        self.assertEqual(p.limits["reset_tz"], "America/Los_Angeles")
        self.assertTrue(any("(o'lchangan)" in x for x in ai_watch.budget_lines()))
