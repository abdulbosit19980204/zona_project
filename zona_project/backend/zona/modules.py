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

# kalit: (nomi, API yo'llari)
MODULES = {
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


def allowed(user, key):
    """Foydalanuvchiga modul ruxsat etilganmi: administrator — hammasi; profil.modules bo'sh — hammasi (rol bo'yicha)."""
    if not user or not getattr(user, "is_authenticated", False) or user.is_superuser:
        return True
    p = getattr(user, "zona_profile", None)
    if p is None:
        from .models import Profile
        p = Profile.objects.filter(user=user).first()
    if p is None or p.role == "admin" or not p.modules:
        return True
    return key in p.modules


def user_states(user):
    """Menyu uchun: modul yoqilgan VA shu foydalanuvchiga ruxsat etilgan."""
    return {k: v and allowed(user, k) for k, v in states().items()}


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
    """Foydalanuvchiga ruxsat etilmagan modul API'si — 403. Kirish: sessiya yoki JWT (qurilma / bot tokenlari bu yerda tekshirilmaydi)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        key = module_of(request.path)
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
            if user and user.is_authenticated and not allowed(user, key):
                return JsonResponse({"detail": f"«{MODULES[key][0]}» moduliga ruxsatingiz yo'q. Administratorga murojaat qiling.", "module": key}, status=403)
        return self.get_response(request)
