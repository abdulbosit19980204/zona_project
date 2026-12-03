"""AN10 (PM 03.12 17:30): jonli savolda bitta modelga haqiqiy devor-soati chegarasi — 03.12 da 37 tadan 4 ta Claude chaqiruvi 8,5 s dan
oshgan (HTTP o'qish timeout'i + SDK qayta urinishi 8 s × 2). Chegara ichida tugamasa — AIError (zanjirdagi keyingi model / odamga)."""
import time
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from zona.ai import providers


class HardLimitTests(SimpleTestCase):
    def provider(self):
        return SimpleNamespace(kind="anthropic", base_url="", api_key_enc="", name="Claude")

    def test_live_call_cut_at_per_call(self):
        def slow(*a):
            time.sleep(3)
            return "kech"
        with mock.patch.dict(providers.__dict__, {"_call_anthropic": slow}), mock.patch.object(providers, "api_key", return_value="k"), \
                mock.patch.dict(providers.PRESETS, {"anthropic": {"key": False}}):
            t0 = time.monotonic()
            with providers.deadline(25, per_call=1):
                with self.assertRaises(providers.AIError):
                    providers.call(self.provider(), "claude-sonnet-5-5", "s", "u")
            self.assertLess(time.monotonic() - t0, 2.5)

    def test_fast_live_call_returns_and_non_live_unchanged(self):
        with mock.patch.dict(providers.__dict__, {"_call_anthropic": lambda *a: "ok"}), \
                mock.patch.dict(providers.PRESETS, {"anthropic": {"key": False}}):
            with providers.deadline(25, per_call=8):
                self.assertEqual(providers.call(self.provider(), "m", "s", "u"), "ok")
            self.assertEqual(providers.call(self.provider(), "m", "s", "u"), "ok")       # jonli emas — oldingi yo'l

    def test_sdk_no_retry_in_live_mode(self):
        fake = mock.MagicMock()
        with mock.patch.dict("sys.modules", {"anthropic": fake}), mock.patch.object(providers, "api_key", return_value="k"):
            with providers.deadline(25, per_call=8):
                providers._anthropic_client(self.provider())
            self.assertEqual(fake.Anthropic.call_args.kwargs["max_retries"], 0)
            providers._anthropic_client(self.provider())
            self.assertEqual(fake.Anthropic.call_args.kwargs["max_retries"], 1)
