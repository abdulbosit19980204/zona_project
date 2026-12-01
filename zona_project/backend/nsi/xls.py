"""Excel import va eksport (4 ta fayl formati). Eksport — asl fayl ko'rinishida, ✎ ustunlari to'ldirilgan."""
import collections
import math
import re
from contextlib import nullcontext

from django.db import transaction
from django.utils import timezone
from openpyxl import load_workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from .models import Batch, History, Item, Ref

# varaq: (bo'lim, sarlavha qatori)
SHEETS = {
    "wh": {"Склады": ("wh", 6)},
    "goods": {"Бух STAR": ("goods_star", 6), "Бух SUPP": ("goods_supp", 6), "ДМС без пары": ("goods_dms", 5)},
    "units": {"Пары единиц": ("units_pairs", 6), "Остаток в N раз": ("units_nx", 5)},
    "merged": {"Проверить пары": ("merged", 3)},  # bitta varaqda ikki baza — bo'lim «База» ustunidan
    "dups": {"Бух STAR": ("dup_star", 7), "Бух SUPP": ("dup_supp", 7), "ДМС Food": ("dup_food", 6), "ДМС NonFood": ("dup_nonfood", 6)},
}
REF_SHEETS = {"Склады Бух STAR": "wh_star", "Подразделения STAR": "dep_star", "Склады Бух SUPP": "wh_supp", "Подразделения SUPP": "dep_supp"}
STOCK = {"Остаток 01.11, шт.", "Остаток Бух 01.11", "Остаток ДМС 01.11", "Последнее движение", "Бух / ДМС", "Товаров", "Группа"}
NONE_DMS, CREATE, NOT_NEEDED = "нет в ДМС", "создать в Бух", "не нужен в Бух"
NOT_DUP = "не дубль"
SECTION_KIND = {s: k for k, d in SHEETS.items() for s, _ in d.values() if s != "merged"} | {"merged_star": "merged", "merged_supp": "merged"}
SPLIT, SAME, UNKNOWN = "Разные — разъединить", "Дубль — верно", "Не знаю"
RISKS = {"подтверждено": "r_conf", "высокий": "r_high", "средний": "r_mid", "низкий": "r_low"}


class ImportError_(Exception):
    pass


