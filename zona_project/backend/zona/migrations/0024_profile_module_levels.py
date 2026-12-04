"""Profile.modules: ro'yxat → {modul: daraja}. Har foydalanuvchiga hozir ishlatayotgan kirishi aniq yoziladi
(endi belgilanmagan modul — yopiq). Rol bo'yicha: viewer — ko'rish, editor — tahrirlash (Mas'uliyat, Support, o'z AI sarfi);
inventarizatsiya / NSI — o'sha moduldagi dostupidan (boshqaruvchi — to'liq)."""
from django.db import migrations

INV = {"manager": "full", "director": "view", "collector": "edit"}
NSI = {"manager": "full", "editor": "edit", "viewer": "view"}
BY_ROLE = {
    "viewer": {"zona": "view", "support": "view", "aiusage": "view"},
    "editor": {"zona": "edit", "support": "edit", "aiusage": "view"},
    "inventory": {"inventory": "edit"},
    "nsi": {"nsi": "edit"},
    "aiusage": {"aiusage": "view"},
}


def forward(apps, schema_editor):
    Profile = apps.get_model("zona", "Profile")
    try:
        inv = {a.user_id: a.level for a in apps.get_model("inventory", "Access").objects.all()}
    except LookupError:
        inv = {}
    try:
        nsi = {a.user_id: a.level for a in apps.get_model("nsi", "Access").objects.all()}
    except LookupError:
        nsi = {}
    for p in Profile.objects.all():
        old = p.modules
        if isinstance(old, dict):
            continue
        if old:
            lvl = "edit" if p.role in ("editor", "inventory", "nsi") else "view"
            new = {k: lvl for k in old}
        else:
            new = dict(BY_ROLE.get(p.role, {}))
        if p.user_id in inv:
            new["inventory"] = INV.get(inv[p.user_id], "view")
        if p.user_id in nsi:
            new["nsi"] = NSI.get(nsi[p.user_id], "view")
        p.modules = {k: new.get(k) for k in ("zona", "support", "prbc", "nsi", "inventory", "qrdrive", "aiusage")}
        p.save(update_fields=["modules"])


def backward(apps, schema_editor):
    Profile = apps.get_model("zona", "Profile")
    for p in Profile.objects.all():
        if isinstance(p.modules, dict):
            p.modules = sorted(k for k, v in p.modules.items() if v)
            p.save(update_fields=["modules"])


class Migration(migrations.Migration):
    dependencies = [
        ("zona", "0023_profile_modules"),
        ("inventory", "0008_catalog_more_types"),
        ("nsi", "0002_groups"),
    ]
    operations = [migrations.RunPython(forward, backward)]
