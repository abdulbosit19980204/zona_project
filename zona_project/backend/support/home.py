"""Bosh sahifa — bot tahlili bir joyda (KOORDINATSIYA K-1 / N8-3): savollar va bot ulushi (hammasi / mustaqil, L1/L2),
xodimlar yuklamasi va javob vaqti, PRBC vazifalari (ochiq / muddati o'tgan — xodim bo'yicha), «Tasdiq bilan» so'rovlari,
AI holati, PRBC / 1C / bot ulanish holati. Yangi hisob yo'q — mavjud funksiyalardan yig'iladi (stats paneli, levels,
evaluate, activity.board, prbc.control, ai_watch). Har bo'lim alohida: biri yiqilsa, qolgani ko'rinadi."""
import logging
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.utils import timezone

from .models import Bot, Message

log = logging.getLogger("support")
BOT_STAGES = ("template", "faq", "rule", "ai", "image", "prbc")


def _safe(fn):
    try:
        return fn()
    except Exception:  # noqa: BLE001 — bitta bo'lim xatosi butun sahifani to'xtatmasin
        log.exception("home section %s", getattr(fn, "__name__", "?"))
        return None


def _questions(start, end):
    from .workload import scoped
    return (scoped(Message.objects.filter(kind=Message.QUESTION, created_at__gte=start, created_at__lt=end))
            .exclude(stage="dup").exclude(status=Message.IGNORED))


def questions_block(start, end):
    """Savollar, bot ulushi (javob bergan va uzatilmagan), o'tgan davr, oxirgi baholash (hammasi / mustaqil)."""
    from . import evaluate
    qs, prev = _questions(start, end), _questions(start - (end - start), start)
    total, ptotal = qs.count(), prev.count()
    # levels.bot_solved bilan bir xil: bot javob bergan bosqich va xodimga uzatilmagan (holat paneli, Tahlil, home_stats — H-q)
    from . import levels
    bot = qs.filter(levels.bot_q()).count()
    pbot = prev.filter(levels.bot_q()).count()
    drafted, wrong = levels.not_counted(qs)  # AN61: ulushga kirmaydi — alohida
    ev = evaluate.latest() or {}
    from . import cases
    # mustaqil holatlar (AN6) — panel va ertalabki hisobot bilan bir xil; fonda hisoblanib keshdan (AN14)
    ci = {}
    got = cases.cached(qs, cases_key(start, end), info=ci) if total else (0, 0)
    ct, cb = got if got else (None, None)
    at = datetime.fromtimestamp(ci["at"], tz=dt_timezone.utc) if ci.get("at") else None
    return {"total": total, "bot": bot, "bot_pct": round(100 * bot / total) if total else None,
            "cases_total": ct, "cases_bot": cb, "cases_at": at, "cases_refreshing": bool(ci.get("refreshing")),
            "prev_total": ptotal, "prev_bot_pct": round(100 * pbot / ptotal) if ptotal else None,
            "escalated": qs.filter(status=Message.ESCALATED).count(), "drafted": drafted, "wrong": wrong,
            "open": qs.filter(status=Message.ESCALATED).exclude(resolution=Message.YES).count(),
            "eval_all": ev.get("coverage_pct"), "eval_ind": (ev.get("independent") or {}).get("coverage_pct"),
            "eval_at": ev.get("at")}


def levels_block(start, end):
    from . import levels
    s = levels.summary(_questions(start, end), limit=5)
    return {k: s[k] for k in ("l1", "l2", "l1_bot", "l1_bot_pct", "target", "l1_staff", "reasons", "items")}


def staff_block(start, end):
    """Xodimlar: javoblar, aniqlashtirish, uzatish, median javob vaqti (activity.board) — eng faollari."""
    from .activity import board
    b = board(start, end)
    rows = [{"id": x["id"], "name": x["name"], "answers": x.get("answers", 0), "handoffs": x.get("handoffs", 0),
             "clarifications": x.get("clarifications", 0), "messages": x.get("messages", 0),
             "median_s": x.get("median_s")} for x in b["staff"] if x.get("answers") or x.get("messages")]
    return {"rows": rows[:8], "totals": b.get("totals", {})}


def prbc_block(now):
    """PRBC vazifalari: nazorat xulosasi va ijrochi bo'yicha ochiq / muddati o'tgan."""
    from prbc.control import control_summary

    from .control_report import _prbc_rows
    summary = control_summary()
    rows = _prbc_rows(now)
    per = []
    if rows is not None:
        open_n, late_n = rows
        per = [{"name": n, "open": c, "overdue": late_n.get(n, 0)} for n, c in open_n.most_common(8)]
    return {**{k: summary.get(k) for k in ("open", "overdue", "due_soon", "done_today", "done_week", "on_time_pct",
                                           "median_minutes", "untasked", "sla_minutes")}, "by_assignee": per}


