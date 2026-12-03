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
from zona.permissions import IsAuthenticatedUser, IsZonaAdmin

from . import services
from .models import Audit, ClaudeAccount, Device, EnrollCode, UsageHour

MAX_BODY = 256 * 1024
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def panel_api(methods, perm=IsZonaAdmin):
    def wrap(fn):
        fn = authentication_classes(AUTHENTICATION)(fn)
        fn = permission_classes([perm])(fn)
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
        token = services.new_token()
        dev = Device.objects.create(hostname=services.clean(d.get("hostname"), 200), os_user=services.clean(d.get("os_user"), 120),
                                    os=services.clean(d.get("os"), 120), platform=services.clean(d.get("platform"), 8).lower(),
                                    machine_guid=services.clean(d.get("machine_guid"), 80), serial=serial,
                                    model_name=services.clean(d.get("model"), 200), person=ec.person, owner=ec.owner,
                                    token_hash=services.secret_hash(token), status=Device.ACTIVE,
                                    agent_version=services.clean(d.get("agent_version"), 40), last_seen_at=timezone.now(), last_ip=ip_of(request))
        ec.used_at, ec.device = timezone.now(), dev
        ec.save(update_fields=["used_at", "device"])
        Audit.objects.create(action="enroll", target=f"{dev.hostname}/{dev.os_user}", data={"device": str(dev.uuid), "owner": ec.owner_id})
    return Response({"device": str(dev.uuid), "token": token}, status=201)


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
    a = d.get("account") if isinstance(d.get("account"), dict) else {}
    if a.get("email") or a.get("account_uuid"):
        services.set_account(dev, services.account_for(a.get("email", ""), a.get("account_uuid", ""), a.get("organization_uuid", ""),
                                                       a.get("organization_name", "")))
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


def user_of(u):
    if not u:
        return None
    p = getattr(u, "zona_profile", None)
    return {"id": u.pk, "full_name": u.get_full_name() or u.username, "email": u.email, "telegram": p.telegram if p else "",
            "role": p.role if p else "", "is_active": u.is_active}


def device_payload(d, admin=True):
    out = {"id": d.pk, "uuid": str(d.uuid), "hostname": d.hostname, "os_user": d.os_user, "os": d.os, "platform": d.platform,
           "model": d.model_name, "owner": user_of(d.owner), "account": {"id": d.account_id, "email": d.account.email,
           "organization_name": d.account.organization_name} if d.account_id else None, "account_seen_at": d.account_seen_at,
           "status": d.status, "agent_version": d.agent_version, "otel": d.otel_enabled, "last_seen_at": d.last_seen_at, "created_at": d.created_at}
    if admin:
        out |= {"serial": d.serial, "last_ip": d.last_ip, "note": d.note}
    return out


DEVICE_QS = ("owner__zona_profile", "account")


def account_payload(a):
    return {"id": a.pk, "email": a.email, "account_uuid": a.account_uuid, "organization_name": a.organization_name, "plan": a.plan,
            "monthly_cost_usd": a.monthly_cost_usd, "billing": a.billing, "renew_on": a.renew_on, "person": name_of(a.person),
            "weekly_new_token_limit": a.weekly_new_token_limit, "is_active": a.is_active, "note": a.note, "last_used_at": a.last_used_at}


@panel_api(["GET", "POST"])
def enroll_codes(request):
    if request.method == "GET":
        rows = EnrollCode.objects.select_related("owner__zona_profile", "device").order_by("-id")[:50]
        return Response([{"id": c.id, "owner": user_of(c.owner), "platform": c.platform, "expires_at": c.expires_at, "used_at": c.used_at,
                          "device": c.device_id} for c in rows])
    from django.contrib.auth import get_user_model
    d = request.data
    owner = get_user_model().objects.filter(pk=d.get("owner"), is_active=True).first() if d.get("owner") else None
    return new_code(request, owner, d.get("platform"))


def new_code(request, owner, platform):
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    ec = EnrollCode.objects.create(code_hash=services.secret_hash(code), owner=owner, platform=services.clean(platform, 8),
                                   expires_at=timezone.now() + timedelta(hours=24), created_by=request.user)
    Audit.objects.create(user=request.user, action="enroll_code", target=owner.username if owner else "", data={"code": ec.pk})
    return Response({"id": ec.pk, "code": f"{code[:4]}-{code[4:]}", "expires_at": ec.expires_at}, status=201)


