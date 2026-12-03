"""Sarfni qabul qilish: narx, akkaunt, log agenti (soatlik jami) va OpenTelemetry (delta / cumulative)."""
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone as dt_tz
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import ClaudeAccount, Device, ModelPrice, OtelSeries, UsageHour

# 1M token uchun USD: input, output, kesh yozish 5 daqiqa, kesh yozish 1 soat, kesh o'qish (admin «Narxlar» da o'zgartiradi)
DEFAULT_PRICES = {
    "haiku": (0.1, 0.5, 0.125, 0.2, 0.01),
    "sonnet": (2, 10, 2.5, 4, 0.1),
    "opus": (4, 20, 5, 8, 0.2),
    "fable": (8, 40, 10, 16, 0.2),
}
FIELDS = ("input", "output", "cache_write", "cache_write_1h", "cache_read")
MAX_ROWS, MAX_AGE_DAYS, BACKFILL_DAYS = 500, 7, 30
SAFE_TXT = re.compile(r"[^\w.@:+\- /()]")


def secret_hash(value):
    """Token / kod / API kalit — faqat HMAC xeshi saqlanadi."""
    return hmac.new(settings.SECRET_KEY.encode(), f"aiusage:{value}".encode(), hashlib.sha256).hexdigest()


def new_token():
    return secrets.token_urlsafe(32)


def clean(v, n=120):
    return SAFE_TXT.sub("", str(v or ""))[:n].strip()


def prices():
    rows = list(ModelPrice.objects.all())
    if not rows:
        rows = [ModelPrice(match=k, input=Decimal(str(p[0])), output=Decimal(str(p[1])), cache_write_5m=Decimal(str(p[2])),
                           cache_write_1h=Decimal(str(p[3])), cache_read=Decimal(str(p[4]))) for k, p in DEFAULT_PRICES.items()]
    return sorted(rows, key=lambda r: -len(r.match))


def cost(model, input=0, output=0, cache_write=0, cache_write_1h=0, cache_read=0, table=None):
    p = next((r for r in (table or prices()) if r.match in (model or "").lower()), None)
    if p is None:
        return Decimal(0)
    w5 = max(0, cache_write - cache_write_1h)
    total = (input * p.input + output * p.output + w5 * p.cache_write_5m + cache_write_1h * p.cache_write_1h + cache_read * p.cache_read)
    return (Decimal(total) / Decimal(1_000_000)).quantize(Decimal("0.000001"))


def account_for(email="", account_uuid="", organization_uuid="", organization_name=""):
    email = clean(email, 200).lower()
    account_uuid = clean(account_uuid, 64)
    acc = None
    if account_uuid:
        acc = ClaudeAccount.objects.filter(account_uuid=account_uuid).first()
    if acc is None and email:
        acc = ClaudeAccount.objects.filter(email=email).first()
    if acc is None:
        if not email and not account_uuid:
            return None
        acc = ClaudeAccount.objects.create(email=email or f"uuid:{account_uuid}", account_uuid=account_uuid)
    changed = []
    for f, v in (("account_uuid", account_uuid), ("organization_uuid", clean(organization_uuid, 64)), ("organization_name", clean(organization_name, 200))):
        if v and getattr(acc, f) != v:
            setattr(acc, f, v)
            changed.append(f)
    if email and acc.email.startswith("uuid:"):
        acc.email = email
        changed.append("email")
    if changed:
        acc.save(update_fields=changed + ["updated_at"])
    return acc


def hour_of(value):
    if isinstance(value, (int, float)):
        dt = datetime.fromtimestamp(value, tz=dt_tz.utc)
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=dt_tz.utc)
    return dt.astimezone(dt_tz.utc).replace(minute=0, second=0, microsecond=0)


class Bad(Exception):
    pass


def check_hour(h, backfill):
    now = timezone.now()
    if h > now + timedelta(minutes=10):
        raise Bad("Kelajakdagi vaqt.")
    if h < now - timedelta(days=BACKFILL_DAYS if backfill else MAX_AGE_DAYS):
        raise Bad("Juda eski vaqt.")


def ingest_log(device, rows, backfill=False):
    """Log agenti: har qator — o'sha soatning to'liq jami (qayta yuborilsa ustidan yoziladi, ikki marta qo'shilmaydi).
    Matn maydonlari (content, prompt…) qabul qilinmaydi — faqat sonlar va identifikatorlar."""
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise Bad(f"1 dan {MAX_ROWS} tagacha qator yuboring.")
    table, saved, skipped, accounts = prices(), 0, 0, {}
    with transaction.atomic():
        for r in rows:
            if not isinstance(r, dict):
                skipped += 1
                continue
            try:
                h = hour_of(r.get("hour"))
                check_hour(h, backfill)
                vals = {f: max(0, int(r.get(f) or 0)) for f in FIELDS}
                reqs = max(0, int(r.get("requests") or 0))
            except (Bad, ValueError, TypeError):
                skipped += 1
                continue
            model = clean(r.get("model"), 80) or "unknown"
            if "synthetic" in model:  # Claude Code ichki yozuvi — API so'rovi emas
                skipped += 1
                continue
            a = r.get("account") if isinstance(r.get("account"), dict) else {}
            key = (a.get("email"), a.get("account_uuid"))
            if key not in accounts:
                accounts[key] = account_for(a.get("email", ""), a.get("account_uuid", ""), a.get("organization_uuid", ""), a.get("organization_name", ""))
            acc = accounts[key]
            # agent shu soatning to'liq jamini yuboradi: akkaunt almashgan bo'lsa, eski akkaunt qatori ikki marta sanalmasin
            UsageHour.objects.filter(device=device, hour=h, model=model, source=UsageHour.LOG).exclude(account=acc).delete()
            UsageHour.objects.update_or_create(device=device, account=acc, hour=h, model=model, source=UsageHour.LOG,
                                               defaults={**vals, "requests": reqs, "cost_usd": cost(model, table=table, **vals)})
            saved += 1
        touch(device, accounts.values())
        if len(accounts) == 1:  # agent bitta — hozir kirilgan — akkauntni yuboradi
            set_account(device, next(iter(accounts.values())))
    return {"saved": saved, "skipped": skipped}


