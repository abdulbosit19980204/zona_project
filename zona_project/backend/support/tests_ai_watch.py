"""AI limitlari kuzatuvi: provayder balansi/limiti tugadi -> admin xabari bir marta, qayta ishladi, kunlik limit, hisobot."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from zona.models import AIProvider, AITaskConfig, AIUsage

from . import ai_watch
from .models import Settings

CREDIT = ("Claude: so'rov rad etildi (Error code: 400 - {'error': {'message': 'Your credit balance is too low to access "
          "the Anthropic API. Please go to Plans & Billing'}})")
QUOTA = "So'rovlar limiti yoki balans tugagan: {\"error\": {\"code\": 429, \"message\": \"You exceeded your current quota\"}}"


def use(provider, ok=True, error="", n=1, task="support", ago=0, i=100, o=50):
    for _ in range(n):
        u = AIUsage.objects.create(task=task, provider=provider, model="m", ok=ok, error=error,
                                   input_tokens=i if ok else 0, output_tokens=o if ok else 0)
        if ago:
            AIUsage.objects.filter(pk=u.pk).update(at=timezone.now() - timedelta(minutes=ago))


class AIWatchTests(TestCase):
    def setUp(self):
        ai_watch._mem.clear()
        from django.core.cache import cache
        cache.clear()
        self.claude = AIProvider.objects.create(name="Claude", kind="anthropic")
        self.gem = AIProvider.objects.create(name="Gemini", kind="gemini")
        AITaskConfig.objects.update_or_create(task=AITaskConfig.SUPPORT, defaults=dict(
            enabled=True, provider=self.claude, fallback_provider=self.gem, model="x"))
        self.sent = []

    def send(self, text):
        self.sent.append(text)

    def test_classify(self):
        self.assertEqual(ai_watch.classify(CREDIT), "credit")
        self.assertEqual(ai_watch.classify("You have no credits remaining. Add credits"), "credit")
        self.assertEqual(ai_watch.classify(QUOTA), "quota")
        self.assertEqual(ai_watch.classify("models/gemini-2.5-flash-lite is no longer available to new users"), "model")
        self.assertEqual(ai_watch.classify("HTTP 503: high demand"), "other")

    def test_down_alert_once_then_recovered(self):
        use("Claude", ok=False, error=CREDIT, n=4)
        ai_watch.check(self.send)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("balans tugagan", self.sent[0])
        self.assertIn("Plans & Billing", self.sent[0])
        ai_watch.check(self.send)  # holat o'zgarmadi — takror xabar yo'q
        self.assertEqual(len(self.sent), 1)
        AIUsage.objects.all().delete()
        use("Claude", ok=True, n=2)
        ai_watch.check(self.send)
        self.assertTrue(any("yana ishlayapti" in t for t in self.sent))

    def test_few_errors_or_temporary_errors_do_not_alert(self):
        use("Claude", ok=False, error=CREDIT, n=2)          # kam
        use("Gemini", ok=False, error="HTTP 503: high demand", n=5)  # vaqtinchalik
        ai_watch.check(self.send)
        self.assertEqual(self.sent, [])

    def test_all_support_providers_down(self):
        use("Claude", ok=False, error=CREDIT, n=3)
        use("Gemini", ok=False, error=QUOTA, n=3)
        ai_watch.check(self.send)
        self.assertTrue(any("AI'siz ishlayapti" in t for t in self.sent))
        self.assertTrue(any("limit tugagan" in t for t in self.sent))

    def test_daily_limit_steps(self):
        s = Settings.load()
        s.ai_daily_limit = 10
        s.save()
        use("Gemini", n=8)
        ai_watch.check(self.send)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("tugayapti", self.sent[0])
        self.assertIn("8 / 10", self.sent[0])
        ai_watch.check(self.send)
        self.assertEqual(len(self.sent), 1)
        use("Gemini", n=2)
        ai_watch.check(self.send)
        self.assertIn("tugadi", self.sent[-1])

    def test_summary(self):
        use("Gemini", n=3, i=1000, o=500)
        use("Claude", ok=False, error=CREDIT, n=4)
        text = ai_watch.summary()
        self.assertIn("Gemini", text)
        self.assertIn("so'rov: 3", text)
        self.assertIn("4 500", text)
        self.assertIn("balans tugagan", text)
        self.assertIn("Ichki kunlik limit", text)

    def test_tick_sends_summary_once_a_day(self):
        n1 = ai_watch.tick(self.send, now=timezone.now().replace(hour=6))  # 11:00 Toshkent
        ai_watch._mem["_last_check"] = 0
        ai_watch.tick(self.send, now=timezone.now().replace(hour=7))
        self.assertEqual(sum("AI hisobot" in t for t in self.sent), 1)
        self.assertGreaterEqual(n1, 1)
