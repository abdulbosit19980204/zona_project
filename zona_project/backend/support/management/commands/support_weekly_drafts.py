"""Haftalik standart taklifi (har dushanba 08:00 da avtomatik keladigan bilan bir xil).
  python manage.py support_weekly_drafts --dry          # nima taklif qilinishini ko'rish (bazaga yozmaydi)
  python manage.py support_weekly_drafts                # qoralama / ibora takliflarini yozish
  python manage.py support_weekly_drafts --send         # va admin chatiga xabar
  --days 7 (davr), --ai / --no-ai (standart: Claude ulangan bo'lsa AI bilan)
"""
import re

from django.core.management.base import BaseCommand

from support import weekly_drafts


class Command(BaseCommand):
    help = "O'tgan hafta odamga uzatilgan savollardan standart qoralamalari va ibora takliflari."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=weekly_drafts.DAYS)
        parser.add_argument("--dry", action="store_true", help="bazaga yozmaslik")
        parser.add_argument("--send", action="store_true", help="admin chatiga yuborish")
        parser.add_argument("--ai", dest="ai", action="store_true", default=None)
        parser.add_argument("--no-ai", dest="ai", action="store_false")

    def handle(self, *args, **o):
        res = weekly_drafts.run(days=max(1, min(o["days"], 60)), use_ai=o["ai"], dry=o["dry"])
        text = weekly_drafts.message(res)
        self.stdout.write(re.sub(r"<[^>]+>", "", text) + ("\n(--dry: bazaga yozilmadi)" if o["dry"] else ""))
        if o["send"] and not o["dry"] and res["drafts"] + res["phrases"]:
            from support.models import Bot
            from support.telegram import Client
            from zona.crypto import decrypt
            bot = Bot.objects.exclude(admin_chat_id=None).order_by("pk").first()
            if bot:
                Client(decrypt(bot.token_enc)).send(bot.admin_chat_id, text)
                self.stdout.write("yuborildi")
