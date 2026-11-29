"""AI provayderlarining HAQIQIY limitlari va sarfi (AIProvider.limits + AIUsage jurnali).

limits (hammasi ixtiyoriy):
  reset_tz       — kunlik kvota qachon tiklanadi (Gemini: «America/Los_Angeles» — Tinch okeani yarim tuni)
  daily_requests — kunlik muvaffaqiyatli so'rovlar chegarasi (provayder bo'yicha)
  daily_tokens   — kunlik token chegarasi
  monthly_usd    — oylik pul byudjeti ($); cycle_day — oy qaysi kundan boshlanadi (1 — kalendar oy)
  price_in / price_out / price_cache — $ / 1M token (cache — keshdan o'qilgan kirish tokeni)
  models         — {model: {"rpd": N, "rpm": N}}; rpd 0 — bu modelda kvota yo'q (chaqirilmaydi)
  blocked        — matn: provayder umuman chaqirilmaydi (masalan «balans yo'q»)
Model kunlik limitga yetsa yoki «per day» 429 qaytarsa — keyingi tiklanishgacha chaqirilmaydi (Redis kesh, hamma jarayonlar)."""
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.db.models import Count, Sum
from django.utils import timezone

AVG_IN, AVG_OUT = 2112, 681  # o'rtacha support so'rovi (prod, 30 kun, 30.11 o'lchov) — token byudjetini hisoblash uchun


def lim(p):
    return p.limits or {}


def _tz(p):
    try:
        return ZoneInfo(lim(p).get("reset_tz") or "Asia/Tashkent")
    except Exception:  # noqa: BLE001
        return ZoneInfo("Asia/Tashkent")


def day_start(p, now=None):
    local = timezone.localtime(now or timezone.now(), _tz(p))
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


def next_reset(p, now=None):
    return day_start(p, now) + timedelta(days=1)


def cycle_start(p, now=None):
    local = timezone.localtime(now or timezone.now(), _tz(p))
    day = max(1, min(int(lim(p).get("cycle_day") or 1), 28))
    start = local.replace(day=day, hour=0, minute=0, second=0, microsecond=0)
    if start > local:
        prev = start.replace(day=1) - timedelta(days=1)
        start = prev.replace(day=day)
    return start


def cost(p, inp, out, cached=0):
    L = lim(p)
    pin, pout = float(L.get("price_in") or 0), float(L.get("price_out") or 0)
    pc = float(L["price_cache"]) if L.get("price_cache") is not None else pin
    cached = min(cached or 0, inp or 0)
    return ((inp - cached) * pin + cached * pc + out * pout) / 1_000_000


def _agg(qs):
    a = qs.aggregate(n=Count("id"), i=Sum("input_tokens"), o=Sum("output_tokens"), c=Sum("cached_tokens"))
    return {"requests": a["n"] or 0, "input": a["i"] or 0, "output": a["o"] or 0, "cached": a["c"] or 0,
            "tokens": (a["i"] or 0) + (a["o"] or 0)}


def usage(p, now=None):
    from ..models import AIUsage
    now = now or timezone.now()
    ok = AIUsage.objects.filter(provider=p.name, ok=True)
    today = _agg(ok.filter(at__gte=day_start(p, now)))
    month = _agg(ok.filter(at__gte=cycle_start(p, now)))
    today["usd"] = round(cost(p, today["input"], today["output"], today["cached"]), 4)
    month["usd"] = round(cost(p, month["input"], month["output"], month["cached"]), 4)
    per_model = dict(ok.filter(at__gte=day_start(p, now)).order_by().values_list("model").annotate(n=Count("id")))
    return {"today": today, "month": month, "per_model": per_model}


def _key(p, model):
    return f"aibudget:x:{p.id}:{model}"


def mark_exhausted(p, model, now=None, seconds=None):
    """Model kunlik kvotasi tugadi — keyingi tiklanishgacha (yoki seconds) chaqirilmaydi."""
    now = now or timezone.now()
    ttl = seconds or max(60, int((next_reset(p, now) - timezone.localtime(now, _tz(p))).total_seconds()))
    try:
        cache.set(_key(p, model), 1, ttl)
    except Exception:  # noqa: BLE001
        pass


