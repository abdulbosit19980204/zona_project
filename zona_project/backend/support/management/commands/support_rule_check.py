"""Bitta qoida ikki joyda farq qilmasin (M10): marshrut, parol, moderatsiya muddati — bot_skill.md, kod va bilim bazasi.

    manage.py support_rule_check      # zid qatorlar ro'yxati; bo'lsa chiqish kodi 1. Faqat o'qiydi.
"""
import sys

from django.core.management.base import BaseCommand

from support import rule_check


class Command(BaseCommand):
    help = "Qoida farqlari: bot_skill.md / kod / tasdiqlangan yozuvlar (marshrut, parol, moderatsiya muddati)"

    def handle(self, *args, **opts):
        repo, db = rule_check.check_repo(), rule_check.check_db()
        for src, rule, line in repo:
            self.stdout.write(f"✗ {src} · {rule_check.LABEL[rule]}: {line[:160]}")
        for pk, lang, rule, line in db:
            self.stdout.write(f"✗ #{pk} {lang} · {rule_check.LABEL[rule]}: {line[:160]}")
        n = len(repo) + len(db)
        self.stdout.write(f"Qoida farqi: {n} (repo {len(repo)}, baza {len(db)})")
        if n:
            sys.exit(1)
