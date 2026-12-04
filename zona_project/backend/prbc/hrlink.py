"""HR2 (egasi 04.12): bizdagi yozuvni — Mas'uliyat a'zosi, inventar xodimi, support kontakti — PRBC kadriga bog'lash.

Bog'langanda kadrdan maydonlar yoziladi (bo'sh PRBC qiymati — mavjudini o'chirmaydi), keyin har HR sinxronidan keyin yangilanadi.
Qo'lda o'zgartirilgan maydon — joriy qiymati biz oxirgi yozgan qiymatdan farq qiladi — ustidan yozilmaydi.
Mas'uliyat a'zosining ismi kadrdan o'zgartirilmaydi: ism bo'yicha yo'naltirish, javob matnlari va jamoa ro'yxatlari shunga
tayanadi (PRBC'da F.I.Sh. katta harf va otasining ismi bilan) — kadr ismi kartada ko'rinadi."""
from django.db import transaction

from .models import Change, Person

TARGETS = {
    "member": {"module": "zona", "label": "Mas'uliyat a'zosi",
               "fields": {"role": "position", "phone": "phone", "email": "email"}},
    "inv_employee": {"module": "inventory", "label": "Inventar xodimi",
                     "fields": {"full_name": "full_name", "position": "position", "phone": "phone", "department": "department"}},
    "tg_user": {"module": "support", "label": "Support kontakti",
                "fields": {"real_name": "full_name", "position": "position", "department": "department", "phone": "phone"}},
}


class Conflict(Exception):
    """Tanlangan kadr shu turdagi boshqa yozuvga bog'langan."""

    def __init__(self, label):
        super().__init__(label)
        self.label = label


def model_of(target):
    from inventory.models import Employee
    from support.models import TgUser
    from zona.models import Member
    return {"member": Member, "inv_employee": Employee, "tg_user": TgUser}[target]


def label_of(target, obj):
    if target == "member":
        return obj.name
    if target == "inv_employee":
        return obj.full_name
    return (obj.real_name or obj.name) + (f" @{obj.username}" if obj.username else "")


def can_edit(user, target, obj=None):
    """Huquq modul bo'yicha: a'zo — Mas'uliyat platformasi, support kontakti — Support bot (tahrirlash darajasi);
    inventar xodimi — inventarizatsiya boshqaruvchisi yoki o'sha filial xodimi. Administrator — hammasi."""
    from zona import modules
    if not (user and user.is_authenticated) or target not in TARGETS:
        return False
    if modules.is_admin(user):
        return True
    if target == "inv_employee":
        from inventory.access import COLLECTOR, MANAGER, can_write_branch, level_of
        lvl = level_of(user)
        if obj is None:
            return lvl in (MANAGER, COLLECTOR)
        return lvl == MANAGER or can_write_branch(user, obj.branch_id)
    return modules.allowed(user, TARGETS[target]["module"], modules.EDIT)


def can_view(user, target, obj=None):
    """HR3: kadr kartasini ko'rish — yozuv turi modulida kamida ko'rish darajasi (inventar — o'z filiallari doirasida)."""
    from zona import modules
    if not (user and user.is_authenticated) or target not in TARGETS:
        return False
    if modules.is_admin(user):
        return True
    if target == "inv_employee":
        from inventory.access import branch_scope, level_of
        if level_of(user) is None:
            return False
        ids = branch_scope(user) if obj is not None else None
        return ids is None or obj.branch_id in ids
    return modules.allowed(user, TARGETS[target]["module"], modules.VIEW)


def cards(user, target):
    """HR3: {yozuv id: qisqa kadr kartasi} — shu turdagi kadrga bog'langan (qo'lda yoki avtomatik) hamma yozuv uchun."""
    qs = Person.objects.filter(**{f"{target}__isnull": False})
    if target == "inv_employee":
        from inventory.access import branch_scope
        ids = branch_scope(user)
        if ids is not None:
            qs = qs.filter(inv_employee__branch_id__in=ids)
    out = {}
    for p in qs.only("id", "full_name", "position", "department", "company", "phone", "tab_number", "status", "left_on",
                     "prbc_hr_id", f"{target}_id"):
        out[getattr(p, f"{target}_id")] = card(p)
    return out


def card(p):
    from zona.serializers import _person_card
    return _person_card(p) if p else None


