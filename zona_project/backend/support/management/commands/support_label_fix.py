"""AN16: AI belgilagan toifa qoidaga zid va mas'uli boshqa bo'lgan savollar — ro'yxat; --apply bilan qoida toifasiga qaytariladi.

  python manage.py support_label_fix --since 2026-11-23                          # faqat ro'yxat (o'qiydi)
  python manage.py support_label_fix --since 2026-11-23 --ai prbc_outlet --apply  # shu AI toifasidagilarini tuzatadi
Xodim belgilagan (staff) savollarga tegmaydi; matn, holat, javob o'zgarmaydi. Oldin baza zaxirasi.
"""
from datetime import datetime

from django.core.management.base import BaseCommand
from django.utils import timezone

from support import systems
from support.models import Message, Settings


class Command(BaseCommand):
    help = "AI toifasi qoidaga zid (mas'ul boshqa) savollar; --apply — qoida toifasiga qaytaradi"

    def add_arguments(self, parser):
        parser.add_argument("--since", required=True, help="YYYY-MM-DD")
        parser.add_argument("--ai", default="", help="faqat shu AI toifasi (masalan prbc_outlet)")
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **o):
        since = timezone.make_aware(datetime.strptime(o["since"], "%Y-%m-%d"))
        s, n, done = Settings.load(), 0, 0
        qs = (Message.objects.filter(kind=Message.QUESTION, labeled_by="ai", created_at__gte=since).exclude(stage="dup")
              .select_related("entry").order_by("id"))
        if o["ai"]:
            qs = qs.filter(category=o["ai"])
        for q in qs:
            new = systems.final_category(q, q.category, s)
            if new == q.category:
                continue
            n += 1
            self.stdout.write(f"#{q.pk} {q.category} -> {new} | {(q.text or q.ocr_text or '(rasm)')[:60]}".replace("\n", " "))
            if o["apply"]:
                done += Message.objects.filter(pk=q.pk, labeled_by="ai", category=q.category).update(category=new)
        self.stdout.write(f"zid: {n}, tuzatildi: {done}")
