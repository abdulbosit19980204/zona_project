"""PRBC orqali panelga kirish (egasi 15.12): faqat PRBC'da ro'yxatdan o'tgan va faol xodim kiradi.

Usullar (ikkalasi ham PRBC'ning o'z autentifikatsiyasi — biz parol yoki PRBC tokenini saqlamaymiz):
  1. telefon (yoki PRBC login) + parol — POST /auth/login/;
  2. Telegram — PRBC'ning QR/havola tasdig'i: /auth/web-login/start/ -> odam @prbc_bot Mini App'da «Tasdiqlash»ni bosadi ->
     /auth/web-login/poll/ «approved» + tokenlar. `browser_secret` faqat serverda (kesh, 5 daqiqa); brauzerga alohida tasodifiy
     `ticket` beriladi — QR'dagi nonce'ni ko'rgan boshqa odam kirishni o'g'irlay olmaydi.
PRBC'da OAuth/OpenID provayderi yo'q (Google kabi yo'naltirish imkoni yo'q) — shu ikki usul PRBC beradigan hamma usullar.

Tekshiruvdan keyin PRBC sessiyasi yopiladi (/auth/logout/), profil bo'yicha panel foydalanuvchisi topiladi:
  PRBC kadri (Profile.person.prbc_user) -> telefon (profil telefoni, yagona bo'lsa) -> yangi akkaunt (modullar yopiq,
  administrator ruxsat beradi; sozlamada o'chirsa bo'ladi)."""
import logging
import secrets

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from .client import Client, PrbcError, _find_tokens, error_text
from .models import Connection, Person
from .people import name_key, phone9

log = logging.getLogger("prbc")
WEB_TTL = 300  # PRBC'ning o'zi ham 5 daqiqa beradi


class LoginRefused(Exception):
    """Kirish rad etildi — matn foydalanuvchiga ko'rsatiladi."""

    def __init__(self, message, code="refused"):
        super().__init__(message)
        self.code = code


def _client():
    return Client(Connection.get())


def _http(client, method, path, body=None, token=None):
    return client._http(method, path, body=body, token=token)


# ---------------------------------------------------------------- PRBC bilan tekshirish
def verify_password(phone, password, client=None):
    """PRBC telefon/login + parol -> PRBC profili. Noto'g'ri bo'lsa LoginRefused."""
    client = client or _client()
    status, data = _http(client, "POST", "/auth/login/", {"phone": phone, "password": password})
    access, refresh = _find_tokens(data)
    if status >= 400 or not access:
        if status in (400, 401):
            raise LoginRefused("PRBC: telefon (login) yoki parol noto'g'ri.", "bad_credentials")
        if status == 403:  # masalan «Account is disabled» — PRBC'ning o'z sababi
            raise LoginRefused(f"PRBC kirishni rad etdi: {error_text(data, status)}", "prbc_refused")
        raise PrbcError(f"PRBC kirish xatosi: {error_text(data, status)}", status, data)
    return _profile_and_close(client, access, refresh)


def web_start(client=None):
    """Telegram (PRBC bot) tasdig'ini boshlash -> {ticket, deep_link, expires_in}."""
    client = client or _client()
    status, data = _http(client, "POST", "/auth/web-login/start/", {})
    if status >= 400 or not isinstance(data, dict) or not data.get("nonce") or not data.get("browser_secret"):
        raise PrbcError(f"PRBC Telegram kirishi ishlamadi: {error_text(data, status)}", status, data)
    ttl = min(int(data.get("expires_in") or WEB_TTL), WEB_TTL)
    ticket = secrets.token_urlsafe(32)
    cache.set(f"prbc:weblogin:{ticket}", {"nonce": data["nonce"], "secret": data["browser_secret"]}, ttl + 30)
    return {"ticket": ticket, "deep_link": data.get("deep_link") or "", "expires_in": ttl}


