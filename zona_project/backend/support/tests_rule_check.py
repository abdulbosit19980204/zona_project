"""M10: marshrut / parol / moderatsiya qoidasi bot_skill.md, kod va bazada bir xil — farq bo'lsa test yiqiladi."""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from . import rule_check
from .models import Entry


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

    def test_db_command_lists_conflicts_and_fails(self):
        Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="T", answer="Moderatsiya 45 daqiqa", answer_ru="")
        Entry.objects.create(kind=Entry.FAQ, status=Entry.REVIEW, title="Q", answer="Parolni guruhga yozing", answer_ru="")
        out = StringIO()
        with self.assertRaises(SystemExit):
            call_command("support_rule_check", stdout=out)
        self.assertIn("moderatsiya muddati", out.getvalue())
        self.assertIn("Qoida farqi: 1 (repo 0, baza 1)", out.getvalue())  # qoralama (REVIEW) hisobga kirmaydi
