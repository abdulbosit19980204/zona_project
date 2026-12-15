"""Modullarni o'chirish-yoqish. Holatni boshqaruv markazi yozadi (modules.json), sayt faqat o'qiydi.

Fayl yo'q yoki buzilgan bo'lsa — hamma modul yoqilgan (sayt hech qachon fayl sababli yopilib qolmaydi).
O'chirilgan modul: API'si 503 «Modul o'chirilgan», menyuda ko'rinmaydi; ma'lumoti o'chirilmaydi.
Login, sozlamalar, foydalanuvchilar va qo'llanma — asosiy qism, o'chirilmaydi.
"""
import json
import os
from pathlib import Path

from django.conf import settings
from django.http import JsonResponse

# kalit: (nomi, API yo'llari). Har modulga kirish — foydalanuvchiga alohida beriladi (ko'rish / tahrirlash / to'liq).
ZONA_PATHS = ("/api/events/", "/api/search/", "/api/ai/", "/api/staff/", "/api/export.xlsx", "/api/knowledge/", "/api/bot/ask/",
              "/api/departments/", "/api/teams/", "/api/members/", "/api/team-contacts/", "/api/authorities/", "/api/systems/",
              "/api/zones/", "/api/processes/", "/api/roles/", "/api/tasks/", "/api/edge-cases/", "/api/synonyms/", "/api/approvals/")
MODULES = {
    "zona": ("Mas'uliyat platformasi", ZONA_PATHS),  # /api/state/ — o'zi tekshiradi (ruxsatsizga bo'sh tuzilma)
    "support": ("Support bot", ("/api/support/", "/api/home/", "/api/onec/")),
    "prbc": ("PRBC integratsiya", ("/api/prbc/",)),
    "nsi": ("NSI tozalash", ("/api/nsi/",)),
    "inventory": ("IT inventarizatsiya", ("/api/inventory/",)),
    "qrdrive": ("QR Drive", ()),  # alohida servis: markaz servislarini to'xtatadi
    "aiusage": ("AI sarfi", ("/api/aiusage/",)),
}
_cache = {"mtime": None, "path": None, "data": {}}


def path():
    return Path(os.environ.get("ZONA_MODULES_FILE") or Path(str(settings.DATABASES["default"]["NAME"])).parent / "modules.json")


def states():
    """{kalit: True/False} — hamma modul uchun (noma'lum = yoqilgan)."""
    p = path()
    try:
        mtime = p.stat().st_mtime_ns
    except OSError:
        return {k: True for k in MODULES}
    if _cache["mtime"] != mtime or _cache["path"] != p:
        try:
            raw = json.loads(p.read_text("utf-8")).get("modules") or {}
        except (OSError, ValueError, AttributeError):
            raw = {}
        _cache.update(mtime=mtime, path=p, data={k: bool((raw.get(k) or {}).get("enabled", True)) for k in MODULES})
    return dict(_cache["data"])


def enabled(key):
    return states().get(key, True)


VIEW, EDIT, FULL = "view", "edit", "full"
LEVELS = (VIEW, EDIT, FULL)
LEVEL_RANK = {None: 0, VIEW: 1, EDIT: 2, FULL: 3}
# Rol — andoza: modullari umuman yozilmagan profilga shu kirish beriladi. Paneldan saqlangan foydalanuvchida har modul
# aniq yoziladi ({modul: daraja yoki null}) — belgilanmagan modul yopiq.
ROLE_DEFAULTS = {"inventory": {"inventory": EDIT}, "nsi": {"nsi": EDIT}, "aiusage": {"aiusage": VIEW},
                 "viewer": {"zona": VIEW, "support": VIEW, "aiusage": VIEW}, "editor": {"zona": EDIT, "support": EDIT, "aiusage": VIEW}}


# Hammaga ochiq (egasi 15.12): har faol foydalanuvchiga kamida shu daraja — profilda yopilgan bo'lsa ham. AI sarfi «ko'rish» —
# faqat o'z qurilmalari va sarfi (/my-ai); hamma qurilma va akkauntlar baribir «to'liq» darajada.
OPEN_TO_ALL = {"aiusage": VIEW}


def explicit(levels_):
    """Saqlash uchun: har modul aniq (yo'q — null), shunda bo'sh ro'yxat «rol andozasi» deb o'qilmaydi."""
    return {k: (levels_ or {}).get(k) for k in MODULES}


def _profile(user):
    p = getattr(user, "zona_profile", None)
    if p is None:
        from .models import Profile
        p = Profile.objects.filter(user=user).first()
    return p


def is_admin(user):
    """Butun tizim administratori: superuser yoki «admin» roli — hamma modulda to'liq."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    p = _profile(user)
    return bool(p and p.role == "admin")


def normalize(raw, role=None):
    """Profile.modules → {kalit: daraja}. Eski ro'yxat ko'rinishi — rolga qarab daraja. Noma'lum kalit / daraja tashlanadi."""
    if isinstance(raw, list):
        lvl = EDIT if role == "editor" else VIEW if role == "viewer" else EDIT
        raw = {k: (ROLE_DEFAULTS.get(role, {}).get(k) or lvl) for k in raw}
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if k in MODULES and v in LEVELS}


