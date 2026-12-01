"""M10: marshrut / parol / moderatsiya qoidasi bot_skill.md, kod va bazada bir xil — farq bo'lsa test yiqiladi."""
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase

from prbc import outlets

from . import engine, rule_check
from .models import Bot, Entry


class RuleCheckTests(TestCase):
    def test_repo_sources_have_no_conflicts(self):
        self.assertEqual(rule_check.check_repo(), [])

    def test_conflicts_are_found(self):
        """28.11 da bot_skill.md da qolib ketgan qator turi va boshqa zid matnlar."""
        for rule, text, lang in (
                ("marshrut", "Marshrutga nuqta qo'shish — supervayzer PRBC orqali qo'shadi", "uz"),
                ("marshrut", "Супервайзер добавит точку в маршрут через PRBC", "ru"),
                ("parol", "Parolni guruhga yozing", "uz"), ("parol", "Напишите пароль в группу", "ru"),
                ("moderatsiya", "Moderatsiya odatda 30 daqiqa", "uz"), ("moderatsiya", "Модерация занимает 2 часа", "ru")):
            self.assertIn(rule, [r for r, _l in rule_check.conflicts(text, lang)], text)

    def test_real_approved_lines_are_ok(self):
        """Prod'dagi tasdiqlangan qatorlar (30.11, faqat o'qilgan) — zid emas."""
        for text, lang in (
                ("2) O'zingiz qo'sha olmasangiz — supervayzeringizga yozing: u **1C orqali** marshrutingizga qo'shadi.", "uz"),
                ("Parol faqat shaxsiy xabarda beriladi — guruhda parol yozmang.", "uz"), ("Не пишите пароль в группе.", "ru"),
                ("Parolni guruhda so'ramang va boshqalarga bermang.", "uz"),
                ("1. Moderatsiya ish vaqtida (9:00–18:00) odatda 5–10 daqiqa; avtomatik o'tmasa, qo'lda — 1 soatgacha.", "uz"),
                ("1. Модерация в рабочее время (9:00–18:00) обычно 5–10 минут; если не прошла автоматически, вручную — до 1 часа.", "ru")):
            self.assertEqual(rule_check.conflicts(text, lang), [], text)

    def test_old_bot_skill_gives_two_conflicts(self):
        """Asl xato (6a39351 dan oldingi bot_skill.md): 2 zid band — biri ikki qatorga bo'lingan (PM 01.12)."""
        import os
        p = os.path.join(os.path.dirname(__file__), "testdata", "bot_skill_before_6a39351.md")
        with open(p, encoding="utf-8") as f:
            got = rule_check.conflicts(f.read(), "uz")
        self.assertEqual([r for r, _l in got], ["marshrut", "marshrut"], got)
        self.assertIn("marshrutda yo'q bo'lsa — supervayzer PRBC orqali qo'shadi", got[1][1])

    def test_sources_cover_ai_system_and_protarget_cards(self):
        src = rule_check.repo_sources()
        self.assertEqual({"bot_skill.md", "engine.ROUTE_*", "engine.AI_SYSTEM", "prbc.outlets.PROTARGET"}, set(src))
        self.assertIn("5–10", " ".join(t for _l, t in src["prbc.outlets.PROTARGET"]))
        bad = "- NUQTANI MARSHRUTGA QO'SHISH: supervayzer PRBC orqali marshrutga qo'shadi.\n"
        with mock.patch.object(engine, "AI_SYSTEM", engine.AI_SYSTEM + "\n" + bad):
            self.assertEqual([(s, r) for s, r, _l in rule_check.check_repo()], [("engine.AI_SYSTEM", "marshrut")])
        cards = {**outlets.PROTARGET, "x": ("", "", "", "moderatsiya 2 soatgacha", "модерация до 1 дня")}
        with mock.patch.object(outlets, "PROTARGET", cards):
            self.assertEqual([r for _s, r, _l in rule_check.check_repo()], ["moderatsiya", "moderatsiya"])

    def test_other_wordings_are_found(self):
        for rule, text, lang in (
                ("moderatsiya", "Moderatsiya 1 kungacha davom etadi", "uz"), ("moderatsiya", "Модерация до 1 дня", "ru"),
                ("moderatsiya", "Moderatsiya yarim soat", "uz"), ("moderatsiya", "Модерация занимает полчаса", "ru"),
                ("moderatsiya", "Moderatsiya 20 min", "uz"), ("moderatsiya", "Модерация 20 мин.", "ru"),
                ("moderatsiya", "Модерация 30 дақиқа", "uz"), ("moderatsiya", "Модерация 2 соатгача", "uz"),
                ("moderatsiya", "Moderatsiya muddati:\n- odatda 30 daqiqa", "uz"),
                ("moderatsiya", "Moderatsiya 30 daqiqadan keyin o'tadi", "uz"),
                ("parol", "Parolni shu yerga yozing", "uz"), ("parol", "Напишите пароль в этот чат", "ru"),
                ("parol", "Паролни гуруҳга ёзинг", "uz"), ("parol", "Пароль отправьте сюда", "ru"),
                ("marshrut", "Nuqta yo'q bo'lsa —\n  supervayzer PRBC orqali marshrutga qo'shadi", "uz"),
                ("marshrut", "Marshrutni supervayzer PRBC'da qo'shadi. Narx 1C'da.", "uz"),
                # PM 01.12 09:41
                ("moderatsiya", "Moderatsiya sutka emas, сутки занимает", "uz"), ("moderatsiya", "Модерация — в течение дня", "ru"),
                ("moderatsiya", "Moderatsiya bir kun davom etadi", "uz"), ("moderatsiya", "Moderatsiya ikki soat", "uz"),
                ("moderatsiya", "Модерация занимает два часа", "ru"), ("parol", "Пароль напишите здесь", "ru"),
                ("marshrut", "Nuqta marshrutda yo'q bo'lsa supervayzerga ayting — PRBC'da", "uz"),
                ("marshrut", "СВ назначит маршрут через PRBC", "ru")):
            self.assertIn(rule, [r for r, _l in rule_check.conflicts(text, lang)], text)

    def test_when_to_write_is_not_a_conflict(self):
        for text, lang in (
                ("Moderatsiya 5–10 daqiqa, 30 daqiqadan keyin ham chiqmasa yozing", "uz"),
                ("Модерация 5–10 минут; если больше 30 минут не появилась — напишите", "ru"),
                ("Moderatsiya 5–10 daqiqa, qo'lda 1 soatgacha; 1 soatdan oshsa yozing", "uz"),
                ("Moderatsiya ish vaqtida (9:00–18:00) o'tadi", "uz"),
                ("Moderatsiya 5–10 daqiqa. Vizit 30 daqiqadan keyin boshlanadi", "uz"),
                ("Moderatsiya qo'lda bir soatgacha", "uz"), ("Модерация вручную — до одного часа", "ru"),
                ("Пароль можно сменить здесь: Профиль → Пароль", "ru"),
                ("Nuqta PRBC'da marshrutda bo'lmasa — supervayzeringizga yozing (1C orqali qo'shadi)", "uz"),
                ("Parolni Профиль bo'limida o'zgartiring", "uz")):
            self.assertEqual(rule_check.conflicts(text, lang), [], text)

    def test_smoke_db_diff_warns_repo_diff_fails(self):
        from support import smoke
        Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="T", answer="Moderatsiya 45 daqiqa", answer_ru="")
        out = StringIO()
        with mock.patch.object(smoke, "run_smoke", return_value=[("x", True, "ok")]), \
                mock.patch.object(rule_check, "warn_admin", return_value=1) as warn:
            call_command("support_smoke", stdout=out)  # yiqilmaydi
        self.assertEqual(warn.call_count, 1)
        self.assertIn("(repo 0, baza 1)", out.getvalue())
        self.assertIn("OGOHLANTIRISH", out.getvalue())
        with mock.patch.object(smoke, "run_smoke", return_value=[("x", True, "ok")]), \
                mock.patch.object(rule_check, "warn_admin", return_value=0), \
                mock.patch.object(rule_check, "check_repo", return_value=[("bot_skill.md", "marshrut", "x")]), \
                self.assertRaises(CommandError):
            call_command("support_smoke", stdout=StringIO())

    def test_admin_warning_once_per_day(self):
        from django.core.cache import cache
        cache.clear()
        Bot.objects.create(name="B", enabled=True, admin_chat_id=-77, token_enc="x")
        diff = [(1, "uz", "moderatsiya", "Moderatsiya 45 daqiqa")]
        with mock.patch("zona.crypto.decrypt", return_value="1:T"), mock.patch("support.telegram.Client") as cl:
            self.assertEqual((rule_check.warn_admin(diff), rule_check.warn_admin(diff)), (1, 0))
        self.assertEqual(cl.return_value.send.call_args[0][0], -77)
        self.assertIn("#1 uz", cl.return_value.send.call_args[0][1])
        cache.clear()

    def test_db_command_lists_conflicts_and_fails(self):
        Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="T", answer="Moderatsiya 45 daqiqa", answer_ru="")
        Entry.objects.create(kind=Entry.FAQ, status=Entry.REVIEW, title="Q", answer="Parolni guruhga yozing", answer_ru="")
        out = StringIO()
        with self.assertRaises(SystemExit):
            call_command("support_rule_check", stdout=out)
        self.assertIn("moderatsiya muddati", out.getvalue())
        self.assertIn("Qoida farqi: 1 (repo 0, baza 1)", out.getvalue())  # qoralama (REVIEW) hisobga kirmaydi