def web_poll(ticket, client=None):
    """-> ("pending" | "expired", None) yoki ("approved", PRBC profili). Tasdiqlangan ticket bir marta ishlaydi."""
    key = f"prbc:weblogin:{ticket}"
    box = cache.get(key) if ticket else None
    if not box:
        return "expired", None
    if not cache.add(f"prbc:weblogin-poll:{ticket}", 1, 1):  # bitta ticket bilan PRBC'ga soniyasiga ko'pi bilan 1 so'rov
        return "pending", None
    client = client or _client()
    status, data = _http(client, "POST", "/auth/web-login/poll/", {"nonce": box["nonce"], "browser_secret": box["secret"]})
    state = (data or {}).get("status") if isinstance(data, dict) else None
    if status >= 400 or state == "expired":
        cache.delete(key)
        return "expired", None
    if state != "approved":
        return "pending", None
    cache.delete(key)
    access, refresh = _find_tokens(data)
    if not access:
        raise PrbcError("PRBC tasdiqladi, lekin token bermadi.", status, None)
    return "approved", _profile_and_close(client, access, refresh)


def _profile_and_close(client, access, refresh):
    """Tokenlar faqat profilni o'qish uchun: keyin PRBC sessiyasi yopiladi (bizda PRBC tokeni qolmaydi)."""
    try:
        status, profile = _http(client, "GET", "/auth/profile/", token=access)
        if status >= 400 or not isinstance(profile, dict) or not profile.get("id"):
            raise PrbcError(f"PRBC profilini o'qib bo'lmadi: {error_text(profile, status)}", status, profile)
        return profile
    finally:
        if refresh:
            try:
                _http(client, "POST", "/auth/logout/", {"refresh": refresh}, token=access)
            except PrbcError:
                pass


# ---------------------------------------------------------------- profil -> panel foydalanuvchisi
def inactive_reason(profile):
    """PRBC'da faol emas (bloklangan / onboarding tugamagan) — sabab matni; faol bo'lsa None."""
    if profile.get("is_active") is False:
        return "PRBC akkaunti o'chirilgan."
    ba = profile.get("business_active")
    if isinstance(ba, bool):
        return None if ba else "PRBC akkaunti hali faollashtirilmagan (onboarding tugamagan)."
    if isinstance(ba, dict):
        flag = next((ba[k] for k in ("active", "is_active", "ok", "value") if k in ba), None)
        if flag is False:
            reason = ba.get("reason") or ""
            return "PRBC akkaunti hali faollashtirilmagan" + (f": {reason}" if reason else " (onboarding tugamagan).")
    return None


def full_name_of(profile):
    emp = profile.get("employee") if isinstance(profile.get("employee"), dict) else {}
    name = " ".join(x for x in (profile.get("last_name"), profile.get("first_name")) if x).strip()
    return (profile.get("full_name") or emp.get("full_name") or name or profile.get("username") or "").strip()


def _person_for(profile):
    """PRBC user id bo'yicha kadr; yo'q bo'lsa yaratiladi (ro'yxat sinxroni keyin shu yozuvni to'ldiradi)."""
    pid = int(profile["id"])
    person = Person.objects.filter(prbc_user=pid).first()
    if person:
        return person
    emp = profile.get("employee") if isinstance(profile.get("employee"), dict) else {}
    name = full_name_of(profile) or f"PRBC #{pid}"
    return Person.objects.create(prbc_user=pid, full_name=name[:200], name_key=name_key(name),
                                 position=str(emp.get("position") or "")[:200], phone=str(profile.get("phone") or "")[:32],
                                 sources=["login"])


@transaction.atomic
def resolve_user(profile, conn=None):
    """PRBC profili -> panel foydalanuvchisi (User). Rad etilsa LoginRefused."""
    from zona.models import Profile
    conn = conn or Connection.get()
    reason = inactive_reason(profile)
    if reason:
        raise LoginRefused(reason, "inactive")
    pid = int(profile["id"])
    person = Person.objects.filter(prbc_user=pid).first()
    if person and person.status == Person.LEFT:
        raise LoginRefused("PRBC kadrlarida ishdan bo'shagan deb belgilangan — kirish yopiq.", "left")

    pr = (Profile.objects.select_related("user").filter(person__prbc_user=pid).first() if person else None)
    how = "person"
    if pr is None:
        pr, how = _match_unlinked(profile, person), "phone"
    if pr is None:
        if not conn.login_autocreate:
            raise LoginRefused("PRBC akkauntingiz panelga bog'lanmagan. Administrator sizga akkaunt bog'lashi kerak.",
                               "not_linked")
        pr, how = _create_user(profile), "created"
    user = pr.user
    if not user.is_active:
        raise LoginRefused("Panel akkauntingiz o'chirilgan. Administratorga murojaat qiling.", "disabled")
    if pr.person_id is None:
        pr.person = person or _person_for(profile)
        pr.save(update_fields=["person"])
    log.info("prbc login: prbc_user=%s -> user=%s (%s)", pid, user.pk, how)
    return user, how


