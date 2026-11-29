"""Suhbatni holatlarga ajratish sinovi (KOORDINATSIYA 0e) — PM to'plami bo'yicha, bazaga hech narsa yozilmaydi.

  python manage.py support_case_eval                                  # AI'siz qoidalar + prod natijasi
  python manage.py support_case_eval --with-ai                        # noaniqda AI (limit sarflanadi — pullik kalit bilan)

Natija: <out>/case_eval_YYYYMMDD_HHMM.{md,json}.
"""
import json
import os

from django.core.management.base import BaseCommand
from django.utils import timezone

from support import case_eval


class Command(BaseCommand):
    help = "Suhbat → holat ajratish aniqligi (PM belgilagan suhbat_toplam.json)."

    def add_arguments(self, parser):
        parser.add_argument("--file", default="/var/lib/foydali/eval/suhbat_toplam.json")
        parser.add_argument("--with-ai", action="store_true", help="Noaniq holatda AI qarori (jonli bot limitidan!)")
        parser.add_argument("--out", default="/var/lib/foydali/eval")

    def handle(self, *args, **o):
        res = case_eval.run(o["file"], use_ai=o["with_ai"])
        os.makedirs(o["out"], exist_ok=True)
        base = os.path.join(o["out"], "case_eval_" + timezone.localtime().strftime("%Y%m%d_%H%M"))
        with open(base + ".json", "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
        with open(base + ".md", "w", encoding="utf-8") as f:
            f.write(case_eval.markdown(res))
        rp, pr = res["replay"], res["prod"]
        self.stdout.write(f"replay {rp['ok']}/{rp['total']} = {rp['pct']}% | prod {pr['ok']}/{pr['total']} = {pr['pct']}%")
        self.stdout.write(f"fayl: {base}.md")
