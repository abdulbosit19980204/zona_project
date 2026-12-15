"""Bosh sahifa — butun tizim tahlili (KOORDINATSIYA «H», H1–H7): davr (from/to yoki days), oldingi TENG davr bilan farq,
biznesga foyda (bot hal qilgan, tejalgan xodim vaqti, tezlik, ochiq qolganlar), kunlik / soatlik grafik qatorlari, «+» va «−»
ro'yxati, kamchiliklar (L1 sabablari, bot javob bera olmagan mavzular, 4 haftalik trend), butun tizim bloklari.

Ta'riflar holat paneli va support_eval bilan bir xil: savollar — jonli (scoped: test guruh va tarix importi yo'q),
takror (dup) va e'tiborsiz (ignored) chiqarilgan; «bot hal qildi» — bot javob bergan bosqich (BOT_STAGES) va xodimga uzatilmagan
(levels.bot_solved). Har raqamning formulasi — `FORMULAS` (panelda «?» belgisi)."""
import logging
from collections import Counter
from datetime import timedelta

from django.core.cache import cache
from django.db.models import Prefetch
from django.utils import timezone

from .models import Message

log = logging.getLogger("support")
TARGET = 80  # bot ulushi maqsadi (%) — «qaysi tomonga ketyapti»
CACHE_S = 60
MIN_MEDIAN_N = 5  # davrda xodim javoblari kam bo'lsa — median oxirgi 30 kundan

FORMULAS = {
    "bot_solved": "Bot javob bergan (andoza / bilim bazasi / qoida / AI / rasm / PRBC tekshiruvi) va xodimga uzatilmagan savollar ÷ "
                  "jami jonli savollar (test guruh, tarix importi, takror va e'tiborsiz chiqarilgan). Guruhga yuborilmagan qoralama va "
                  "«xato» deb belgilangan bot javobi ulushga kirmaydi — kartada alohida ko'rsatiladi.",
    "independent": "Oxirgi support_eval: bot javobi bilim bazasidagi standart bilan mos kelgan savollar ulushi (mustaqil — "
                   "xodim javobidan o'rganilmagan).",
    "saved": "Bot hal qilgan savollar × xodimning median javob vaqti (savol → birinchi xodim javobi, ish vaqti bo'yicha). Davrda "
             "xodim javoblari 5 tadan kam bo'lsa — oxirgi 30 kun mediani. So'm — sozlamadagi «1 soat ish narxi» bo'lsa.",
    "speed": "Bot javobi mediani (Telegram'da yuborilgandan javob ketguncha, soniya) va xodim javobi mediani (daqiqa); "
             "«N marta tezroq» = xodim ÷ bot.",
    "open": "Xodimga uzatilgan va hali «hal bo'ldi» deb belgilanmagan savollar; PRBC — muddati o'tgan ochiq vazifalar (bizniki).",
    "series": "Kunlar (1 kun tanlansa — soatlar) bo'yicha: bot hal qildi / xodim / ochiq; bot ulushi %, L1 avtomatik %, "
              "xato javoblar (👎 yoki «hal bo'lmadi»), AI so'rovlari, token va $, PRBC vazifalari.",
    "l1": "L1 — xodim amal bajarmaydigan (tushuntirish yetarli) savollar; L1 avtomatik % = L1 dan bot o'zi hal qilganlari.",
    "reasons": "Xodimga ketgan L1 savollar sababi: standart yo'q / tekshiruv yo'q (STIR, kod bor, tekshiruv yo'q) / "
               "kontekst (mazmun yo'q) / AI yo'q.",
    "topics": "Bot javob bera olmagan (xodimga ketgan) savollar umumiy ibora bo'yicha guruhlangan — eng ko'p 5 ta.",
    "trend": "Oxirgi 4 hafta (davr oxiridan 7 kunlik bo'laklar) bot ulushi va maqsad (80%) gacha qolgani.",
    "checks": "Jonli tekshiruv bilan yopilgan savollar: PRBC (mijoz holati) va 1C (zakaz holati, qoldiq) bosqichlari.",
    "ai_cost": "AI sarfi ($) = provayder narxi (limitlar: price_in / price_out, $ / 1M token) × davrdagi muvaffaqiyatli "
               "so'rovlar tokeni; 1 hal qilingan savol narxi = sarf ÷ bot hal qilgan savollar.",
    "inventory": "Inventarizatsiya jurnalidagi o'zgarishlar (qo'shish, tahrir, o'chirish, import, holat; kirishlarsiz).",
}


