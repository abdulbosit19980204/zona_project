"""AN10 (PM 30.11 17:25): jonli rejimda bitta osilgan model butun muddatni yemasin — har urinish ≤ per_call, keyingi model
javob beradi; umumiy muddat tugagach sinalmagan modellar xato deb yozilmaydi; ketma-ket 2 marta vaqt tugagan model hamma
jarayonlarda 20 daqiqa zanjir oxirida; ichma-ich muddat — qisqasi amal qiladi."""
import time
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from zona.ai import providers, service
from zona.crypto import encrypt
from zona.models import AIProvider, AITaskConfig, AIUsage


class LiveDeadlineTests(TestCase):
    def setUp(self):
        service._cool.clear()
        cache.clear()
        self.p = AIProvider.objects.create(name="G", kind="gemini", is_active=True, api_key_enc=encrypt("k"))
        AITaskConfig.objects.update_or_create(task=AITaskConfig.SUPPORT, defaults={
            "enabled": True, "provider": self.p, "model": "slow", "fallback_provider": self.p, "fallback_model": "fast",
            "extra_fallbacks": []})

    @staticmethod
    def call(provider, model, *a, **k):
        t = providers._timeout()  # osilgan model — o'ziga berilgan butun vaqtni kutadi
        if model == "slow":
            time.sleep(min(t, 0.4))
            raise providers.AIError("Provayder javob bermadi (vaqt tugadi)")
        return providers.Result(text="ok", input_tokens=1, output_tokens=1)

    def test_hanging_first_model_does_not_eat_whole_deadline(self):
        t0 = time.monotonic()
        with mock.patch("zona.ai.providers.call", side_effect=self.call), providers.deadline(3, per_call=0.3):
            data, meta = service.run(AITaskConfig.SUPPORT, None, "t", "sys", "msg", None)
        self.assertEqual(meta["model"], "fast")
        self.assertLess(time.monotonic() - t0, 1.5)  # 1-model 0,3 s dan keyin tashlandi, 2-model javob berdi

    def test_untried_models_not_logged_after_deadline(self):
        with mock.patch("zona.ai.providers.call", side_effect=self.call), providers.deadline(1.35, per_call=0.4):
            with self.assertRaises(providers.AIError):
                service.run(AITaskConfig.SUPPORT, None, "t", "sys", "msg", None)
        self.assertEqual(list(AIUsage.objects.values_list("model", flat=True)), ["slow"])  # «fast» soxta xato yozilmadi
        self.assertNotIn((self.p.id, "fast"), service._cool)  # muddat tugagani uchun sovutilmadi

    def test_two_timeouts_in_a_row_cool_model_for_all_processes(self):
        with mock.patch("zona.ai.providers.call", side_effect=self.call):
            for _ in range(2):
                service._cool.clear()  # boshqa jarayon (lokal xotira yo'q) — faqat umumiy keshga tayanadi
                with providers.deadline(3, per_call=0.2):
                    service.run(AITaskConfig.SUPPORT, None, "t", "sys", "msg", None)
        service._cool.clear()
        chain = service._chain(AITaskConfig.objects.get(task=AITaskConfig.SUPPORT))
        self.assertEqual(chain[0][1], "fast")
        self.assertEqual(chain[-1][1], "slow")  # 20 daqiqa zanjir oxirida
        self.assertTrue(cache.get("ai:cool:gemini:slow"))

    def test_after_timeout_next_attempt_is_another_model(self):
        """28743: zanjir boshida bitta model ikki kalitda — 8,2 + 8,2 s; endi ikkinchi urinish boshqa model."""
        p2 = AIProvider.objects.create(name="G2", kind="gemini", is_active=True, api_key_enc=encrypt("k2"))
        AITaskConfig.objects.filter(task=AITaskConfig.SUPPORT).update(
            fallback_provider=p2, fallback_model="slow", extra_fallbacks=[{"provider": self.p.pk, "model": "fast"}])
        order = []

        def call(provider, model, *a, **k):
            order.append((provider.name, model))
            return self.call(provider, model, *a, **k)
        with mock.patch("zona.ai.providers.call", side_effect=call), providers.deadline(5, per_call=0.3):
            _data, meta = service.run(AITaskConfig.SUPPORT, None, "t", "sys", "msg", None)
        self.assertEqual((order, meta["model"]), ([("G", "slow"), ("G", "fast")], "fast"))

    def test_nested_deadline_keeps_shorter(self):
        with mock.patch("zona.conf.get", return_value=60):
            with providers.deadline(2):
                with providers.deadline(25, per_call=8):
                    self.assertLessEqual(providers._timeout(), 2)
                    self.assertLessEqual(providers.time_left(), 2)
            with providers.deadline(25, per_call=8):
                self.assertLessEqual(providers._timeout(), 8)


class QuotaAndSlowTests(LiveDeadlineTests):
    """AN10 qo'shimcha (PM 01.12): 429 kalit kvota tiklanguncha chetda (hamma jarayonlar, ketma-ket — ikki baravar); p90 > 5 s model
    jonli rejimda oxirda, ommaviy ishda — sozlamadagi tartib."""

    def chain(self):
        return [m for _p, m in service._chain(AITaskConfig.objects.get(task=AITaskConfig.SUPPORT))][:2]

    def test_quota_is_shared_and_doubles(self):
        e = providers.AIError("So'rovlar limiti yoki balans tugagan: quota")
        e.status = 429

        def call(provider, model, *a, **k):
            if model == "slow":
                raise e
            return providers.Result(text="ok", input_tokens=1, output_tokens=1)
        with mock.patch("zona.ai.providers.call", side_effect=call):
            service.run(AITaskConfig.SUPPORT, None, "t", "sys", "msg", None)
        service._cool.clear()  # boshqa jarayon / restart
        self.assertEqual(self.chain()[0], "fast")
        self.assertTrue(cache.get(f"ai:coolq:{self.p.id}:slow"))
        with mock.patch("django.core.cache.cache.set") as st:
            service._quota(self.p, "slow")
        self.assertEqual(st.call_args[0][2], 2 * service.QUOTA_COOLDOWN)  # 2-marta ketma-ket — 1 soat
        service._fast(self.p, "slow")
        self.assertIsNone(cache.get(f"ai:quota:{self.p.id}:slow"))  # muvaffaqiyat — qaytadan 30 daqiqadan

    def test_slow_p90_goes_last_only_in_live(self):
        for i in range(6):
            AIUsage.objects.create(task=AITaskConfig.SUPPORT, provider="G", model="slow", ok=i < 4, latency_ms=8000 if i > 3 else 6500,
                                   error="" if i < 4 else "Provayder javob bermadi (vaqt tugadi)", prompt="savol")
            AIUsage.objects.create(task=AITaskConfig.SUPPORT, provider="G", model="fast", ok=True, latency_ms=30000,
                                   prompt="Support: bilim bazasi tahlili")  # ommaviy ish — hisobga olinmaydi
        self.assertEqual(self.chain()[0], "slow")  # ommaviy ish: sozlamadagi tartib
        with providers.deadline(10):
            self.assertEqual(self.chain()[0], "fast")
