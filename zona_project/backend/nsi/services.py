"""Qarorlar: tekshirish, saqlash, tarix, bekor qilish, bog'liq yozuvlarni yopish."""
from django.db import transaction
from django.utils import timezone

from . import realtime
from .models import History, Item, Ref
from .xls import num, snapshot, txt, unit_key

DESTS = ("STAR", "SUPP", "никуда")
VERDICTS = {
    "goods_star": ("yes", "code", "none"), "goods_supp": ("yes", "code", "none"), "goods_dms": ("code", "create", "skip"),
    "dup_star": ("merge", "notdup"), "dup_supp": ("merge", "notdup"), "dup_food": ("merge", "notdup"), "dup_nonfood": ("merge", "notdup"),
    "units_pairs": ("coef",), "units_nx": ("coef", "stock"), "merged_star": ("split", "same", "unknown"), "merged_supp": ("split", "same", "unknown"), "wh": ("dest",),
}
BULK = {"goods_star": ("yes",), "goods_supp": ("yes",), "dup_star": ("merge",), "dup_supp": ("merge",), "units_pairs": ("coef",), "wh": ("dest",), "merged_star": ("same",), "merged_supp": ("same",)}


class Bad(Exception):
    pass


class Conflict(Exception):
    def __init__(self, item):
        self.item = item


def clean(it, verdict, answer, comment):
    """(answer, comment) yoki Bad."""
    section, a = it.section, answer if isinstance(answer, dict) else {}
    comment = txt(comment)[:500]
    if verdict not in (("merge", "notdup") if is_group(it) else VERDICTS[section]):
        raise Bad("Bu bo'lim uchun noto'g'ri qaror.")
    if verdict == "notdup":
        return {}, comment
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
            kind = [GOODS_OF[section][6:]] if section in GOODS_OF else ["dms"]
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
        if section in GOODS_OF and main in cards:
            for code, c in cards.items():
                if code not in out and code != main and c["stock"] and c["unit"] and cards[main]["unit"] and unit_key(c["unit"]) != unit_key(cards[main]["unit"]) and code not in coef:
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
            unlink(it, user)
        elif verdict == "reopen":
            apply(it, user, Item.OPEN, "", {}, txt(comment)[:500], action, bulk)
            unlink(it, user)
        else:
            a, c = clean(it, verdict, answer, comment)
            clash(it, verdict, a)
            apply(it, user, Item.LATER if verdict == "unknown" else Item.DONE, verdict, a, c, action, bulk)
            link(it, user)
        return it


# ------------------------------------------------------------------ guruh (bir xil DMS tovari) ↔ tovar qatorlari
GOODS_OF = {"dup_star": "goods_star", "dup_supp": "goods_supp", "goods_star": "goods_star", "goods_supp": "goods_supp"}


def is_group(it):
    return "cards" in it.data


def _rows(it):
    section = GOODS_OF.get(it.section) if is_group(it) else None
    if not section:
        return Item.objects.none()
    return Item.objects.filter(section=section, active=True, key__in=[c["code"] for c in it.data["cards"]])


def _released(it):
    """Guruhdan chiqqan kartalar: ular alohida tovar sifatida yana ko'rib chiqiladi."""
    codes = {c["code"] for c in it.data["cards"]}
    if it.status != Item.DONE:
        return set()
    return codes if it.verdict == "notdup" else set(it.answer.get("out") or []) & codes


def link(it, user):
    """Guruh saqlandi: ichida qolgan kartalar «Mos» bo'lib yopiladi, chiqarilganlari tovarlar ro'yxatiga qaytadi."""
    if not is_group(it):
        return
    out = _released(it)
    for g in _rows(it):
        mine = g.answer.get("by_group") == it.pk
        if g.key in out:
            if mine:
                apply(g, user, Item.OPEN, "", {}, g.comment, "auto", f"g{it.pk}")
            Item.objects.filter(pk=g.pk).update(covered=False)
        else:
            if it.status == Item.DONE and g.status in (Item.OPEN, Item.LATER):
                apply(g, user, Item.DONE, "yes", {"by_group": it.pk}, g.comment, "auto", f"g{it.pk}")
            Item.objects.filter(pk=g.pk).update(covered=True)


