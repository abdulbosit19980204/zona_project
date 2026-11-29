"""AI zanjiri (KOORDINATSIYA B2, 30.11): eskirgan model (gemini-2.5-flash-lite «no longer available») zaxiralarda yo'q;
«model yo'q» xatosi — 24 soat, «balans tugagan» — 30 daqiqa zanjir oxirida (har so'rovda qayta urinib javob kechikmasin)."""
import time
from unittest import mock

from django.test import TestCase

from zona.ai import providers, service
from zona.crypto import encrypt
from zona.models import AIProvider, AITaskConfig


class ChainCooldownTests(TestCase):
    def setUp(self):
        service._cool.clear()
        self.p = AIProvider.objects.create(name="G", kind="gemini", is_active=True, api_key_enc=encrypt("k"))
        AITaskConfig.objects.update_or_create(task=AITaskConfig.SUPPORT, defaults={
            "enabled": True, "provider": self.p, "model": "old-model", "fallback_provider": self.p, "fallback_model": "good"})

    def test_retired_model_not_in_auto_backup(self):
        self.assertNotIn("gemini-2.5-flash-lite", service.AUTO_BACKUP["gemini"])

    def test_gone_and_credit_errors_are_cooled(self):
        def call(provider, model, *a, **k):
            if model == "old-model":
                raise providers.AIError("Model yoki manzil topilmadi: This model models/old-model is no longer available")
            return providers.Result(text="ok", input_tokens=1, output_tokens=1)
        with mock.patch("zona.ai.providers.call", side_effect=call):
            data, meta = service.run(AITaskConfig.SUPPORT, None, "t", "sys", "msg", None)
        self.assertEqual((data["text"], meta["model"]), ("ok", "good"))
        left = service._cool[(self.p.id, "old-model")] - time.monotonic()
        self.assertGreater(left, 23 * 3600)
        chain = service._chain(AITaskConfig.objects.get(task=AITaskConfig.SUPPORT))
        self.assertEqual(chain[-1][1], "old-model")  # zanjir oxirida

        def credit(provider, model, *a, **k):
            if model == "good":
                raise providers.AIError("Claude: so'rov rad etildi (Error code: 400 - Your credit balance is too low)")
            return providers.Result(text="ok2", input_tokens=1, output_tokens=1)
        with mock.patch("zona.ai.providers.call", side_effect=credit):
            service.run(AITaskConfig.SUPPORT, None, "t", "sys", "msg", None)
        left = service._cool[(self.p.id, "good")] - time.monotonic()
        self.assertTrue(25 * 60 < left <= service.QUOTA_COOLDOWN)