def learn(p, model, now=None):
    """Kunlik kvota tugaganda: shu kalit+model bugun nechta muvaffaqiyatli so'rov bergani — haqiqiy sig'im (o'zi o'rganiladi).
    limits.models[model].rpd_seen = eng kattasi; reset_tz bo'lmasa Gemini uchun Tinch okeani vaqti qo'yiladi."""
    from ..models import AIProvider
    now = now or timezone.now()
    L = dict(p.limits or {})
    if p.kind == "gemini" and not L.get("reset_tz"):
        L["reset_tz"] = "America/Los_Angeles"
    n = _model_count_today(p, model, now)
    models = dict(L.get("models") or {})
    m = dict(models.get(model) or {})
    if n and n > int(m.get("rpd_seen") or 0):
        m["rpd_seen"] = n
        m["seen_at"] = timezone.localtime(now).strftime("%Y-%m-%d")
        models[model] = m
        L["models"] = models
    if L != (p.limits or {}):
        p.limits = L
        AIProvider.objects.filter(pk=p.pk).update(limits=L)
    return n


def _model_count_today(p, model, now):
    k = f"aibudget:n:{p.id}:{model}:{day_start(p, now):%Y%m%d}"
    try:
        n = cache.get(k)
    except Exception:  # noqa: BLE001
        n = None
    if n is None:
        from ..models import AIUsage
        n = AIUsage.objects.filter(provider=p.name, model=model, ok=True, at__gte=day_start(p, now)).count()
        try:
            cache.set(k, n, 60)
        except Exception:  # noqa: BLE001
            pass
    return n


def blocked(p, model, now=None):
    """Sabab matni (chaqirilmaydi) yoki "" (chaqirish mumkin). Limitlar bo'sh — hech qachon bloklanmaydi."""
    L = lim(p)
    if not L:
        return ""
    if L.get("blocked"):
        return str(L["blocked"])
    now = now or timezone.now()
    try:
        if cache.get(_key(p, model)):
            return "kunlik kvota tugagan (tiklanishgacha)"
    except Exception:  # noqa: BLE001
        pass
    rpd = ((L.get("models") or {}).get(model) or {}).get("rpd")
    if rpd is not None and _model_count_today(p, model, now) >= int(rpd):
        return f"modelning kunlik limiti ({rpd} so'rov)"
    if L.get("daily_requests") or L.get("daily_tokens") or L.get("monthly_usd"):
        u = usage(p, now)
        if L.get("daily_requests") and u["today"]["requests"] >= int(L["daily_requests"]):
            return f"kunlik so'rov limiti ({L['daily_requests']})"
        if L.get("daily_tokens") and u["today"]["tokens"] >= int(L["daily_tokens"]):
            return f"kunlik token limiti ({int(L['daily_tokens']):,})".replace(",", " ")
        if L.get("monthly_usd") and u["month"]["usd"] >= float(L["monthly_usd"]):
            return f"oylik byudjet (${L['monthly_usd']})"
    return ""


def report(p, now=None):
    """Panel / hisobot uchun: bugungi va oylik sarf, limitlar, foizlar, $ byudjetdan kelib chiqqan token byudjeti."""
    L = lim(p)
    u = usage(p, now)
    out = {"name": p.name, "kind": p.kind, "limits": L, "today": u["today"], "month": u["month"], "per_model": u["per_model"],
           "reset_at": next_reset(p, now).isoformat(), "blocked": L.get("blocked", ""), "pct": {}}
    if L.get("daily_requests"):
        out["pct"]["daily_requests"] = round(100 * u["today"]["requests"] / int(L["daily_requests"]))
    if L.get("daily_tokens"):
        out["pct"]["daily_tokens"] = round(100 * u["today"]["tokens"] / int(L["daily_tokens"]))
    if L.get("monthly_usd"):
        out["pct"]["monthly_usd"] = round(100 * u["month"]["usd"] / float(L["monthly_usd"]))
        per_token = cost(p, AVG_IN, AVG_OUT) / (AVG_IN + AVG_OUT) if L.get("price_in") else 0
        if per_token:
            out["monthly_token_budget"] = int(float(L["monthly_usd"]) / per_token)
            out["daily_token_budget"] = int(out["monthly_token_budget"] / 30)
            out["monthly_request_budget"] = int(float(L["monthly_usd"]) / cost(p, AVG_IN, AVG_OUT))
    return out