def unlink(it, user):
    """Guruh qayta ochildi: kartalar yana faqat guruh ichida ko'rinadi (xodim alohida hal qilgani o'zgarmaydi)."""
    for g in _rows(it):
        if g.answer.get("by_group") == it.pk:
            apply(g, user, Item.OPEN, "", {}, g.comment, "auto", f"g{it.pk}")
            g.refresh_from_db()
        Item.objects.filter(pk=g.pk).update(covered=g.status == Item.OPEN)


# ------------------------------------------------------------------ 5-fayl (birlashtirilganlar) ↔ 4-fayl (dubl guruhlari)
def pair_codes(it):
    return it.key.split(">", 1)


def merged_of(group):
    """Guruh ichidagi ikkala kartasi ham 5-faylda shubhali juftlik bo'lgan yozuvlar."""
    base = (GOODS_OF.get(group.section) or "")[6:]
    codes = {c["code"] for c in group.data.get("cards") or []}
    return [m for m in Item.objects.filter(section=f"merged_{base}", active=True) if set(pair_codes(m)) <= codes] if base else []


def groups_of(m):
    a, b = pair_codes(m)
    base = m.section[7:]
    return [g for g in Item.objects.filter(section__in=[f"dup_{base}", f"goods_{base}"], active=True, search__contains=a.lower())
            if is_group(g) and {a, b} <= {c["code"] for c in g.data["cards"]}]


def clash(it, verdict, answer):
    """Ikki bo'limdagi qarorlar bir-biriga zid bo'lmasin."""
    if verdict == "merge":
        out = set(answer.get("out") or [])
        for m in merged_of(it):
            if m.status == Item.DONE and m.verdict == "split" and not set(pair_codes(m)) & out:
                raise Bad(f"{' va '.join(pair_codes(m))}: «Birlashtirilganlar» bo'limida har xil tovar deb belgilangan — bittasini guruhdan chiqaring.")
    if it.section.startswith("merged_"):
        a, b = pair_codes(it)
        for g in groups_of(it):
            if g.status != Item.DONE:
                continue
            together = g.verdict == "merge" and not {a, b} & set(g.answer.get("out") or [])
            if verdict == "split" and together:
                raise Bad("Bu ikki karta dubl guruhida birlashtirilgan — avval o'sha guruhni qayta oching.")
            if verdict == "same" and not together:
                raise Bad("Bu ikki karta dubl guruhida har xil tovar deb belgilangan — avval o'sha guruhni qayta oching.")


def link_files():
    """5-fayl kartalariga 2-fayldan artikul, birlik, DMS; dubl guruhlariga 5-fayldagi ogohlantirish."""
    for base in ("star", "supp"):
        ms = list(Item.objects.filter(section=f"merged_{base}", active=True))
        goods = {i.key: i for i in Item.objects.filter(section=f"goods_{base}", active=True, key__in=[c for m in ms for c in pair_codes(m)])}
        for m in ms:
            for k, code in zip(("_a", "_b"), pair_codes(m)):
                g = goods.get(code)
                d = g.data if g else {}
                m.data[k] = {"art": txt(d.get("Артикул Бух")), "unit": txt(d.get("Ед. Бух")), "brand": g.brand if g else "", "stock": num(d.get("Остаток Бух 01.11")) if g else None,
                             "dms": txt(d.get("Код ДМС")), "dms_name": txt(d.get("Наименование ДМС"))}
        Item.objects.bulk_update(ms, ["data"], batch_size=100)
        pairs = [(set(pair_codes(m)), {"codes": pair_codes(m), "risk": m.issue, "why": txt(m.data.get("Почему подозрительно"))}) for m in ms]
        gs = []
        for g in Item.objects.filter(section__in=[f"dup_{base}", f"goods_{base}"], active=True, cards__gt=1):
            codes = {c["code"] for c in g.data["cards"]}
            risk = [p for s, p in pairs if s <= codes]
            if g.data.get("risk") != (risk or None):
                g.data["risk"] = risk or None
                gs.append(g)
        Item.objects.bulk_update(gs, ["data"], batch_size=100)


