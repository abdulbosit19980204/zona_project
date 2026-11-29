"""AI tokenlarini tejash (KOORDINATSIYA 0k, 2026-11-29): system prompt — faqat o'zgarmas qism (AI_SYSTEM + bot_skill +
MAS'ULLAR), har savolda bir xil — provayder keshi (Anthropic cache_control, Gemini implicit) ishlaydi; eng yaqin yozuvlar,
mas'ul, misollar — user xabarida. AIUsage'ga keshdan o'qilgan tokenlar soni yoziladi."""
from unittest import mock

from django.test import TestCase

from zona.ai import providers
from zona.ai.service import _log
from zona.models import AIProvider, AITaskConfig, AIUsage, Department, Member

from . import engine
from .models import Entry, Settings


class PromptSplitTests(TestCase):
    def setUp(self):
        dep = Department.objects.create(name="IT")
        Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1", telegram="StargroupSaid")
        self.e1 = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Aksiya chiqmayapti", answer="Limit tugagan.")
        self.e2 = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Parol esdan chiqdi", answer="Login yozing.")
        Settings.load()
        Settings.objects.update(ai_enabled=True, ai_daily_limit=100)
        self.calls = []

    def ask(self, text, entries):
        def run(task, user, label, system, message, schema):
            self.calls.append((system, message))
            return {"answer": "ok", "confidence": 0.9, "needs_human": False, "reason": ""}, {}
        with mock.patch("zona.ai.service.run", side_effect=run):
            engine.ai_answer(text, "uz", entries, None, Settings.load(), asker="Agent Ali")

    def test_system_is_stable_and_variable_part_in_message(self):
        self.ask("aksiya chiqmayapti", [self.e1])
        self.ask("parol esdan chiqdi", [self.e2])
        (s1, m1), (s2, m2) = self.calls
        self.assertEqual(s1, s2)  # kesh: har savolda bir xil
        self.assertIn("KIM NIMA QILADI", s1)  # bot_skill.md
        self.assertIn("MAS'ULLAR", s1)
        self.assertNotIn("Limit tugagan", s1)
        self.assertIn("Limit tugagan", m1)
        self.assertIn("SAVOL BERUVCHI: Agent Ali", m1)
        self.assertIn("Login yozing", m2)

    def test_skill_has_no_external_personal_names(self):
        skill = engine.bot_skill()
        self.assertTrue(skill)
        for name in ("Guzel", "Eldar", "@anarbekoov077"):
            self.assertNotIn(name, skill)


class CachedTokensTests(TestCase):
    def test_usage_records_cached_tokens(self):
        p = AIProvider.objects.create(name="Claude", kind="anthropic")
        import time
        _log(AITaskConfig.SUPPORT, p, "claude-haiku-4-5", None, "x", time.monotonic(),
             res=providers.Result("{}", 1200, 50, cached_tokens=1000))
        u = AIUsage.objects.get()
        self.assertEqual((u.input_tokens, u.cached_tokens, u.output_tokens), (1200, 1000, 50))
