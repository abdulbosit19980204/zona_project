"""AI sarfi API (/api/aiusage/...). Qurilma — Bearer device token; panel — JWT (administrator)."""
import gzip
from pathlib import Path
import json
import secrets
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.db import transaction
from django.http import HttpResponse
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, parser_classes, permission_classes, renderer_classes
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from zona.auth import AUTHENTICATION
from zona.permissions import IsZonaAdmin

from . import services
from .models import Audit, ClaudeAccount, Device, EnrollCode, UsageHour

MAX_BODY = 256 * 1024
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def panel_api(methods):
    def wrap(fn):
        fn = authentication_classes(AUTHENTICATION)(fn)
        fn = permission_classes([IsZonaAdmin])(fn)
        fn = renderer_classes([JSONRenderer])(fn)
        fn = parser_classes([JSONParser])(fn)
        return api_view(methods)(fn)
    return wrap


def device_api(methods):
    def wrap(fn):
        fn = authentication_classes([])(fn)
        fn = permission_classes([AllowAny])(fn)
        fn = renderer_classes([JSONRenderer])(fn)
        fn = parser_classes([])(fn)  # tana o'zimiz o'qiymiz (hajm cheklovi, gzip)
        return api_view(methods)(fn)
    return wrap


def bad(text, code=400):
    return Response({"detail": text}, status=code)


def ip_of(request):
    return (request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or "").split(",")[0].strip() or None


def body_json(request):
    raw = request.body
    if len(raw) > MAX_BODY:
        raise services.Bad("So'rov juda katta.")
    if request.META.get("HTTP_CONTENT_ENCODING") == "gzip":
        raw = gzip.decompress(raw)[:MAX_BODY * 8]
    try:
        return json.loads(raw or b"{}")
    except ValueError as e:
        raise services.Bad("JSON noto'g'ri.") from e


RATE = 30  # qurilma: daqiqasiga so'rov


class Limited(Exception):
    pass


def device_of(request):
    auth = request.META.get("HTTP_AUTHORIZATION", "")
    if not auth.startswith("Bearer "):
        return None
    h = services.secret_hash(auth[7:].strip())
    key = f"aiusage:rate:{h[:24]}:{int(timezone.now().timestamp() // 60)}"
    if cache.get_or_set(key, 0, 90) >= RATE:
        raise Limited()
    try:
        cache.incr(key)
    except ValueError:
        pass
    d = Device.objects.filter(token_hash=h, status=Device.ACTIVE).first()
    if d:
        Device.objects.filter(pk=d.pk).update(last_ip=ip_of(request))
    return d


def limited():
    return Response({"detail": "Juda ko'p so'rov — bir daqiqadan keyin qayta urining."}, status=429, headers={"Retry-After": "60"})


AGENT_DIR = Path(__file__).resolve().parent / "agent"
BOM = chr(0xFEFF)
SCRIPTS = {"install.ps1": "text/plain", "agent.ps1": "text/plain", "install.sh": "text/x-shellscript", "agent.js": "text/javascript"}


def script(request, name):
    """O'rnatuvchi va agent skriptlari (sir yo'q). Manzil — so'rov kelgan domen (ikkala domen ham ishlaydi)."""
    if name not in SCRIPTS:
        return HttpResponse(status=404)
    text = (AGENT_DIR / name).read_text("utf-8-sig").replace("__BASE__", request.build_absolute_uri("/").rstrip("/"))
    if name == "agent.ps1":  # faylga yoziladi: Windows PowerShell 5.1 uni UTF-8 deb o'qishi uchun BOM (install.ps1 — matn, BOMsiz)
        text = BOM + text
    r = HttpResponse(text.encode("utf-8"), content_type=f"{SCRIPTS[name]}; charset=utf-8")
    r["Cache-Control"] = "no-store"
    return r


