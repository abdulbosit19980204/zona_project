"""Akkaunt almashish tarixi va akkaunt bo'yicha statistika (egasi 09.12: «qachon almashgan, qachon qaysi akkauntni ishlatdi,
akkauntlar bo'yicha statistika, umumiy statistika»).

Davr (AccountSpan) — qurilmada bitta akkaunt uzluksiz ishlatilgan vaqt; sarf — o'sha qurilma va akkauntning shu oraliqdagi UsageHour
qatorlari (log / OTel dan to'liqrog'i — services.pick_rows)."""
from collections import defaultdict
from datetime import timedelta

from .models import AccountSpan, ClaudeAccount, ClaudeSession, UsageHour
from .services import pick_rows

FIELDS = ("device_id", "account_id", "hour", "source", "model", "input", "output", "cache_write", "cache_read", "cost_usd", "requests")


def _rows(start, end, **flt):
    qs = UsageHour.objects.filter(hour__gte=start.replace(minute=0, second=0, microsecond=0), hour__lt=end, **flt)
    return pick_rows(list(qs.values(*FIELDS)))


def _clip(a, b, start, end):
    """[a, b] va [start, end] kesishmasi (soniya)."""
    return max(0.0, (min(b, end) - max(a, start)).total_seconds())


def spans(start, end, user_of, account=None, device=None, limit=500):
    """Davrdagi akkaunt davrlari (yangisi tepada): qurilma, egasi, akkaunt, boshlanish / tugash, davomiylik va shu oraliqdagi sarf.
    `switched_from` — shu qurilmada oldingi davrning akkaunti (almashish ko'rinsin)."""
    qs = AccountSpan.objects.select_related("device__owner", "account").filter(end__gte=start, start__lte=end)
    if account:
        qs = qs.filter(account_id=account)
    if device:
        qs = qs.filter(device_id=device)
    items = list(qs.order_by("-start")[:limit])
    use = defaultdict(lambda: defaultdict(lambda: [0.0, 0, 0]))  # (device, account) -> hour -> [usd, new, req]
    for r in _rows(start - timedelta(hours=1), end + timedelta(hours=1), device_id__in={s.device_id for s in items}):
        x = use[(r["device_id"], r["account_id"])][r["hour"]]
        x[0] += float(r["cost_usd"] or 0)
        x[1] += r["input"] + r["output"] + r["cache_write"]
        x[2] += r["requests"]
    prev = {}
    for s in AccountSpan.objects.filter(device_id__in={s.device_id for s in items}).select_related("account").order_by("start"):
        prev.setdefault(s.device_id, []).append(s)
    out = []
    for s in items:
        hours = use[(s.device_id, s.account_id)]
        h0 = s.start.replace(minute=0, second=0, microsecond=0)
        usd = new = req = 0
        for h, v in hours.items():
            if h0 <= h <= s.end:
                usd += v[0]; new += v[1]; req += v[2]
        chain = prev.get(s.device_id, [])
        i = next((k for k, x in enumerate(chain) if x.pk == s.pk), -1)
        before = chain[i - 1] if i > 0 else None
        d = s.device
        out.append({"id": s.pk, "device": {"id": d.pk, "hostname": d.hostname, "os_user": d.os_user, "platform": d.platform},
                    "owner": user_of(d.owner), "account": {"id": s.account_id, "email": s.account.email if s.account else ""},
                    "switched_from": {"id": before.account_id, "email": before.account.email if before.account else ""} if before else None,
                    "start": s.start, "end": s.end, "minutes": round((s.end - s.start).total_seconds() / 60),
                    "new_tokens": new, "cost_usd": round(usd, 4), "requests": req, "source": s.source})
    return out


def account_stats(start, end, user_of):
    """Har akkaunt: sarf (yangi token, $, so'rov), faol soatlar, qurilmalar va xodimlar, sessiyalar, almashishlar soni, qurilmalarda
    shu akkauntda o'tgan vaqt, birinchi / oxirgi ishlatilgan; jami — hamma akkaunt bo'yicha."""
    per = defaultdict(lambda: {"usd": 0.0, "new": 0, "req": 0, "cache_read": 0, "hours": set(), "devices": set(), "first": None, "last": None,
                               "days": set()})
    for r in _rows(start, end):
        x = per[r["account_id"]]
        x["usd"] += float(r["cost_usd"] or 0)
        x["new"] += r["input"] + r["output"] + r["cache_write"]
        x["cache_read"] += r["cache_read"]
        x["req"] += r["requests"]
        if r["input"] or r["output"] or r["cache_write"]:
            x["hours"].add((r["device_id"], r["hour"]))
            x["days"].add(r["hour"].date())
        x["devices"].add(r["device_id"])
        x["first"] = min(x["first"], r["hour"]) if x["first"] else r["hour"]
        x["last"] = max(x["last"], r["hour"]) if x["last"] else r["hour"]
    span_time, switches, span_devs = defaultdict(float), defaultdict(int), defaultdict(set)
    for s in AccountSpan.objects.filter(end__gte=start, start__lte=end).only("device_id", "account_id", "start", "end"):
        span_time[s.account_id] += _clip(s.start, s.end, start, end)
        span_devs[s.account_id].add(s.device_id)
        if start <= s.start <= end:
            switches[s.account_id] += 1
    sessions = defaultdict(int)
    for a in ClaudeSession.objects.filter(last_at__gte=start, first_at__lte=end).values_list("account_id", flat=True):
        sessions[a] += 1
    from .models import Device
    owners = {d.pk: d.owner for d in Device.objects.select_related("owner")}
    accs = {a.pk: a for a in ClaudeAccount.objects.select_related("holder")}
    out = []
    for aid in set(per) | set(span_time) | set(sessions):
        a = accs.get(aid)
        x = per[aid]
        devs = x["devices"] | span_devs[aid]
        users = {owners[d].pk: owners[d] for d in devs if owners.get(d)}
        out.append({"account": {"id": aid, "email": a.email if a else "", "plan": a.plan if a else "", "stage": a.stage if a else "",
                                "week_pct": a.week_pct if a else None, "limits_at": a.limits_at if a else None,
                                "limits_source": a.limits_source if a else ""},
                    "holder": user_of(a.holder) if a and a.holder_id else None,
                    "new_tokens": x["new"], "cache_read": x["cache_read"], "cost_usd": round(x["usd"], 2), "requests": x["req"],
                    "active_hours": len(x["hours"]), "active_days": len(x["days"]), "devices": len(devs),
                    "users": [user_of(u) for u in users.values()], "sessions": sessions[aid], "switches": switches[aid],
                    "span_hours": round(span_time[aid] / 3600, 1), "first_used": x["first"], "last_used": x["last"]})
    out.sort(key=lambda r: -r["cost_usd"])
    total = {k: sum(r[k] for r in out) for k in ("new_tokens", "cache_read", "requests", "active_hours", "sessions", "switches")}
    total["cost_usd"] = round(sum(r["cost_usd"] for r in out), 2)
    total["accounts"] = sum(1 for r in out if r["new_tokens"] or r["span_hours"])
    total["devices"] = len({d for aid in per for d in per[aid]["devices"]} | {d for aid in span_devs for d in span_devs[aid]})
    return {"accounts": out, "total": total}