def set_account(device, acc):
    """Qurilmada hozir qaysi Claude akkaunti ishlatilyapti (agent har yuborishda aytadi)."""
    if acc:
        Device.objects.filter(pk=device.pk).update(account=acc, account_seen_at=timezone.now())


def touch(device, accounts):
    now = timezone.now()
    Device.objects.filter(pk=device.pk).update(last_seen_at=now)
    ids = [a.pk for a in accounts if a]
    if ids:
        ClaudeAccount.objects.filter(pk__in=ids).update(last_used_at=now)


# ------------------------------------------------------------------ OpenTelemetry (OTLP/HTTP JSON)
TOKEN_TYPE = {"input": "input", "output": "output", "cacheRead": "cache_read", "cacheCreation": "cache_write"}


def _attrs(lst):
    out = {}
    for a in lst or []:
        v = a.get("value") or {}
        out[a.get("key")] = next((v[k] for k in ("stringValue", "intValue", "doubleValue", "boolValue") if k in v), None)
    return out


def _num(dp):
    v = dp.get("asDouble", dp.get("asInt", 0))
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def ingest_otlp(device, body):
    """claude_code.token.usage / cost.usage / active_time.total → UsageHour(source=otel). Standart — delta;
    cumulative kelsa, oxirgi qiymatdan farqi olinadi (OtelSeries). Noma'lum metrika — e'tiborsiz (faqat soni qaytadi)."""
    acc_cache, add, unknown = {}, {}, 0
    for rm in (body or {}).get("resourceMetrics") or []:
        res = _attrs((rm.get("resource") or {}).get("attributes"))
        for sm in rm.get("scopeMetrics") or []:
            for m in sm.get("metrics") or []:
                name = m.get("name", "")
                data = m.get("sum") or m.get("gauge") or {}
                cumulative = data.get("aggregationTemporality") == 2
                if name not in ("claude_code.token.usage", "claude_code.cost.usage", "claude_code.active_time.total"):
                    unknown += 1
                    continue
                for dp in data.get("dataPoints") or []:
                    at = {**res, **_attrs(dp.get("attributes"))}
                    val = _num(dp)
                    if cumulative:
                        val = _delta(device, name, at, val, dp.get("startTimeUnixNano"))
                    if val <= 0:
                        continue
                    try:
                        h = hour_of(int(dp.get("timeUnixNano") or 0) / 1e9)
                        check_hour(h, False)
                    except (Bad, ValueError):
                        continue
                    email, uid = at.get("user.email") or "", at.get("user.account_uuid") or ""
                    if (email, uid) not in acc_cache:
                        acc_cache[(email, uid)] = account_for(email, uid, at.get("organization.id") or "")
                    k = (acc_cache[(email, uid)], h, clean(at.get("model"), 80) or "unknown")
                    slot = add.setdefault(k, {f: 0 for f in FIELDS} | {"cost_usd": 0.0, "active_seconds": 0, "requests": 0})
                    if name == "claude_code.token.usage":
                        f = TOKEN_TYPE.get(at.get("type"))
                        if f:
                            slot[f] += int(val)
                    elif name == "claude_code.cost.usage":
                        slot["cost_usd"] += val
                    else:
                        slot["active_seconds"] += int(val)
    table = prices()
    with transaction.atomic():
        for (acc, h, model), v in add.items():
            row, _ = UsageHour.objects.select_for_update().get_or_create(device=device, account=acc, hour=h, model=model, source=UsageHour.OTEL)
            for f in FIELDS:
                setattr(row, f, getattr(row, f) + v[f])
            row.active_seconds += v["active_seconds"]
            # Claude Code o'zi hisoblagan narx bo'lsa — o'sha, bo'lmasa jadvaldan
            row.cost_usd = (row.cost_usd + Decimal(str(round(v["cost_usd"], 6)))) if v["cost_usd"] else cost(model, table=table, **{f: getattr(row, f) for f in FIELDS})
            row.save()
        Device.objects.filter(pk=device.pk).update(otel_enabled=True)
        touch(device, {a for a, _, _ in add})
    return {"points": len(add), "unknown_metrics": unknown}


def _delta(device, name, at, value, start):
    key = hashlib.sha256(repr((name, sorted((k, str(v)) for k, v in at.items() if k != "session.id"), at.get("session.id"))).encode()).hexdigest()
    s, created = OtelSeries.objects.get_or_create(device=device, key=key, defaults={"value": value, "start": str(start or "")})
    if created:
        return value
    if str(start or "") != s.start or value < s.value:  # hisoblagich qaytadan boshlangan
        d = value
    else:
        d = value - s.value
    OtelSeries.objects.filter(pk=s.pk).update(value=value, start=str(start or ""))
    return d
