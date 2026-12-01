"""Qarorlar: tekshirish, saqlash, tarix, bekor qilish, bog'liq yozuvlarni yopish."""
from django.db import transaction
from django.utils import timezone

from . import realtime
from .models import History, Item, Ref
from .xls import num, snapshot, txt

DESTS = ("STAR", "SUPP", "никуда")
VERDICTS = {
    "goods_star": ("yes", "code", "none"), "goods_supp": ("yes", "code", "none"), "goods_dms": ("code", "create", "skip"),
    "dup_star": ("merge", "notdup"), "dup_supp": ("merge", "notdup"), "dup_food": ("merge", "notdup"), "dup_nonfood": ("merge", "notdup"),
    "units_pairs": ("coef",), "units_nx": ("coef", "stock"), "wh": ("dest",),
}
BULK = {"goods_star": ("yes",), "goods_supp": ("yes",), "dup_star": ("merge",), "dup_supp": ("merge",), "units_pairs": ("coef",), "wh": ("dest",)}


class Bad(Exception):
    pass


class Conflict(Exception):
    def __init__(self, item):
        self.item = item


def clean(it, verdict, answer, comment):
    """(answer, comment) yoki Bad."""
    section, a = it.section, answer if isinstance(answer, dict) else {}
    comment = txt(comment)[:500]
    if verdict not in VERDICTS[section]:
        raise Bad("Bu bo'lim uchun noto'g'ri qaror.")
    if verdict == "yes":
        if not it.data.get("Код ДМС"):
            raise Bad("DMS juftligi yo'q — «Boshqa kod» yoki «DMS'da yo'q» ni tanlang.")
        return {}, comment
    if verdict == "code":
        code = txt(a.get("code"))
        kinds = ["star", "supp"] if section == "goods_dms" else ["dms"]
        refs = list(Ref.objects.filter(kind__in=kinds, code=code, **({"name": txt(a["name"])} if a.get("name") else {}))) if code else []
        if a.get("base") in kinds:
            refs = [r for r in refs if r.kind == a["base"]]
        if not refs:
            raise Bad("Bunday kod ro'yxatda yo'q — ro'yxatdan tanlang.")
        if len(refs) > 1:
            raise Bad("Bu kod bir nechta tovarda bor — ro'yxatdan aniq tovarni tanlang.")
        ref = refs[0]
        if section != "goods_dms" and code == txt(it.data.get("Код ДМС")) and ref.name == txt(it.data.get("Наименование ДМС")):
            raise Bad("Bu kod hozirgi juftlikning o'zi — «Mos» ni tanlang.")
        return {"code": code, "name": ref.name, **({"base": ref.kind} if section == "goods_dms" else {})}, comment
    if verdict == "skip" and len(comment) < 3:
        raise Bad("«Бух'da kerak emas» uchun sababini izohga yozing.")
    if verdict == "coef":
        c = num(a.get("coef"))
        if not c or c <= 0 or c > 1_000_000:
            raise Bad("Koeffitsient 0 dan katta son bo'lsin.")
        return {"coef": int(c) if float(c).is_integer() else round(c, 6)}, comment
    if verdict == "dest":
        dest = txt(a.get("dest"))
        if dest not in DESTS:
            raise Bad("Qayerga ketishini tanlang: STAR, SUPP yoki никуда.")
        out = {"dest": dest, "wh": "", "dep": ""}
        if dest != "никуда":
            s = dest.lower()
            for f, kind in (("wh", f"wh_{s}"), ("dep", f"dep_{s}")):
                v = txt(a.get(f))
                if v and not Ref.objects.filter(kind=kind, name=v).exists():
                    raise Bad("Ombor yoki bo'linma ro'yxatda yo'q — ro'yxatdan tanlang.")
                out[f] = v
            if not out["wh"] and not it.data.get(f"Сейчас в Бух {dest}: склад (подразделение)"):
                raise Bad("Hozir bu bazada ombor belgilanmagan — Бух omborini tanlang.")
        return out, comment
    if verdict == "merge":
        cards = {c["code"]: c for c in it.data["cards"]}
        added, names = [], {}
        mybase = section[4:] if section in ("dup_food", "dup_nonfood") else ""
        for code in a.get("added") or []:
            code = txt(code)
            kind = {"dup_star": ["star"], "dup_supp": ["supp"]}.get(section, ["dms"])
            refs = [r for r in Ref.objects.filter(kind__in=kind, code=code) if not mybase or r.extra.get("base", mybase) == mybase]
            want = txt((a.get("names") or {}).get(code)) if isinstance(a.get("names"), dict) else ""
            ref = next((r for r in refs if r.name == want), refs[0] if refs else None)
            if not ref:
                raise Bad(f"{code}: bunday karta ro'yxatda yo'q.")
            if code not in cards and code not in added:
                added.append(code)
                names[code] = ref.name
        main = txt(a.get("main"))
        out = [c for c in dict.fromkeys(txt(x) for x in a.get("out") or []) if c in cards]
        if main not in cards and main not in added:
            raise Bad("Asosiy kartani tanlang.")
        if main in out:
            raise Bad("Asosiy karta guruhdan chiqarilgan bo'lishi mumkin emas.")
        if len(cards) + len(added) - len(out) < 2:
            raise Bad("Birlashtirish uchun kamida 2 ta karta qolishi kerak.")
        coef = {}
        for code, v in (a.get("coef") or {}).items():
            k = num(v)
            if code in cards and code not in out and code != main and v not in (None, ""):
                if not k or k <= 0:
                    raise Bad("Koeffitsient 0 dan katta son bo'lsin.")
                coef[code] = int(k) if float(k).is_integer() else round(k, 6)
        if section in ("dup_star", "dup_supp") and main in cards:
            for code, c in cards.items():
                if code not in out and code != main and c["stock"] and c["unit"] and cards[main]["unit"] and c["unit"] != cards[main]["unit"] and code not in coef:
                    raise Bad(f"{code}: birligi asosiy kartadan farq qiladi ({c['unit']} / {cards[main]['unit']}) — koeffitsientni kiriting.")
        return {"main": main, "out": out, "added": added, "names": names, "coef": coef}, comment
    return {}, comment


