"""NSI API (/api/nsi/...). Har javob foydalanuvchining bo'limlari bilan cheklanadi."""
import json
import os
import secrets
import subprocess
import sys
import tempfile
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Max, Min, Q, Sum, When
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.utils import timezone
from django.utils.http import content_disposition_header
from rest_framework.decorators import api_view, authentication_classes, parser_classes, permission_classes, renderer_classes
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from zona.auth import AUTHENTICATION

from . import services, xls
from .access import (SECTIONS, WARN_RU, WARN_UZ, WARN_VERSION, HasNsi, IsManager, acked, access_of, can_edit, level_of, sections_of)
from .i18n import translate
from .models import Access, Ack, Batch, History, Item, Ref

User = get_user_model()
PAGE = 50
MAX_FILE = 12 * 1024 * 1024
BULK_MAX = 500


def nsi_api(methods, permissions=(HasNsi,), multipart=False):
    def wrap(fn):
        fn = authentication_classes(AUTHENTICATION)(fn)
        fn = permission_classes(list(permissions))(fn)
        fn = renderer_classes([JSONRenderer])(fn)
        fn = parser_classes([JSONParser, MultiPartParser] if multipart else [JSONParser])(fn)
        return api_view(methods)(fn)
    return wrap


def bad(request, text, http=400, **extra):
    return Response({"detail": translate(request, text), **extra}, status=http)


def name_of(u):
    return (u.get_full_name() or u.username) if u else ""