def recluster():
    """Importdan keyin: bir xil DMS tovari (kod + nom) bitta bo'lib chiqsin.
    4-fayldagi guruh kartalari tovarlar ro'yxatidan yashiriladi; 4-faylda yo'q takrorlar bitta guruh yozuviga yig'iladi."""
    from .xls import dup_issue, low, name_sim
    for base in ("star", "supp"):
        section = f"goods_{base}"
        rows = {i.key: i for i in Item.objects.filter(section=section, active=True).exclude(key__startswith="grp|")}
        covered, groups = {}, list(Item.objects.filter(section=f"dup_{base}", active=True))
        for g in groups:
            for c in g.data["cards"]:
                r = rows.get(c["code"])
                if r is not None:
                    covered[r.key] = g
                    c.update(art=txt(r.data.get("Артикул Бух")), brand=r.brand, dms_art=txt(r.data.get("Артикул ДМС")))
            g.search = low(g.search, *[c.get("art") for c in g.data["cards"]])
        Item.objects.bulk_update(groups, ["data", "search"], batch_size=100)
        clusters = {}
        for r in rows.values():
            code = txt(r.data.get("Код ДМС"))
            if code and r.key not in covered:
                clusters.setdefault((code, txt(r.data.get("Наименование ДМС"))), []).append(r)
        old = {i.key: i for i in Item.objects.filter(section=section, key__startswith="grp|")}
        for (code, name), rs in clusters.items():
            if len(rs) < 2:
                continue
            key = f"grp|{code}|{name}"[:160]
            it = old.pop(key, None) or Item(section=section, key=key)
            best = max(rs, key=lambda r: (num(r.data.get("Остаток Бух 01.11")) or 0))
            cards = [{"code": r.key, "name": r.title, "row": r.row, "unit": txt(r.data.get("Ед. Бух")), "stock": num(r.data.get("Остаток Бух 01.11")) or 0, "moved": "",
                      "suggest": r is best, "plu": "", "brand": r.brand, "art": txt(r.data.get("Артикул Бух")), "dms_art": txt(r.data.get("Артикул ДМС"))} for r in rs]
            fresh = {"ref": code, "ref_name": name, "cards": cards, "sim": name_sim([c["name"] for c in cards]), "src": 2}
            if it.pk and it.status == Item.DONE and {c["code"] for c in it.data["cards"]} != {c["code"] for c in cards}:
                it.status, it.version = Item.RECHECK, it.version + 1
            it.data, it.title, it.brand, it.issue, it.need, it.active, it.cards = fresh, name[:300], best.brand, dup_issue(cards), True, True, len(cards)
            it.weight, it.row = sum(abs(c["stock"]) for c in cards), min(c["row"] for c in cards)
            it.search = low(code, name, *[v for c in cards for v in (c["code"], c["name"], c["art"])])
            it.save()
            for r in rs:
                covered[r.key] = it
        Item.objects.filter(pk__in=[i.pk for i in old.values()]).update(active=False)
        hide = [r.pk for r in rows.values() if r.key in covered and r.key not in _released(covered[r.key]) and (r.status == Item.OPEN or r.answer.get("by_group"))]
        Item.objects.filter(section=section).update(covered=False)
        for n in range(0, len(hide), 500):
            Item.objects.filter(pk__in=hide[n:n + 500]).update(covered=True)
    link_files()


def undo(h, user):
    """Bitta tarix yozuvini orqaga qaytarish: yozuv o'shandan keyin o'zgarmagan bo'lishi shart."""
    with transaction.atomic():
        it = Item.objects.select_for_update().get(pk=h.item_id)
        h.refresh_from_db()
        if h.undone or snapshot(it) != h.after:
            raise Conflict(it)
        b = h.before
        if b.get("status") == Item.DONE:
            clash(it, b.get("verdict", ""), b.get("answer") or {})
        apply(it, user, b.get("status", Item.OPEN), b.get("verdict", ""), b.get("answer") or {}, b.get("comment", ""), "undo")
        History.objects.filter(pk=h.pk).update(undone=True)
        unlink(it, user) if it.status != Item.DONE else link(it, user)
        return it
