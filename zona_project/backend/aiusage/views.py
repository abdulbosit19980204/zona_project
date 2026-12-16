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
from django.contrib.auth import get_user_model
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, parser_classes, permission_classes, renderer_classes
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from zona.auth import AUTHENTICATION
from zona.permissions import IsAuthenticatedUser, IsZonaAdmin

from . import services
from .models import AiConfig, Audit, ClaudeAccount, PlanPrice, ClaudeSession, Device, EnrollCode, UsageHour, UsageSlice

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
AGENT_VERSION = "1.5.0"  # agent bundan eski bo'lsa o'zini yangilaydi (xodim ishtirokisiz)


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
        info = {"hostname": services.clean(d.get("hostname"), 200), "os_user": services.clean(d.get("os_user"), 120),
                "os": services.clean(d.get("os"), 120), "platform": services.clean(d.get("platform"), 8).lower(),
                "machine_guid": services.clean(d.get("machine_guid"), 80), "serial": services.clean(d.get("serial"), 120),
                "model_name": services.clean(d.get("model"), 200), "agent_version": services.clean(d.get("agent_version"), 40)}
        token = services.new_token()
        group = list(services.same_machine(info["machine_guid"], info["serial"], info["hostname"]).select_for_update())
        existed = bool(group)
        if existed:  # bitta kompyuter = bitta yozuv: qayta o'rnatishda yangi qurilma qo'shilmaydi
            dev = max(group, key=lambda x: (x.status == Device.ACTIVE, x.last_seen_at or x.created_at, x.pk))
            services.merge_into(dev, group)
            dev.refresh_from_db()
        else:
            dev = Device(person=ec.person)
        for k, v in info.items():
            setattr(dev, k, v)
        dev.token_hash, dev.status, dev.last_seen_at, dev.last_ip = services.secret_hash(token), Device.ACTIVE, timezone.now(), ip_of(request)
        conflict, msg = False, ""
        if ec.owner_id and dev.owner_id and dev.owner_id != ec.owner_id:
            dev.pending_owner_id, conflict = ec.owner_id, True
            msg = (f"Bu kompyuter {dev.owner.get_full_name() or dev.owner.username} nomida ro'yxatda. Egasi darhol almashmaydi: saytda "
                   "«Egasini o'zimga o'tkazish» taklifi chiqdi (yoki administrator tasdiqlaydi).")
        elif ec.owner_id:
            dev.owner_id, dev.pending_owner_id = ec.owner_id, None
        if existed and not conflict:
            msg = "Bu kompyuter allaqachon ro'yxatda - yangi qurilma qo'shilmadi, mavjud yozuv yangilandi."
        dev.save()
        ec.used_at, ec.device = timezone.now(), dev
        ec.save(update_fields=["used_at", "device"])
        Audit.objects.create(action="enroll", target=f"{dev.hostname}/{dev.os_user}",
                             data={"device": str(dev.uuid), "owner": ec.owner_id, "existing": existed, "conflict": conflict})
    return Response({"device": str(dev.uuid), "token": token, "existing": existed, "owner_conflict": conflict, "message": msg}, status=201)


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
    if isinstance(d.get("diag"), dict):
        upd["diag"], upd["diag_at"] = services.clean_diag(d["diag"]), timezone.now()
    Device.objects.filter(pk=dev.pk).update(**upd)
    a = d.get("account") if isinstance(d.get("account"), dict) else {}
    out = {"ok": True, "interval_minutes": 5, "agent": AGENT_VERSION}
    if d.get("timeline"):  # 1.4.0+: qurilmadagi akkaunt almashish tarixi (o'rnatilgandan beri)
        dev.refresh_from_db(fields=["last_seen_at"])
        out["timeline"] = services.ingest_timeline(dev, d.get("timeline"), d.get("accts"), ip=ip_of(request))
    da = d.get("desktop_account") if isinstance(d.get("desktop_account"), dict) else {}
    if da.get("account_uuid") and isinstance(upd.get("diag"), dict):
        # desktop ilovada kirilgan akkaunt (Claude Code'dagidan farq qilishi mumkin) — qurilma qatorida «Desktop: …»
        dacc = services.account_for("", da.get("account_uuid", ""), da.get("organization_uuid", ""))
        services.mark_seen(dacc, dev, "desktop", ip_of(request))
        if dacc:
            Device.objects.filter(pk=dev.pk).update(diag={**upd["diag"], "desktop_account": dacc.email})
    if not (a.get("email") or a.get("account_uuid")) and da.get("account_uuid"):
        a = da  # 1.4.1: Claude Code'ga kirilmagan, faqat desktop ilova — qurilma akkaunti desktop'dagi akkaunt (faqat uuid)
    if a.get("email") or a.get("account_uuid"):
        acc = services.account_for(a.get("email", ""), a.get("account_uuid", ""), a.get("organization_uuid", ""), a.get("organization_name", ""))
        services.set_account(dev, acc)
        services.track_span(dev, acc)
        services.mark_seen(acc, dev, "cli" if a is not da else "desktop", ip_of(request))
        services.set_limits(dev, acc, d.get("limits"))
        services.set_plan_info(acc, d.get("plan_info"))
    if d.get("plan_samples"):  # 1.4.0+: Claude desktop ilovasining haqiqiy limit foizlari (xodim ishtirokisiz)
        out["plan_samples"] = services.ingest_plan_samples(dev, d.get("plan_samples"), ip=ip_of(request))
    services.set_usage_cache(None, d.get("usage_cache"))
    return Response(out)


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
        bf = bool(d.get("backfill"))
        rows_only = d.get("rows") or not (d.get("slices") or d.get("sessions"))
        res = services.ingest_log(dev, d.get("rows") or [], backfill=bf, complete=bool(d.get("complete")), ip=ip_of(request)) if rows_only else {"saved": 0, "skipped": 0}
        if d.get("sessions"):
            res["sessions"] = services.ingest_sessions(dev, d.get("sessions"))
        if d.get("slices"):
            res["slices"] = services.ingest_slices(dev, d.get("slices"), backfill=bf)
        return Response(res)
    except services.Bad as e:
        return bad(str(e))