# ------------------------------------------------------------------ qurilma
@device_api(["POST"])
def enroll(request):
    try:
        d = body_json(request)
    except services.Bad as e:
        return bad(str(e))
    code = services.clean(d.get("code"), 20).upper().replace("-", "")
    with transaction.atomic():
        ec = EnrollCode.objects.select_for_update().filter(code_hash=services.secret_hash(code), used_at__isnull=True,
                                                           expires_at__gt=timezone.now()).first()
        if not ec:
            return bad("Kod noto'g'ri, ishlatilgan yoki muddati o'tgan.", 403)
        serial = services.clean(d.get("serial"), 120)
        inv = ec.inv_item
        if inv is None and serial and len(serial) >= 5:
            from inventory.models import Item
            inv = Item.objects.filter(serial__iexact=serial, is_deleted=False).first()
        token = services.new_token()
        dev = Device.objects.create(hostname=services.clean(d.get("hostname"), 200), os_user=services.clean(d.get("os_user"), 120),
                                    os=services.clean(d.get("os"), 120), platform=services.clean(d.get("platform"), 8).lower(),
                                    machine_guid=services.clean(d.get("machine_guid"), 80), serial=serial,
                                    model_name=services.clean(d.get("model"), 200), person=ec.person, inv_item=inv,
                                    token_hash=services.secret_hash(token), status=Device.ACTIVE,
                                    agent_version=services.clean(d.get("agent_version"), 40), last_seen_at=timezone.now(), last_ip=ip_of(request))
        ec.used_at, ec.device = timezone.now(), dev
        ec.save(update_fields=["used_at", "device"])
        Audit.objects.create(action="enroll", target=f"{dev.hostname}/{dev.os_user}", data={"device": str(dev.uuid), "inv": inv.pk if inv else None})
    return Response({"device": str(dev.uuid), "token": token, "inv_item": inv.inv_number if inv else None}, status=201)


@device_api(["POST"])
def heartbeat(request):
    try:
        dev = device_of(request)
    except Limited:
        return limited()
    if not dev:
        return bad("Qurilma tokeni noto'g'ri yoki bekor qilingan.", 401)
    try:
        d = body_json(request)
    except services.Bad as e:
        return bad(str(e))
    upd = {"last_seen_at": timezone.now(), "agent_version": services.clean(d.get("agent_version"), 40) or dev.agent_version}
    if "otel" in d:
        upd["otel_enabled"] = bool(d.get("otel"))
    Device.objects.filter(pk=dev.pk).update(**upd)
    return Response({"ok": True, "interval_minutes": 15})


@device_api(["POST"])
def ingest(request):
    try:
        dev = device_of(request)
    except Limited:
        return limited()
    if not dev:
        return bad("Qurilma tokeni noto'g'ri yoki bekor qilingan.", 401)
    try:
        d = body_json(request)
        return Response(services.ingest_log(dev, d.get("rows"), backfill=bool(d.get("backfill"))))
    except services.Bad as e:
        return bad(str(e))


@device_api(["POST"])
def otlp_metrics(request):
    try:
        dev = device_of(request)
    except Limited:
        return limited()
    if not dev:
        return bad("Qurilma tokeni noto'g'ri yoki bekor qilingan.", 401)
    if "protobuf" in (request.content_type or ""):
        return bad("OTEL_EXPORTER_OTLP_PROTOCOL=http/json qo'ying.", 415)
    try:
        res = services.ingest_otlp(dev, body_json(request))
    except services.Bad as e:
        return bad(str(e))
    return Response({"partialSuccess": {}} | {"_": res})


# ------------------------------------------------------------------ panel
def name_of(p):
    return {"id": p.pk, "full_name": p.full_name, "position": p.position, "department": p.department, "status": p.status} if p else None


def device_payload(d):
    return {"id": d.pk, "uuid": str(d.uuid), "hostname": d.hostname, "os_user": d.os_user, "os": d.os, "platform": d.platform, "serial": d.serial,
            "model": d.model_name, "person": name_of(d.person), "inv_item": {"id": d.inv_item_id, "inv_number": d.inv_item.inv_number,
            "model": d.inv_item.model} if d.inv_item_id else None, "status": d.status, "agent_version": d.agent_version, "otel": d.otel_enabled,
            "last_seen_at": d.last_seen_at, "last_ip": d.last_ip, "created_at": d.created_at, "note": d.note}


def account_payload(a):
    return {"id": a.pk, "email": a.email, "account_uuid": a.account_uuid, "organization_name": a.organization_name, "plan": a.plan,
            "monthly_cost_usd": a.monthly_cost_usd, "billing": a.billing, "renew_on": a.renew_on, "person": name_of(a.person),
            "weekly_new_token_limit": a.weekly_new_token_limit, "is_active": a.is_active, "note": a.note, "last_used_at": a.last_used_at}


