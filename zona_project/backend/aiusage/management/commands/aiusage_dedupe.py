"""Bir kompyuter bir necha marta ulangan bo'lsa — yozuvlarni bittaga qo'shish (sarf ikki marta sanalmaydi)."""
from django.core.management.base import BaseCommand
from django.db import transaction

from aiusage import services
from aiusage.models import ClaudeAccount


class Command(BaseCommand):
    help = "AI sarfi: dublikat qurilmalarni birlashtirish va limit kalibrovkasini qayta hisoblash"

    def handle(self, *args, **opts):
        with transaction.atomic():
            n = services.dedupe_all()
        for a in ClaudeAccount.objects.all():
            services.calibrate(a)
        self.stdout.write(f"merged={n}")
