"""Ertalabki nazorat hisoboti (admin chatiga har kuni 09:00 dan keyin keladigan bilan bir xil).
  python manage.py support_control_report                     # kecha — ekranga
  python manage.py support_control_report --date 2026-11-28   # boshqa kun
  python manage.py support_control_report --send              # admin chatiga ham yuborish
"""
import re
from datetime import date

from django.core.management.base import BaseCommand, CommandError

from support import control_report


class Command(BaseCommand):
    help = "Nazorat hisoboti: savollar, bot hal qildi (hammasi / mustaqil), mas'ullar, ochiq savollar, PRBC vazifalari."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="Toshkent kuni YYYY-MM-DD (standart: kecha)")
        parser.add_argument("--send", action="store_true", help="admin chatiga yuborish")

    def handle(self, *args, **o):
        try:
            day = date.fromisoformat(o["date"]) if o.get("date") else None
        except ValueError as e:
            raise CommandError("--date: YYYY-MM-DD") from e
        text = control_report.build(day=day)
        self.stdout.write(re.sub(r"<[^>]+>", "", text))
        if o["send"]:
            from support.models import Bot
            from support.telegram import Client
            from zona.crypto import decrypt
            bot = Bot.objects.exclude(admin_chat_id=None).order_by("pk").first()
            if not bot:
                self.stderr.write("admin chati yo'q")
                return
            Client(decrypt(bot.token_enc)).send(bot.admin_chat_id, text)
            self.stdout.write("yuborildi")