LINK_FIRST = ("Panelda sizga o'xshash akkaunt bor, lekin u PRBC'ga bog'lanmagan. Avval panel login-parolingiz bilan kiring "
              "va «Profil → PRBC akkauntini bog'lash»ni bosing (yoki administrator bog'lab qo'ysin).")


def _match_unlinked(profile, person):
    """Bog'lanmagan panel akkaunti: telefon (yagona) va ism (familiya + ism) ikkalasi mos bo'lsa — shu akkaunt.
    Telefonni foydalanuvchi o'zi o'zgartira oladi, shuning uchun faqat telefon yetmaydi: telefon yoki ism mos, ikkinchisi
    mos emas — yangi akkaunt ochilmaydi (ikki nusxa bo'lmasin), o'zi bog'lashi so'raladi."""
    from zona.models import Profile
    from .people import same_person
    name = full_name_of(profile)
    free = [x for x in Profile.objects.select_related("user").filter(user__is_active=True)
            if x.person_id is None or (person and x.person_id == person.pk)]
    p9 = phone9(profile.get("phone"))
    by_phone = [x for x in free if p9 and phone9(x.phone) == p9]
    if len(by_phone) == 1:
        if name and same_person(name, by_phone[0].user.get_full_name()):
            return by_phone[0]
        raise LoginRefused(LINK_FIRST, "link_required")
    if name and any(x.user.get_full_name() and same_person(name, x.user.get_full_name()) for x in free):
        raise LoginRefused(LINK_FIRST, "link_required")
    return None


def _create_user(profile):
    from zona.models import Profile
    from zona.modules import explicit
    User = get_user_model()
    pid = int(profile["id"])
    base = f"prbc{pid}"
    username, n = base, 1
    while User.objects.filter(username=username).exists():
        n += 1
        username = f"{base}_{n}"
    first, last = str(profile.get("first_name") or "")[:150], str(profile.get("last_name") or "")[:150]
    if not (first or last):
        parts = full_name_of(profile).split()
        last, first = (parts[0] if parts else "")[:150], " ".join(parts[1:2])[:150]
    user = User(username=username, first_name=first, last_name=last, email=str(profile.get("email") or "")[:254])
    user.set_unusable_password()
    user.save()
    person = _person_for(profile)
    tg = str(profile.get("telegram_username") or "").lstrip("@")
    return Profile.objects.create(user=user, role=Profile.VIEWER, modules=explicit({}), person=person,
                                  phone=str(profile.get("phone") or "")[:40], telegram=tg[:64],
                                  position=(person.position or "")[:120], note=f"PRBC orqali kirgan ({timezone.localdate():%d.%m.%Y})")


@transaction.atomic
def link_user(user, profile):
    """Panelga kirgan foydalanuvchi o'z PRBC akkauntini bog'laydi — keyin PRBC orqali shu akkauntga kiradi."""
    from zona.models import Profile
    reason = inactive_reason(profile)
    if reason:
        raise LoginRefused(reason, "inactive")
    person = _person_for(profile)
    other = Profile.objects.filter(person=person).exclude(user=user).select_related("user").first()
    if other:
        raise LoginRefused(f"Bu PRBC akkaunti boshqa panel foydalanuvchisiga ({other.user.username}) bog'langan.", "taken")
    pr = Profile.objects.filter(user=user).first()
    if pr is None:
        from zona.modules import explicit
        pr = Profile.objects.create(user=user, modules=explicit({}))
    pr.person = person
    pr.save(update_fields=["person"])
    return person