@device_api(["POST"])
def inventory_push(request):
    """Agent: Claude muhiti — faqat o'zgargan bo'limlar va barcha bo'lim xeshlari."""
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
    return Response(services.ingest_inventory(dev, d.get("sections"), d.get("hashes")))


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
           "model": d.model_name, "owner": user_of(d.owner), "pending_owner": user_of(d.pending_owner), "account": {"id": d.account_id, "email": d.account.email,
           "organization_name": d.account.organization_name} if d.account_id else None, "account_seen_at": d.account_seen_at,
           "status": d.status, "agent_version": d.agent_version, "otel": d.otel_enabled, "diag": d.diag or None, "diag_at": d.diag_at, "last_seen_at": d.last_seen_at, "created_at": d.created_at}
    if admin:
        out |= {"serial": d.serial, "last_ip": d.last_ip, "note": d.note}
    return out


DEVICE_QS = ("owner__zona_profile", "pending_owner__zona_profile", "account")


def limits_of(a):
    """Haftalik limit — faqat shu akkauntning haqiqiy foizi (status satri yoki claude.ai dan qo'lda) va undan kalibrovka."""
    w = services.live_week(a)
    now = timezone.now()
    five = a.five_pct if a.five_resets_at and a.five_resets_at > now and a.limits_source in ("status", "cache") else None
    return w | {"five_pct": five, "five_resets_at": a.five_resets_at if five is not None else None}


def used_by(a):
    """Akkauntni oxirgi 30 kunda haqiqatan ishlatganlar: qurilma egalari (sarf bo'yicha)."""
    since = timezone.now() - timedelta(days=30)
    rows = (UsageHour.objects.filter(account=a, hour__gte=since).exclude(device__owner=None)
            .values("device__owner").annotate(usd=Sum("cost_usd")).order_by("-usd")[:10])
    users = {u.pk: u for u in get_user_model().objects.filter(pk__in=[r["device__owner"] for r in rows]).select_related("zona_profile")}
    return [{**user_of(users[r["device__owner"]]), "cost_usd": round(float(r["usd"] or 0), 2)} for r in rows if r["device__owner"] in users]


def account_payload(a):
    net, gross = services.sub_cost(a)
    return {"sub_net": net, "sub_gross": gross, "holder": user_of(a.holder), "backups": [user_of(u) for u in a.backups.all()], "used_by": used_by(a), "stage": a.stage, "manual": a.manual, "org_type": a.org_type, "rate_tier": a.rate_tier, "usage_breakdown": a.usage_breakdown, "id": a.pk, "email": a.email, "account_uuid": a.account_uuid, "organization_name": a.organization_name, "plan": a.plan, "limits": limits_of(a),
            "monthly_cost_usd": a.monthly_cost_usd, "billing": a.billing, "renew_on": a.renew_on, "person": name_of(a.person),
            "weekly_new_token_limit": a.weekly_new_token_limit, "is_active": a.is_active, "note": a.note, "last_used_at": a.last_used_at,
            "seen": services.seen_payload(a)}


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


def with_usage(devs):
    """Har qurilma: 24 soat / 7 / 30 kunlik sarf va 14 kunlik kunlik yangi token (jadvaldagi mini grafik)."""
    devs = list(devs)
    now = timezone.now()
    rows = effective(UsageHour.objects.filter(device__in=devs, hour__gte=now - timedelta(days=30)))
    agg = defaultdict(lambda: {"d1": [], "d7": [], "d30": []})
    spark = defaultdict(lambda: [0] * 14)
    last = {}
    today = timezone.localdate()
    for r in rows:
        age = now - r["hour"]
        a = agg[r["device_id"]]
        a["d30"].append(r)
        if age <= timedelta(days=7):
            a["d7"].append(r)
        if age <= timedelta(days=1):
            a["d1"].append(r)
        k = (today - timezone.localtime(r["hour"]).date()).days
        if 0 <= k < 14:
            spark[r["device_id"]][13 - k] += r["input"] + r["output"] + r["cache_write"]
        if r["device_id"] not in last or r["hour"] > last[r["device_id"]]:
            last[r["device_id"]] = r["hour"]
    pick = ("new_tokens", "cache_read", "requests", "cost_usd")
    out = []
    for d in devs:
        u = {k: {f: v[f] for f in pick} for k, v in ((k, totals(x)) for k, x in agg[d.pk].items())} if d.pk in agg else None
        out.append((d, {"usage": u, "spark": spark.get(d.pk, [0] * 14), "last_use": last.get(d.pk)}))
    return out


@panel_api(["GET"])
def devices(request):
    devs = list(Device.objects.select_related(*DEVICE_QS))
    sug = services.owner_suggestions(devs)
    return Response([device_payload(d) | x | ({"owner_suggest": user_of(sug[d.pk][0]) | {"why": sug[d.pk][1], "via": sug[d.pk][2]}} if d.pk in sug else {})
                     for d, x in with_usage(devs)])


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
    if request.data.get("pending") == "accept" and d.pending_owner_id:
        d.owner_id, d.pending_owner_id = d.pending_owner_id, None
    elif request.data.get("pending") == "decline":
        d.pending_owner_id = None
    d.save()
    Audit.objects.create(user=request.user, action="device_edit", target=d.hostname, data={"owner": d.owner_id})
    return Response(device_payload(d))