@panel_api(["GET"])
def devices(request):
    return Response([device_payload(d) for d in Device.objects.select_related(*DEVICE_QS)])


@panel_api(["PATCH", "DELETE"])
def device_detail(request, pk):
    d = Device.objects.select_related(*DEVICE_QS).filter(pk=pk).first()
    if not d:
        return bad("Topilmadi.", 404)
    if request.method == "DELETE":
        return revoke(request, d)
    from django.contrib.auth import get_user_model
    if "owner" in request.data:
        d.owner = get_user_model().objects.filter(pk=request.data.get("owner")).first() if request.data.get("owner") else None
    if "note" in request.data:
        d.note = str(request.data.get("note") or "")[:300]
    d.save()
    Audit.objects.create(user=request.user, action="device_edit", target=d.hostname, data={"owner": d.owner_id})
    return Response(device_payload(d))


def revoke(request, d, admin=True):
    """Bekor qilish: token ishlamay qoladi, sarf tarixi saqlanadi."""
    d.status, d.token_hash = Device.REVOKED, ""
    d.save(update_fields=["status", "token_hash"])
    Audit.objects.create(user=request.user, action="revoke", target=d.hostname, data={"device": d.pk})
    return Response(device_payload(d, admin))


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
    return _summary(request, UsageHour.objects.all())


def _summary(request, base):
    days = {"day": 1, "week": 7, "month": 30}.get(request.query_params.get("period"), 7)
    since = timezone.now() - timedelta(days=days)
    rows = effective(base.filter(hour__gte=since))
    group = request.query_params.get("group") or "device"
    keyf = {"device": "device_id", "account": "account_id", "model": "model"}.get(group, "device_id")
    by = defaultdict(list)
    for r in rows:
        by[r[keyf]].append(r)
    return Response({"period_days": days, "total": totals(rows), "groups": [{"key": k, **totals(v)} for k, v in by.items()]})


@panel_api(["GET"])
def timeseries(request):
    return _timeseries(request, UsageHour.objects.all())


def _timeseries(request, base):
    p = request.query_params
    try:
        days = min(max(int(p.get("days") or 30), 1), 180)
    except ValueError:
        days = 30
    qs = base.filter(hour__gte=timezone.now() - timedelta(days=days))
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
def users(request):
    """Qurilmani ulashda egasini tanlash: saytdagi foydalanuvchilar (ro'yxatdan o'tgan xodimlar ham)."""
    from django.contrib.auth import get_user_model
    q = (request.query_params.get("q") or "").strip()
    qs = get_user_model().objects.filter(is_active=True).select_related("zona_profile")
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q) | Q(username__icontains=q)
                       | Q(zona_profile__telegram__icontains=q))
    return Response([user_of(u) for u in qs.order_by("first_name", "last_name", "username")[:30]])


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


# ------------------------------------------------------------------ xodim: faqat o'z qurilmalari
def mine(request):
    return Device.objects.filter(owner=request.user)


@panel_api(["GET"], IsAuthenticatedUser)
def me_devices(request):
    return Response([device_payload(d, admin=False) for d in mine(request).select_related(*DEVICE_QS)])


@panel_api(["DELETE"], IsAuthenticatedUser)
def me_device_detail(request, pk):
    d = mine(request).select_related(*DEVICE_QS).filter(pk=pk).first()
    if not d:
        return bad("Topilmadi.", 404)
    return revoke(request, d, admin=False)


@panel_api(["POST"], IsAuthenticatedUser)
def me_enroll_code(request):
    return new_code(request, request.user, request.data.get("platform"))


def _mine_usage(request):
    qs = UsageHour.objects.filter(device__owner=request.user)
    dev = request.query_params.get("device")
    return qs.filter(device_id=dev) if dev and dev.isdigit() else qs


@panel_api(["GET"], IsAuthenticatedUser)
def me_timeseries(request):
    return _timeseries(request, _mine_usage(request))


@panel_api(["GET"], IsAuthenticatedUser)
def me_summary(request):
    return _summary(request, _mine_usage(request))