def approvals_block(start):
    """«Tasdiq bilan» so'rovlari: holatlar soni (davr ichida) va kutayotganlari."""
    from collections import Counter

    from prbc.actions import CATALOG
    from prbc.models import ActionRequest
    titles = {a["key"]: a["title"] for a in CATALOG}
    counts = Counter(ActionRequest.objects.filter(created_at__gte=start).values_list("status", flat=True))
    pending = [{"id": r.id, "question": r.question, "actions": [titles.get(k, k) for k in r.keys],
                "created_at": r.created_at, "expires_at": r.expires_at}
               for r in ActionRequest.objects.filter(status=ActionRequest.PENDING)[:5]]
    return {"counts": dict(counts), "pending": pending}


def ai_block(now):
    from . import ai_watch
    states = ai_watch.provider_states(now)
    used, limit, pct = ai_watch.daily_use(now)
    return {"providers": [{"name": k, "state": v.get("state", ""), "ok": v.get("ok", 0), "fail": v.get("fail", 0),
                           "error": v.get("error", "")} for k, v in (states or {}).items()],
            "daily_used": used, "daily_limit": limit, "daily_pct": pct,
            "budgets": ai_watch._budgets(now)}  # haqiqiy limitlar: bugun / oy, %, $ byudjetdan token


def connections_block():
    """Ulanishlar: botlar (oxirgi aloqa, xato), PRBC (tayyor / oxirgi sinxron / xato), 1C bazalari (tekshiruv)."""
    out = {"bots": [{"name": b.name, "enabled": b.enabled, "mode": b.mode, "last_ok_at": b.last_ok_at,
                     "last_error": (b.last_error or "")[:200]} for b in Bot.objects.all()]}
    try:
        from prbc.models import Connection as P
        from prbc.views import not_ready
        c = P.get()
        out["prbc"] = {"ready": not not_ready(c), "enabled": c.enabled, "last_sync_at": c.last_sync_at,
                       "error": (c.last_error or "")[:200]}
    except Exception:  # noqa: BLE001
        out["prbc"] = None
    try:
        from onec.models import Connection as O
        out["onec"] = [{"code": c.code, "name": c.name, "enabled": c.enabled, "ok": c.check_ok,
                        "checked_at": c.checked_at, "ms": c.check_ms, "error": (c.check_error or "")[:200]}
                       for c in O.objects.all()]
    except Exception:  # noqa: BLE001
        out["onec"] = []
    return out


def cases_key(start, end):
    return f"home:{start.isoformat()}:{end.isoformat()}"


def resp_key(info):
    """Butun javob keshi kaliti (davr bo'yicha)."""
    return f"home:resp:v3:{info['from']}:{info['to']}"


WARM_EVERY = 300  # ish vaqtida «bugun» va «7 kun» shuncha soniyada fonda isitiladi (prbc_worker)


def warm(now=None):
    """AN14: bosh sahifaning «bugun» va «7 kun» javobi keshga oldindan — ertalab birinchi ochgan ham kutmaydi."""
    from . import cases, swr
    from .workload import local, period
    today = local(now or timezone.now()).date()
    done = []
    for days in (1, 7):
        params = {"from": (today - timedelta(days=days - 1)).isoformat(), "to": today.isoformat()}
        start, end, info = period(params, default_days=1)
        cases.refresh(_questions(start, end), cases_key(start, end))
        swr.put(resp_key(info), home(params=params))
        done.append(resp_key(info))
    return done


def warm_due(now=None):
    """Isitish vaqti: ish kuni, ish boshlanishidan 1 soat oldin — ish tugaguncha (Sozlamalar → ish vaqti)."""
    from .workload import is_day_off, local, work_hours
    loc = local(now or timezone.now())
    start, end, _days = work_hours()
    return not is_day_off(loc) and max(0, start - 1) <= loc.hour < end


def home(days=7, now=None, params=None):
    """Davr: params (from/to — YYYY-MM-DD, yoki days) yoki days — Toshkent kunlari (bugun ham to'liq), holat paneli va tahlil
    bilan bir xil (workload.period). params berilsa — butun tizim tahlili ham (home_stats, «H»: biznes foydasi, grafiklar, +/−)."""
    from .workload import period
    now = now or timezone.now()
    if params is not None:
        start, end, info = period(params, default_days=1, max_days=366)
        days = info["days"]
    else:
        days = max(1, min(int(days or 7), 90))
        start, end, _info = period({"days": days})
    extra = {}
    if params is not None:
        from . import home_stats
        extra = _safe(lambda: home_stats.cached(params, now)) or {"error": "tahlil hisoblanmadi"}
    return {"days": days, "generated_at": now, **extra,
            "questions": _safe(lambda: questions_block(start, end)),
            "levels": _safe(lambda: levels_block(start, end)),
            "staff": _safe(lambda: staff_block(start, end)),
            "prbc": _safe(lambda: prbc_block(now)),
            "approvals": _safe(lambda: approvals_block(start)),
            "ai": _safe(lambda: ai_block(now)),
            "connections": _safe(connections_block)}
