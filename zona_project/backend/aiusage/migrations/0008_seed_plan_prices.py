"""claude.com/pricing (2026-12-04, soliqsiz) narxlari. Administrator panelda o'zgartiradi."""
import datetime

from django.db import migrations

PLANS = [
    # key, nomi, oylik, yillik (oyiga), limit (Pro = 1), o'rin uchun, izoh
    ("pro", "Pro", "20", "17", 1.0, False, ""),
    ("max", "Max", "100", None, 5.0, False, "5x Pro; $100/oy API krediti"),
    ("ultra", "Ultra", "200", None, 10.0, False, "10x Pro haftasiga; 5 soatlik limit yo'q; $200/oy API krediti"),
    ("team_standard", "Team Standard", "25", "20", 1.25, True, "2–150 o'rin; Pro dan ko'proq (nisbat taxminiy)"),
    ("team_premium", "Team Premium", "125", "100", 6.25, True, "Standard dan 5x"),
    ("enterprise", "Enterprise", None, "20", None, True, "o'rin + API narxida sarf; 20 o'rindan, yillik"),
    ("api", "API", None, None, None, False, "faqat sarf (API narxi)"),
]


def seed(apps, schema_editor):
    PlanPrice = apps.get_model("aiusage", "PlanPrice")
    AiConfig = apps.get_model("aiusage", "AiConfig")
    for i, (k, n, m, a, x, seat, note) in enumerate(PLANS):
        PlanPrice.objects.update_or_create(key=k, defaults={"name": n, "monthly_usd": m, "annual_monthly_usd": a, "usage_x": x,
                                                             "per_seat": seat, "note": note, "order": i})
    AiConfig.objects.get_or_create(pk=1, defaults={"vat_pct": 12, "prices_checked_at": datetime.date(2026, 12, 4)})


class Migration(migrations.Migration):
    dependencies = [("aiusage", "0007_plan_prices")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
