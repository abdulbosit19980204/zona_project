"""AN10 (2) ⟲ (PM 04.12 10:50): jonli AI «jami 8 s» amalda «har modelga 8 s, zanjir bo'yicha 25 s» edi — 29344: d_ai 25 398 ms
(OCR 10,9 s, reply 63,4 s), 29346: d_ai 14 930 ms. Endi jonli savolda butun AI zanjiri (zaxira modellar bilan) jami 8 s, vaqt
tugasa — mas'ulga uzatish (AI kutilmaydi); matnli savolda to'liq OCR kutilmaydi; timing.d_ai_models — har model urinishi."""
import time
from unittest import mock

from django.test import TestCase, override_settings

from zona import conf
from zona.ai import providers, service
from zona.models import AIProvider, AITaskConfig

from . import engine
from .models import Message, Settings
from .tests import group_msg
from .tests_v6 import FlowBase

T29346 = "Ассалам алекум мен Андижон к7 Ман докон кошишди очиб куйинг"


class LiveChainTotalTests(TestCase):
    def setUp(self):
        self.ps = [AIProvider.objects.create(name=f"P{i}", kind="anthropic", is_active=True) for i in range(3)]
        AITaskConfig.objects.update_or_create(task=AITaskConfig.SUPPORT,
                                              defaults={"enabled": True, "provider": self.ps[0], "model": "m0"})

    def test_three_model_chain_total_within_8_5s(self):
        """Soxta zanjir: 1-model tez xato, 2- va 3-model 10 s osiladi → jami ≤ 8,5 s, 3-model sinalmaydi (muddat tugadi)."""
        def fake(provider, model, *a):
            if model == "m0":
                raise providers.AIError("server xatosi")
            time.sleep(10)
            return providers.Result("{}")
        chain = [(p, f"m{i}") for i, p in enumerate(self.ps)]
        with mock.patch.object(service, "_chain", return_value=chain), mock.patch.dict(providers.__dict__, {"_call_anthropic": fake}), \
                mock.patch.object(providers, "api_key", return_value="k"), mock.patch.object(service.budget, "blocked", return_value=""):
            t0 = time.monotonic()
            with providers.deadline(engine.live_ai_seconds(), per_call=conf.get("AI_LIVE_PER_CALL")), providers.track() as rows:
                with self.assertRaises(providers.AIError):
                    service.run(AITaskConfig.SUPPORT, None, "t", "s", "u", None)
            spent = time.monotonic() - t0
        self.assertEqual(engine.live_ai_seconds(), 8.0)
        self.assertLess(spent, 8.5)
        self.assertEqual([(r[0], r[2]) for r in rows], [("anthropic/m0", False), ("anthropic/m1", False)])


def hang_until_deadline(*a, **k):
    """Zanjirning o'zini taqlid qiladi: har model «osiladi», umumiy muddat tugaguncha (AN10: 25 s gacha ketgan)."""
    while (providers.time_left() or 99) > 1:
        time.sleep(0.05)
    raise providers.AIError("Javob muddati tugadi (vaqt tugadi)")


@override_settings(ZONA={"AI_LIVE_TOTAL": 2})
class LiveQuestionTests(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.load()
        Settings.objects.update(merge_window=0)

    def test_29346_ai_cut_and_handed_over(self):
        with mock.patch("zona.ai.service.run", side_effect=hang_until_deadline):
            self.h().handle(group_msg(601, 3460, T29346))
        q = Message.objects.get(message_id=601, chat_id=-100)
        t = q.timing or {}
        self.assertIn("d_ai", t)
        self.assertLess(t["d_ai"], 2500)               # butun zanjir jonli muddat ichida (prod'da 8 s)
        self.assertNotEqual(q.status, Message.ANSWERED)  # AI kutilmadi — mas'ulga uzatildi

    def test_text_question_with_photo_waits_ocr_at_most_limit(self):
        """29344: matnli savol + rasm — to'liq OCR 10,9 s kutilgan. Endi OCR rasm yuklangan zahoti fonda, ko'pi bilan OCR_TEXT_WAIT."""
        def slow_ocr(data):
            time.sleep(1.5)
            return "Торговые точки раздел не отображается"
        h = self.h()
        h.bg_ocr = True  # fon OCR yoqilgan (worker rejimidagidek)
        with mock.patch("support.runner.ocr.read_text", side_effect=slow_ocr), \
                mock.patch("support.runner.ocr.red_text", return_value=""), mock.patch("support.runner.OCR_TEXT_WAIT", 0.3), \
                mock.patch("zona.ai.service.run", side_effect=providers.AIError("o'chiq")):
            h.handle(group_msg(602, 3461, "Здравствуйте! У меня в боте PRBC не отображается раздел торговые точки", photo=True))
        q = Message.objects.get(message_id=602, chat_id=-100)
        self.assertLess((q.timing or {}).get("ocr", 0), 1000)              # javobdan oldin to'liq OCR kutilmadi (1,5 s)
        self.assertEqual(q.ocr_text, "Торговые точки раздел не отображается")  # javobdan keyin o'qildi (tahlil uchun)

    def test_photo_only_question_still_waits_ocr(self):
        with mock.patch("support.runner.ocr.read_text", return_value="Нет в маршруте"), \
                mock.patch("support.runner.ocr.red_text", return_value=""), \
                mock.patch("support.runner.vision.match", return_value=(None, 64, None)):
            self.h().handle(group_msg(603, 3462, "", photo=True))
        q = Message.objects.get(message_id=603, chat_id=-100)
        self.assertEqual(q.ocr_text, "Нет в маршруте")
