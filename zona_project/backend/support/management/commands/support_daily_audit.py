"""Kunlik jonli audit (M7) qo'lda: bot javoblari fayli va xulosa. Faqat o'qiydi.

    manage.py support_daily_audit                 # bugun
    manage.py support_daily_audit --day 2026-11-30 --send   # admin chatiga ham
"""
from datetime import date

from django.core.management.base import BaseCommand
from django.utils import timezone

from support import daily_audit


class Command(BaseCommand):
    help = "Kunlik audit: kunning hamma bot javobi (shubhalilari tepada) -> EVAL_DIR/javoblar_YYYYMMDD.md"

    def add_arguments(self, parser):
        parser.add_argument("--day", default="", help="YYYY-MM-DD (standart: bugun, Toshkent)")
        parser.add_argument("--out", default="", help="papka (standart: SUPPORT_EVAL_DIR)")
        parser.add_argument("--send", action="store_true", help="xulosani admin chatiga yuborish")

    def handle(self, *args, **opts):
        from support.control_report import _tz
        day = date.fromisoformat(opts["day"]) if opts["day"] else timezone.localtime(timezone.now(), _tz()).date()
        text, summ = daily_audit.build(day)
        fp = daily_audit.write(day, text, opts["out"] or None)
        msg = daily_audit.message(day, summ, fp)
        self.stdout.write(f"{day}: javob {summ['total']}, shubhali {summ['suspicious']} {summ['by_flag']} -> {fp or '(yozilmadi)'}")
        if opts["send"]:
            from support.models import Bot
            from support.telegram import Client
            from zona.crypto import decrypt
            bot = Bot.objects.exclude(admin_chat_id=None).order_by("pk").first()
            if bot and bot.token_enc:
                Client(decrypt(bot.token_enc)).send(bot.admin_chat_id, msg)
                self.stdout.write("admin chatiga yuborildi")