def _questions(start, end):
    from .workload import scoped
    return (scoped(Message.objects.filter(kind=Message.QUESTION, created_at__gte=start, created_at__lt=end))
            .exclude(stage="dup").exclude(status=Message.IGNORED))


def _pct(a, b):
    return round(100 * a / b) if b else None


def _bucket_keys(start, end, hourly):
    from .workload import local
    keys = []
    if hourly:
        return [f"{h:02d}:00" for h in range(24)]
    d = local(start).date()
    last = local(end - timedelta(seconds=1)).date()
    while d <= last:
        keys.append(d.isoformat())
        d += timedelta(days=1)
    return keys


def _key(dt, hourly):
    from .workload import local
    loc = local(dt)
    return f"{loc.hour:02d}:00" if hourly else loc.date().isoformat()


def _rows(start, end):
    """Savollar (L1/L2 va bot hal qilgani bilan) — bitta so'rov + xodim javoblari oldindan."""
    from . import levels
    qs = _questions(start, end).select_related("entry").prefetch_related(
        Prefetch("staff_replies", queryset=Message.objects.filter(kind=Message.STAFF).only("id", "text", "question_id"),
                 to_attr="_staff"))
    out = []
    for q in qs:
        out.append({"q": q, "at": q.created_at, "bot": levels.bot_solved(q), "stage": q.stage,
                    "drafted": q.stage in levels.BOT_STAGES and q.status == Message.DRAFTED,
                    "wrong": q.stage in levels.BOT_STAGES and q.status not in levels.NOT_SENT and q.review == "wrong",
                    "open": q.status == Message.ESCALATED and q.resolution != Message.YES,
                    "bad": q.stage in levels.BOT_STAGES and (q.feedback < 0 or q.resolution == Message.NO),
                    # savol emaslar (rahmat, xodimga shaxsiy gap, so'rovga javob) L1 ga kirmaydi — levels.summary bilan bir xil (M3)
                    "l1": levels.level(q, q._staff) == "L1" and not levels.not_question(q)})
    return out


def _summ(rows):
    n = len(rows)
    bot = sum(1 for r in rows if r["bot"])
    l1 = [r for r in rows if r["l1"]]
    l1_bot = sum(1 for r in l1 if r["bot"])
    return {"total": n, "bot": bot, "bot_pct": _pct(bot, n), "staff": n - bot - sum(1 for r in rows if r["open"] and not r["bot"]),
            "open": sum(1 for r in rows if r["open"]), "bad": sum(1 for r in rows if r["bad"]),
            "l1": len(l1), "l1_bot": l1_bot, "l1_pct": _pct(l1_bot, len(l1)),
            "checks": sum(1 for r in rows if r["bot"] and r["stage"] in ("prbc", "onec")),
            "drafted": sum(1 for r in rows if r.get("drafted")), "wrong": sum(1 for r in rows if r.get("wrong"))}


def _speeds(start, end):
    """(xodim mediani s, xodim javoblari soni, bot mediani s)."""
    from .workload import speed, workload
    w = workload(start, end)
    s = speed(start, end)
    return w.get("human_median"), w.get("human_needed") or 0, s.get("p50")


def _ai(start, end, keys, hourly):
    """AI: so'rovlar, xatolar, token, $ — davr va qatorlar bo'yicha (provayder narxi limitlardan)."""
    from zona.ai.budget import cost
    from zona.models import AIProvider, AIUsage
    prov = {p.name: p for p in AIProvider.objects.all()}
    per = {k: {"req": 0, "fail": 0, "tokens": 0, "usd": 0.0} for k in keys}
    tot = {"req": 0, "fail": 0, "tokens": 0, "usd": 0.0}
    for at, name, ok, i, o, c in AIUsage.objects.filter(at__gte=start, at__lt=end).values_list(
            "at", "provider", "ok", "input_tokens", "output_tokens", "cached_tokens"):
        b = per.setdefault(_key(at, hourly), {"req": 0, "fail": 0, "tokens": 0, "usd": 0.0})
        usd = cost(prov[name], i, o, c) if ok and name in prov else 0.0
        for d in (b, tot):
            d["req"] += 1
            d["fail"] += 0 if ok else 1
            d["tokens"] += (i + o) if ok else 0
            d["usd"] += usd
    tot["usd"] = round(tot["usd"], 4)
    tot["fail_pct"] = _pct(tot["fail"], tot["req"])
    return tot, per