def record(it, user, action, before, bulk=""):
    History.objects.create(item=it, section=it.section, user=user, action=action, before=before, after=snapshot(it), bulk=bulk)
    realtime.broadcast(it.section, {"type": "item", "id": it.pk, "version": it.version, "status": it.status,
                                    "by": (user.get_full_name() or user.username) if user else "", "uid": user.pk if user else None,
                                    "bulk": bool(bulk)})


def apply(it, user, status, verdict, answer, comment, action, bulk=""):
    before = snapshot(it)
    it.status, it.verdict, it.answer, it.comment = status, verdict, answer, comment
    it.version += 1
    it.decided_by, it.decided_at = (user, timezone.now()) if status != Item.OPEN else (None, None)
    it.save(update_fields=["status", "verdict", "answer", "comment", "version", "decided_by", "decided_at"])
    record(it, user, action, before, bulk)


def locked(pk, version):
    it = Item.objects.select_for_update().filter(pk=pk, active=True).first()
    if not it:
        raise Bad("Yozuv topilmadi yoki oxirgi importda yo'q.")
    if version is not None and it.version != version:
        raise Conflict(it)
    return it


def decide(pk, user, verdict, answer=None, comment="", version=None, action="decide", bulk=""):
    with transaction.atomic():
        it = locked(pk, version)
        if verdict == "later":
            apply(it, user, Item.LATER, "", {}, txt(comment)[:500], action, bulk)
        elif verdict == "reopen":
            apply(it, user, Item.OPEN, "", {}, txt(comment)[:500], action, bulk)
            unlink(it, user)
        else:
            a, c = clean(it, verdict, answer, comment)
            apply(it, user, Item.DONE, verdict, a, c, action, bulk)
            link(it, user)
        return it


# ------------------------------------------------------------------ dubl guruhi ↔ tovar qatori
def _goods(it):
    section = {"dup_star": "goods_star", "dup_supp": "goods_supp"}.get(it.section)
    if not section:
        return Item.objects.none()
    return Item.objects.filter(section=section, active=True, key__in=[c["code"] for c in it.data["cards"]], issue="dup")


def link(it, user):
    """Dubl guruhi hal bo'ldi: guruhda qolgan kartalarning «дубль в Бух» qatori (o'sha DMS kodi) «Mos» bo'lib yopiladi;
    qaror o'zgarib guruhdan chiqqan karta yana ochiladi."""
    if it.section not in ("dup_star", "dup_supp"):
        return
    keep = {c["code"] for c in it.data["cards"]} - set(it.answer.get("out") or []) if it.verdict == "merge" else set()
    for g in _goods(it):
        mine = g.answer.get("by_group") == it.pk
        if g.key in keep and (txt(g.data.get("Код ДМС")), txt(g.data.get("Наименование ДМС"))) == (it.data["ref"], it.data["ref_name"]):
            if g.status in (Item.OPEN, Item.LATER):
                apply(g, user, Item.DONE, "yes", {"by_group": it.pk}, g.comment, "auto", f"g{it.pk}")
        elif mine:
            apply(g, user, Item.OPEN, "", {}, g.comment, "auto", f"g{it.pk}")


def unlink(it, user):
    for g in _goods(it):
        if g.answer.get("by_group") == it.pk:
            apply(g, user, Item.OPEN, "", {}, g.comment, "auto", f"g{it.pk}")


def undo(h, user):
    """Bitta tarix yozuvini orqaga qaytarish: yozuv o'shandan keyin o'zgarmagan bo'lishi shart."""
    with transaction.atomic():
        it = Item.objects.select_for_update().get(pk=h.item_id)
        h.refresh_from_db()
        if h.undone or snapshot(it) != h.after:
            raise Conflict(it)
        b = h.before
        apply(it, user, b.get("status", Item.OPEN), b.get("verdict", ""), b.get("answer") or {}, b.get("comment", ""), "undo")
        History.objects.filter(pk=h.pk).update(undone=True)
        unlink(it, user) if it.status != Item.DONE else link(it, user)
        return it
