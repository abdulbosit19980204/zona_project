"""HR4 (PM 04.12): dublikat kadrlarni birlashtirish — administrator amali.

Oldindan ko'rsatish (plan): qaysi bog'lanishlar (kontakt o'rni, Mas'uliyat a'zosi, inventar xodimi, Telegram foydalanuvchisi), PRBC id'lari,
va boshqa yozuvlardagi havolalar (o'zgarishlar tarixi, PRBC vazifalari, panel foydalanuvchilari, AI sarfi) qoldiriladigan kadrga ko'chadi.
Birlashtirish — bitta tranzaksiya; o'chiriladigan kadrning to'liq nusxasi va ko'chirilgan havolalar «merged» yozuviga (Change.data)
saqlanadi (zaxira / tekshiruv uchun). Ikkala kadrda bir turdagi turli bog'lanish bo'lsa — birlashtirilmaydi (avval qo'lda uzing)."""
from django.db import transaction
from django.forms.models import model_to_dict

from .models import Change, Person

LINKS = ("staff_person", "member", "inv_employee", "tg_user")
IDS = ("prbc_user", "prbc_hr_id", "prbc_employee")
FILL = ("tab_number", "position", "department", "company", "phone", "email", "hired_on", "left_on", "left_reason", "hire_task",
        "leave_task", "agent_code")
MERGED = "merged"


def _label(obj):
    return str(obj) if obj is not None else ""


def _relations():
    """Person'ga ishora qiluvchi boshqa jadvallar (FK): Change, Task, zona.Profile, aiusage …"""
    # related_name="+" (aiusage) — yashirin munosabat, shuning uchun include_hidden
    return [f for f in Person._meta.get_fields(include_hidden=True)
            if f.auto_created and not f.concrete and (f.one_to_many or f.one_to_one)]


def plan(keep, drop):
    """-> {links: [{field, label}], ids: [...], fields: [...], refs: {model: n}, conflicts: [{field, keep, drop}]}"""
    if keep.pk == drop.pk:
        return {"links": [], "ids": [], "fields": [], "refs": {}, "conflicts": [{"field": "self", "keep": "", "drop": ""}]}
    out = {"links": [], "ids": [], "fields": [], "refs": {}, "conflicts": []}
    for f in LINKS:
        a, b = getattr(keep, f"{f}_id"), getattr(drop, f"{f}_id")
        if b and not a:
            out["links"].append({"field": f, "label": _label(getattr(drop, f))})
        elif a and b and a != b:
            out["conflicts"].append({"field": f, "keep": _label(getattr(keep, f)), "drop": _label(getattr(drop, f))})
    for f in IDS:
        a, b = getattr(keep, f), getattr(drop, f)
        if b is not None and a is None:
            out["ids"].append(f)
        elif a is not None and b is not None and a != b:
            out["conflicts"].append({"field": f, "keep": str(a), "drop": str(b)})
    out["fields"] = [f for f in FILL if getattr(drop, f) and not getattr(keep, f)]
    for r in _relations():
        n = r.related_model.objects.filter(**{r.field.name: drop}).count()
        if n:
            out["refs"][f"{r.related_model._meta.app_label}.{r.related_model.__name__}"] = n
    return out


@transaction.atomic
def merge(keep, drop, actor=""):
    """drop -> keep. -> plan (bajarilgan). Ziddiyat bo'lsa — ValueError (hech narsa o'zgarmaydi)."""
    keep = Person.objects.select_for_update().get(pk=keep.pk)
    drop = Person.objects.select_for_update().get(pk=drop.pk)
    p = plan(keep, drop)
    if p["conflicts"]:
        raise ValueError("Ikkala kadrda turli bog'lanish / PRBC id bor: " + ", ".join(c["field"] for c in p["conflicts"]))
    snapshot = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in model_to_dict(drop).items()}
    snapshot["id"] = drop.pk
    moved = {}
    for r in _relations():
        if r.related_model is Change:
            continue  # tarix — pastda, merged yozuvi bilan birga
        ids = list(r.related_model.objects.filter(**{r.field.name: drop}).values_list("pk", flat=True))
        if ids:
            r.related_model.objects.filter(pk__in=ids).update(**{r.field.name: keep})
            moved[f"{r.related_model._meta.app_label}.{r.related_model.__name__}"] = ids
    ids_vals = {f: getattr(drop, f) for f in p["ids"]}
    links = {x["field"]: getattr(drop, f"{x['field']}_id") for x in p["links"]}
    # unique maydonlar: avval o'chiriladigandan bo'shatiladi
    Person.objects.filter(pk=drop.pk).update(**{f: None for f in (*IDS, *LINKS)})
    for f, v in ids_vals.items():
        setattr(keep, f, v)
    for f, v in links.items():
        setattr(keep, f"{f}_id", v)
    for f in p["fields"]:
        setattr(keep, f, getattr(drop, f))
    if drop.code_manual and "agent_code" in p["fields"]:
        keep.code_manual = True
    keep.link_manual = keep.link_manual or drop.link_manual
    keep.in_roster = keep.in_roster or drop.in_roster
    keep.sources = sorted(set(keep.sources or []) | set(drop.sources or []))
    if drop.hr_filled:
        keep.hr_filled = {**drop.hr_filled, **(keep.hr_filled or {})}
    keep.save()
    Change.objects.filter(person=drop).update(person=keep)
    Change.objects.create(person=keep, kind=MERGED, actor=actor,
                          text=f"Birlashtirildi: «{drop.full_name}» (#{drop.pk}) → «{keep.full_name}» (#{keep.pk})"[:500],
                          data={"dropped": snapshot, "moved": moved, "plan": p})
    drop.delete()
    return p
