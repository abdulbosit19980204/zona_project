"""/api/auth/prbc/ — PRBC orqali panelga kirish (prbc.login). Kirmaganlar uchun ochiq, urinishlar soni cheklangan."""
from django.core.cache import cache
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from zona.api import zona_api
from zona.auth import issue_tokens
from zona.serializers import user_payload

from . import login as L
from .client import PrbcError
from .models import Connection

MAX_ATTEMPTS, LOCK_SECONDS = 8, 900   # parol: bir IP + telefon uchun (panel loginidagi kabi)
MAX_STARTS, START_WINDOW = 60, 600    # Telegram tasdig'i: bir IP 10 daqiqada (ofis bitta IP ortida bo'lsa ham yetadi)


def _ip(request):
    return request.META.get("REMOTE_ADDR", "")


def _limited(key, limit, window):
    n = cache.get(key, 0)
    if n >= limit:
        return True
    cache.set(key, n + 1, window)
    return False


def _bad(message, code=status.HTTP_400_BAD_REQUEST, **extra):
    return Response({"detail": message, **extra}, status=code)


def _closed():
    return not Connection.get().login_enabled


def _session(user, how):
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    return Response({**issue_tokens(user), "user": user_payload(user), "how": how})


@zona_api(["GET"], [AllowAny])
def info(request):
    """Kirish sahifasi uchun: PRBC orqali kirish yoqilganmi."""
    c = Connection.get()
    return Response({"enabled": bool(c.login_enabled), "password": True, "telegram": True})


@zona_api(["POST"], [AllowAny])
def password(request):
    """{phone, password[, link]} -> {access, refresh, user}. link=true (panelga kirgan bo'lsa) — faqat bog'laydi."""
    if _closed():
        return _bad("PRBC orqali kirish o'chirilgan.", status.HTTP_403_FORBIDDEN)
    phone = str(request.data.get("phone", "")).strip()
    pwd = str(request.data.get("password", ""))
    if not phone or not pwd:
        return _bad("Telefon (login) va parolni kiriting.")
    key = f"prbc:login:{_ip(request)}:{phone.lower()}"
    if cache.get(key, 0) >= MAX_ATTEMPTS:
        return _bad("Juda ko'p urinish. 15 daqiqadan keyin qayta urinib ko'ring.", status.HTTP_429_TOO_MANY_REQUESTS)
    try:
        profile = L.verify_password(phone, pwd)
    except L.LoginRefused as e:
        cache.set(key, cache.get(key, 0) + 1, LOCK_SECONDS)
        return _bad(str(e), code_name=e.code)
    except PrbcError as e:
        return _bad(str(e), status.HTTP_502_BAD_GATEWAY)
    cache.delete(key)
    return _finish(request, profile)


@zona_api(["POST"], [AllowAny])
def web_start(request):
    """Telegram (PRBC bot) orqali kirish: -> {ticket, deep_link, expires_in}. deep_link — QR va «Telegram'da ochish»."""
    if _closed():
        return _bad("PRBC orqali kirish o'chirilgan.", status.HTTP_403_FORBIDDEN)
    if _limited(f"prbc:webstart:{_ip(request)}", MAX_STARTS, START_WINDOW):
        return _bad("Juda ko'p urinish. Birozdan keyin qayta urinib ko'ring.", status.HTTP_429_TOO_MANY_REQUESTS)
    try:
        return Response(L.web_start())
    except PrbcError as e:
        return _bad(str(e), status.HTTP_502_BAD_GATEWAY)


@zona_api(["POST"], [AllowAny])
def web_poll(request):
    """{ticket[, link]} -> {status: pending | expired} yoki {status: approved, access, refresh, user}."""
    if _closed():
        return _bad("PRBC orqali kirish o'chirilgan.", status.HTTP_403_FORBIDDEN)
    try:
        state, profile = L.web_poll(str(request.data.get("ticket", "")))
    except PrbcError as e:
        return _bad(str(e), status.HTTP_502_BAD_GATEWAY)
    if state != "approved":
        return Response({"status": state})
    resp = _finish(request, profile)
    if resp.status_code < 400:
        resp.data = {"status": "approved", **resp.data}
    return resp


def _finish(request, profile):
    """Tasdiqlangan PRBC profili: link=true va panelga kirgan — bog'lash; aks holda — kirish."""
    try:
        if request.data.get("link"):
            if not (request.user and request.user.is_authenticated):
                return _bad("Bog'lash uchun avval panelga kiring.", status.HTTP_401_UNAUTHORIZED)
            person = L.link_user(request.user, profile)
            return Response({"linked": True, "person": {"id": person.pk, "full_name": person.full_name},
                             "user": user_payload(request.user)})
        user, how = L.resolve_user(profile)
    except L.LoginRefused as e:
        return _bad(str(e), status.HTTP_403_FORBIDDEN, code_name=e.code)
    return _session(user, how)