def revoke(request, d, admin=True):
    """Bekor qilish: token ishlamay qoladi, sarf tarixi saqlanadi."""
    d.status, d.token_hash = Device.REVOKED, ""
    d.save(update_fields=["status", "token_hash"])
    Audit.objects.create(user=request.user, action="revoke", target=d.hostname, data={"device": d.pk})
    return Response(device_payload(d, admin))


@panel_api(["GET", "POST"])
def accounts(request):
    if request.method == "POST":  # qo'lda ro'yxat: xodimga berishdan oldin o'zi sinab ko'rish uchun
        d = request.data
        email = str(d.get("email") or "").strip().lower()[:200]
        if "@" not in email:
            return bad("Akkaunt emailini kiriting.")
        if ClaudeAccount.objects.filter(email=email).exists():
            return bad("Bu akkaunt allaqachon ro'yxatda.")
        a = ClaudeAccount.objects.create(email=email, manual=True, stage="test" if d.get("stage") == "test" else "active")
        return account_detail_apply(request, a, status=201)
    return Response([account_payload(a) for a in ClaudeAccount.objects.select_related("person", "holder__zona_profile").prefetch_related("backups__zona_profile")])


@panel_api(["PATCH", "DELETE"])
def account_detail(request, pk):
    a = ClaudeAccount.objects.filter(pk=pk).first()
    if not a:
        return bad("Topilmadi.", 404)
    if request.method == "DELETE":
        used = UsageHour.objects.filter(account=a).exists() or ClaudeSession.objects.filter(account=a).exists()
        if used:  # tarix bor — o'chirilmaydi, yopiladi
            a.stage, a.is_active = "closed", False
            a.save(update_fields=["stage", "is_active", "updated_at"])
            Audit.objects.create(user=request.user, action="account_close", target=a.email, data={})
            return Response(account_payload(a))
        Audit.objects.create(user=request.user, action="account_delete", target=a.email, data={})
        a.delete()
        return Response(status=204)
    return account_detail_apply(request, a)


def account_detail_apply(request, a, status=200):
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
    if d.get("stage") in ("test", "active", "closed"):
        a.stage = d["stage"]
        a.is_active = a.stage != "closed"
    if "holder" in d:
        from django.contrib.auth import get_user_model
        a.holder = get_user_model().objects.filter(pk=d.get("holder")).first() if d.get("holder") else None
    if "backups" in d and isinstance(d["backups"], list):
        from django.contrib.auth import get_user_model
        ids = [int(x) for x in d["backups"] if str(x).isdigit()][:20]
        a.save()
        a.backups.set(get_user_model().objects.filter(pk__in=ids).exclude(pk=a.holder_id))
    if "person" in d:
        from prbc.models import Person
        a.person = Person.objects.filter(pk=d.get("person")).first()
    a.save()
    if "real_week_pct" in d:  # claude.ai → Settings → Usage: «This week N%» va «Resets ...»
        from django.utils.dateparse import parse_datetime
        try:
            pct = float(d["real_week_pct"])
        except (TypeError, ValueError):
            return bad("Foiz — 0 dan 100 gacha son.")
        resets = parse_datetime(str(d.get("real_week_resets_at") or ""))
        if not 0 <= pct <= 100 or not resets:
            return bad("Foiz (0–100) va yangilanish vaqtini kiriting.")
        if timezone.is_naive(resets):
            resets = timezone.make_aware(resets)
        shares = None
        if isinstance(d.get("real_shares"), dict) and any(d["real_shares"].get(k) not in (None, "") for k in services.PRODUCTS):
            try:  # claude.ai «This week's usage by product»: Claude Code / Chats / Cowork / Other ulushlari
                shares = {k: float(d["real_shares"].get(k) or 0) for k in services.PRODUCTS}
            except (TypeError, ValueError):
                return bad("Ulushlar — 0 dan 100 gacha son.")
            if any(not 0 <= v <= 100 for v in shares.values()) or not 95 <= sum(shares.values()) <= 105:
                return bad("Mahsulotlar ulushi yig'indisi 100% bo'lishi kerak (claude.ai dagi kabi).")
        services.set_manual_limit(a, pct, resets, shares)
        a.refresh_from_db()
    Audit.objects.create(user=request.user, action="account_edit", target=a.email, data={"person": a.person_id, "plan": a.plan, "holder": a.holder_id, "stage": a.stage,
                                                                                         "backups": sorted(a.backups.values_list("pk", flat=True))})
    return Response(account_payload(a), status=status)


def effective(qs):
    """Har qurilma-soatda bitta, to'liqroq manba (log yoki OTel) — services.pick_rows."""
    rows = list(qs.values("device_id", "account_id", "hour", "model", "source", *services.FIELDS, "requests", "cost_usd", "active_seconds"))
    return services.pick_rows(rows)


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
    """Har akkaunt: joriy limit haftasi (haqiqiy yangilanish vaqtidan), haqiqiy / kalibrlangan foiz, tavsiya."""
    month_ago = timezone.now() - timedelta(days=30)
    out = []
    for a in ClaudeAccount.objects.select_related("person"):
        w = limits_of(a)
        pct = w.get("pct")
        tip = ("30 kun ishlatilmagan — o'rinni bo'shatish" if not a.last_used_at or a.last_used_at < month_ago
               else "Yangilanishdan oldin tugaydi — tarifni oshirish yoki yukni bo'lish" if w.get("before_reset")
               else "Tarif yetadi" if pct is not None and pct < 40 else "")
        out.append({**account_payload(a), "tip": tip})
    return Response(out)


# ------------------------------------------------------------------ xodim: faqat o'z qurilmalari
def mine(request):
    return Device.objects.filter(owner=request.user)