def _prbc(start, end, keys, hourly, now):
    """PRBC vazifalari (bizniki, test guruhsiz): ochildi / bajarildi / muddati o'tdi — davr va qatorlar bo'yicha."""
    from prbc.control import OPEN
    from prbc.models import Task
    ours = Task.objects.filter(kind=Task.OURS).exclude(support_task__message__group__is_test=True)
    per = {k: {"opened": 0, "done": 0, "overdue": 0} for k in keys}
    tot = {"opened": 0, "done": 0, "overdue": 0}
    for at in ours.filter(created_at__gte=start, created_at__lt=end).values_list("created_at", flat=True):
        per.setdefault(_key(at, hourly), {"opened": 0, "done": 0, "overdue": 0})["opened"] += 1
        tot["opened"] += 1
    for at in ours.filter(completed_at__gte=start, completed_at__lt=end).values_list("completed_at", flat=True):
        per.setdefault(_key(at, hourly), {"opened": 0, "done": 0, "overdue": 0})["done"] += 1
        tot["done"] += 1
    # muddati shu davrda o'tgan: kech bajarilgan yoki hali ochiq
    for due, done, cat in ours.filter(due_at__gte=start, due_at__lt=min(end, now)).values_list("due_at", "completed_at", "status_category"):
        if (done and done > due) or (not done and cat in OPEN):
            per.setdefault(_key(due, hourly), {"opened": 0, "done": 0, "overdue": 0})["overdue"] += 1
            tot["overdue"] += 1
    late = ours.filter(status_category__in=OPEN, due_at__lt=now).order_by("due_at")
    oldest = late.values_list("due_at", flat=True).first()
    return tot, per, {"overdue_now": late.count(), "oldest_due": oldest}


def _topics(rows, limit=5):
    """Bot javob bera olmagan (xodimga ketgan) savollar — umumiy ibora bo'yicha klasterlar (haftalik taklif bilan bir xil)."""
    from . import engine
    from .weekly_drafts import clusters, phrase
    items = []
    for r in rows:
        if r["bot"]:
            continue
        text = (r["q"].text or "").strip()
        if not engine.substantive(text) or not engine.learnable_question(text):
            continue
        p = phrase(text)
        if p:
            items.append((r["q"], text, "", p))
        if len(items) >= 400:
            break
    out = []
    for g in clusters(items)[:limit]:
        qs = [it[0] for it in g["items"]]
        out.append({"key": g["key"][:80], "category": g["cat"] or "", "n": len(qs), "example": qs[0].pk,
                    "open": sum(1 for q in qs if q.status == Message.ESCALATED and q.resolution != Message.YES)})
    return out


def _trend(end):
    """Oxirgi 4 hafta bot ulushi (davr oxiridan orqaga 7 kunlik bo'laklar)."""
    from . import levels
    weeks = []
    for i in range(4, 0, -1):
        a, b = end - timedelta(days=7 * i), end - timedelta(days=7 * (i - 1))
        rows = list(_questions(a, b).values_list("stage", "status", "review"))
        bot = sum(1 for st, s, rv in rows if st in levels.BOT_STAGES and s not in levels.NOT_SENT and rv != "wrong")  # AN61
        weeks.append({"from": a.date().isoformat(), "to": (b - timedelta(days=1)).date().isoformat(), "total": len(rows),
                      "bot_pct": _pct(bot, len(rows))})
    return weeks


def _inventory(start, end):
    try:
        from inventory.models import Log
        qs = Log.objects.exclude(action=Log.LOGIN)
        return qs.filter(at__gte=start, at__lt=end).count()
    except Exception:  # noqa: BLE001
        return None


