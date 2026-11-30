"""AN16 (PM 30.11 23:00): tungi AI belgilash mas'ulni almashtirmaydi — ProTarget moderatsiyasi (client, Pro-target) AI tomonidan
prbc_outlet (Xusniddin) bo'lib qolgan; 1C kartasi toifadan oldin (28697)."""
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from zona.models import Department, Member

from . import ai_review, control_report
from .models import AIJob, Bot, Entry, Group, Message, Settings

OCR_28628 = ("09:12 чел * 9,62 Новая торговая точка Торговая точка Zoirjon Chuqur Bozor отправлена на модерацию! После "
             "прохождения модерации вы сможете делать заказы для точки.")
OCR_28705 = ("Уведомления 52 Поиск Заявка на регистрацию ТТ отклонена Торговая точка отклонена. Заявка на регистрацию ТТ одобрена "
             "Торговая точка успешно активирована.")
CARD_28697 = "📋 Статус в PRBC: Создана в 1С. ⚠️ Нет кода в СоответствиеТиповТРТ_Протаргет — сторона 1С."


class LabelOwnerTests(TestCase):
    def setUp(self):
        dep = Department.objects.create(name="IT")

        def mk(name, tg, level, **kw):
            return Member.objects.create(name=name, role="x", department=dep, level=level, telegram=tg, **kw)
        self.said, self.xus = mk("Saidabror", "StargroupSaid", "L1"), mk("Xusniddin", "xus", "L1")
        self.pt = mk("Pro-target", "", "EXT", is_team=True)
        Settings.load()
        Settings.objects.update(category_owners={"client": self.pt.pk, "order": self.pt.pk, "visit": str(self.pt.pk),
                                                 "prbc_outlet": self.xus.pk, "price": self.said.pk, "payment": self.said.pk})
        self.bot = Bot.objects.create(name="L")
        self.group = Group.objects.create(bot=self.bot, chat_id=-7, title="G")
        self.mod = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, answer="Kuting",
                                        title="ProTarget: yangi nuqta moderatsiyaga yuborilgan")
        self.rej = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, answer="Rad etildi",
                                        title="ProTarget: «Заявка на регистрацию ТТ отклонена» — yangi nuqta moderatsiyadan o'tmadi")

    def q(self, text="", ocr="", **kw):
        n = Message.objects.count() + 1
        kw.setdefault("status", Message.ANSWERED)
        return Message.objects.create(bot=self.bot, group=self.group, chat_id=-7, message_id=n, kind=Message.QUESTION, text=text,
                                      ocr_text=ocr, **kw)

    def label(self, pairs):
        """[(savol, AI toifasi)] -> tungi belgilashdan keyingi toifalar."""
        items = [{"id": q.pk, "app": "protarget", "origin": "protarget", "category": c, "problem": "", "solution": "",
                  "train": False, "reason": ""} for q, c in pairs]
        with mock.patch.object(ai_review, "_run", return_value={"items": items}), \
                mock.patch("support.engine.ai_quota_left", return_value=10_000):
            ai_review.label_questions(AIJob.objects.create(kind=AIJob.LABELS))
        return [Message.objects.get(pk=q.pk).category for q, _c in pairs]

    def test_rule_category_stays_when_owner_changes(self):
        q28628 = self.q("Yana shuqa bolib qolyaptiku", OCR_28628, entry=self.mod)
        q28705 = self.q("", OCR_28705, entry=self.rej, status=Message.ESCALATED)
        got = self.label([
            (q28628, "prbc_outlet"), (q28705, "prbc_outlet"),
            (self.q("Vizit boshlanmayapti"), "client"),        # mas'ul bitta (Pro-target) — AI toifasi
            (self.q("Tekshirberilar"), "payment"),             # qoida bo'sh — AI toifasi
            (self.q("ИНН уже есть в 1С"), "client")])          # qoida prbc_outlet — AI client desa ham qoladi
        self.assertEqual(got, ["client", "client", "client", "payment", "prbc_outlet"])
        self.assertEqual(Message.objects.get(pk=q28628.pk).labeled_by, "ai")  # qolgan belgilar (muammo, yechim) AI'niki
        start, end = timezone.now() - timedelta(hours=1), timezone.now() + timedelta(minutes=1)
        self.assertEqual(control_report.taskless_inner(start, end), [])  # 28705 — Pro-target, ro'yxatda yo'q

    def test_onec_card_before_category(self):
        """28697: toifa prbc_outlet (Xusniddin) bo'lib qolgan bo'lsa ham — kartada 1C tomoni kamchiligi, Saidabror."""
        q = self.q("В программе это точка не появилось?", status=Message.ESCALATED, category="prbc_outlet", answer_text=CARD_28697)
        start, end = timezone.now() - timedelta(hours=1), timezone.now() + timedelta(minutes=1)
        self.assertEqual([(x.pk, w) for x, w in control_report.taskless_inner(start, end)], [(q.pk, "Saidabror")])
        from . import runner, tasks
        with mock.patch.object(tasks, "owner_task", side_effect=lambda q, m, r, tg=None: m) as call:
            self.assertEqual(runner.not_solved_task(q), self.said)
            self.assertEqual(call.call_count, 1)

    def test_fix_command_lists_then_applies(self):
        bad = self.q("Yana shuqa bolib qolyaptiku", OCR_28628, entry=self.mod, category="prbc_outlet", labeled_by="ai")
        staff = self.q("", OCR_28705, entry=self.rej, category="prbc_outlet", labeled_by="staff")
        other = self.q("Narx noto'g'ri", category="order", labeled_by="ai")
        since, out = (timezone.now() - timedelta(days=2)).date().isoformat(), StringIO()
        call_command("support_label_fix", since=since, stdout=out)
        self.assertIn("zid: 2, tuzatildi: 0", out.getvalue())
        call_command("support_label_fix", since=since, ai="prbc_outlet", apply=True, stdout=out)
        self.assertIn("zid: 1, tuzatildi: 1", out.getvalue())
        self.assertEqual([Message.objects.get(pk=x.pk).category for x in (bad, staff, other)], ["client", "prbc_outlet", "order"])

    def test_prompt_defines_categories(self):
        self.assertIn("HAR DOIM client, prbc_outlet emas", ai_review.LABEL_SYSTEM)