@panel_api(["GET"], IsAuthenticatedUser)
def me_devices(request):
    """O'z qurilmalari + o'zi ulagan, lekin boshqa xodim nomidagi (egasini almashtirish taklifi bilan)."""
    qs = Device.objects.filter(Q(owner=request.user) | Q(pending_owner=request.user)).select_related(*DEVICE_QS)
    return Response([device_payload(d, admin=False) | (x if d.owner_id == request.user.pk else {"usage": None, "spark": [0] * 14, "last_use": None})
                     for d, x in with_usage(qs)])


@panel_api(["POST"], IsAuthenticatedUser)
def me_device_owner(request, pk):
    """Egasini almashtirish taklifi: yangi xodim qabul qiladi yoki rad etadi; hozirgi egasi rad etishi mumkin."""
    d = Device.objects.filter(pk=pk).filter(Q(owner=request.user) | Q(pending_owner=request.user)).exclude(pending_owner=None).first()
    if not d:
        return bad("Taklif topilmadi.", 404)
    act = request.data.get("action")
    if act == "accept" and d.pending_owner_id == request.user.pk:
        d.owner_id, d.pending_owner_id = request.user.pk, None
    elif act == "decline":
        d.pending_owner_id = None
    else:
        return bad("Amal: accept yoki decline.")
    d.save(update_fields=["owner", "pending_owner"])
    Audit.objects.create(user=request.user, action=f"owner_{act}", target=d.hostname, data={"device": d.pk})
    return Response({"ok": True})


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
    ids |= set(ClaudeAccount.objects.filter(holder=request.user).values_list("pk", flat=True))  # unga berilgan akkauntlar
    ids |= set(ClaudeAccount.objects.filter(backups=request.user).values_list("pk", flat=True))  # zaxira sifatida
    return Response([{"stage": a.stage, "id": a.pk, "email": a.email, "organization_name": a.organization_name, "last_used_at": a.last_used_at, "plan": a.plan,
                      "limits": limits_of(a), "mine_week": totals(by.get(a.pk, []))} for a in ClaudeAccount.objects.filter(pk__in=ids - {None})])


# ------------------------------------------------------------------ loyiha / vosita bo'yicha; tarif rejasi
def _breakdown(request, base):
    p = request.query_params
    dim = p.get("dim") if p.get("dim") in services.DIMS else UsageSlice.PROJECT
    try:
        days = min(max(int(p.get("days") or 30), 1), 180)
    except ValueError:
        days = 30
    qs = base.filter(dim=dim, hour__gte=timezone.now() - timedelta(days=days))
    if p.get("device", "").isdigit():
        qs = qs.filter(device_id=p["device"])
    by = defaultdict(list)
    for r in qs.values("key", "model", *services.FIELDS, "requests", "cost_usd"):
        r["active_seconds"] = 0
        by[r["key"]].append(r)
    out = []
    for k, v in by.items():
        models = defaultdict(int)
        for r in v:
            models[r["model"]] += r["input"] + r["output"] + r["cache_write"]
        out.append({"key": k, **totals(v), "models": dict(models)})
    out.sort(key=lambda x: -(x["new_tokens"] + x["cache_read"] / 10))
    return Response({"dim": dim, "days": days, "items": out[:40]})


@panel_api(["GET"])
def breakdown(request):
    return _breakdown(request, UsageSlice.objects.all())


@panel_api(["GET"], IsAuthenticatedUser)
def me_breakdown(request):
    return _breakdown(request, UsageSlice.objects.filter(device__owner=request.user))




def calibrated_limits():
    """Haqiqiy foizdan kalibrlangan akkauntlar → har tarifning haftalik limiti ($ ekvivalent). Kalibrovka yo'q — None (taxmin qilinmaydi)."""
    anchors, measured = [], {}
    ratio = services.plan_ratio()  # katalogdagi nisbat (Pro = 1)
    for a in ClaudeAccount.objects.filter(week_limit_usd__gt=0, plan__in=list(ratio)):
        anchors.append(a.week_limit_usd / ratio[a.plan])
        measured.setdefault(a.plan, []).append(a.week_limit_usd)
    if not anchors:
        return None, []
    base = sum(anchors) / len(anchors)
    out = {k: base * r for k, r in ratio.items()}
    out.update({k: sum(v) / len(v) for k, v in measured.items()})
    return out, sorted(measured)


def suggest_plan(weekly_usd, limits):
    """Eng yuqori haftaga 20% zaxira bilan yetadigan eng arzon tarif (narxi bo'lmasa — eng kichik limit)."""
    if not limits:
        return None
    cat = services.plan_catalog()
    cost = lambda k: services.price_of(k, cat)[0] or 1e9  # noqa: E731
    fits = [k for k in limits if limits[k] >= weekly_usd * 1.2]
    if fits:
        return min(fits, key=lambda k: (cost(k), limits[k]))
    return max(limits, key=lambda k: limits[k])