def _change(key, cur, prev, good, unit="", href=""):
    """«+» / «−» qatori: good = "up" (o'sish yaxshi), "down" (kamayish yaxshi) yoki None (betaraf — «~»)."""
    if cur is None or prev is None or cur == prev:
        return None
    delta = cur - prev
    better = None if good is None else (delta > 0 if good == "up" else delta < 0)
    rel = abs(delta) / abs(prev) if prev else 1.0
    if unit == "pp":
        rel = abs(delta) / 10  # 10 p.p. = 100% o'zgarish (tartib uchun)
    return {"key": key, "sign": "~" if better is None else ("+" if better else "-"), "cur": cur, "prev": prev, "delta": round(delta, 1), "unit": unit,
            "weight": round(rel, 3), "href": href}


def build(params, now=None):
    from .workload import period
    now = now or timezone.now()
    start, end, info = period(params, default_days=1)
    span = end - start
    pstart = start - span
    hourly = info["days"] == 1
    keys = _bucket_keys(start, end, hourly)

    rows, prows = _rows(start, end), _rows(pstart, start)
    cur, prev = _summ(rows), _summ(prows)

    # xodim va bot tezligi (median); davrda xodim javoblari kam bo'lsa — oxirgi 30 kundan
    staff_s, staff_n, bot_s = _speeds(start, end)
    pstaff_s, _pn, pbot_s = _speeds(pstart, start)
    median_src = "period"
    if staff_n < MIN_MEDIAN_N or staff_s is None:
        staff_s, _n30, _b = _speeds(end - timedelta(days=30), end)
        median_src = "30d"
    from .models import Settings
    hour_cost = int(getattr(Settings.load(), "hour_cost", 0) or 0)
    saved_h = round(cur["bot"] * (staff_s or 0) / 3600, 1) if staff_s else None
    psaved_h = round(prev["bot"] * (pstaff_s or staff_s or 0) / 3600, 1) if (pstaff_s or staff_s) else None

    ai, ai_per = _ai(start, end, keys, hourly)
    pai, _x = _ai(pstart, start, [], hourly)
    pr, pr_per, pr_now = _prbc(start, end, keys, hourly, now)
    ppr, _y, _z = _prbc(pstart, start, [], hourly, now)

    # qatorlar (grafiklar)
    per = {k: {"bot": 0, "staff": 0, "open": 0, "bad": 0, "n": 0, "l1": 0, "l1_bot": 0} for k in keys}
    for r in rows:
        b = per.setdefault(_key(r["at"], hourly), {"bot": 0, "staff": 0, "open": 0, "bad": 0, "n": 0, "l1": 0, "l1_bot": 0})
        b["n"] += 1
        b["bad"] += 1 if r["bad"] else 0
        if r["bot"]:
            b["bot"] += 1
        elif r["open"]:
            b["open"] += 1
        else:
            b["staff"] += 1
        if r["l1"]:
            b["l1"] += 1
            b["l1_bot"] += 1 if r["bot"] else 0
    series = []
    for k in keys:
        b = per[k]
        a = ai_per.get(k, {})
        p = pr_per.get(k, {})
        series.append({"t": k, "bot": b["bot"], "staff": b["staff"], "open": b["open"], "bad": b["bad"],
                       "bot_pct": _pct(b["bot"], b["n"]), "l1_pct": _pct(b["l1_bot"], b["l1"]),
                       "ai_req": a.get("req", 0), "ai_fail": a.get("fail", 0), "ai_tokens": a.get("tokens", 0),
                       "ai_usd": round(a.get("usd", 0.0), 4),
                       "prbc_opened": p.get("opened", 0), "prbc_done": p.get("done", 0), "prbc_overdue": p.get("overdue", 0)})

    open_rows = sorted((r for r in rows if r["open"]), key=lambda r: r["at"])
    # ochiq savollar — davrdan qat'i nazar, hozir ham ochiq turganlari ham kerak: eng eskisi (30 kun ichida)
    all_open = (_questions(now - timedelta(days=30), now).filter(status=Message.ESCALATED).exclude(resolution=Message.YES))
    oldest_open = all_open.order_by("created_at").values_list("created_at", flat=True).first()

    ratio = round(staff_s / bot_s, 1) if staff_s and bot_s else None
    business = {
        "bot_solved": {"value": cur["bot"], "prev": prev["bot"], "pct": cur["bot_pct"], "prev_pct": prev["bot_pct"], "total": cur["total"],
                       "drafted": cur["drafted"], "wrong": cur["wrong"]},
        "saved": {"hours": saved_h, "prev_hours": psaved_h, "median_s": staff_s, "median_src": median_src, "hour_cost": hour_cost,
                  "sum": round(saved_h * hour_cost) if saved_h is not None and hour_cost else None},
        "speed": {"bot_s": bot_s, "prev_bot_s": pbot_s, "staff_s": staff_s, "prev_staff_s": pstaff_s, "ratio": ratio,
                  "median_src": median_src},
        "open": {"questions": cur["open"], "prev": prev["open"], "open_now": all_open.count(), "oldest_at": oldest_open,
                 "first_in_period": open_rows[0]["at"] if open_rows else None,
                 "prbc_overdue": pr_now["overdue_now"], "prbc_oldest_due": pr_now["oldest_due"]},
    }

    changes = [c for c in (
        _change("bot_pct", cur["bot_pct"], prev["bot_pct"], "up", "pp", "/support/analytics"),
        _change("l1_pct", cur["l1_pct"], prev["l1_pct"], "up", "pp", "/support"),
        _change("staff_min", round(staff_s / 60) if staff_s and median_src == "period" else None,
                round(pstaff_s / 60) if pstaff_s else None, "down", "min", "/support/analytics"),
        _change("bot_s", bot_s, pbot_s, "down", "s", "/support/analytics"),
        _change("questions", cur["total"], prev["total"], None, "", "/support"),  # ko'p/kam savol — yaxshi ham, yomon ham emas
        _change("open", cur["open"], prev["open"], "down", "", "/support?status=escalated"),
        _change("bad", cur["bad"], prev["bad"], "down", "", "/support"),
        _change("ai_fail_pct", ai.get("fail_pct"), pai.get("fail_pct"), "down", "pp", "/ai-history"),
        _change("prbc_overdue", pr["overdue"], ppr["overdue"], "down", "", "/prbc/tasks"),
        _change("prbc_done", pr["done"], ppr["done"], "up", "", "/prbc/tasks"),
        _change("checks", cur["checks"], prev["checks"], "up", "", "/support"),
        _change("saved_h", saved_h, psaved_h, "up", "h", "/support/analytics"),
    ) if c]
    changes.sort(key=lambda c: -c["weight"])

    from . import levels as L
    reasons = Counter(L.reason(r["q"]) for r in rows if r["l1"] and not r["bot"])
    rsum = sum(reasons.values())
    gaps = {"reasons": [{"reason": k, "n": reasons.get(k, 0), "pct": _pct(reasons.get(k, 0), rsum)} for k in L.REASONS],
            "l1_staff": rsum, "topics": _topics(rows), "trend": _trend(end), "target": TARGET,
            "to_target": (TARGET - cur["bot_pct"]) if cur["bot_pct"] is not None else None}

    inv, pinv = _inventory(start, end), _inventory(pstart, start)
    system = {
        "support": {"total": cur["total"], "prev_total": prev["total"], "bot_pct": cur["bot_pct"], "prev_bot_pct": prev["bot_pct"]},
        "prbc": {**pr, "prev": ppr, **pr_now},
        "checks": {"n": cur["checks"], "prev": prev["checks"],
                   "prbc": sum(1 for r in rows if r["bot"] and r["stage"] == "prbc"),
                   "onec": sum(1 for r in rows if r["bot"] and r["stage"] == "onec")},
        "inventory": {"n": inv, "prev": pinv},
        "qr": None,  # QR Drive — alohida servis, bazasiga ulanish yo'q
        "ai": {**ai, "prev": pai, "per_solved_usd": round(ai["usd"] / cur["bot"], 4) if cur["bot"] and ai["usd"] else None},
    }
    return {"period": {**info, "prev_from": pstart.date().isoformat(),
                       "prev_to": (start - timedelta(days=1)).date().isoformat(), "hourly": hourly},
            "summary": cur, "prev_summary": prev, "business": business, "series": series, "changes": changes[:10],
            "gaps": gaps, "system": system, "formulas": FORMULAS}


def cached(params, now=None):
    from .workload import period
    _s, _e, info = period(params, default_days=1)
    key = f"home:v2:{info['from']}:{info['to']}"
    try:
        hit = cache.get(key)
    except Exception:  # noqa: BLE001
        hit = None
    if hit is not None:
        return hit
    out = build(params, now)
    try:
        cache.set(key, out, CACHE_S)
    except Exception:  # noqa: BLE001
        pass
    return out