@panel_api(["GET", "POST"])
def enroll_codes(request):
    if request.method == "GET":
        rows = EnrollCode.objects.select_related("person", "device").order_by("-id")[:50]
        return Response([{"id": c.id, "person": name_of(c.person), "platform": c.platform, "expires_at": c.expires_at, "used_at": c.used_at,
                          "device": c.device_id} for c in rows])
    from prbc.models import Person
    d = request.data
    person = Person.objects.filter(pk=d.get("person"), status__in=["active", "leaving"]).first() if d.get("person") else None
    inv = None
    if d.get("inv_item"):
        from inventory.models import Item
        inv = Item.objects.filter(pk=d.get("inv_item")).first()
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    ec = EnrollCode.objects.create(code_hash=services.secret_hash(code), person=person, inv_item=inv, platform=services.clean(d.get("platform"), 8),
                                   expires_at=timezone.now() + timedelta(hours=24), created_by=request.user)
    Audit.objects.create(user=request.user, action="enroll_code", target=person.full_name if person else "", data={"code": ec.pk})
    return Response({"id": ec.pk, "code": f"{code[:4]}-{code[4:]}", "expires_at": ec.expires_at}, status=201)


@panel_api(["GET"])
def devices(request):
    return Response([device_payload(d) for d in Device.objects.select_related("person", "inv_item")])


@panel_api(["PATCH", "DELETE"])
def device_detail(request, pk):
    d = Device.objects.filter(pk=pk).first()
    if not d:
        return bad("Topilmadi.", 404)
    if request.method == "DELETE":  # bekor qilish: token ishlamay qoladi, sarf tarixi saqlanadi
        d.status, d.token_hash = Device.REVOKED, ""
        d.save(update_fields=["status", "token_hash"])
        Audit.objects.create(user=request.user, action="revoke", target=d.hostname, data={"device": d.pk})
        return Response(device_payload(d))
    from prbc.models import Person
    from inventory.models import Item
    if "person" in request.data:
        d.person = Person.objects.filter(pk=request.data.get("person")).first()
    if "inv_item" in request.data:
        d.inv_item = Item.objects.filter(pk=request.data.get("inv_item")).first()
    if "note" in request.data:
        d.note = str(request.data.get("note") or "")[:300]
    d.save()
    Audit.objects.create(user=request.user, action="device_edit", target=d.hostname, data={"person": d.person_id, "inv": d.inv_item_id})
    return Response(device_payload(d))


@panel_api(["GET"])
def accounts(request):
    return Response([account_payload(a) for a in ClaudeAccount.objects.select_related("person")])


@panel_api(["PATCH"])
def account_detail(request, pk):
    a = ClaudeAccount.objects.filter(pk=pk).first()
    if not a:
        return bad("Topilmadi.", 404)
    d = request.data
    if "plan" in d and d["plan"] in dict(ClaudeAccount.PLANS) | {"": ""}:
        a.plan = d["plan"]
    for f in ("monthly_cost_usd", "weekly_new_token_limit"):
        if f in d:
            setattr(a, f, d[f] or None)
    for f in ("note", "billing"):
        if f in d:
            setattr(a, f, str(d[f] or "")[:300])
    if "renew_on" in d:
        a.renew_on = d["renew_on"] or None
    if "is_active" in d:
        a.is_active = bool(d["is_active"])
    if "person" in d:
        from prbc.models import Person
        a.person = Person.objects.filter(pk=d.get("person")).first()
    a.save()
    Audit.objects.create(user=request.user, action="account_edit", target=a.email, data={"person": a.person_id, "plan": a.plan})
    return Response(account_payload(a))


def effective(qs):
    """OTel bor soatda faqat OTel, yo'q soatda log (ikki marta sanalmaydi)."""
    rows = list(qs.values("device_id", "account_id", "hour", "model", "source", *services.FIELDS, "requests", "cost_usd", "active_seconds"))
    otel = {(r["device_id"], r["hour"]) for r in rows if r["source"] == UsageHour.OTEL}
    return [r for r in rows if r["source"] == UsageHour.OTEL or (r["device_id"], r["hour"]) not in otel]