@panel_api(["GET"], IsAuthenticatedUser)
def me_accounts(request):
    """O'z qurilmalarida ishlatilgan Claude akkauntlari: 7 kunlik sarf (tarif va narx — faqat administratorda)."""
    since = timezone.now() - timedelta(days=7)
    rows = effective(UsageHour.objects.filter(device__owner=request.user, hour__gte=since))
    by = defaultdict(list)
    for r in rows:
        by[r["account_id"]].append(r)
    ids = set(UsageHour.objects.filter(device__owner=request.user).values_list("account_id", flat=True).distinct())
    ids |= set(mine(request).exclude(account=None).values_list("account_id", flat=True))
    return Response([{"id": a.pk, "email": a.email, "organization_name": a.organization_name, "last_used_at": a.last_used_at,
                      "week": totals(by.get(a.pk, []))} for a in ClaudeAccount.objects.filter(pk__in=ids - {None})])


# ------------------------------------------------------------------ xodimning o'zi ro'yxatdan o'tishi
TG_RE = __import__("re").compile(r"^[A-Za-z][A-Za-z0-9_]{4,31}$")


def corp_domains():
    import os
    return [x.strip().lower().lstrip("@") for x in os.environ.get("ZONA_CORP_EMAIL_DOMAINS", "stargroup.uz").split(",") if x.strip()]


@api_view(["GET", "POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@renderer_classes([JSONRenderer])
@parser_classes([JSONParser])
def register(request):
    """Xodim o'zi: ism, korporativ email, Telegram, parol → «faqat AI sarfi» roli (boshqa modullar yopiq, administrator ochadi)."""
    if request.method == "GET":
        return Response({"domains": corp_domains()})
    from django.contrib.auth import get_user_model
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email
    from zona.auth import issue_tokens
    from zona.models import Profile
    from zona.serializers import user_payload
    key = f"aiusage:register:{ip_of(request)}"
    if cache.get_or_set(key, 0, 3600) >= 5:
        return Response({"detail": "Juda ko'p urinish — bir soatdan keyin qayta urining."}, status=429)
    cache.incr(key)
    d = request.data if isinstance(request.data, dict) else {}
    first, last = services.clean(d.get("first_name"), 60), services.clean(d.get("last_name"), 60)
    email = services.clean(d.get("email"), 150).lower()
    tg = services.clean(d.get("telegram"), 40).lstrip("@")
    password = str(d.get("password") or "")
    errors = {}
    if len(first) < 2:
        errors["first_name"] = "Ismingizni yozing."
    if len(last) < 2:
        errors["last_name"] = "Familiyangizni yozing."
    try:
        validate_email(email)
        if email.rsplit("@", 1)[1] not in corp_domains():
            errors["email"] = "Faqat korporativ pochta: " + ", ".join("@" + x for x in corp_domains())
    except ValidationError:
        errors["email"] = "Email noto'g'ri."
    if not TG_RE.match(tg):
        errors["telegram"] = "Telegram username: @ bilan boshlanadigan 5–32 belgi (harf, raqam, _)."
    User = get_user_model()
    if "email" not in errors and (User.objects.filter(username__iexact=email).exists() or User.objects.filter(email__iexact=email).exists()):
        errors["email"] = "Bu email bilan ro'yxatdan o'tilgan. Kirish sahifasidan kiring."
    if "telegram" not in errors and Profile.objects.filter(telegram__iexact=tg).exists():
        errors["telegram"] = "Bu Telegram bilan ro'yxatdan o'tilgan."
    try:
        validate_password(password, User(username=email, email=email, first_name=first, last_name=last))
    except ValidationError as e:
        errors["password"] = " ".join(e.messages)
    if errors:
        return Response(errors, status=400)
    with transaction.atomic():
        u = User.objects.create_user(username=email, email=email, password=password, first_name=first, last_name=last)
        Profile.objects.update_or_create(user=u, defaults={"role": Profile.AIUSAGE, "telegram": tg})
        Audit.objects.create(user=u, action="register", target=email, data={"telegram": tg})
    u.last_login = timezone.now()
    u.save(update_fields=["last_login"])
    return Response({**issue_tokens(u), "user": user_payload(u)}, status=201)
