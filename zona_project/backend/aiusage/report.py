"""Rahbariyat hisoboti: tanlangan davrda kim, qaysi akkaunt va qurilmada, nimaga (loyiha / vosita / model) qancha ishlatgan.

Bekor qilingan (bloklangan) qurilmalar ham kiradi — ularning tarixi o'chirilmaydi.
"""
import io
from collections import defaultdict
from datetime import timedelta

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import services
from .models import ClaudeAccount, ClaudeSession, Device, UsageHour, UsageSlice

T_KEYS = ("new_tokens", "cache_read", "requests", "cost_usd")


def _t(rows):
    from .views import totals
    t = totals(rows)
    return {k: t[k] for k in T_KEYS} | {"all_tokens": t["all_tokens"], "active_hours": len({(r["device_id"], r["hour"]) for r in rows if r.get("device_id")})}


def _top(d, n=3):
    return [k for k, _ in sorted(d.items(), key=lambda x: -x[1])[:n]]


def build(start, end):
    from .views import effective, user_of
    now = timezone.now()
    devs = {d.pk: d for d in Device.objects.select_related("owner__zona_profile", "account")}
    rows = [r for r in effective(UsageHour.objects.filter(hour__gte=start, hour__lt=end)) if "synthetic" not in r["model"]]
    slices = list(UsageSlice.objects.filter(hour__gte=start, hour__lt=end).exclude(model__contains="synthetic")
                  .values("device_id", "hour", "dim", "key", "model", *services.FIELDS, "requests", "cost_usd"))
    sess = list(ClaudeSession.objects.filter(last_at__gte=start, first_at__lt=end).values("device_id", "account_id", "project"))
    owner = lambda dev_id: devs[dev_id].owner_id if dev_id in devs else None  # noqa: E731

    total = _t(rows)
    total |= {"sessions": len(sess), "active_days": len({timezone.localtime(r["hour"]).date() for r in rows}),
              "people": len({owner(r["device_id"]) for r in rows} - {None}), "devices": len({r["device_id"] for r in rows}),
              "accounts": len({r["account_id"] for r in rows} - {None})}

    # xodimlar
    by_owner, proj_o, tool_o = defaultdict(list), defaultdict(lambda: defaultdict(float)), defaultdict(lambda: defaultdict(float))
    for r in rows:
        by_owner[owner(r["device_id"])].append(r)
    for s in slices:
        n = s["input"] + s["output"] + s["cache_write"]
        (proj_o if s["dim"] == UsageSlice.PROJECT else tool_o)[owner(s["device_id"])][s["key"]] += n
    sess_o = defaultdict(int)
    for s in sess:
        sess_o[owner(s["device_id"])] += 1
    people = []
    for o, rs in by_owner.items():
        ds = [d for d in devs.values() if d.owner_id == o and any(r["device_id"] == d.pk for r in rs)]
        u = next((d.owner for d in ds if d.owner), None)
        x = _t(rs)
        people.append({"owner": user_of(u), "key": o or "none", **x, "sessions": sess_o[o],
                       "active_days": len({timezone.localtime(r["hour"]).date() for r in rs}),
                       "devices": [{"id": d.pk, "hostname": d.hostname, "revoked": d.status == Device.REVOKED} for d in ds],
                       "accounts": sorted({a.email for a in ClaudeAccount.objects.filter(pk__in={r["account_id"] for r in rs} - {None})}),
                       "top_projects": _top(proj_o[o]), "top_tools": _top(tool_o[o]),
                       "share": round(x["cost_usd"] / total["cost_usd"] * 100, 1) if total["cost_usd"] else 0})
    people.sort(key=lambda p: -p["cost_usd"])

    # akkauntlar: API narxi ekvivalenti va obuna narxi (davrga mos qismi) — qiymat koeffitsienti
    months = max((end - start).total_seconds() / (30.44 * 86400), 1 / 30.44)
    by_acc = defaultdict(list)
    for r in rows:
        by_acc[r["account_id"]].append(r)
    accounts = []
    catalog = services.plan_catalog()
    for a in ClaudeAccount.objects.filter(pk__in=[k for k in by_acc if k]):
        x = _t(by_acc[a.pk])
        _net, gross = services.sub_cost(a, catalog)  # NDS bilan (akkaunt narxi yoki katalog)
        sub = gross * months if gross else None
        accounts.append({"id": a.pk, "email": a.email, "plan": a.plan, "org_type": a.org_type, "monthly_cost_usd": gross,
                         **x, "subscription_usd": round(sub, 2) if sub else None, "value_x": round(x["cost_usd"] / sub, 1) if sub else None,
                         "people": sorted({(devs[r["device_id"]].owner.get_full_name() or devs[r["device_id"]].owner.username)
                                           for r in by_acc[a.pk] if r["device_id"] in devs and devs[r["device_id"]].owner})})
    if by_acc.get(None):
        accounts.append({"id": None, "email": None, "plan": "", **_t(by_acc[None]), "subscription_usd": None, "value_x": None, "people": []})
    accounts.sort(key=lambda a: -a["cost_usd"])

    def dim(name):
        agg, who = defaultdict(list), defaultdict(set)
        for s in slices:
            if s["dim"] == name:
                agg[s["key"]].append(s | {"active_seconds": 0, "account_id": None})
                who[s["key"]].add(owner(s["device_id"]))
        out = [{"key": k, **_t(v), "people": len(who[k] - {None})} for k, v in agg.items()]
        return sorted(out, key=lambda x: -x["new_tokens"])[:100]

    by_model = defaultdict(list)
    for r in rows:
        by_model[r["model"]].append(r)
    models = sorted(({"key": k, **_t(v)} for k, v in by_model.items()), key=lambda x: -x["cost_usd"])

    by_dev = defaultdict(list)
    for r in rows:
        by_dev[r["device_id"]].append(r)
    devices = []
    for k, v in by_dev.items():
        d = devs.get(k)
        devices.append({"id": k, "hostname": d.hostname if d else "?", "os_user": d.os_user if d else "", "status": d.status if d else "",
                        "revoked": bool(d and d.status == Device.REVOKED), "owner": user_of(d.owner) if d else None, **_t(v)})
    devices.sort(key=lambda x: -x["cost_usd"])

    by_day = defaultdict(list)
    for r in rows:
        by_day[timezone.localtime(r["hour"]).date().isoformat()].append(r)
    days = [{"day": k, **_t(v)} for k, v in sorted(by_day.items())]

    # oylik trend (davrdan qat'i nazar, oxirgi 12 oy) — doimiy nazorat uchun
    m0 = timezone.localtime(now).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    first = (m0 - timedelta(days=330)).replace(day=1)
    by_m = defaultdict(list)
    for r in effective(UsageHour.objects.filter(hour__gte=first).exclude(model__contains="synthetic")):
        by_m[timezone.localtime(r["hour"]).strftime("%Y-%m")].append(r)
    trend = [{"month": k, **_t(v), "people": len({owner(r["device_id"]) for r in v} - {None})} for k, v in sorted(by_m.items())]

    return {"from": start, "to": end, "generated_at": now, "total": total, "people": people, "accounts": accounts, "projects": dim(UsageSlice.PROJECT),
            "tools": dim(UsageSlice.TOOL), "models": models, "devices": devices, "days": days, "months": trend}


