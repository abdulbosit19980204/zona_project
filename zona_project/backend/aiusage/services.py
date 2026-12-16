"""Sarfni qabul qilish: narx, akkaunt, log agenti (soatlik jami) va OpenTelemetry (delta / cumulative)."""
import hashlib
from collections import defaultdict
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone as dt_tz
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from .models import AccountSeen, AccountSpan, AiConfig, Audit, ClaudeAccount, PlanPrice, ClaudeSession, Device, DeviceInventory, EnrollCode, LimitSample, ModelPrice, OtelSeries, UsageHour, UsageSlice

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
    if acc is not None and email and acc.email != email:
        other = ClaudeAccount.objects.filter(email=email).exclude(pk=acc.pk).first()
        if other is not None:
            if acc.email.startswith("uuid:") and other.account_uuid in ("", account_uuid):
                # 13.12 (Ulug'bek): desktop'dan faqat uuid bilan kelgan akkaunt Claude Code'da email bilan ham keldi, email esa
                # qo'lda qo'shilgan yozuvda (pro2.claude@…) — avval UNIQUE xatosi (500) edi, sarf yozilmasdi. Endi bitta yozuvga.
                acc = merge_account(acc, other)
                acc.refresh_from_db()
            else:
                email = ""  # boshqa akkaunt id'si bilan band email — uuid bo'yicha yozuv qoladi, email o'zgartirilmaydi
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


def ingest_log(device, rows, backfill=False, complete=False, ip=None):
    """Log agenti: har qator — o'sha soatning to'liq jami (qayta yuborilsa ustidan yoziladi, ikki marta qo'shilmaydi).
    Matn maydonlari (content, prompt…) qabul qilinmaydi — faqat sonlar va identifikatorlar."""
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise Bad(f"1 dan {MAX_ROWS} tagacha qator yuboring.")
    table, saved, skipped, accounts = prices(), 0, 0, {}
    sent = defaultdict(set)  # soat -> {(model, akkaunt)}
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
            if not complete:  # eski agent (≤1.2): soatni bitta (hozirgi) akkauntga yozadi — boshqa akkaunt qatori ikki marta sanalmasin
                UsageHour.objects.filter(device=device, hour=h, model=model, source=UsageHour.LOG).exclude(account=acc).delete()
            sent[h].add((model, acc.pk if acc else None))
            UsageHour.objects.update_or_create(device=device, account=acc, hour=h, model=model, source=UsageHour.LOG,
                                               defaults={**vals, "requests": reqs, "cost_usd": cost(model, table=table, **vals)})
            saved += 1
        if complete:  # agent 1.3+: har soat to'liq (har xabar o'z akkauntida) — yuborilmagan (model, akkaunt) qatorlari eskirgan
            for h, keep in sent.items():
                for u in UsageHour.objects.filter(device=device, hour=h, source=UsageHour.LOG).only("pk", "model", "account_id"):
                    if (u.model, u.account_id) not in keep:
                        u.delete()
        touch(device, accounts.values())
        for acc in accounts.values():
            mark_seen(acc, device, "log", ip)
        if len(accounts) == 1:  # agent bitta — hozir kirilgan — akkauntni yuboradi
            set_account(device, next(iter(accounts.values())))
    return {"saved": saved, "skipped": skipped}


def set_account(device, acc):
    """Qurilmada hozir qaysi Claude akkaunti ishlatilyapti (agent har yuborishda aytadi)."""
    if acc:
        Device.objects.filter(pk=device.pk).update(account=acc, account_seen_at=timezone.now())


DIAG_KEYS = {"stage": str, "ps": str, "os": str, "culture": str, "claude_dir": bool, "claude_json": bool, "oauth": bool, "config_dir": bool,
             "jsonl": int, "mb": float, "prev_sent": str, "prev_error": str, "error": str, "scan_error": str, "partial": bool,
             "long": int, "desk": int, "desk_roots": int}  # 1.4.0: uzun yo'lli loglar, desktop sessiyalari, desktop papkalari


def clean_diag(d):
    """Agent o'z-o'zini tekshiruvi — faqat ma'lum kalitlar, qisqa qiymatlar (yo'l, matn, token yo'q)."""
    out = {}
    for k, typ in DIAG_KEYS.items():
        v = d.get(k)
        if v is None:
            continue
        try:
            out[k] = clean(v, 300) if typ is str else typ(v)
        except (TypeError, ValueError):
            continue
    return out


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


# ------------------------------------------------------------------ loyiha va vosita bo'laklari
DIMS = (UsageSlice.PROJECT, UsageSlice.TOOL)


