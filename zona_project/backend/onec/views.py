"""1C ulanishi sozlamalari API (/api/onec/...). Faqat Zona administratori. Parol faqat yoziladi — javobda yo'q."""
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from zona.api import zona_api
from zona.crypto import encrypt
from zona.permissions import IsZonaAdmin

from .client import ALLOWED, WRITES, Client
from .models import Connection

ADMIN = [IsZonaAdmin]


def _actor(request):
    return request.user.get_username() if request.user and request.user.is_authenticated else ""


def payload(c):
    return {"code": c.code, "name": c.name, "base_url": c.base_url, "login": c.login, "password_set": bool(c.password_enc),
            "enabled": c.enabled, "ready": c.ready, "checked_at": c.checked_at, "check_ok": c.check_ok,
            "check_ms": c.check_ms, "check_error": c.check_error, "updated_at": c.updated_at, "updated_by": c.updated_by}


@zona_api(["GET"], ADMIN)
def connections(request):
    rows = [payload(c) for c in Connection.ensure()]
    return Response({"connections": rows, "allowed": sorted(ALLOWED), "blocked": sorted(WRITES)})


@zona_api(["PATCH"], ADMIN)
def connection(request, code):
    Connection.ensure()
    c = Connection.objects.filter(code=code).first()
    if c is None:
        return Response({"detail": "Bunday 1C bazasi yo'q"}, status=status.HTTP_404_NOT_FOUND)
    d = request.data
    if "base_url" in d:
        url = str(d["base_url"] or "").strip().rstrip("/")
        if not url.startswith(("https://", "http://")):
            return Response({"detail": "Manzil https:// bilan boshlanishi kerak"}, status=status.HTTP_400_BAD_REQUEST)
        c.base_url = url[:200]
    if "login" in d:
        c.login = str(d["login"] or "").strip()[:120]
    if d.get("password"):  # bo'sh — o'zgarmaydi
        c.password_enc = encrypt(str(d["password"]))
        c.check_ok, c.check_error = None, ""
    if d.get("clear_password"):
        c.password_enc = ""
        c.check_ok, c.check_error = None, ""
    if "enabled" in d:
        c.enabled = bool(d["enabled"])
    c.updated_by = _actor(request)[:150]
    c.save()
    return Response(payload(c))


@zona_api(["POST"], ADMIN)
def check(request, code):
    """«Ulanishni tekshirish»: 1C `ping` — javob vaqti va xato matni (yoqilmagan bo'lsa ham tekshiriladi)."""
    Connection.ensure()
    c = Connection.objects.filter(code=code).first()
    if c is None:
        return Response({"detail": "Bunday 1C bazasi yo'q"}, status=status.HTTP_404_NOT_FOUND)
    ok, ms, error = Client(c).ping()
    c.checked_at, c.check_ok, c.check_ms, c.check_error = timezone.now(), ok, ms, error[:300]
    c.save(update_fields=["checked_at", "check_ok", "check_ms", "check_error"])
    return Response({**payload(c), "ok": ok, "ms": ms, "error": error})