def txt(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def num(v):
    try:
        f = float(str(v).replace(" ", "").replace("\xa0", "").replace(",", "."))
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def plain(v):
    if v is None or isinstance(v, (int, str, bool)):
        return v.strip() if isinstance(v, str) else v
    if isinstance(v, float):
        return int(v) if v.is_integer() else v
    return str(v)[:10] if hasattr(v, "isoformat") else str(v)


def low(*parts):
    return " ".join(txt(p) for p in parts if p not in (None, "")).lower().replace("ё", "е")


def issue_of(raw):
    r = low(raw)
    if not r:
        return ""
    for needle, code in (("дубль", "dup"), ("названия сильно", "name"), ("нет пары", "nopair"), ("штрихкод", "barcode"), ("plu", "plu"),
                         ("артикул у нескольких", "article"), ("в обеих", "both"), ("не уходит", "nowhere")):
        if needle in r:
            return code
    return "other"


def detect(wb):
    names = set(wb.sheetnames)
    if "Склады" in names:
        return "wh"
    if "Проверить пары" in names:
        return "merged"
    if "ДМС без пары" in names:
        return "goods"
    if "Пары единиц" in names:
        return "units"
    if {"ДМС Food", "ДМС NonFood"} & names:
        return "dups"
    for s in ("Бух STAR", "Бух SUPP"):  # bitta bo'lim eksporti: sarlavhadan aniqlanadi
        if s in names:
            head = [[txt(x) for x in row] for row in wb[s].iter_rows(min_row=6, max_row=7, values_only=True)]
            return "dups" if any("Группа" in h for h in head) else "goods" if any("Код Бух" in h for h in head) else _unknown()
    return _unknown()


def _unknown():
    raise ImportError_("Fayl formati tanilmadi: varaq nomlari mos emas.")


def rows_of(ws, header_row):
    """[(excel qatori, {ustun: qiymat})]; sarlavha kutilgan qatorda bo'lishi shart."""
    head, out = None, []
    for i, r in enumerate(ws.iter_rows(values_only=True), 1):
        if i == header_row:
            head = [txt(x) for x in r]
        elif i > header_row and any(v not in (None, "") for v in r):
            out.append((i, {h: plain(v) for h, v in zip(head, r) if h}))
    if not head or not any(h.startswith("✎") for h in head):
        raise ImportError_(f"«{ws.title}» varag'ida sarlavha {header_row}-qatorda topilmadi.")
    return out


def split(row):
    data = {k: v for k, v in row.items() if not k.startswith("✎") and k}
    return data, {k.lstrip("✎ ").strip(): v for k, v in row.items() if k.startswith("✎") and v not in (None, "")}


def yes(v):
    return low(v) in ("да", "yes", "ha", "1")


def parse(wb, kind):
    """{bo'lim: [Item maydonlari]}, ogohlantirishlar."""
    out, warn = {}, []
    for title, (section, hr) in SHEETS[kind].items():
        if title not in wb.sheetnames:
            continue
        rows = rows_of(wb[title], hr)
        got = globals()["_" + section.split("_")[0]](section, rows, warn)
        for x in got:
            out.setdefault(x["section"], []).append(x)
        seen = collections.Counter((x["section"], x["key"]) for x in got)
        dup = [k[1] for k, n in seen.items() if n > 1]
        if dup:
            raise ImportError_(f"«{title}»: kalit takrorlangan — {', '.join(dup[:5])}")
    if not out:
        raise ImportError_("Faylda tanish varaq yo'q.")
    return out, warn


def base(section, row, key, data, **kw):
    return {"section": section, "row": row, "key": key[:160], "data": data, "title": "", "brand": "", "issue": "", "need": True,
            "weight": 0, "status": Item.OPEN, "verdict": "", "answer": {}, "comment": "", "cards": 1, **kw}


def _wh(section, rows, warn):
    out, nocode = [], 0
    for n, r in rows:
        d, a = split(r)
        code = txt(d.get("Код склада ДМС"))
        if not code:
            nocode += 1
        key = f"{d.get('База ДМС')}|{code or '—' + txt(d.get('Склад ДМС')) + '|' + txt(d.get('Организация ДМС'))}"
        x = base(section, n, key, d, title=txt(d.get("Склад ДМС")), brand=txt(d.get("Организация ДМС"))[:120], issue=issue_of(d.get("Замечание")),
                 weight=abs(num(d.get("Остаток 01.11, шт.")) or 0), comment=txt(a.get("Комментарий"))[:500])
        x["need"] = bool(x["issue"])
        dest = txt(a.get("Куда уходит"))
        if dest:
            x.update(status=Item.DONE, verdict="dest", answer={"dest": dest, "wh": txt(a.get("Склад Бух")), "dep": txt(a.get("Подразделение Бух"))})
        out.append(x)
    if nocode:
        warn.append(f"{nocode} ta omborda kod yo'q — baza, nom va tashkilot bo'yicha tanildi.")
    return out


def _goods(section, rows, warn):
    out = []
    for n, r in rows:
        d, a = split(r)
        if section == "goods_dms":
            x = base(section, n, f"{d.get('База ДМС')}|{txt(d.get('Код ДМС'))}", d, title=txt(d.get("Наименование ДМС"))[:300], brand=txt(d.get("База ДМС")),
                     issue="nopair", weight=abs(num(d.get("Остаток ДМС 01.11")) or 0), comment=txt(a.get("Комментарий"))[:500])
            v = txt(a.get("Код товара Бух"))
            if v:
                low_v = low(v)
                verdict = "create" if low_v.startswith("созда") else "skip" if low_v.startswith("не нужен") else "code"
                x.update(status=Item.DONE, verdict=verdict, answer={"code": v} if verdict == "code" else {})
        else:
            x = base(section, n, txt(d.get("Код Бух")), d, title=txt(d.get("Наименование Бух"))[:300], brand=txt(d.get("Бренд"))[:120],
                     issue=issue_of(d.get("Что проверить")), weight=abs(num(d.get("Остаток Бух 01.11")) or 0), comment=txt(a.get("Комментарий"))[:500])
            x["need"] = bool(x["issue"])
            if not x["key"]:
                raise ImportError_(f"{n}-qatorda «Код Бух» bo'sh.")
            v, code = low(a.get("Пара верна?")), txt(a.get("Правильный код ДМС"))
            if yes(v):
                x.update(status=Item.DONE, verdict="yes")
            elif v == "нет" and code:
                x.update(status=Item.DONE, verdict="none" if low(code) == low(NONE_DMS) else "code", answer={} if low(code) == low(NONE_DMS) else {"code": code})
        out.append(x)
    return out


def ratio_flag(d):
    a, b = num(d.get("Остаток Бух 01.11")), num(d.get("Остаток ДМС 01.11"))
    if not a or not b:
        return "zero", None
    q = max(abs(a / b), abs(b / a))
    return ("huge" if q > 100 else "exact" if abs(q - round(q)) < 1e-6 else "inexact"), round(q, 3)


def _units(section, rows, warn):
    out, cnt = [], collections.Counter()
    for n, r in rows:
        d, a = split(r)
        if section == "units_pairs":
            x = base(section, n, f"{txt(d.get('Ед. Бух'))}|{txt(d.get('Ед. ДМС'))}", d, title=f"{txt(d.get('Ед. Бух')) or '—'} → {txt(d.get('Ед. ДМС'))}",
                     weight=num(d.get("Товаров")) or 0, issue="" if d.get("Предлагаем: ед. ДМС в 1 ед. Бух") not in (None, "") else "nocoef")
            c = num(a.get("Сколько ед. ДМС в 1 ед. Бух"))
        else:
            flag, q = ratio_flag(d)
            cnt[flag] += 1
            x = base(section, n, f"{d.get('Бух')}|{txt(d.get('Код Бух'))}", {**d, "_q": q}, title=txt(d.get("Наименование"))[:300], brand=txt(d.get("Бух")),
                     issue=flag, weight=abs(num(d.get("Остаток Бух 01.11")) or 0))
            c = num(a.get("Сколько ед. Бух в 1 ед. ДМС"))
        x["comment"] = txt(a.get("Комментарий"))[:500]
        if c and c > 0:
            x.update(status=Item.DONE, verdict="coef", answer={"coef": c})
        out.append(x)
    if cnt["inexact"]:
        warn.append(f"«Остаток в N раз»: {cnt['inexact']} tasida farq aniq butun marta emas.")
    if cnt["huge"]:
        warn.append(f"«Остаток в N раз»: {cnt['huge']} tasida farq 100 martadan katta — birlik emas, qoldiq xatosi bo'lishi mumkin.")
    return out


def _merged(section, rows, warn):
    """5-fayl: bazada birlashtirilgan, lekin har xil bo'lishi mumkin juftliklar. Bir xil juftlik (baza + dubl + asosiy) — bitta yozuv."""
    out = {}
    for n, r in rows:
        d, a = split(r)
        base_ = txt(d.get("База")).upper()
        dup, main = txt(d.get("Дубль: код")), txt(d.get("→ Основная: код"))
        if base_ not in ("STAR", "SUPP") or not dup or not main:
            raise ImportError_(f"{n}-qatorda «База» yoki kod noto'g'ri.")
        sec, key = f"merged_{base_.lower()}", f"{dup}>{main}"
        risk = RISKS.get(low(d.get("Риск")), "other")
        note = next((txt(v)[:500] for k, v in a.items() if k.startswith("Комментарий")), "")
        dec = txt(a.get("Решение"))
        old = out.get((sec, key))
        if old:  # takror qator: eng yuqori risk, sabablari birga
            old["data"]["_rows"].append(n)
            for f in ("Почему подозрительно", "Когда объединены", "Риск"):
                v = txt(d.get(f))
                if v and v not in txt(old["data"].get(f)):
                    old["data"][f] = f"{old['data'].get(f)}; {v}"
            x = old
        else:
            x = base(sec, n, key, {**d, "_rows": [n]}, title=txt(d.get("Дубль: наименование"))[:300], brand=txt(d.get("Риск")), issue=risk,
                     need=risk != "r_low", weight=abs(num(d.get("Дубль: остаток")) or 0))
            out[(sec, key)] = x
        x["comment"] = x["comment"] or note
        if dec in (SPLIT, SAME) and not x["verdict"]:
            x.update(status=Item.DONE, verdict="split" if dec == SPLIT else "same")
        elif dec == UNKNOWN and not x["verdict"]:
            x.update(status=Item.LATER, verdict="unknown")
    extra = len(rows) - len(out)
    if extra:
        warn.append(f"«Проверить пары»: {extra} ta qator boshqa qator bilan bir xil juftlik — bitta yozuv qilindi.")
    return list(out.values())


def unit_key(u):
    """Bir xil birlik: «шт», «шт.», «туба=1 шт.» — bitta; «пачка=5 шт.» — boshqa."""
    k = re.sub(r"[\s.]", "", low(u))
    m = re.fullmatch(r"[^=]*=1(\D+)", k)
    return m.group(1) if m else k


def name_sim(names):
    """Guruhdagi eng uzoq ikki nom o'xshashligi, % (so'zlar bo'yicha; raqam va hajm ham so'z)."""
    sets = [set(re.findall(r"[\w.,%]+", low(x))) for x in names]
    worst = 1.0
    for i, a in enumerate(sets):
        for b in sets[i + 1:]:
            worst = min(worst, 2 * len(a & b) / (len(a) + len(b)) if a or b else 1.0)
    return round(worst * 100)


def dup_issue(cards):
    """Guruh turi: birlik har xil / nomlar bir xil / yaqin / farqli."""
    if len({unit_key(c["unit"]) for c in cards if c["unit"]}) > 1:
        return "units"
    s = name_sim([c["name"] for c in cards])
    return "same" if s >= 95 else "close" if s >= 60 else "far"


def _dup(section, rows, warn):
    bux = section in ("dup_star", "dup_supp")
    groups = collections.OrderedDict()
    for n, r in rows:
        groups.setdefault(txt(r.get("Группа")), []).append((n, *split(r)))
    out = []
    mixed = 0
    for g, cards in groups.items():
        first = cards[0][1]
        key = txt(first.get("Товар ДМС (код)" if bux else "Артикул бух."))
        cc = []
        for n, d, a in cards:
            code = txt(d.get("Код Бух" if bux else "Код ДМС"))
            cc.append({"code": code, "name": txt(d.get("Наименование Бух" if bux else "Наименование")), "row": n, "unit": txt(d.get("Ед. Бух")),
                       "stock": num(d.get("Остаток Бух 01.11" if bux else "Остаток ДМС 01.11")) or 0, "moved": txt(d.get("Последнее движение"))[:10],
                       "suggest": yes(d.get("Предлагаем основную")), "plu": txt(d.get("PLU")), "brand": txt(d.get("Торговая марка"))})
        units = {unit_key(c["unit"]) for c in cc if c["unit"]}
        mixed += bux and len(units) > 1
        main = [c["code"] for c, (_, _, a) in zip(cc, cards) if yes(a.get("Основная"))]
        outs = [c["code"] for c, (_, _, a) in zip(cc, cards) if (NOT_DUP in low(a.get("Комментарий"))) or low(a.get("Дубль?")) == "нет"]
        title = txt(first.get("Наименование ДМС")) if bux else cc[0]["name"]
        x = base(section, cards[0][0], key, {"group": g, "ref": key, "ref_name": title, "cards": cc, "sim": name_sim([c["name"] for c in cc])}, title=title[:300], brand=cc[0]["brand"][:120],
                 issue=dup_issue(cc), cards=len(cc), weight=sum(abs(c["stock"]) for c in cc),
                 comment="; ".join(txt(a.get("Комментарий")) for _, _, a in cards if txt(a.get("Комментарий")) and NOT_DUP not in low(a.get("Комментарий")))[:500])
        if len(main) == 1:
            x.update(status=Item.DONE, verdict="merge", answer={"main": main[0], "out": [c for c in outs if c != main[0]], "added": []})
        elif not main and len(outs) == len(cc):
            x.update(status=Item.DONE, verdict="notdup")
        out.append(x)
    if mixed:
        warn.append(f"{section}: {mixed} ta guruhda birliklar har xil — koeffitsient tekshirilsin.")
    # kalit takrorlansa (bir xil kod ikki guruhda) — kartalar kodi bilan ajratiladi
    n = collections.Counter(x["key"] for x in out)
    for x in out:
        if n[x["key"]] > 1 or not x["key"]:
            x["key"] = f"{x['key']}|{min(c['code'] for c in x['data']['cards'])}"
    return out


def search_of(x):
    d = x["data"]
    if "cards" in d:
        return low(d["ref"], d["ref_name"], *[v for c in d["cards"] for v in (c["code"], c["name"], c["plu"])])
    return low(*[v for k, v in d.items() if not k.startswith("_") and k not in STOCK and isinstance(v, (str, int))])


def core(data):
    """Solishtirish uchun: qoldiq va sana o'zgarishi qarorni eskirtirmaydi."""
    if "cards" in data:
        return {"ref": data["ref"], "cards": sorted((c["code"], c["name"], c["unit"]) for c in data["cards"])}
    return {k: v for k, v in data.items() if k not in STOCK and not k.startswith("_")}


def refs_from(wb, kind, parsed):
    refs = {}

    def add(k, code, name, **extra):
        code, name = txt(code), txt(name)[:300]
        # DMS kodi Food va NonFood'da bir xil bo'lishi mumkin (boshqa tovar) — kod bilan nom birga kalit
        if name and (k, code, name) not in refs:
            refs[(k, code, name)] = Ref(kind=k, code=code, name=name, extra=extra, search=low(code, name, *extra.values()))
    for title, k in REF_SHEETS.items():
        if kind == "wh" and title in wb.sheetnames:
            for r in wb[title].iter_rows(min_row=4, values_only=True):
                if r and r[0]:
                    add(k, r[0] if len(r) > 1 and r[1] else "", r[1] if len(r) > 1 and r[1] else r[0])
    for section, items in parsed.items():
        for x in items:
            d = x["data"]
            if section in ("goods_star", "goods_supp"):
                add(section[6:], d.get("Код Бух"), d.get("Наименование Бух"), art=txt(d.get("Артикул Бух")), unit=txt(d.get("Ед. Бух")))
                add("dms", d.get("Код ДМС"), d.get("Наименование ДМС"), art=txt(d.get("Артикул ДМС")), unit=txt(d.get("Ед. ДМС")))
            elif section == "goods_dms":
                add("dms", d.get("Код ДМС"), d.get("Наименование ДМС"), art=txt(d.get("Артикул бух. ДМС")), unit=txt(d.get("Ед. ДМС")), base=txt(d.get("База ДМС")))
            elif section.startswith("merged_"):
                add(section[7:], d.get("Дубль: код"), d.get("Дубль: наименование"))
                add(section[7:], d.get("→ Основная: код"), d.get("Основная: наименование"))
            elif "cards" in d:
                for c in d["cards"]:
                    add({"dup_star": "star", "dup_supp": "supp"}.get(section, "dms"), c["code"], c["name"], unit=c["unit"],
                        **({"base": section[4:]} if section in ("dup_food", "dup_nonfood") else {}))
    return list(refs.values())


def snapshot(it):
    return {"status": it.status, "verdict": it.verdict, "answer": it.answer, "comment": it.comment}


def run_import(path, filename, user=None, apply=False):
    """Tekshirish (apply=False) yoki yozish. Saqlangan qarorlar o'chirilmaydi; manbasi o'zgargan qaror «qayta ko'rish» ga tushadi."""
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        kind = detect(wb)
        parsed, warn = parse(wb, kind)
        refs = refs_from(wb, kind, parsed)
        partial = not set(SHEETS[kind]) <= set(wb.sheetnames) or (
            kind == "merged" and len(parsed) < 2 and Item.objects.filter(section__startswith="merged_", active=True).exclude(section__in=parsed).exists())  # bitta bo'lim eksporti: faqat qarorlar olinadi, asl fayl almashmaydi
    finally:
        wb.close()
    report = {"kind": kind, "filename": filename, "sections": {}, "warnings": warn, "applied": apply, "partial": partial}
    if partial:
        warn.append("Faylda hamma varaq yo'q — faqat qarorlar olinadi, ma'lumotlar o'zgarmaydi.")
    now = timezone.now()
    with transaction.atomic() if apply else nullcontext():
        for section, items in parsed.items():
            old = {i.key: i for i in Item.objects.filter(section=section).exclude(key__startswith="grp|")}
            new, upd, hist = [], [], []
            st = {"rows": len(items), "new": 0, "changed": 0, "recheck": 0, "missing": 0, "decisions": 0}
            for x in items:
                it = old.pop(x["key"], None)
                fresh = {k: x[k] for k in ("title", "data", "brand", "issue", "need", "weight", "row", "cards")}
                fresh["search"] = search_of(x)
                if it is None and partial:
                    continue
                if it is None:
                    st["new"] += 1
                    it = Item(section=section, key=x["key"], **fresh, comment=x["comment"])
                    if x["status"] != Item.OPEN:
                        st["decisions"] += 1
                        it.status, it.verdict, it.answer, it.decided_by, it.decided_at = x["status"], x["verdict"], x["answer"], user, now
                    new.append(it)
                    continue
                changed = not partial and (core(it.data) != core(x["data"]) or it.issue != x["issue"])
                before = snapshot(it)
                if not partial:
                    for k, v in fresh.items():
                        setattr(it, k, v)
                    it.active = True
                if changed:
                    st["changed"] += 1
                    if it.status == Item.DONE:
                        st["recheck"] += 1
                        it.status, it.version = Item.RECHECK, it.version + 1
                        hist.append(History(item=it, section=section, user=user, action="import", before=before, after=snapshot(it)))
                elif it.status == Item.OPEN and x["status"] != Item.OPEN or it.status == Item.LATER and x["status"] == Item.DONE:
                    st["decisions"] += 1
                    it.status, it.verdict, it.answer, it.comment = x["status"], x["verdict"], x["answer"], x["comment"] or it.comment
                    it.decided_by, it.decided_at, it.version = user, now, it.version + 1
                    hist.append(History(item=it, section=section, user=user, action="import", before=before, after=snapshot(it)))
                upd.append(it)
            gone = [] if partial else [i for i in old.values() if i.active]
            st["missing"] = len(gone)
            report["sections"][section] = st
            if apply:
                Item.objects.bulk_create(new, batch_size=300)
                Item.objects.bulk_update(upd, ["title", "data", "brand", "issue", "need", "weight", "row", "cards", "search", "active", "status", "verdict",
                                               "answer", "comment", "version", "decided_by", "decided_at"], batch_size=100)
                for n in range(0, len(gone), 500):
                    Item.objects.filter(pk__in=[i.pk for i in gone[n:n + 500]]).update(active=False)
                History.objects.bulk_create(hist, batch_size=300)
        if apply:
            if partial:
                return report
            from .services import recluster
            recluster()
            have = set(Ref.objects.values_list("kind", "code", "name"))
            Ref.objects.bulk_create([r for r in refs if (r.kind, r.code, r.name) not in have], batch_size=300, ignore_conflicts=True)
            Batch.objects.create(kind=kind, filename=filename[:200], path=str(path), stats=report["sections"], user=user)
    return report


# ------------------------------------------------------------------ eksport
def _pens(ws, hr):
    """Faqat ✎ ustunlari: {nom: ustun raqami}."""
    return {txt(c.value).lstrip("✎ ").strip(): c.column for c in ws[hr] if txt(c.value).startswith("✎")}


def safe(v):
    """Formula kiritilishining oldini olish (=, +, -, @ bilan boshlangan matn)."""
    return "'" + v if isinstance(v, str) and v[:1] in "=+@\t" else v


def fill(ws, pen, section, it):
    def put(row, name, value):
        if name in pen and value not in (None, ""):
            ws.cell(row, pen[name]).value = safe(value)
    done, a = it.status == Item.DONE, it.answer or {}
    if section.startswith("merged_"):
        note_pen = next((k for k in pen if k.startswith("Комментарий")), "")
        for r in it.data["_rows"]:
            put(r, "Решение", {"split": SPLIT, "same": SAME, "unknown": UNKNOWN}.get(it.verdict) if it.status != Item.RECHECK else "")
            put(r, note_pen, it.comment)
        return
    note = it.comment
    if "cards" in it.data and not section.startswith("dup_"):  # 4-faylda yo'q takror (2-fayl): izoh ustuniga
        for c in it.data["cards"]:
            if done:
                out = it.verdict == "notdup" or c["code"] in (a.get("out") or [])
                k = (a.get("coef") or {}).get(c["code"])
                put(c["row"], "Комментарий", "; ".join(x for x in (
                    NOT_DUP if out else "основная карточка" if c["code"] == a.get("main") else f"дубль, основная {a.get('main')}", f"коэф. {k}" if k else "", note) if x))
        return
    if section.startswith("dup_"):
        bux = section in ("dup_star", "dup_supp")
        for c in it.data["cards"]:
            extra = ""
            if done and it.verdict == "merge":
                if c["code"] == a.get("main"):
                    put(c["row"], "Основная", "да")
                    put(c["row"], "Дубль?", "да")
                elif c["code"] in (a.get("out") or []):
                    put(c["row"], "Дубль?", "нет")
                    extra = NOT_DUP if bux else ""
                else:
                    put(c["row"], "Дубль?", "да")
            elif done and it.verdict == "notdup":
                put(c["row"], "Дубль?", "нет")
                extra = NOT_DUP if bux else ""
            k = (a.get("coef") or {}).get(c["code"])
            extra = "; ".join(x for x in (extra, f"коэф. {k}" if done and k else "", note if c["row"] == it.row else "") if x)
            if done and c["row"] == it.row and a.get("added"):
                names = a.get("names") or {}
                extra = "; ".join(x for x in (extra, "добавить в группу: " + ", ".join(f"{c_} {names.get(c_, '')}".strip() for c_ in a["added"])) if x)
            put(c["row"], "Комментарий", extra)
        return
    if done:
        if section in ("goods_star", "goods_supp"):
            put(it.row, "Пара верна?", "да" if it.verdict == "yes" else "нет")
            if it.verdict != "yes":
                put(it.row, "Правильный код ДМС", a.get("code") if it.verdict == "code" else NONE_DMS)
                if it.verdict == "code":  # kod Food va NonFood'da takrorlanadi — nomi ham yoziladi
                    note = "; ".join(x for x in (txt(a.get("name")), note) if x)
        elif section == "goods_dms":
            if it.verdict == "code" and a.get("base"):
                note = "; ".join(x for x in (f"Бух {a['base'].upper()}", note) if x)
            put(it.row, "Код товара Бух", {"code": a.get("code"), "create": CREATE, "skip": NOT_NEEDED}[it.verdict])
        elif section == "units_pairs":
            put(it.row, "Сколько ед. ДМС в 1 ед. Бух", a.get("coef"))
        elif section == "units_nx":
            if it.verdict == "stock":
                note = "; ".join(x for x in ("ошибка остатка, не единица", note) if x)
            put(it.row, "Сколько ед. Бух в 1 ед. ДМС", a.get("coef"))
        elif section == "wh":
            put(it.row, "Куда уходит", a.get("dest"))
            put(it.row, "Склад Бух", a.get("wh"))
            put(it.row, "Подразделение Бух", a.get("dep"))
    put(it.row, "Комментарий", note)


def only_bases(ws, hr, sections):
    """Bitta varaqdagi boshqa baza qatorlari olib tashlanadi (xodim faqat o'z bo'limini ko'radi)."""
    bases = {s.rsplit("_", 1)[1].upper() for s in sections}
    if bases >= {"STAR", "SUPP"}:
        return
    col = next(c.column for c in ws[hr] if txt(c.value) == "База")
    for r in range(ws.max_row, hr, -1):
        if txt(ws.cell(r, col).value).upper() not in bases:
            ws.delete_rows(r)
    if ws.auto_filter.ref:
        ws.auto_filter.ref = f"A{hr}:{get_column_letter(ws.max_column)}{ws.max_row}"


def run_original(kind, sections, out):
    """Asl fayl; hamma bo'limga ruxsati bo'lmasa — faqat o'z varaqlari (✎ ustunlari faylda qanday bo'lsa, shunday)."""
    batch = Batch.objects.filter(kind=kind).first()
    if not batch:
        raise ImportError_("Bu fayl hali yuklanmagan.")
    wb = load_workbook(batch.path)
    for title, (section, hr) in SHEETS[kind].items():
        if title not in wb.sheetnames:
            continue
        if section == "merged":
            only_bases(wb[title], hr, sections)
        elif section not in sections:
            del wb[title]
    wb.save(out)
    return batch.filename


def run_export(kind, sections, out):
    batch = Batch.objects.filter(kind=kind).first()
    if not batch:
        raise ImportError_("Bu fayl hali yuklanmagan.")
    wb = load_workbook(batch.path)
    log = []
    dest_refs = kind == "wh"
    for title, (section, hr) in SHEETS[kind].items():
        if title not in wb.sheetnames:
            continue
        mine = [s for s in sections if SECTION_KIND.get(s) == kind] if section == "merged" else [section]
        if section not in sections and not (section == "merged" and mine):
            if not (dest_refs and title in REF_SHEETS):
                del wb[title]
            continue
        ws = wb[title]
        dv = list(ws.data_validations.dataValidation)
        pen = _pens(ws, hr)
        for r in range(hr + 1, ws.max_row + 1):  # eski ✎ qiymatlar emas — bazadagi holat
            for c in pen.values():
                ws.cell(r, c).value = None
        for it in Item.objects.filter(section__in=mine, active=True).select_related("decided_by").order_by("id").iterator(chunk_size=2000):
            fill(ws, pen, it.section, it)
            if it.status != Item.OPEN:
                u = it.decided_by
                log.append([title, it.row, it.key, it.title, dict(Item.STATUSES)[it.status], it.verdict, it.comment,
                            (u.get_full_name() or u.username) if u else "", timezone.localtime(it.decided_at).strftime("%d.%m.%Y %H:%M") if it.decided_at else ""])
        ws.data_validations.dataValidation = dv
        if section == "merged":
            only_bases(ws, hr, mine)
    js = wb.create_sheet("Журнал")
    js.append(["Лист", "Строка", "Ключ", "Наименование", "Статус", "Решение", "Комментарий", "Кто", "Когда"])
    for r in log:
        js.append([safe(v) for v in r])
    for c in js[1]:
        c.font = Font(bold=True)
    for i, w in enumerate((14, 8, 18, 50, 14, 12, 40, 22, 17), 1):
        js.column_dimensions[get_column_letter(i)].width = w
    js.freeze_panes = "A2"
    wb.save(out)
    return re.sub(r"\.xlsx$", "", batch.filename)