def totals(rows):
    t = {f: 0 for f in services.FIELDS} | {"requests": 0, "cost_usd": Decimal(0), "active_seconds": 0}
    for r in rows:
        for k in t:
            t[k] += r[k] or 0
    t["new_tokens"] = t["input"] + t["output"] + t["cache_write"]
    t["all_tokens"] = t["new_tokens"] + t["cache_read"]
    t["cost_usd"] = float(t["cost_usd"])
    return t


@panel_api(["GET"])
def summary(request):
    days = {"day": 1, "week": 7, "month": 30}.get(request.query_params.get("period"), 7)
    since = timezone.now() - timedelta(days=days)
    rows = effective(UsageHour.objects.filter(hour__gte=since))
    group = request.query_params.get("group") or "device"
    keyf = {"device": "device_id", "account": "account_id", "model": "model"}.get(group, "device_id")
    by = defaultdict(list)
    for r in rows:
        by[r[keyf]].append(r)
    return Response({"period_days": days, "total": totals(rows), "groups": [{"key": k, **totals(v)} for k, v in by.items()]})


@panel_api(["GET"])
def timeseries(request):
    p = request.query_params
    days = min(max(int(p.get("days") or 30), 1), 180)
    qs = UsageHour.objects.filter(hour__gte=timezone.now() - timedelta(days=days))
    for f in ("device", "account"):
        if p.get(f):
            qs = qs.filter(**{f"{f}_id": p[f]})
    step = "hour" if p.get("step") == "hour" else "day"
    by = defaultdict(list)
    for r in effective(qs):
        t = timezone.localtime(r["hour"])
        k = t.strftime("%Y-%m-%dT%H:00") if step == "hour" else t.strftime("%Y-%m-%d")
        by[(k, r["model"])].append(r)
    return Response({"step": step, "points": [{"t": k, "model": m, **totals(v)} for (k, m), v in sorted(by.items())]})


# ------------------------------------------------------------------ panel: xodim tanlash, haftalik limit
DEFAULT_WEEKLY = {"pro": 23.6, "team_standard": 25.1, "max": 94.6, "team_premium": 107, "ultra": 203}  # mln yangi token / hafta, taxminiy


@panel_api(["GET"])
def people(request):
    """Qurilmani ulashda xodim tanlash (PRBC xodimi, ishlayotganlar) va undagi inventar kompyuterlar."""
    from prbc.models import Person
    q = (request.query_params.get("q") or "").strip()
    qs = Person.objects.filter(status__in=["active", "leaving"])
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(department__icontains=q) | Q(position__icontains=q))
    rows = list(qs.order_by("full_name")[:30])
    items = defaultdict(list)
    emp = [p.inv_employee_id for p in rows if p.inv_employee_id]
    if emp:
        from inventory.models import Item
        for it in Item.objects.filter(employee_id__in=emp, is_deleted=False).select_related("device_type"):
            items[it.employee_id].append({"id": it.pk, "inv_number": it.inv_number, "model": f"{it.brand} {it.model}".strip(), "type": it.device_type.name, "serial": it.serial})
    return Response([{**name_of(p), "items": items.get(p.inv_employee_id, [])} for p in rows])


@panel_api(["GET"])
def limits(request):
    """Har akkaunt: shu 7 kunlik yangi token, taxminiy limit va foiz, tavsiya."""
    since = timezone.now() - timedelta(days=7)
    rows = effective(UsageHour.objects.filter(hour__gte=since))
    by = defaultdict(list)
    for r in rows:
        by[r["account_id"]].append(r)
    out = []
    month_ago = timezone.now() - timedelta(days=30)
    for a in ClaudeAccount.objects.select_related("person"):
        t = totals(by.get(a.pk, []))
        lim = a.weekly_new_token_limit or (int(DEFAULT_WEEKLY[a.plan] * 1e6) if a.plan in DEFAULT_WEEKLY else None)
        pct = round(t["new_tokens"] / lim * 100, 1) if lim else None
        tip = ("30 kun ishlatilmagan — o'rinni bo'shatish" if not a.last_used_at or a.last_used_at < month_ago
               else "Limitga yaqin — tarifni oshirish" if pct is not None and pct >= 85
               else "Tarif yetadi" if pct is not None and pct < 40 else "")
        out.append({**account_payload(a), "week": t, "limit": lim, "pct": pct, "tip": tip})
    return Response(out)