def ingest_slices(device, slices, backfill=False):
    """Agent: soatning to'liq jami (ustidan yoziladi). Kalit — papka nomi yoki vosita nomi; matn emas."""
    if not slices:
        return 0
    if not isinstance(slices, list) or len(slices) > MAX_ROWS * 4:
        raise Bad("Bo'laklar soni noto'g'ri.")
    table, saved = prices(), 0
    with transaction.atomic():
        for r in slices:
            if not isinstance(r, dict) or r.get("dim") not in DIMS:
                continue
            try:
                h = hour_of(r.get("hour"))
                check_hour(h, backfill)
                vals = {f: max(0, int(r.get(f) or 0)) for f in FIELDS}
                reqs = max(0, int(r.get("requests") or 0))
            except (Bad, ValueError, TypeError):
                continue
            model = clean(r.get("model"), 80) or "unknown"
            if "synthetic" in model:
                continue
            UsageSlice.objects.update_or_create(device=device, hour=h, dim=r["dim"], key=clean(r.get("key"), 120), model=model,
                                                defaults={**vals, "requests": reqs, "cost_usd": cost(model, table=table, **vals)})
            saved += 1
    return saved


# ------------------------------------------------------------------ claude.ai limiti (status satri)
def _epoch(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if v > 1e11:  # millisekund
        v /= 1000
    return datetime.fromtimestamp(v, tz=dt_tz.utc) if v > 0 else None


def _pct(v):
    try:
        return max(0.0, min(float(v), 1000.0))
    except (TypeError, ValueError):
        return None


def set_limits(device, acc, limits):
    """{five_hour: {used_percentage, resets_at}, seven_day: {...}, captured_at} — akkaunt darajasida (barcha qurilmalar bir xil ko'radi)."""
    if not acc or not isinstance(limits, dict):
        return False
    at = _epoch(limits.get("captured_at")) or timezone.now()
    now = timezone.now()
    if at > now + timedelta(minutes=5) or at < now - timedelta(hours=12):
        return False
    if acc.limits_at and acc.limits_at > at:  # boshqa qurilmadan yangiroq ma'lumot bor
        return False
    w = limits.get("seven_day") if isinstance(limits.get("seven_day"), dict) else {}
    f = limits.get("five_hour") if isinstance(limits.get("five_hour"), dict) else {}
    upd = {"limits_at": at, "limits_source": "status", "week_pct": _pct(w.get("used_percentage")), "week_resets_at": _epoch(w.get("resets_at")),
           "five_pct": _pct(f.get("used_percentage")), "five_resets_at": _epoch(f.get("resets_at"))}
    if upd["week_pct"] is None and upd["five_pct"] is None:
        return False
    ClaudeAccount.objects.filter(pk=acc.pk).update(**upd)
    last = LimitSample.objects.filter(account=acc).order_by("-at").first()
    if not last or at - last.at >= timedelta(minutes=50) or (last.week_pct or 0) > (upd["week_pct"] or 0):
        LimitSample.objects.create(account=acc, at=at, week_pct=upd["week_pct"], five_pct=upd["five_pct"], week_resets_at=upd["week_resets_at"])
    for k, v in upd.items():
        setattr(acc, k, v)
    calibrate(acc)
    return True


PRODUCTS = ("claude_code", "chat", "cowork", "other")


def set_manual_limit(acc, pct, resets_at, shares=None):
    """Administrator claude.ai «Usage» sahifasidagi haqiqiy foizni yozadi (status satri ishlamaydigan joyda — desktop ilova).
    shares — «This week's usage by product» ulushlari (%, yig'indisi ~100): Claude Code, Chats, Cowork, Other."""
    acc.week_pct, acc.week_resets_at, acc.limits_at, acc.limits_source = pct, resets_at, timezone.now(), "manual"
    upd = {"week_pct": pct, "week_resets_at": resets_at, "limits_at": acc.limits_at, "limits_source": "manual"}
    if shares:
        acc.usage_breakdown = [{"key": k, "percent": float(shares.get(k) or 0), "of_limit": round(pct * float(shares.get(k) or 0) / 100, 1)}
                               for k in PRODUCTS]
        upd["usage_breakdown"] = acc.usage_breakdown
    ClaudeAccount.objects.filter(pk=acc.pk).update(**upd)
    LimitSample.objects.create(account=acc, at=acc.limits_at, week_pct=pct, week_resets_at=resets_at)
    return calibrate(acc)


def forecast(acc):
    """Shu sur'atda haftalik limit qachon tugaydi (joriy hafta namunalari bo'yicha). None — ma'lumot yetarli emas."""
    if acc.week_pct is None or not acc.week_resets_at or not acc.limits_at:
        return None
    start = acc.week_resets_at - timedelta(days=7)
    first = LimitSample.objects.filter(account=acc, at__gte=start, week_pct__isnull=False).order_by("at").first()
    if not first or acc.limits_at - first.at < timedelta(hours=3):
        hours = max((acc.limits_at - start).total_seconds() / 3600, 1)
        rate = acc.week_pct / hours
    else:
        rate = (acc.week_pct - first.week_pct) / ((acc.limits_at - first.at).total_seconds() / 3600)
    if rate <= 0:
        return {"rate_per_hour": 0, "runs_out_at": None, "before_reset": False}
    out = acc.limits_at + timedelta(hours=max(0, 100 - acc.week_pct) / rate)
    return {"rate_per_hour": round(rate, 2), "runs_out_at": out, "before_reset": out < acc.week_resets_at}


# ------------------------------------------------------------------ bitta kompyuter = bitta yozuv
def same_machine(machine_guid="", serial="", hostname=""):
    """Shu kompyuterning yozuvlari: avvalo Windows MachineGuid / Mac IOPlatformUUID, bo'lmasa seriya + nom."""
    if machine_guid:
        return Device.objects.filter(machine_guid=machine_guid)
    if serial and hostname:
        return Device.objects.filter(machine_guid="", serial=serial, hostname=hostname)
    return Device.objects.none()


def merge_into(keep, others):
    """Dublikat yozuvlarni bittaga qo'shadi: sarf tarixi ko'chadi (bir soat ikki marta sanalmaydi), dublikat yozuv o'chadi."""
    n = 0
    for d in others:
        if d.pk == keep.pk:
            continue
        for u in UsageHour.objects.filter(device=d):
            if UsageHour.objects.filter(device=keep, account_id=u.account_id, hour=u.hour, model=u.model, source=u.source).exists():
                u.delete()
            else:
                UsageHour.objects.filter(pk=u.pk).update(device=keep)
        for x in UsageSlice.objects.filter(device=d):
            if UsageSlice.objects.filter(device=keep, hour=x.hour, dim=x.dim, key=x.key, model=x.model).exists():
                x.delete()
            else:
                UsageSlice.objects.filter(pk=x.pk).update(device=keep)
        OtelSeries.objects.filter(device=d).delete()
        for x in ClaudeSession.objects.filter(device=d):
            if ClaudeSession.objects.filter(device=keep, session_id=x.session_id).exists():
                x.delete()
            else:
                ClaudeSession.objects.filter(pk=x.pk).update(device=keep)
        if not DeviceInventory.objects.filter(device=keep).exists():
            DeviceInventory.objects.filter(device=d).update(device=keep)
        EnrollCode.objects.filter(device=d).update(device=keep)
        if not keep.owner_id and d.owner_id:
            keep.owner_id = d.owner_id
        if not keep.account_id and d.account_id:
            keep.account_id, keep.account_seen_at = d.account_id, d.account_seen_at
        Audit.objects.create(action="merge", target=keep.hostname, data={"from": d.pk, "into": keep.pk})
        d.delete()
        n += 1
    if n:
        keep.save(update_fields=["owner", "account", "account_seen_at"])
    return n


def dedupe_all():
    """Eski dublikatlarni tozalash (bir kompyuter bir necha marta ulangan): faol va oxirgi signal bergan yozuv qoladi."""
    seen, merged = set(), 0
    for d in Device.objects.order_by("id"):
        key = d.machine_guid or (f"{d.serial}|{d.hostname}" if d.serial and d.hostname else None)
        if not key or key in seen:
            continue
        seen.add(key)
        group = list(same_machine(d.machine_guid, d.serial, d.hostname))
        if len(group) < 2:
            continue
        keep = max(group, key=lambda x: (x.status == Device.ACTIVE, x.last_seen_at or x.created_at, x.pk))
        merged += merge_into(keep, group)
    return merged


# ------------------------------------------------------------------ haftalik limit: faqat haqiqiy foizdan
def week_window(acc, now=None):
    """Joriy limit haftasi [boshi, yangilanishi) — akkauntning haqiqiy yangilanish vaqtidan (claude.ai: masalan Du 03:00)."""
    if not acc.week_resets_at:
        return None, None
    now = now or timezone.now()
    r = acc.week_resets_at
    while r <= now:
        r += timedelta(days=7)
    while r - timedelta(days=7) > now:
        r -= timedelta(days=7)
    return r - timedelta(days=7), r


NO_MODEL = ("unknown", "")


def pick_rows(rows):
    """Bir qurilma-soat uchun bitta manba: log (Claude Code jurnali) va OTel (telemetriya) dan qaysi biri ko'proq sarfni ko'rgan bo'lsa,
    o'sha (ikki marta sanalmaydi, qisman telemetriya to'liq jurnalni yashirmaydi). Modelsiz qatorlar (OTel faol vaqt — tokeni yo'q)
    shu soatda eng ko'p ishlatilgan modelga yoziladi — «unknown» ko'rinmaydi."""
    by = defaultdict(lambda: {UsageHour.LOG: [], UsageHour.OTEL: []})
    for r in rows:
        by[(r["device_id"], r["hour"])][r["source"]].append(r)
    out = []
    for g in by.values():
        val = {src: (sum(float(r["cost_usd"] or 0) for r in rs), sum(r["input"] + r["output"] + r["cache_write"] for r in rs)) for src, rs in g.items()}
        src = UsageHour.OTEL if g[UsageHour.OTEL] and val[UsageHour.OTEL] >= val[UsageHour.LOG] else UsageHour.LOG
        other = UsageHour.LOG if src == UsageHour.OTEL else UsageHour.OTEL
        keep = g[src] + [r for r in g[other] if not (r["input"] or r["output"] or r["cache_write"] or r["cache_read"] or float(r["cost_usd"] or 0))]
        known = defaultdict(int)
        for r in keep:
            if r["model"] not in NO_MODEL:
                known[r["model"]] += r["input"] + r["output"] + r["cache_write"] + r["cache_read"]
        top = max(known, key=known.get) if known else None
        for r in keep:
            if r["model"] in NO_MODEL and top:
                r = {**r, "model": top}
            out.append(r)
    return out


def account_usage(acc, start, end, per_device=False):
    """Akkauntning shu davrdagi sarfi — barcha qurilmalari yig'indisi (har qurilma-soatda to'liqroq manba: log yoki OTel)."""
    qs = UsageHour.objects.filter(account=acc, hour__gte=start.replace(minute=0, second=0, microsecond=0), hour__lt=end)
    usd, new, dev = 0.0, 0, defaultdict(lambda: [0.0, 0, 0])
    for r in pick_rows(qs.values("device_id", "hour", "source", "model", "input", "output", "cache_write", "cache_read", "cost_usd", "requests")):
        n = r["input"] + r["output"] + r["cache_write"]
        usd += float(r["cost_usd"])
        new += n
        x = dev[r["device_id"]]
        x[0] += float(r["cost_usd"]); x[1] += n; x[2] += r["requests"]
    return (usd, new, dict(dev)) if per_device else (usd, new)


def owner_suggestions(devs):
    """Egasiz qurilma uchun ehtimoliy ega: shu akkaunt, shu Windows/Mac foydalanuvchisi yoki shu kompyuter nomi ildizi egasining boshqa qurilmasi."""
    stem = lambda h: re.sub(r"[-_ ]?(pc|laptop|desktop|mac|macbook|\d+)$", "", (h or "").lower())  # noqa: E731
    owned = list(Device.objects.exclude(owner=None).exclude(status=Device.REVOKED).select_related("owner"))
    out = {}
    for d in devs:
        if d.owner_id:
            continue
        for why, ok in (("account", lambda o: d.account_id and o.account_id == d.account_id),
                        ("os_user", lambda o: d.os_user and o.os_user.lower() == d.os_user.lower()),
                        ("hostname", lambda o: stem(d.hostname) and stem(o.hostname) == stem(d.hostname))):
            hit = {o.owner_id: o for o in owned if ok(o)}
            if len(hit) == 1:
                o = next(iter(hit.values()))
                out[d.pk] = (o.owner, why, o.hostname)
                break
    return out


def split_pct(acc):
    """Haqiqiy foizning qismi: (Claude Code, boshqa joylar — telefon, claude.ai chat, Cowork).
    claude.ai «This week's usage by product» — ulush (yig'indisi 100%), shuning uchun Claude Code = umumiy foiz × ulush.
    Taqsimot bo'lmasa — hammasi Claude Code."""
    if acc.week_pct is None:
        return None, 0.0
    bd = acc.usage_breakdown if acc.limits_source in ("cache", "manual") and isinstance(acc.usage_breakdown, list) else None
    share = next((x.get("percent") for x in bd or [] if x.get("key") == "claude_code" and x.get("percent") is not None), None)
    if share is None:
        return acc.week_pct, 0.0
    cc = round(acc.week_pct * min(float(share), 100.0) / 100, 1)
    return cc, round(acc.week_pct - cc, 1)


def calibrate(acc):
    """Haqiqiy foiz (≥3%) kelganda: limit = shu haftadagi Claude Code sarfi (API narxi ekvivalenti) / Claude Code foizi.
    Telefon va claude.ai chat sarfi qurilmalarda ko'rinmaydi — ular foizdan ayriladi (Claude Code taqsimoti bo'lsa)."""
    if acc.week_pct is None or acc.week_pct < 3 or not acc.week_resets_at or not acc.limits_at:
        return None
    cc, _other = split_pct(acc)
    if not cc or cc < 2:
        return None
    start, _ = week_window(acc, acc.limits_at)
    usd, _new = account_usage(acc, start, acc.limits_at)
    if usd <= 0:
        return None
    acc.week_limit_usd = usd / (cc / 100)
    ClaudeAccount.objects.filter(pk=acc.pk).update(week_limit_usd=acc.week_limit_usd)
    return acc.week_limit_usd


def live_week(acc, now=None):
    """Joriy hafta: haqiqiy foiz (agar yangi bo'lsa) yoki kalibrovka bo'yicha hozirgi foiz. Taxminiy tarif jadvali ishlatilmaydi."""
    now = now or timezone.now()
    start, resets = week_window(acc, now)
    if not start:
        return {"known": False}
    usd, new = account_usage(acc, start, now)
    fresh = bool(acc.limits_at and acc.week_pct is not None and now - acc.limits_at < timedelta(minutes=20) and acc.limits_at >= start)
    this_week = bool(acc.limits_at and acc.week_pct is not None and acc.limits_at >= start)
    cc_pct, other = split_pct(acc)
    other = other if this_week else 0.0  # telefon / chat / Cowork qismi — oxirgi haqiqiy o'lchovdan (shu hafta)
    est, since_usd = None, None
    if acc.week_limit_usd:
        if this_week:  # oxirgi haqiqiy foizga tayanadi: unga faqat o'shandan keyingi sarf qo'shiladi
            since_usd = max(0.0, usd - account_usage(acc, start, acc.limits_at)[0])
            est = acc.week_pct + since_usd / acc.week_limit_usd * 100
        else:
            est = usd / acc.week_limit_usd * 100
        est = round(min(est, 100.0), 1)  # limit 100% dan oshmaydi: unga yetganda Claude to'xtatadi
    pct = min(acc.week_pct, 100.0) if fresh else est
    elapsed = max((now - start).total_seconds() / 3600, 1)
    runs_out = None
    if pct and pct > 0:
        runs_out = now + timedelta(hours=max(0.0, 100 - pct) / (pct / elapsed))
    return {"known": True, "start": start, "resets_at": resets, "used_usd": round(usd, 2), "new_tokens": new, "pct": pct,
            "pct_source": "real" if fresh else ("calibrated" if est is not None else None), "real_pct": acc.week_pct, "real_at": acc.limits_at,
            "source": acc.limits_source, "limit_usd": round(acc.week_limit_usd, 2) if acc.week_limit_usd else None,
            "runs_out_at": runs_out, "before_reset": bool(runs_out and runs_out < resets), "other_pct": other or None,
            "code_pct": round(pct - other, 1) if pct is not None else None,
            "since_real_usd": round(since_usd, 2) if since_usd is not None else None,
            "real_age_h": round((now - acc.limits_at).total_seconds() / 3600, 1) if acc.limits_at else None}


# ------------------------------------------------------------------ sessiyalar va Claude muhiti (inventar)
def ingest_sessions(device, items):
    """Har element — sessiyaning to'liq jami (agent o'zgargan sessiyalarni qayta hisoblab yuboradi): ustidan yoziladi."""
    if not isinstance(items, list) or len(items) > 2000:
        raise Bad("Sessiyalar ro'yxati noto'g'ri.")
    table, n, accounts = prices(), 0, {}
    with transaction.atomic():
        for r in items:
            if not isinstance(r, dict) or not r.get("id"):
                continue
            try:
                first, last = hour_of(r.get("first")), hour_of(r.get("last"))
                vals = {f: max(0, int(r.get(f) or 0)) for f in ("input", "output", "cache_write", "cache_read")}
                reqs = max(0, int(r.get("requests") or 0))
            except (ValueError, TypeError):
                continue
            models = {clean(k, 80): max(0, int(v or 0)) for k, v in (r.get("models") or {}).items() if isinstance(v, (int, float))} if isinstance(r.get("models"), dict) else {}
            tools = {clean(k, 120): max(0, int(v or 0)) for k, v in (r.get("tools") or {}).items() if isinstance(v, (int, float))} if isinstance(r.get("tools"), dict) else {}
            a = r.get("account") if isinstance(r.get("account"), dict) else {}
            key = (a.get("email"), a.get("account_uuid"))
            if key not in accounts:
                accounts[key] = account_for(a.get("email", ""), a.get("account_uuid", ""), a.get("organization_uuid", ""), a.get("organization_name", ""))
            # narx: asosiy model bo'yicha taxminiy (sessiyada modellar aralash bo'lsa — yangi token ulushi bo'yicha)
            tot_new = sum(models.values()) or 1
            usd = sum(cost(m, table=table, **{f: int(vals[f] * share / tot_new) for f in vals}) for m, share in (models or {"unknown": 1}).items())
            ClaudeSession.objects.update_or_create(device=device, session_id=clean(r["id"], 64), defaults={
                "account": accounts[key], "project": clean(r.get("project"), 120), "entrypoint": clean(r.get("entrypoint"), 40),
                "first_at": first, "last_at": last, "requests": reqs, **vals, "cost_usd": usd, "models_used": models, "tools": dict(list(tools.items())[:30])})
            n += 1
    return n


INV_SECTIONS = ("claude", "skills", "plugins", "mcp", "agents", "commands", "scheduled", "hooks", "settings", "projects", "live", "tasks",
                "desktop", "desktop_sessions")  # 1.5.0: Claude desktop ilovasi (sozlamalar va sessiyalar)


def _scrub(v, depth=0):
    """Inventar: faqat oddiy qiymatlar, uzun matn qisqartiriladi, kalit/sir nomli maydonlar tashlanadi."""
    if depth > 6:
        return None
    if isinstance(v, dict):
        return {clean(k, 60): _scrub(x, depth + 1) for k, x in list(v.items())[:400]
                if not re.search(r"(?i)token|secret|password|api[_-]?key|authorization|cookie|env", str(k))}
    if isinstance(v, list):
        return [_scrub(x, depth + 1) for x in v[:600]]
    if isinstance(v, str):
        return v[:300]
    if isinstance(v, (int, float, bool)) or v is None:
        return v
    return str(v)[:100]


def ingest_inventory(device, sections, hashes):
    """Faqat o'zgargan bo'limlar keladi; hamma bo'lim xeshi bilan solishtiriladi — serverda yo'q / eskisi bo'lsa qayta so'raladi."""
    inv, _ = DeviceInventory.objects.get_or_create(device=device)
    now = timezone.now().isoformat()
    sections = sections if isinstance(sections, dict) else {}
    hashes = hashes if isinstance(hashes, dict) else {}
    for name, data in sections.items():
        if name not in INV_SECTIONS:
            continue
        inv.sections[name] = _scrub(data)
        inv.hashes[name] = clean(hashes.get(name), 64)
        inv.changed[name] = now
    for name in list(inv.sections):
        if name in hashes and hashes[name] == "":  # agentda bo'lim yo'q bo'lib qoldi
            inv.sections.pop(name, None)
            inv.hashes.pop(name, None)
    inv.save()
    resend = [n for n, h in hashes.items() if n in INV_SECTIONS and h and inv.hashes.get(n) != h]
    return {"saved": len(sections), "resend": resend}


PLAN_OF_ORG = {"claude_pro": "pro", "claude_max": "max", "claude_ultra": "ultra", "claude_team": "team_standard", "claude_enterprise": "enterprise"}


def set_plan_info(acc, info):
    """~/.claude.json oauthAccount: tarif turi va limit darajasi; tarif bo'sh bo'lsa — o'zi qo'yiladi (administrator o'zgartirishi mumkin)."""
    if not acc or not isinstance(info, dict):
        return
    ot, tier = clean(info.get("organization_type"), 40), clean(info.get("rate_tier"), 60)
    upd = {}
    if ot and ot != acc.org_type:
        upd["org_type"] = ot
    if tier and tier != acc.rate_tier:
        upd["rate_tier"] = tier
    if not acc.plan:
        plan = PLAN_OF_ORG.get(ot)
        if plan == "team_standard" and "premium" in str(info.get("seat_tier") or tier).lower():
            plan = "team_premium"
        if plan:
            upd["plan"] = plan
    if upd:
        ClaudeAccount.objects.filter(pk=acc.pk).update(**upd)


def set_usage_cache(acc, c):
    """Claude Code o'zi saqlagan haqiqiy foiz (~/.claude.json cachedUsageUtilization) — desktop ilova va VS Code'da ham bor.
    Qaysi akkauntniki ekani — account_uuid bo'yicha (almashtirib ishlatilganda ham to'g'ri akkauntga yoziladi)."""
    if not isinstance(c, dict):
        return False
    uuid = clean(c.get("account_uuid"), 64)
    acc = ClaudeAccount.objects.filter(account_uuid=uuid).first() if uuid else None
    if not acc:
        return False
    at = _epoch(c.get("fetched_at"))
    now = timezone.now()
    if not at or at > now + timedelta(minutes=5) or at < now - timedelta(days=7):
        return False
    w = c.get("seven_day") if isinstance(c.get("seven_day"), dict) else {}
    f = c.get("five_hour") if isinstance(c.get("five_hour"), dict) else {}
    upd = {}
    if isinstance(c.get("breakdown"), list):
        upd["usage_breakdown"] = [{"key": clean(x.get("key"), 30), "percent": _pct(x.get("percent")), "of_limit": _pct(x.get("percent_of_limit"))}
                                  for x in c["breakdown"][:10] if isinstance(x, dict)]
    if acc.limits_at and acc.limits_at >= at:  # yangiroq ma'lumot bor (status satri yoki qo'lda)
        if upd:
            ClaudeAccount.objects.filter(pk=acc.pk).update(**upd)
        return False
    from django.utils.dateparse import parse_datetime
    def when(v):
        d = parse_datetime(str(v or ""))
        return d if d and timezone.is_aware(d) else _epoch(v)
    week = _pct(w.get("utilization"))
    if week is None:
        return False
    upd |= {"limits_at": at, "limits_source": "cache", "week_pct": week, "week_resets_at": when(w.get("resets_at"))}
    five = _pct(f.get("utilization"))
    upd |= {"five_pct": five, "five_resets_at": when(f.get("resets_at")) if five is not None else None}
    ClaudeAccount.objects.filter(pk=acc.pk).update(**upd)
    acc.refresh_from_db()
    LimitSample.objects.create(account=acc, at=at, week_pct=week, five_pct=five, week_resets_at=acc.week_resets_at)
    calibrate(acc)
    return True


# ------------------------------------------------------------------ tariflar narxi (claude.com/pricing) va NDS
def plan_catalog():
    """{kalit: PlanPrice} — tartib bilan."""
    return {p.key: p for p in PlanPrice.objects.all()}


def plan_ratio():
    """Tariflar haftalik limiti nisbati (Pro = 1) — katalogdan."""
    return {k: p.usage_x for k, p in plan_catalog().items() if p.usage_x}


def vat():
    return float(AiConfig.get().vat_pct or 0)


def price_of(key, catalog=None):
    """Tarifning oylik narxi: (soliqsiz, NDS bilan). Oylik bo'lmasa — yillik narxning oyiga."""
    p = (catalog or plan_catalog()).get(key)
    if not p:
        return None, None
    net = p.monthly_usd if p.monthly_usd is not None else p.annual_monthly_usd
    if net is None:
        return None, None
    net = float(net)
    return net, round(net * (1 + vat() / 100), 2)


def sub_cost(acc, catalog=None):
    """Akkaunt obunasi oyiga: (soliqsiz, NDS bilan). Akkauntda o'z narxi kiritilgan bo'lsa — o'sha (soliqsiz deb), aks holda katalog."""
    if acc.monthly_cost_usd:
        net = float(acc.monthly_cost_usd)
        return net, round(net * (1 + vat() / 100), 2)
    return price_of(acc.plan, catalog)


# ------------------------------------------------------------------ akkaunt almashish tarixi (egasi 09.12)
def _iso(v):
    """«2026-12-09T10:00:00Z» -> aware datetime yoki None."""
    try:
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt_tz.utc)


