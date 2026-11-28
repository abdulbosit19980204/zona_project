"""AI provayderlari holati va limitlar (admin chatiga keladigan kunlik hisobot bilan bir xil).
  python manage.py support_ai_status            # ekranga
  python manage.py support_ai_status --send     # admin chatiga ham yuborish
"""
import re

from django.core.management.base import BaseCommand

from support import ai_watch


class Command(BaseCommand):
    help = "AI provayderlari holati, so'rovlar, tokenlar va ichki kunlik limit."

    def add_arguments(self, parser):
        parser.add_argument("--send", action="store_true", help="admin chatiga yuborish")

    def handle(self, *args, **o):
        text = ai_watch.summary()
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