# ------------------------------------------------------------------ Excel
HEAD = PatternFill("solid", fgColor="1F4E79")


def _sheet(wb, title, cols, data):
    ws = wb.create_sheet(title)
    for i, (h, w) in enumerate(cols, 1):
        c = ws.cell(1, i, h)
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = w
    for r in data:
        ws.append(r)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def _m(n):
    return round((n or 0) / 1e6, 2)


def xlsx(rep):
    wb = Workbook()
    wb.remove(wb.active)
    t = rep["total"]
    f, e = timezone.localtime(rep["from"]).strftime("%d.%m.%Y"), timezone.localtime(rep["to"] - timedelta(seconds=1)).strftime("%d.%m.%Y")
    ws = _sheet(wb, "Umumiy", [("Ko'rsatkich", 36), ("Qiymat", 22)], [
        ("Davr", f"{f} — {e}"), ("Yangi token, mln", _m(t["new_tokens"])), ("Kesh o'qish, mln", _m(t["cache_read"])),
        ("API narxi ekvivalenti, $", round(t["cost_usd"], 2)), ("So'rovlar", t["requests"]), ("Sessiyalar", t["sessions"]),
        ("Faol kunlar", t["active_days"]), ("Faol xodimlar", t["people"]), ("Qurilmalar", t["devices"]), ("Akkauntlar", t["accounts"]),
        ("Tayyorlangan", timezone.localtime(rep["generated_at"]).strftime("%d.%m.%Y %H:%M"))])
    ws["A13"] = "API narxi — shu tokenlar Anthropic API orqali ishlatilganda qancha turishi (obuna narxi emas)."
    _sheet(wb, "Xodimlar", [("Xodim", 28), ("Email", 30), ("Yangi token, mln", 16), ("API narxi, $", 14), ("Ulush, %", 10), ("So'rovlar", 12),
                            ("Sessiyalar", 12), ("Faol kunlar", 12), ("Qurilmalar", 30), ("Akkauntlar", 34), ("Asosiy loyihalar", 40), ("Nimaga (vositalar)", 40)],
           [((p["owner"] or {}).get("full_name") or "Egasi biriktirilmagan", (p["owner"] or {}).get("email", ""), _m(p["new_tokens"]), round(p["cost_usd"], 2), p["share"],
             p["requests"], p["sessions"], p["active_days"], ", ".join(d["hostname"] + (" (bloklangan)" if d["revoked"] else "") for d in p["devices"]),
             ", ".join(p["accounts"]), ", ".join(p["top_projects"]), ", ".join(p["top_tools"])) for p in rep["people"]])
    _sheet(wb, "Akkauntlar", [("Akkaunt", 34), ("Tarif", 14), ("Obuna $/oy (NDS bilan)", 14), ("Davr obunasi, $ (NDS bilan)", 16), ("API narxi, $", 14), ("Qiymat, x", 10),
                              ("Yangi token, mln", 16), ("So'rovlar", 12), ("Xodimlar", 40)],
           [(a["email"] or "(noma'lum)", a["plan"], a.get("monthly_cost_usd"), a["subscription_usd"], round(a["cost_usd"], 2), a["value_x"], _m(a["new_tokens"]),
             a["requests"], ", ".join(a["people"])) for a in rep["accounts"]])
    for title, key, name in (("Loyihalar", "projects", "Loyiha"), ("Nimaga (vositalar)", "tools", "Vosita / skill / MCP")):
        _sheet(wb, title, [(name, 44), ("Yangi token, mln", 16), ("API narxi, $", 14), ("So'rovlar", 12), ("Xodimlar soni", 14)],
               [(x["key"], _m(x["new_tokens"]), round(x["cost_usd"], 2), x["requests"], x["people"]) for x in rep[key]])
    _sheet(wb, "Modellar", [("Model", 34), ("Yangi token, mln", 16), ("API narxi, $", 14), ("So'rovlar", 12)],
           [(x["key"], _m(x["new_tokens"]), round(x["cost_usd"], 2), x["requests"]) for x in rep["models"]])
    _sheet(wb, "Qurilmalar", [("Qurilma", 24), ("Holat", 14), ("Xodim", 28), ("Yangi token, mln", 16), ("API narxi, $", 14), ("So'rovlar", 12)],
           [(x["hostname"], "bloklangan" if x["revoked"] else "faol", (x["owner"] or {}).get("full_name", ""), _m(x["new_tokens"]), round(x["cost_usd"], 2), x["requests"])
            for x in rep["devices"]])
    _sheet(wb, "Kunlar", [("Kun", 14), ("Yangi token, mln", 16), ("API narxi, $", 14), ("So'rovlar", 12)],
           [(x["day"], _m(x["new_tokens"]), round(x["cost_usd"], 2), x["requests"]) for x in rep["days"]])
    _sheet(wb, "Oylar (12)", [("Oy", 12), ("Yangi token, mln", 16), ("API narxi, $", 14), ("So'rovlar", 12), ("Faol xodimlar", 14)],
           [(x["month"], _m(x["new_tokens"]), round(x["cost_usd"], 2), x["requests"], x["people"]) for x in rep["months"]])
    buf = io.BytesIO()
    wb.save(buf)
    r = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    r["Content-Disposition"] = f'attachment; filename="AI_sarfi_{timezone.localtime(rep["from"]).strftime("%Y%m%d")}-{timezone.localtime(rep["to"] - timedelta(seconds=1)).strftime("%Y%m%d")}.xlsx"'
    r["Access-Control-Expose-Headers"] = "Content-Disposition"
    return r