def track_span(device, acc, at=None):
    """Heartbeat: qurilmada hozir shu akkaunt — oxirgi davr o'sha akkauntniki bo'lsa davom etadi, aks holda yangi davr (almashish)."""
    at = at or timezone.now()
    last = AccountSpan.objects.filter(device=device).order_by("-start").first()
    if last and last.account_id == (acc.pk if acc else None):
        if at > last.end:
            AccountSpan.objects.filter(pk=last.pk).update(end=at)
        return last
    if last and last.end > at:
        return last  # soat orqada qolgan agent — tarixni buzmaydi
    return AccountSpan.objects.create(device=device, account=acc, start=at, end=at, source="beat")


def ingest_timeline(device, timeline, accts=None, ip=None):
    """Agentning akkaunt tarixi: [[iso, account_uuid], ...] — har yozuv shu vaqtdan boshlab shu akkaunt (almashish nuqtalari).
    accts: {uuid: {email, account_uuid, organization_uuid, organization_name}}. Mavjud davrlar bilan birlashtiriladi (takror yo'q),
    keyin har davr oxiri keyingisining boshigacha qisqartiriladi. -> yangi davrlar soni."""
    if not isinstance(timeline, list):
        return 0
    if len(timeline) == 2 and all(isinstance(x, str) for x in timeline):
        timeline = [timeline]  # PowerShell bitta yozuvli ichma-ich massivni yoyib yuborishi mumkin
    accts = accts if isinstance(accts, dict) else {}
    now = timezone.now()
    points = []
    for e in timeline[-500:]:
        if not isinstance(e, (list, tuple)) or len(e) < 2:
            continue
        t, uuid = _iso(e[0]), clean(e[1], 64)
        if t is None or not uuid or t > now + timedelta(minutes=5) or t < now - timedelta(days=400):
            continue
        points.append((t, uuid))
    points.sort()
    cache, made = {}, 0
    with transaction.atomic():
        spans = list(AccountSpan.objects.select_for_update().filter(device=device).order_by("start"))
        for i, (t, uuid) in enumerate(points):
            if uuid not in cache:
                a = accts.get(uuid) if isinstance(accts.get(uuid), dict) else {}
                cache[uuid] = account_for(a.get("email", ""), uuid, a.get("organization_uuid", ""), a.get("organization_name", ""))
                mark_seen(cache[uuid], device, "history", ip, at=t)
            acc = cache[uuid]
            if any(abs((s.start - t).total_seconds()) <= 90 and s.account_id == (acc.pk if acc else None) for s in spans):
                continue
            nxt = points[i + 1][0] if i + 1 < len(points) else max(t, device.last_seen_at or t)
            spans.append(AccountSpan.objects.create(device=device, account=acc, start=t, end=nxt, source="agent"))
            made += 1
        # tartib: har davr keyingisi boshlanguncha; bir xil akkauntning ketma-ket davrlari bitta
        spans.sort(key=lambda s: s.start)
        prev = None
        for s in spans:
            if prev is not None and prev.account_id == s.account_id:
                if s.end > prev.end:
                    prev.end = s.end
                    AccountSpan.objects.filter(pk=prev.pk).update(end=prev.end)
                s.delete()
                continue
            if prev is not None and prev.end > s.start:
                prev.end = s.start
                AccountSpan.objects.filter(pk=prev.pk).update(end=prev.end)
            prev = s
    return made