@panel_api(["GET"])
def planning(request):
    """Xodim (qurilma egasi) bo'yicha 4 hafta: yangi token va $ ekvivalent; tavsiya — haqiqiy limitdan kalibrlangan tarif."""
    now = timezone.now()
    rows = effective(UsageHour.objects.filter(hour__gte=now - timedelta(days=28)))
    owner = dict(Device.objects.values_list("pk", "owner_id"))
    tok = defaultdict(lambda: [0, 0, 0, 0])
    usd = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    for r in rows:
        w = min(int((now - r["hour"]).total_seconds() // (7 * 86400)), 3)
        k = owner.get(r["device_id"])
        tok[k][w] += r["input"] + r["output"] + r["cache_write"]
        usd[k][w] += float(r["cost_usd"])
    from django.contrib.auth import get_user_model
    users = {u.pk: u for u in get_user_model().objects.filter(pk__in=[k for k in tok if k]).select_related("zona_profile")}
    acc_of = {}
    for d in Device.objects.filter(status=Device.ACTIVE).exclude(account=None).select_related("account"):
        acc_of.setdefault(d.owner_id, d.account)
    limits, measured = calibrated_limits()
    out = []
    for k, w in tok.items():
        a = acc_of.get(k)
        peak_usd = max(usd[k])
        lw = services.live_week(a) if a else {}
        out.append({"owner": user_of(users.get(k)) if k else None, "weeks": w, "this_week": w[0], "avg_week": sum(w) / 4, "peak_week": max(w),
                    "usd_weeks": [round(x, 2) for x in usd[k]], "peak_usd": round(peak_usd, 2),
                    "account": {"email": a.email, "plan": a.plan, "pct": lw.get("pct"), "pct_source": lw.get("pct_source")} if a else None,
                    "suggest": suggest_plan(peak_usd, limits), "peak_pct_of_plan": round(peak_usd / limits[a.plan] * 100) if a and limits and a.plan in limits else None})
    out.sort(key=lambda x: -x["peak_week"])
    return Response({"limits": limits, "measured": measured, "people": out, **plans_payload()})


def plans_payload():
    cat = services.plan_catalog()
    cfg = AiConfig.get()
    rows = []
    for k, p in cat.items():
        net, gross = services.price_of(k, cat)
        rows.append({"key": k, "name": p.name, "monthly_usd": float(p.monthly_usd) if p.monthly_usd is not None else None,
                     "annual_monthly_usd": float(p.annual_monthly_usd) if p.annual_monthly_usd is not None else None, "usage_x": p.usage_x,
                     "per_seat": p.per_seat, "note": p.note, "price_net": net, "price_gross": gross})
    return {"plans": rows, "vat_pct": float(cfg.vat_pct), "prices_checked_at": cfg.prices_checked_at}


@panel_api(["GET", "PATCH"])
def plans(request):
    """Tariflar narxi (claude.com/pricing, soliqsiz) va NDS foizi — administrator o'zgartiradi."""
    if request.method == "PATCH":
        d = request.data
        cfg = AiConfig.get()
        if "vat_pct" in d:
            try:
                v = float(d["vat_pct"])
            except (TypeError, ValueError):
                return bad("NDS foizi noto'g'ri.")
            if not 0 <= v <= 50:
                return bad("NDS 0–50% oralig'ida.")
            cfg.vat_pct = v
            cfg.prices_checked_at = timezone.localdate()
            cfg.save()
        for r in d.get("plans") or []:
            p = PlanPrice.objects.filter(key=r.get("key")).first() if isinstance(r, dict) else None
            if not p:
                continue
            for f in ("monthly_usd", "annual_monthly_usd"):
                if f in r:
                    try:
                        setattr(p, f, None if r[f] in (None, "") else max(0.0, float(r[f])))
                    except (TypeError, ValueError):
                        return bad(f"{p.name}: narx noto'g'ri.")
            if "usage_x" in r:
                try:
                    p.usage_x = None if r["usage_x"] in (None, "") else max(0.1, float(r["usage_x"]))
                except (TypeError, ValueError):
                    return bad(f"{p.name}: limit nisbati noto'g'ri.")
            if "note" in r:
                p.note = str(r["note"] or "")[:200]
            p.save()
            cfg.prices_checked_at = timezone.localdate()
            cfg.save(update_fields=["prices_checked_at"])
        Audit.objects.create(user=request.user, action="plans_edit", target="plans", data={"vat": float(cfg.vat_pct)})
    return Response(plans_payload())


# ------------------------------------------------------------------ xodim profili: qurilmalar, Claude muhiti, sessiyalar
def session_payload(x):
    return {"id": x.session_id, "device": x.device_id, "account": x.account.email if x.account_id else None, "project": x.project,
            "entrypoint": x.entrypoint, "first_at": x.first_at, "last_at": x.last_at, "requests": x.requests,
            "new_tokens": x.input + x.output + x.cache_write, "cache_read": x.cache_read, "cost_usd": float(x.cost_usd),
            "models": x.models_used, "tools": x.tools}


def _ms(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


DESK_KEYS = ("id", "kind", "title", "model", "effort", "project", "created", "last", "turns", "sched", "archived", "mode", "error", "error_at", "crashes",
             "status", "needs", "chrome", "remote", "spawned", "side", "app", "cli_ver", "conn_used", "artifacts", "cu_apps")


def _desktop(devs, days):
    """Claude desktop ilovasi sessiyalari (agent 1.5.0): sarlavha, model, turn, rejalashtirilgan vazifa, xato. Token / $ — shu sessiyaning
    Claude Code logidan (cli = log fayli nomi); akkaunt — desktop papkasidagi akkaunt uuid bo'yicha."""
    since = (timezone.now() - timedelta(days=days)).timestamp() * 1000
    rows = []
    for d in devs:
        inv = getattr(d, "inventory", None)
        for x in (inv.sections.get("desktop_sessions") if inv else None) or []:
            if isinstance(x, dict) and x.get("id") and _ms(x.get("last")) >= since:
                rows.append((d, x))
    clis = {str(x["cli"]) for _, x in rows if x.get("cli")}
    use = {(s.device_id, s.session_id): s for s in ClaudeSession.objects.filter(device__in=devs, session_id__in=clis)} if clis else {}
    uuids = {str(x["acct"]) for _, x in rows if x.get("acct")}
    emails = dict(ClaudeAccount.objects.filter(account_uuid__in=uuids).exclude(email="").values_list("account_uuid", "email")) if uuids else {}
    out = []
    for d, x in rows:
        s = use.get((d.pk, str(x.get("cli") or "")))
        out.append({k: x.get(k) for k in DESK_KEYS} | {"device": d.pk, "account": emails.get(str(x.get("acct") or "")),
                                                       "requests": s.requests if s else None, "new_tokens": s.input + s.output + s.cache_write if s else None,
                                                       "cost_usd": float(s.cost_usd) if s else None})
    out.sort(key=lambda r: -_ms(r.get("last")))
    return out[:500]


def _profile(request, devs, admin):
    devs = list(devs.select_related(*DEVICE_QS).prefetch_related("inventory"))
    out = []
    for d, x in with_usage(devs):
        inv = getattr(d, "inventory", None)
        sec = {k: v for k, v in inv.sections.items() if k != "desktop_sessions"} if inv else {}  # desktop sessiyalari alohida (token bilan)
        out.append(device_payload(d, admin) | x | {"inventory": sec, "inventory_changed": inv.changed if inv else {},
                                                    "inventory_at": inv.updated_at if inv else None})
    try:
        days = min(max(int(request.query_params.get("days") or 30), 1), 180)
    except ValueError:
        days = 30
    ss = ClaudeSession.objects.filter(device__in=devs, last_at__gte=timezone.now() - timedelta(days=days)).select_related("account").order_by("-last_at")[:300]
    acc_ids = set(UsageHour.objects.filter(device__in=devs, hour__gte=timezone.now() - timedelta(days=30)).values_list("account_id", flat=True))
    acc_ids |= {d.account_id for d in devs}
    mine_ids = {d.pk for d in devs}
    accs = []
    for a in ClaudeAccount.objects.filter(pk__in=acc_ids - {None}):
        x = account_payload(a)
        w = x["limits"]
        if w.get("known"):  # akkaunt haftasi: barcha qurilmalari bo'yicha (jami = limitdagi sarf)
            _, _, per = services.account_usage(a, w["start"], timezone.now(), per_device=True)
            names = {d.pk: (d.hostname, d.owner_id) for d in Device.objects.filter(pk__in=list(per)).select_related("owner")}
            x["week_devices"] = sorted(({"device": k, "hostname": names.get(k, ("?", None))[0] if (admin or k in mine_ids) else None, "mine": k in mine_ids,
                                         "cost_usd": round(v[0], 2), "new_tokens": v[1], "requests": v[2]} for k, v in per.items()), key=lambda r: -r["cost_usd"])
        accs.append(x)
    return Response({"devices": out, "sessions": [session_payload(x) for x in ss], "accounts": accs, "desktop": _desktop(devs, days)})


@panel_api(["GET"])
def profile(request):
    """Administrator: bitta xodim (owner) yoki bitta qurilma bo'yicha to'liq ma'lumot."""
    p = request.query_params
    qs = Device.objects.all()  # bloklangan qurilmalar ham: tarixi saqlanadi
    if p.get("device", "").isdigit():
        qs = qs.filter(pk=p["device"])
    elif p.get("owner", "").isdigit():
        qs = qs.filter(owner_id=p["owner"])
    elif p.get("owner") == "none":
        qs = qs.filter(owner=None)
    else:
        return bad("owner yoki device kerak.")
    return _profile(request, qs, True)


@panel_api(["GET"], IsAuthenticatedUser)
def me_profile(request):
    qs = mine(request)
    if request.query_params.get("device", "").isdigit():
        qs = qs.filter(pk=request.query_params["device"])
    return _profile(request, qs, False)


@panel_api(["GET"])
def people(request):
    """Xodimlar ro'yxati: qurilmalar, akkauntlar, ochiq sessiyalar, skill / plugin / MCP soni, 7 kunlik sarf."""
    now = timezone.now()
    devs = list(Device.objects.select_related("owner__zona_profile", "account").prefetch_related("inventory"))
    rows = effective(UsageHour.objects.filter(hour__gte=now - timedelta(days=7), device__in=devs))
    by_dev = defaultdict(list)
    for r in rows:
        by_dev[r["device_id"]].append(r)
    sess7, week_ms = defaultdict(int), (now - timedelta(days=7)).timestamp() * 1000
    for dev_id in ClaudeSession.objects.filter(device__in=devs, last_at__gte=now - timedelta(days=7)).values_list("device_id", flat=True):
        sess7[dev_id] += 1
    people = {}
    for d in devs:
        k = d.owner_id or 0
        p = people.setdefault(k, {"owner": user_of(d.owner), "devices": [], "accounts": set(), "live": 0, "sessions_7d": 0, "desktop_7d": 0, "skills": set(),
                                  "plugins": set(), "mcp": set(), "scheduled": 0, "rows": [], "last_seen": None})
        revoked = d.status == Device.REVOKED
        p["devices"].append({"id": d.pk, "hostname": d.hostname, "revoked": revoked,
                             "online": bool(not revoked and d.last_seen_at and now - d.last_seen_at < timedelta(minutes=30))})
        p["rows"] += by_dev[d.pk]
        p["sessions_7d"] += sess7[d.pk]
        if revoked:  # bloklangan: sarf tarixi hisobga kiradi, hozirgi muhit (ochiq sessiya, skill...) emas
            continue
        if d.account_id:
            p["accounts"].add(d.account.email)
        inv = getattr(d, "inventory", None)
        sec = inv.sections if inv else {}
        p["live"] += sum(1 for x in (sec.get("live") or []) if isinstance(x, dict) and x.get("alive"))
        p["skills"] |= {x.get("name") for x in (sec.get("skills") or []) if isinstance(x, dict)}
        p["plugins"] |= {x.get("name") for x in (sec.get("plugins") or []) if isinstance(x, dict)}
        p["mcp"] |= {x.get("name") for x in (sec.get("mcp") or []) if isinstance(x, dict)}
        p["scheduled"] += len(sec.get("scheduled") or [])
        p["desktop_7d"] += sum(1 for x in (sec.get("desktop_sessions") or []) if isinstance(x, dict) and _ms(x.get("last")) >= week_ms)
        if d.last_seen_at and (not p["last_seen"] or d.last_seen_at > p["last_seen"]):
            p["last_seen"] = d.last_seen_at
    out = []
    for k, p in people.items():
        t = totals(p.pop("rows"))
        accs = {r for r in p.pop("accounts")}
        out.append(p | {"key": k or "none", "accounts": sorted(accs), "skills": len(p["skills"] - {None}), "plugins": len(p["plugins"] - {None}),
                        "mcp": len(p["mcp"] - {None}), "week": {f: t[f] for f in ("new_tokens", "cache_read", "requests", "cost_usd")}})
    out.sort(key=lambda x: -x["week"]["new_tokens"])
    return Response(out)


@panel_api(["GET"])
def report(request):
    """Rahbariyat hisoboti (export=xlsx — Excel). Davr: from / to (sana), standart — joriy oy."""
    from . import report as rp
    p = request.query_params
    now = timezone.now()
    start = _when(p.get("from")) or timezone.localtime(now).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = min(_when(p.get("to"), end=True) or now, now + timedelta(hours=1))
    if start >= end or end - start > timedelta(days=400):
        return bad("Davr noto'g'ri (400 kungacha).")
    data = rp.build(start, end)
    if p.get("export") == "xlsx":
        Audit.objects.create(user=request.user, action="report_xlsx", target=f"{start:%Y-%m-%d}..{end:%Y-%m-%d}", data={})
        return rp.xlsx(data)
    return Response(data)


# ------------------------------------------------------------------ erkin analitika: istalgan davr, soat/kun/hafta/oy, guruhlash
STEPS = ("hour", "day", "week", "month")
GROUPS = ("none", "model", "device", "account", "owner", "project", "tool")
METRIC_KEYS = ("new_tokens", "all_tokens", "input", "output", "cache_write", "cache_read", "requests", "cost_usd")


def _when(v, end=False):
    from django.utils.dateparse import parse_date, parse_datetime
    v = (v or "").strip()
    dt = parse_datetime(v) if "T" in v or " " in v else None
    if dt:
        return dt if timezone.is_aware(dt) else timezone.make_aware(dt)
    d = parse_date(v) if v else None
    if not d:
        return None
    from datetime import datetime, time
    return timezone.make_aware(datetime.combine(d + timedelta(days=1) if end else d, time()))


def _bucket(dt, step):
    t = timezone.localtime(dt)
    if step == "hour":
        return t.strftime("%Y-%m-%dT%H:00")
    d = t.date()
    if step == "week":
        d -= timedelta(days=d.weekday())
    elif step == "month":
        d = d.replace(day=1)
    return d.isoformat()


def _buckets(start, end, step):
    out, t = [], timezone.localtime(start).replace(minute=0, second=0, microsecond=0)
    seen = set()
    while t < end and len(out) < 2000:
        k = _bucket(t, step)
        if k not in seen:
            seen.add(k)
            out.append(k)
        t += timedelta(hours=1) if step == "hour" else timedelta(days=1)
    return out


def _analytics(request, hours, slices, admin):
    p = request.query_params
    now = timezone.now()
    end = min(_when(p.get("to"), end=True) or now, now + timedelta(hours=1))
    start = _when(p.get("from")) or end - timedelta(days=30)
    start = max(start, end - timedelta(days=366))
    if start >= end:
        return bad("Davr noto'g'ri: «dan» «gacha» dan oldin bo'lishi kerak.")
    span = end - start
    step = p.get("step") if p.get("step") in STEPS else ("hour" if span <= timedelta(days=2) else "day" if span <= timedelta(days=92) else "week")
    if step == "hour" and span > timedelta(days=31):
        step = "day"
    group = p.get("group") if p.get("group") in GROUPS else "model"
    metric = p.get("metric") if p.get("metric") in METRIC_KEYS else "new_tokens"
    flt = {}
    if p.get("device", "").isdigit():
        flt["device_id"] = int(p["device"])
    if admin and p.get("owner", "").isdigit():
        flt["device__owner_id"] = int(p["owner"])
    elif admin and p.get("owner") == "none":
        flt["device__owner__isnull"] = True
    hflt = dict(flt)
    if p.get("account", "").isdigit():
        hflt["account_id"] = int(p["account"])
    hours, slices = hours.exclude(model__contains="synthetic"), slices.exclude(model__contains="synthetic")  # Claude Code ichki yozuvi, token yo'q
    hrows = effective(hours.filter(hour__gte=start, hour__lt=end, **hflt))
    prev = totals(effective(hours.filter(hour__gte=start - span, hour__lt=start, **hflt)))
    owner_of = dict(Device.objects.values_list("pk", "owner_id")) if group == "owner" else {}
    if group in (UsageSlice.PROJECT, UsageSlice.TOOL):
        rows = list(slices.filter(dim=group, hour__gte=start, hour__lt=end, **flt).values("hour", "key", "model", "device_id", *services.FIELDS, "requests", "cost_usd"))
        for r in rows:
            r["active_seconds"] = 0
        keyf = lambda r: r["key"]  # noqa: E731
    else:
        rows = hrows
        keyf = {"none": lambda r: "all", "model": lambda r: r["model"], "device": lambda r: r["device_id"], "account": lambda r: r["account_id"],
                "owner": lambda r: owner_of.get(r["device_id"])}[group]
    by_key = defaultdict(list)
    for r in rows:
        by_key[keyf(r)].append(r)
    series = sorted(({"key": k, **totals(v)} for k, v in by_key.items()), key=lambda x: -x[metric])
    top = {x["key"] for x in series[:10]}
    buckets = _buckets(start, end, step)
    idx = {b: i for i, b in enumerate(buckets)}
    data = defaultdict(lambda: [0] * len(buckets))
    for k, v in by_key.items():
        kk = k if k in top else "__other"
        for r in v:
            i = idx.get(_bucket(r["hour"], step))
            if i is None:
                continue
            t = totals([r])
            data[kk][i] += t[metric]
    labels = {}
    if group == "device":
        labels = {d.pk: f"{d.hostname}" + (f" · {(d.owner.get_full_name() or d.owner.username)}" if admin and d.owner else "")
                  for d in Device.objects.filter(pk__in=[k for k in by_key if k]).select_related("owner")}
    elif group == "account":
        labels = dict(ClaudeAccount.objects.filter(pk__in=[k for k in by_key if k]).values_list("pk", "email"))
    elif group == "owner":
        from django.contrib.auth import get_user_model
        labels = {u.pk: u.get_full_name() or u.username for u in get_user_model().objects.filter(pk__in=[k for k in by_key if k])}
    heat = {m: [[0] * 24 for _ in range(7)] for m in ("new_tokens", "requests", "cost_usd")}
    for r in hrows:
        t = timezone.localtime(r["hour"])
        tt = totals([r])
        for m in heat:
            heat[m][t.weekday()][t.hour] += tt[m]
    for x in series:
        x["label"] = labels.get(x["key"], x["key"]) if group in ("device", "account", "owner") else x["key"]
    if admin and group in (UsageSlice.PROJECT, UsageSlice.TOOL):  # bir xil nomli loyiha — kimlarniki (aralashmasin)
        from django.contrib.auth import get_user_model
        dev_owner = dict(Device.objects.values_list("pk", "owner_id"))
        names = {u.pk: u.get_full_name() or u.username for u in get_user_model().objects.filter(pk__in=set(dev_owner.values()) - {None})}
        for x in series[:60]:
            share = defaultdict(int)
            for r in by_key[x["key"]]:
                share[dev_owner.get(r["device_id"])] += r["input"] + r["output"] + r["cache_write"]
            x["owners"] = [names.get(o, "—") for o, _ in sorted(share.items(), key=lambda i: -i[1])[:3]]
    return Response({"from": start, "to": end, "step": step, "group": group, "metric": metric, "buckets": buckets,
                     "series": series[:60], "data": {str(k): v for k, v in data.items()}, "total": totals(hrows), "prev": prev, "heat": heat})


@panel_api(["GET"])
def analytics(request):
    return _analytics(request, UsageHour.objects.all(), UsageSlice.objects.all(), True)


@panel_api(["GET"], IsAuthenticatedUser)
def me_analytics(request):
    return _analytics(request, UsageHour.objects.filter(device__owner=request.user), UsageSlice.objects.filter(device__owner=request.user), False)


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


# ------------------------------------------------------------------ akkaunt almashish tarixi va statistika (egasi 09.12)
def _period(request):
    """?days=N (1..400, standart 30) yoki ?from=YYYY-MM-DD&to=YYYY-MM-DD -> (start, end)."""
    from datetime import datetime, time
    p, now = request.query_params, timezone.now()
    try:
        if p.get("from"):
            tz = timezone.get_current_timezone()
            start = timezone.make_aware(datetime.combine(datetime.strptime(p["from"], "%Y-%m-%d").date(), time.min), tz)
            end = timezone.make_aware(datetime.combine(datetime.strptime(p.get("to") or p["from"], "%Y-%m-%d").date(), time.max), tz)
            return max(start, end - timedelta(days=400)), min(end, now)
        days = min(max(int(p.get("days") or 30), 1), 400)
    except (TypeError, ValueError):
        days = 30
    return now - timedelta(days=days), now


@panel_api(["GET"])
def account_history(request):
    """Akkaunt almashish tarixi: ?days / ?from&to, ?account=id, ?device=id — har davr: qurilma, egasi, akkaunt, qachondan qachongacha,
    qaysi akkauntdan o'tilgan, shu davrdagi sarf."""
    from . import history
    start, end = _period(request)
    p = request.query_params
    acc = int(p["account"]) if str(p.get("account") or "").isdigit() else None
    dev = int(p["device"]) if str(p.get("device") or "").isdigit() else None
    return Response({"start": start, "end": end, "items": history.spans(start, end, user_of, account=acc, device=dev)})


@panel_api(["GET"])
def account_stats(request):
    """Akkauntlar bo'yicha va umumiy statistika: ?days / ?from&to."""
    from . import history
    start, end = _period(request)
    return Response({"start": start, "end": end, **history.account_stats(start, end, user_of)})


@panel_api(["POST"])
def account_merge(request, pk):
    """Email'i noma'lum (faqat uuid — desktop ilova) akkauntni ro'yxatdagi yozuvga birlashtirish: {into: id}."""
    src = ClaudeAccount.objects.filter(pk=pk).first()
    if not src:
        return bad("Topilmadi.", 404)
    email = str(request.data.get("email") or "").strip().lower()[:200]
    if email and not request.data.get("into"):  # administrator emailni o'zi yozdi (egasi 14.12)
        if "@" not in email or "." not in email.split("@")[-1]:
            return bad("Email noto'g'ri.")
        dst = ClaudeAccount.objects.filter(email=email).first()
        if dst is None:
            if not src.email.startswith("uuid:"):
                return bad("Bu akkauntning emaili allaqachon ma'lum.")
            ClaudeAccount.objects.filter(pk=src.pk).update(email=email)
            Audit.objects.create(user=request.user, action="account_email", target=email, data={"from": src.email, "uuid": src.account_uuid})
            src.refresh_from_db()
            return Response(account_payload(src))
    else:
        dst = ClaudeAccount.objects.filter(pk=request.data.get("into") or 0).first()
    if not dst:
        return bad("Topilmadi.", 404)
    try:
        services.merge_account(src, dst)
    except services.Bad as e:
        return bad(str(e))
    Audit.objects.create(user=request.user, action="account_merge", target=dst.email, data={"from": src.email, "uuid": src.account_uuid})
    dst.refresh_from_db()
    return Response(account_payload(dst))