def _values(p, target):
    """{bizdagi maydon: kadr qiymati} — faqat bo'sh bo'lmaganlari, maydon uzunligigacha qisqartirilgan."""
    model, out = model_of(target), {}
    for f, src in TARGETS[target]["fields"].items():
        v = " ".join(str(getattr(p, src) or "").split())
        if v:
            out[f] = v[:model._meta.get_field(f).max_length]
    return out


def fill(p, obj, target, force=False):
    """Kadrdan yozish. force — bog'lash paytida (hammasi); aks holda faqat biz oxirgi yozgan qiymati o'zgarmagan maydonlar.
    -> o'zgargan maydonlar ro'yxati. p.hr_filled yangilanadi (saqlash — chaqiruvchida)."""
    filled = dict((p.hr_filled or {}).get(target) or {})
    changed = []
    for f, v in _values(p, target).items():
        cur = getattr(obj, f) or ""
        if not force and (f not in filled or cur != filled[f]):
            continue  # qo'lda o'zgartirilgan (yoki biz yozmagan) — tegilmaydi
        if cur != v:
            setattr(obj, f, v)
            changed.append(f)
        filled[f] = v
    if changed:
        obj.save(update_fields=changed + (["updated_at"] if any(x.name == "updated_at" for x in obj._meta.fields) else []))
    p.hr_filled = {**(p.hr_filled or {}), target: filled}
    return changed


def manual_fields(p, obj, target):
    filled = (p.hr_filled or {}).get(target) or {}
    return [f for f, v in filled.items() if (getattr(obj, f) or "") != v]


def linked_person(target, obj):
    return Person.objects.filter(**{target: obj}).first()


def state(target, obj):
    p = linked_person(target, obj)
    return {"person": card(p), "manual": manual_fields(p, obj, target) if p else [],
            "fields": list(TARGETS[target]["fields"])}


@transaction.atomic
def link(target, obj, person, actor="", move=False):
    """Yozuvni kadrga bog'lash (person=None — uzish). Kadr shu turdagi boshqa yozuvga bog'langan bo'lsa — Conflict (move=True — ko'chiriladi).
    -> {maydon: yozilgan qiymat}."""
    for old in Person.objects.select_for_update().filter(**{target: obj}).exclude(pk=getattr(person, "pk", None)):
        setattr(old, target, None)
        old.hr_filled = {k: v for k, v in (old.hr_filled or {}).items() if k != target} or None
        old.link_manual = True
        old.save()
        Change.objects.create(person=old, kind=Change.LINKED, actor=actor,
                              text=f"Qo'lda uzildi: {old.full_name} — {TARGETS[target]['label']} «{label_of(target, obj)}»"[:500])
    if person is None:
        return {}
    other = getattr(person, target)
    if other is not None and other.pk != obj.pk:
        if not move:
            raise Conflict(label_of(target, other))
        Change.objects.create(person=person, kind=Change.LINKED, actor=actor,
                              text=f"Ko'chirildi: {person.full_name} — «{label_of(target, other)}» → «{label_of(target, obj)}»"[:500])
    already = other is not None and other.pk == obj.pk and target in (person.hr_filled or {})
    setattr(person, target, obj)
    person.link_manual = True
    if not already:
        person.hr_filled = {k: v for k, v in (person.hr_filled or {}).items() if k != target}
    changed = fill(person, obj, target, force=not already)
    person.save()
    if not already:
        text = f"Qo'lda bog'landi: {person.full_name} — {TARGETS[target]['label']} «{label_of(target, obj)}»"
        Change.objects.create(person=person, kind=Change.LINKED, actor=actor,
                              text=(text + (f" (kadrdan: {', '.join(changed)})" if changed else ""))[:500])
    return {f: getattr(obj, f) for f in TARGETS[target]["fields"]}


def refresh_links():
    """Har HR sinxronidan keyin: kadr orqali bog'langan yozuvlarda lavozim / bo'lim / telefon … yangilanadi
    (qo'lda o'zgartirilgani — yo'q). -> yangilangan yozuvlar soni."""
    n = 0
    for p in Person.objects.filter(hr_filled__isnull=False).select_related("member", "inv_employee", "tg_user"):
        before = p.hr_filled
        for target in list((p.hr_filled or {}).keys()):
            obj = getattr(p, target, None) if target in TARGETS else None
            if obj is None:
                p.hr_filled = {k: v for k, v in (p.hr_filled or {}).items() if k != target}
                continue
            if fill(p, obj, target):
                n += 1
        if p.hr_filled != before:
            Person.objects.filter(pk=p.pk).update(hr_filled=p.hr_filled or None)
    return n