def ingest_plan_samples(device, samples, ip=None):
    """Claude desktop ilovasining limit tarixi (plan-usage-history.json): [{t, acct, org, sd, fh}] — sd = haftalik %, fh = 5 soatlik %.
    Xodim hech narsa qilmasdan haqiqiy foiz keladi (claude.ai «Usage» dagi kabi). Akkaunt — desktop sessiyalari papkasidan (acct)
    yoki shu tashkilotning yagona akkaunti. -> saqlangan namunalar soni."""
    if not isinstance(samples, list):
        return 0
    now, saved, touched = timezone.now(), 0, {}
    for x in samples[-200:]:
        if not isinstance(x, dict):
            continue
        at = _epoch(x.get("t"))
        if at is None or at > now + timedelta(minutes=5) or at < now - timedelta(days=60):
            continue
        sd, fh = _pct(x.get("sd")), _pct(x.get("fh"))
        if sd is None and fh is None:
            continue
        acct, org = clean(x.get("acct"), 64), clean(x.get("org"), 64)
        acc = account_for("", acct, org) if acct else None
        if acc is None and org:
            same = list(ClaudeAccount.objects.filter(organization_uuid=org)[:2])
            acc = same[0] if len(same) == 1 else None
        if acc is None:
            continue
        mark_seen(acc, device, "plan", ip, at=at)
        if LimitSample.objects.filter(account=acc, at__gte=at - timedelta(minutes=2), at__lte=at + timedelta(minutes=2)).exists():
            continue
        LimitSample.objects.create(account=acc, at=at, week_pct=sd, five_pct=fh, week_resets_at=acc.week_resets_at)
        saved += 1
        if not touched.get(acc.pk) or touched[acc.pk][0] < at:
            touched[acc.pk] = (at, sd, fh, acc)
    for at, sd, fh, acc in touched.values():
        if acc.limits_at and acc.limits_at >= at:
            continue  # status satri / qo'lda kiritilgan yangiroq
        upd = {"limits_at": at, "limits_source": "desktop"}
        if sd is not None:
            upd["week_pct"] = sd
        if fh is not None:
            upd["five_pct"] = fh
        ClaudeAccount.objects.filter(pk=acc.pk).update(**upd)
        for k, v in upd.items():
            setattr(acc, k, v)
        calibrate(acc)
    return saved