def to_int(v, d=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return d


def media_dir():
    p = Path(os.environ.get("ZONA_NSI_FILES") or Path(str(settings.DATABASES["default"]["NAME"])).parent / "nsi-files")
    p.mkdir(parents=True, exist_ok=True)
    return p


def payload(it, full=True):
    d = {"id": it.pk, "section": it.section, "key": it.key, "title": it.title, "brand": it.brand, "issue": it.issue, "need": it.need, "cards": it.cards,
         "weight": it.weight, "status": it.status, "verdict": it.verdict, "answer": it.answer, "comment": it.comment, "version": it.version,
         "by": name_of(it.decided_by), "at": it.decided_at}
    if full:
        d["data"] = it.data
    return d


# ------------------------------------------------------------------ kirish
def counts(sections):
    out = {s: {"total": 0, "open": 0, "done": 0, "later": 0, "recheck": 0, "need": 0, "cards": 0} for s in sections}
    for r in Item.objects.filter(section__in=sections, active=True, covered=False).values("section", "status").annotate(n=Count("id"), k=Sum("cards"), need=Count("id", filter=Q(need=True))).order_by():
        c = out[r["section"]]
        c[r["status"]] += r["n"]
        c["total"] += r["n"]
        c["cards"] += r["k"]
        if r["status"] != Item.DONE:
            c["need"] += r["need"]
    return out


@nsi_api(["GET"])
def bootstrap(request):
    from zona.permissions import role_of
    u, secs = request.user, sections_of(request.user)
    today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    return Response({
        "me": {"id": u.pk, "name": name_of(u), "level": level_of(u), "sections": secs, "restricted": role_of(u) == "nsi", "acked": acked(u),
               "edit": [s for s in secs if can_edit(u, s)]},
        "warning": {"version": WARN_VERSION, "uz": WARN_UZ, "ru": WARN_RU},
        "counts": counts(secs),
        "today": History.objects.filter(user=u, at__gte=today, action__in=("decide", "bulk"), undone=False).count(),
    })


@nsi_api(["POST"])
def ack(request):
    if to_int(request.data.get("version")) != WARN_VERSION or request.data.get("agree") is not True:
        return bad(request, "Ogohlantirishni o'qib, belgilang.")
    if not acked(request.user):
        Ack.objects.create(user=request.user, version=WARN_VERSION, text=WARN_UZ + "\n" + WARN_RU)
        Access.objects.filter(user=request.user).update(ack_at=timezone.now(), ack_version=WARN_VERSION)
    return Response({"ok": True})


# ------------------------------------------------------------------ ro'yxat
ORDERS = {"queue": ["-need", "-weight", "id"], "name": ["title", "id"], "row": ["row"], "recent": ["-decided_at", "-id"]}


def filtered(request, section, params=None):
    p = params if params is not None else request.query_params
    qs = Item.objects.filter(section=section, active=True, covered=False)
    st = p.get("status") or ""
    if st == "todo":
        qs = qs.filter(status__in=[Item.OPEN, Item.RECHECK])
    elif st in dict(Item.STATUSES):
        qs = qs.filter(status=st)
    if p.get("issue"):
        qs = qs.filter(issue="" if p["issue"] == "none" else p["issue"])
    if p.get("need") in ("1", True, "true"):
        qs = qs.filter(need=True)
    if p.get("verdict"):
        qs = qs.filter(verdict=p["verdict"])
    if p.get("brand"):
        qs = qs.filter(brand=p["brand"])
    if p.get("stock") == "1":
        qs = qs.filter(weight__gt=0)
    if p.get("mine") == "1":
        qs = qs.filter(decided_by=request.user)
    for w in xls.low(p.get("q") or "").split()[:6]:
        qs = qs.filter(search__contains=w)
    return qs


def guard(request, section):
    return section in sections_of(request.user)


@nsi_api(["GET"])
def items(request, section):
    if not guard(request, section):
        return bad(request, "Bu bo'limga ruxsatingiz yo'q.", 403)
    qs = filtered(request, section)
    order = ORDERS.get(request.query_params.get("order"), ORDERS["queue"])
    size = min(max(to_int(request.query_params.get("size"), PAGE), 1), 100)
    page = max(to_int(request.query_params.get("page"), 1), 1)
    total = qs.count()
    if section.startswith("merged_") and order is ORDERS["queue"]:  # avval riski yuqori
        qs = qs.annotate(rank=Case(When(issue="r_conf", then=0), When(issue="r_high", then=1), When(issue="r_mid", then=2), default=3, output_field=IntegerField()))
        order = ["rank", "-weight", "id"]
    rows = list(qs.select_related("decided_by").order_by(*order)[(page - 1) * size:page * size])
    return Response({"count": total, "page": page, "size": size, "results": [payload(i) for i in rows]})


@nsi_api(["GET"])
def facets(request, section):
    """Filtrlar soni: holat, muammo turi, brend."""
    if not guard(request, section):
        return bad(request, "Bu bo'limga ruxsatingiz yo'q.", 403)
    qs = Item.objects.filter(section=section, active=True, covered=False)
    brands = list(qs.exclude(brand="").values("brand").annotate(n=Count("id"), done=Count("id", filter=Q(status=Item.DONE))).order_by("brand"))
    issues = list(qs.values("issue").annotate(n=Count("id"), done=Count("id", filter=Q(status=Item.DONE))).order_by("-n"))
    return Response({"counts": counts([section])[section], "brands": brands, "issues": issues,
                     "verdicts": list(qs.exclude(verdict="").values("verdict").annotate(n=Count("id")).order_by("-n"))})


def related(it):
    """Kartaga bog'liq: dubl guruhi, boshqa bazadagi shu kod, birlik ma'lumoti."""
    out = []
    code = xls.txt(it.data.get("Код Бух")) if "cards" not in it.data else ""
    if it.section.startswith("merged_"):
        out += [{"type": "dup", "section": g.section, "id": g.pk, "title": g.title, "status": g.status, "n": len(g.data["cards"])} for g in services.groups_of(it)]
    if "cards" in it.data:
        out += [{"type": "merged", "section": m.section, "id": m.pk, "title": m.title, "status": m.status, "n": 2} for m in services.merged_of(it)]
    base = {"goods_star": "star", "goods_supp": "supp"}.get(it.section)
    if base and code:
        g = Item.objects.filter(section=f"dup_{base}", active=True, search__contains=xls.low(code)).first()
        if g and any(c["code"] == code for c in g.data["cards"]):
            out.append({"type": "dup", "section": g.section, "id": g.pk, "title": g.title, "status": g.status, "n": len(g.data["cards"])})
        n = Item.objects.filter(section="units_nx", active=True, key=f"{base.upper()}|{code}").first()
        if n:
            out.append({"type": "nx", "section": n.section, "id": n.pk, "title": str(n.data.get("_q") or ""), "status": n.status, "n": 0})
    return out


@nsi_api(["GET"])
def item(request, pk):
    it = Item.objects.select_related("decided_by").filter(pk=pk).first()
    if not it or not guard(request, it.section):
        return bad(request, "Yozuv topilmadi.", 404)
    hist = it.history.select_related("user")[:30]
    mine = sections_of(request.user)
    return Response({**payload(it), "related": [r for r in related(it) if r["section"] in mine],
                     "history": [hist_payload(h, False) for h in hist]})


# ------------------------------------------------------------------ qaror
def check_edit(request, section):
    if not can_edit(request.user, section):
        return bad(request, "Bu bo'limda faqat ko'rish huquqingiz bor.", 403)
    if not acked(request.user):
        return bad(request, "Avval ogohlantirishni o'qib, rozilik bildiring.", 403, code="ack")
    return None


@nsi_api(["POST"])
def decide(request, pk):
    it = Item.objects.filter(pk=pk).only("section").first()
    if not it or not guard(request, it.section):
        return bad(request, "Yozuv topilmadi.", 404)
    err = check_edit(request, it.section)
    if err:
        return err
    d = request.data
    try:
        it = services.decide(pk, request.user, str(d.get("verdict") or ""), d.get("answer"), d.get("comment") or "", to_int(d.get("version"), -1))
    except services.Conflict as e:
        cur = Item.objects.select_related("decided_by").get(pk=e.item.pk)
        return bad(request, "Bu yozuvni hozirgina boshqa xodim o'zgartirdi.", 409, item=payload(cur))
    except services.Bad as e:
        return bad(request, str(e))
    h = it.history.first()
    return Response({"item": payload(it), "history": h.pk if h else None})


@nsi_api(["POST"])
def bulk(request, section):
    """To'plam: tanlangan id lar (ko'pi bilan 500). Har biri alohida tekshiriladi, mos kelmagani tegilmaydi."""
    if not guard(request, section):
        return bad(request, "Bu bo'limga ruxsatingiz yo'q.", 403)
    err = check_edit(request, section)
    if err:
        return err
    verdict = str(request.data.get("verdict") or "")
    if verdict not in (*services.BULK.get(section, ()), "later", "reopen"):
        return bad(request, "Bu qaror to'plam bilan qo'yilmaydi.")
    rows = request.data.get("items")
    if not isinstance(rows, list) or not rows or len(rows) > BULK_MAX:
        return bad(request, "1 dan 500 tagacha yozuv tanlang.")
    key, ok, skipped = uuid.uuid4().hex, 0, []
    with transaction.atomic():
        for r in rows:
            pk, ver = (to_int(r.get("id")), to_int(r.get("version"), -1)) if isinstance(r, dict) else (0, -1)
            it = Item.objects.filter(pk=pk, section=section).first()
            if not it:
                continue
            answer = {}
            if verdict == "merge" and "cards" in it.data:  # taklif qilingan asosiy karta
                main = [c["code"] for c in it.data["cards"] if c.get("suggest")]
                answer = {"main": main[0] if len(main) == 1 else ""}
            elif verdict == "coef":
                answer = {"coef": it.data.get("Предлагаем: ед. ДМС в 1 ед. Бух")}
            elif verdict == "dest":
                star, supp = (it.data.get(f"Сейчас в Бух {b}: склад (подразделение)") for b in ("STAR", "SUPP"))
                answer = {"dest": "" if bool(star) == bool(supp) else "STAR" if star else "SUPP"}
            try:
                with transaction.atomic():
                    services.decide(pk, request.user, verdict, answer, it.comment, ver, "bulk", key)
                ok += 1
            except services.Conflict:
                skipped.append({"id": pk, "why": translate(request, "Boshqa xodim o'zgartirgan")})
            except services.Bad as e:
                skipped.append({"id": pk, "why": translate(request, str(e))})
    return Response({"ok": ok, "skipped": skipped[:50], "skipped_count": len(skipped), "bulk": key if ok else ""})


@nsi_api(["POST"])
def undo(request):
    """Orqaga qaytarish: history id yoki bulk kalit. O'zi qilganini — xodim, hammasini — boshqaruvchi."""
    d = request.data
    qs = History.objects.select_related("item").filter(undone=False).exclude(action__in=("undo", "auto"))
    if d.get("bulk"):
        qs = qs.filter(bulk=str(d["bulk"])[:32], action="bulk")
    else:
        qs = qs.filter(pk=to_int(d.get("history")))
    if level_of(request.user) != Access.MANAGER:
        qs = qs.filter(user=request.user)
    rows = [h for h in qs[:BULK_MAX + 1] if can_edit(request.user, h.section)]
    if not rows:
        return bad(request, "Qaytariladigan yozuv topilmadi.", 404)
    err = check_edit(request, rows[0].section)
    if err:
        return err
    ok = skipped = 0
    for h in rows:
        try:
            services.undo(h, request.user)
            ok += 1
        except (services.Conflict, services.Bad):
            skipped += 1
    if not ok:
        return bad(request, "Yozuv keyin o'zgargan — qaytarib bo'lmaydi.", 409)
    return Response({"ok": ok, "skipped": skipped})


# ------------------------------------------------------------------ qidiruv (to'g'ri kodni tanlash)
@nsi_api(["GET"])
def lookup(request):
    kinds = [k for k in (request.query_params.get("kind") or "").split(",") if k in ("dms", "star", "supp", "wh_star", "wh_supp", "dep_star", "dep_supp")]
    need = {"star": {"goods_star", "dup_star", "goods_dms"}, "supp": {"goods_supp", "dup_supp", "goods_dms"}}
    mine = set(sections_of(request.user))
    kinds = [k for k in kinds if (not need.get(k) or need[k] & mine) and (not k.startswith(("wh_", "dep_")) or "wh" in mine)]
    qs = Ref.objects.filter(kind__in=kinds)
    base = request.query_params.get("base") or ""
    for w in xls.low(request.query_params.get("q") or "").split()[:6]:
        qs = qs.filter(search__contains=w)
    rows = [r for r in qs.order_by("name")[:120] if not base or r.extra.get("base", base) == base][:40]
    return Response([{"kind": r.kind, "code": r.code, "name": r.name, **r.extra} for r in rows])


# ------------------------------------------------------------------ tarix va analitika
def hist_payload(h, with_item=True):
    d = {"id": h.pk, "at": h.at, "by": name_of(h.user), "uid": h.user_id, "action": h.action, "before": h.before, "after": h.after, "undone": h.undone,
         "bulk": h.bulk, "section": h.section}
    if with_item:
        d["item"] = {"id": h.item_id, "key": h.item.key, "title": h.item.title}
    return d


@nsi_api(["GET"])
def history(request):
    p = request.query_params
    qs = History.objects.select_related("user", "item").filter(section__in=sections_of(request.user))
    if p.get("section"):
        qs = qs.filter(section=p["section"])
    if p.get("user"):
        qs = qs.filter(user_id=to_int(p["user"]))
    if p.get("action"):
        qs = qs.filter(action=p["action"])
    for w in xls.low(p.get("q") or "").split()[:4]:
        qs = qs.filter(item__search__contains=w)
    page = max(to_int(p.get("page"), 1), 1)
    return Response({"count": qs.count(), "page": page, "size": PAGE, "results": [hist_payload(h) for h in qs[(page - 1) * PAGE:page * PAGE]]})


@nsi_api(["GET"])
def stats(request):
    secs = sections_of(request.user)
    if request.query_params.get("section") in secs:
        secs = [request.query_params["section"]]
    now = timezone.now()
    today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    cnt = counts(secs)
    work = History.objects.filter(section__in=secs, action__in=("decide", "bulk"))
    daily = {str(r["d"]): r["n"] for r in work.filter(undone=False, at__gte=today - timedelta(days=29)).annotate(d=TruncDate("at")).values("d").annotate(n=Count("id")).order_by()}
    days = [(today - timedelta(days=29 - i)).date() for i in range(30)]
    done = Item.objects.filter(section__in=secs, active=True, covered=False, status=Item.DONE)
    by_item = {r["decided_by"]: r["n"] for r in done.values("decided_by").annotate(n=Count("id")).order_by()}
    people = []
    users = {u.pk: u for u in User.objects.filter(Q(pk__in=work.values("user_id")) | Q(nsi_access__isnull=False))}
    agg = work.values("user_id").annotate(n=Count("id"), single=Count("id", filter=Q(action="decide")), today=Count("id", filter=Q(at__gte=today)),
                                          week=Count("id", filter=Q(at__gte=now - timedelta(days=7))), first=Min("at"), last=Max("at"),
                                          undone=Count("id", filter=Q(undone=True)), days=Count(TruncDate("at"), distinct=True)).order_by()
    agg = {r["user_id"]: r for r in agg}
    for pk, u in users.items():
        r = agg.get(pk) or {}
        acc = access_of(u)
        mine = sections_of(u)
        if not r and not (acc and set(acc.sections or []) & set(secs)):
            continue
        people.append({"id": pk, "name": name_of(u), "level": level_of(u), "sections": [s for s in mine if s in secs], "decisions": r.get("n", 0), "single": r.get("single", 0),
                       "done": by_item.get(pk, 0), "today": r.get("today", 0), "week": r.get("week", 0), "undone": r.get("undone", 0),
                       "per_day": round(r["n"] / r["days"], 1) if r.get("days") else 0, "last": r.get("last")})
    people.sort(key=lambda x: -x["decisions"])
    left = sum(c["total"] - c["done"] for c in cnt.values())
    active_days = [n for n in daily.values() if n]
    speed = round(sum(active_days[-7:]) / len(active_days[-7:]), 1) if active_days else 0
    return Response({"counts": cnt, "left": left, "speed": speed, "forecast_days": -(-left // int(speed)) if speed >= 1 else None,
                     "daily": [{"d": str(d), "n": daily.get(str(d), 0)} for d in days], "people": people,
                     "issues": list(Item.objects.filter(section__in=secs, active=True, covered=False).exclude(issue="").values("section", "issue")
                                    .annotate(n=Count("id"), done=Count("id", filter=Q(status=Item.DONE))).order_by("section", "-n"))})


# ------------------------------------------------------------------ import / eksport (alohida jarayonda: saytni sekinlashtirmaydi)
def run_job(args):
    if getattr(settings, "NSI_INLINE_JOBS", False):
        from .management.commands.nsi_job import execute
        return execute(args)
    cmd = [sys.executable, str(settings.BASE_DIR / "manage.py"), "nsi_job", json.dumps(args)]
    if os.name == "posix":
        cmd = ["nice", "-n", "10", *cmd]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=240, cwd=str(settings.BASE_DIR))
    for line in reversed((r.stdout or "").splitlines()):
        if line.startswith("NSI_RESULT "):
            return json.loads(line[11:])
    return {"error": "Fayl qayta ishlanmadi."}


@nsi_api(["GET"], [IsManager])
def batches(request):
    last = {}
    for b in Batch.objects.select_related("user")[:200]:
        last.setdefault(b.kind, {"id": b.pk, "kind": b.kind, "filename": b.filename, "at": b.created_at, "by": name_of(b.user), "stats": b.stats})
    return Response(list(last.values()))


@nsi_api(["POST"], [IsManager], multipart=True)
def import_file(request):
    """1-qadam: fayl → tekshirish (token). 2-qadam: token → yozish."""
    token = str(request.data.get("token") or "")
    if token:
        path = media_dir() / f"{uuid.UUID(token).hex}.xlsx" if len(token) == 32 and all(c in "0123456789abcdef" for c in token) else None
        if not path or not path.exists():
            return bad(request, "Tekshirilgan fayl topilmadi — qayta yuklang.")
        if Batch.objects.filter(path=str(path)).exists():
            return bad(request, "Bu fayl allaqachon yuklangan.")
        apply = True
        filename = str(request.data.get("filename") or "file.xlsx")[:200]
    else:
        f = request.FILES.get("file")
        if not f or not f.name.lower().endswith(".xlsx") or f.size > MAX_FILE:
            return bad(request, "12 MB gacha .xlsx fayl yuklang.")
        token, apply, filename = uuid.uuid4().hex, False, f.name[:200]
        path = media_dir() / f"{token}.xlsx"
        with open(path, "wb") as out:
            for chunk in f.chunks():
                out.write(chunk)
    res = run_job({"job": "import", "path": str(path), "filename": filename, "user": request.user.pk, "apply": apply})
    if res.get("error"):
        if not apply:
            path.unlink(missing_ok=True)
        return bad(request, res["error"])
    if apply:
        from . import realtime
        for s in res["sections"]:
            realtime.broadcast(s, {"type": "import"})
    return Response({**res, "token": token})


@nsi_api(["GET"])
def export_file(request, kind):
    if kind not in xls.SHEETS:
        return bad(request, "Fayl topilmadi.", 404)
    mine = sections_of(request.user)
    secs = [s for s in mine if xls.SECTION_KIND[s] == kind]
    if not secs:
        return bad(request, "Bu bo'limga ruxsatingiz yo'q.", 403)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "o.xlsx"
        res = run_job({"job": "export", "kind": kind, "sections": secs, "out": str(out)})
        if res.get("error") or not out.exists():
            return bad(request, res.get("error") or "Fayl tayyorlanmadi.")
        body = out.read_bytes()
    r = HttpResponse(body, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    r["Content-Disposition"] = content_disposition_header(True, f"{res['name']}_{timezone.localtime():%Y-%m-%d_%H%M}.xlsx")
    return r


@nsi_api(["GET"])
def original_file(request, kind):
    """Asl Excel. Hamma bo'limiga ruxsati bor — fayl o'zi (bayt-ma-bayt), aks holda faqat o'z varaqlari / qatorlari."""
    if kind not in xls.SHEETS:
        return bad(request, "Fayl topilmadi.", 404)
    secs = [s for s in sections_of(request.user) if xls.SECTION_KIND[s] == kind]
    if not secs:
        return bad(request, "Bu bo'limga ruxsatingiz yo'q.", 403)
    batch = Batch.objects.filter(kind=kind).first()
    if not batch or not Path(batch.path).exists():
        return bad(request, "Bu fayl hali yuklanmagan.", 404)
    if len(secs) == sum(k == kind for k in xls.SECTION_KIND.values()):
        body = Path(batch.path).read_bytes()
    else:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "o.xlsx"
            res = run_job({"job": "original", "kind": kind, "sections": secs, "out": str(out)})
            if res.get("error") or not out.exists():
                return bad(request, res.get("error") or "Fayl tayyorlanmadi.")
            body = out.read_bytes()
    r = HttpResponse(body, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    r["Content-Disposition"] = content_disposition_header(True, batch.filename)
    return r


# ------------------------------------------------------------------ dostup
def access_payload(a):
    return {"id": a.pk, "user_id": a.user_id, "username": a.user.username, "name": name_of(a.user), "first_name": a.user.first_name, "last_name": a.user.last_name,
            "level": a.level, "sections": a.sections, "note": a.note, "active": a.user.is_active, "last_login": a.user.last_login, "ack_at": a.ack_at}


def clean_access(data, acc):
    if data.get("level", acc.level) not in dict(Access.LEVELS):
        raise services.Bad("Daraja noto'g'ri.")
    acc.level = data.get("level", acc.level)
    if "sections" in data:
        acc.sections = [s for s in SECTIONS if s in (data["sections"] or [])]
    if "note" in data:
        acc.note = str(data["note"] or "")[:200]
    if acc.level != Access.MANAGER and not acc.sections:
        raise services.Bad("Kamida bitta bo'limni tanlang.")


@nsi_api(["GET", "POST"], [IsManager])
def users(request):
    if request.method == "GET":
        return Response([access_payload(a) for a in Access.objects.select_related("user").order_by("user__username")])
    d, password = request.data, None
    try:
        with transaction.atomic():
            ex = str(d.get("existing") or "").strip()
            if ex:
                user = User.objects.filter(username__iexact=ex).first()
                if not user:
                    raise services.Bad("Bunday login topilmadi.")
                if Access.objects.filter(user=user).exists():
                    raise services.Bad("Bu loginda NSI ruxsati bor.")
            else:
                from zona.models import Profile
                username = str(d.get("username") or "").strip().lower().replace(" ", ".")[:150]
                if len(username) < 3:
                    raise services.Bad("Login kamida 3 belgi bo'lsin.")
                if User.objects.filter(username__iexact=username).exists():
                    raise services.Bad("Bunday login bor.")
                password = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyzACDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(12))
                user = User.objects.create_user(username=username, password=password, first_name=str(d.get("first_name") or "")[:150],
                                                last_name=str(d.get("last_name") or "")[:150])
                Profile.objects.update_or_create(user=user, defaults={"role": Profile.NSI})
            acc = Access(user=user, level=Access.EDITOR)
            clean_access(d, acc)
            acc.save()
    except services.Bad as e:
        return bad(request, str(e))
    return Response({**access_payload(acc), "password": password}, status=201)  # parol faqat shu javobda, saqlanmaydi


@nsi_api(["PATCH", "DELETE"], [IsManager])
def user_detail(request, pk):
    from zona.auth import revoke_all
    from zona.permissions import role_of
    acc = Access.objects.select_related("user").filter(pk=pk).first()
    if not acc:
        return bad(request, "Topilmadi.", 404)
    u = acc.user
    if request.method == "DELETE":
        restricted = role_of(u) == "nsi"
        acc.delete()
        if restricted:  # tarix saqlanadi: login o'chirilmaydi, bloklanadi
            u.is_active = False
            u.save(update_fields=["is_active"])
            revoke_all(u)
        return Response(status=204)
    try:
        clean_access(request.data, acc)
    except services.Bad as e:
        return bad(request, str(e))
    acc.save()
    password = None
    if role_of(u) == "nsi":  # boshqa modul foydalanuvchisining logini bu yerdan o'zgartirilmaydi
        for f in ("first_name", "last_name"):
            if f in request.data:
                setattr(u, f, str(request.data[f] or "")[:150])
        if "active" in request.data:
            u.is_active = bool(request.data["active"])
        if request.data.get("reset"):
            password = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyzACDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(12))
            u.set_password(password)
        u.save()
        if password or not u.is_active:
            revoke_all(u)
    return Response({**access_payload(acc), "password": password})