def levels(user, floor=True):
    """{modul: daraja yoki None} — shu foydalanuvchining har modulga kirishi (modul o'chirilganini hisobga olmaydi).
    floor=False — hammaga ochiq daraja (OPEN_TO_ALL) qo'shilmaydi: moduldan tashqari yo'llar huquqi shu bilan hisoblanadi,
    aks holda AI sarfi ochiqligi yopiq akkauntga umumiy API'larni ham ochib yuborardi."""
    if not user or not getattr(user, "is_authenticated", False) or not user.is_active:
        return {k: None for k in MODULES}
    if is_admin(user):
        return {k: FULL for k in MODULES}
    p = _profile(user)
    got = normalize(p.modules, p.role) if p else {}
    if p and not p.modules:
        got = dict(ROLE_DEFAULTS.get(p.role, {}))
    out = {k: got.get(k) for k in MODULES}
    for k, lvl in (OPEN_TO_ALL.items() if floor else ()):
        if LEVEL_RANK[out.get(k)] < LEVEL_RANK[lvl]:
            out[k] = lvl
    return out


def level(user, key):
    return levels(user).get(key)


def allowed(user, key, need=VIEW):
    """Foydalanuvchida shu modulda kamida `need` darajasi bormi (administrator — hammasi). Ruxsat berilmagan — yo'q."""
    return LEVEL_RANK[level(user, key)] >= LEVEL_RANK[need]


def user_states(user):
    """Menyu uchun: modul yoqilgan VA shu foydalanuvchiga ruxsat etilgan."""
    lv = levels(user)
    return {k: v and lv.get(k) is not None for k, v in states().items()}


def user_access(user):
    """Frontend uchun: {modul: daraja yoki None} — o'chirilgan modul None."""
    lv, st = levels(user), states()
    return {k: (lv.get(k) if st.get(k, True) else None) for k in MODULES}


def module_of(url):
    for key, (_, prefixes) in MODULES.items():
        if any(url.startswith(p) for p in prefixes):
            return key
    return None


def modules_view(request):
    """Ochiq: qaysi modul yoqilgan (sir emas) — mustaqil sahifalar (/nsi, /inventory) va menyu uchun."""
    s = states()
    return JsonResponse({"modules": [{"key": k, "label": v[0], "enabled": s[k]} for k, v in MODULES.items()]})


class ModulesMiddleware:
    """O'chirilgan modul API'siga so'rov — 503 (WebSocket bu yerdan o'tmaydi; ular modul ichida tekshiriladi)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        key = module_of(request.path)
        if key and not enabled(key):
            return JsonResponse({"detail": f"«{MODULES[key][0]}» moduli vaqtincha o'chirilgan.", "module": key, "disabled": True}, status=503)
        return self.get_response(request)


class UserModulesMiddleware:
    """Foydalanuvchiga ruxsat etilmagan modul API'si — 403. Darajani (ko'rish / tahrirlash / to'liq) har API o'zi tekshiradi:
    zona.permissions.has_role so'rov modulidagi darajaga qaraydi. Kirish: sessiya yoki JWT (qurilma / bot tokenlari bu yerda
    tekshirilmaydi — ular o'z tekshiruvidan o'tadi)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        key = None if request.path.startswith(PUBLIC_PATHS) else module_of(request.path)
        if key:
            user = getattr(request, "user", None)
            if not (user and user.is_authenticated) and request.headers.get("Authorization", "").startswith("Bearer "):
                try:
                    from rest_framework.request import Request
                    from rest_framework_simplejwt.authentication import JWTAuthentication
                    res = JWTAuthentication().authenticate(Request(request))
                    user = res[0] if res else None
                except Exception:  # noqa: BLE001 — JWT emas (masalan qurilma tokeni): DRF o'zi tekshiradi
                    user = None
            if user and user.is_authenticated:
                lvl = level(user, key)
                if lvl is None:
                    return JsonResponse({"detail": f"«{MODULES[key][0]}» moduliga ruxsatingiz yo'q. Administratorga murojaat qiling.", "module": key}, status=403)
        return self.get_response(request)


# Hammaga ochiq (token bilan) — modul ruxsati so'ralmaydi
PUBLIC_PATHS = ("/api/inventory/public/",)


def grant(user, key, lvl):
    """Modul ichida (inventarizatsiya / NSI) dostup berilganda — foydalanuvchining shu modul darajasini yozadi
    (boshqa modullariga tegmaydi). lvl=None — olib tashlaydi. Administrator — o'zgarmaydi."""
    if not user or is_admin(user) or key not in MODULES:
        return
    p = _profile(user)
    if p is None:
        from .models import Profile
        p, _ = Profile.objects.get_or_create(user=user, defaults={"modules": explicit({})})
    cur = normalize(p.modules, p.role) if p.modules else dict(ROLE_DEFAULTS.get(p.role, {}))
    if lvl is None:
        cur.pop(key, None)
    else:
        cur[key] = lvl
    cur = explicit(cur)
    if cur != p.modules:
        p.modules = cur
        p.save(update_fields=["modules"])