@transaction.atomic
def merge_account(src, dst):
    """Faqat uuid bilan kelgan (email'i noma'lum — desktop ilova) akkauntni administrator tanlagan yozuvga birlashtirish
    (masalan qo'lda qo'shilgan «claude@stargroup.uz»): sarf, sessiyalar, almashish tarixi, limit tarixi va qurilmalar ko'chadi,
    uuid / tashkilot yozuvga o'tadi. Bir xil qurilma-soat-model qatori ikkalasida bo'lsa — qo'shiladi (ikki marta sanalmaydi)."""
    if src.pk == dst.pk:
        raise Bad("Bir xil akkaunt.")
    if dst.account_uuid and src.account_uuid and dst.account_uuid != src.account_uuid:
        raise Bad("Bu yozuvda boshqa akkaunt id bor — boshqa akkaunt.")
    for u in UsageHour.objects.select_for_update().filter(account=src):
        same = UsageHour.objects.filter(device_id=u.device_id, account=dst, hour=u.hour, model=u.model, source=u.source).first()
        if same:
            for f in (*FIELDS, "requests", "active_seconds"):
                setattr(same, f, getattr(same, f) + getattr(u, f))
            same.cost_usd += u.cost_usd
            same.save()
            u.delete()
        else:
            UsageHour.objects.filter(pk=u.pk).update(account=dst)
    ClaudeSession.objects.filter(account=src).update(account=dst)
    AccountSpan.objects.filter(account=src).update(account=dst)
    for r in AccountSeen.objects.filter(account=src):
        same = AccountSeen.objects.filter(account=dst, device_id=r.device_id, source=r.source, ip=r.ip).first()
        if same:
            AccountSeen.objects.filter(pk=same.pk).update(first_at=min(same.first_at, r.first_at), last_at=max(same.last_at, r.last_at),
                                                          count=same.count + r.count)
            r.delete()
        else:
            AccountSeen.objects.filter(pk=r.pk).update(account=dst)
    LimitSample.objects.filter(account=src).update(account=dst)
    Device.objects.filter(account=src).update(account=dst)
    upd = {}
    for f in ("account_uuid", "organization_uuid", "organization_name", "org_type", "rate_tier"):
        if getattr(src, f) and not getattr(dst, f):
            upd[f] = getattr(src, f)
    if src.limits_at and (not dst.limits_at or src.limits_at > dst.limits_at):
        upd.update({f: getattr(src, f) for f in ("week_pct", "week_resets_at", "five_pct", "five_resets_at", "limits_at", "limits_source")})
    if src.last_used_at and (not dst.last_used_at or src.last_used_at > dst.last_used_at):
        upd["last_used_at"] = src.last_used_at
    src.delete()  # uuid bo'shasin (dst ga yoziladi)
    if upd:
        ClaudeAccount.objects.filter(pk=dst.pk).update(**upd)
    return dst


def mark_seen(acc, device, source, ip=None, at=None):
    """Akkaunt shu qurilmada (shu manbadan, shu IP dan) ko'rindi — birinchi / oxirgi vaqt va soni (egasi 14.12)."""
    if acc is None or device is None:
        return
    at = at or timezone.now()
    ip = ip or None
    flt = {"account": acc, "device": device, "source": source, "ip": ip}
    if AccountSeen.objects.filter(**flt).update(last_at=at, count=F("count") + 1):
        return
    try:
        with transaction.atomic():
            AccountSeen.objects.create(**flt, first_at=at, last_at=at)
    except IntegrityError:
        AccountSeen.objects.filter(**flt).update(last_at=at, count=F("count") + 1)


def seen_payload(acc, limit=20):
    out = []
    for r in AccountSeen.objects.filter(account=acc).select_related("device__owner").order_by("-last_at")[:limit]:
        o = r.device.owner
        out.append({"device": {"id": r.device_id, "hostname": r.device.hostname, "os_user": r.device.os_user, "platform": r.device.platform},
                    "owner": (o.get_full_name() or o.username) if o else None, "source": r.source, "ip": r.ip,
                    "first_at": r.first_at, "last_at": r.last_at, "count": r.count})
    return out
