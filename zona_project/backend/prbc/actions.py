"""Bot PRBC'da o'zi bajara oladigan amallar katalogi — har biri alohida ruxsat bilan (standart: o'chiq).

O'chiq amal: bot muammoni aniqlaydi, javobda nima topilganini va nima qilish kerakligini yozadi, savol mutaxassisga
o'tadi — PRBC'da hech narsa o'zgarmaydi. Yoqilgan amal: bot o'zi bajaradi va javobda nima qilinganini (oldin → keyin)
batafsil yozadi. Har amal AccessLog'ga oldingi va keyingi holati bilan yoziladi; ``reversible`` bo'lsa panelda
«Ortga qaytarish» bor."""

import contextvars
from contextlib import contextmanager

CATALOG = [
    # --- «Yangi tochka qo'sha olmayapman» (Заявки на точки: «ни одно подключение к 1С», «+» yo'q)
    {"key": "seat", "group": "outlet", "reversible": True,
     "title": "«Integratsiyalar» ruxsati — Xodim",
     "does": "Ruxsati yo'q yoki «Ko'ruvchi» savdo vakiliga «Xodim» darajasini beradi (Ko'ruvchi tochka yarata olmaydi). "
             "Admin va tekshiruvchiga tegilmaydi.",
     "api": "POST /admin/organization-modules/{org}/integration-access/"},
    {"key": "role", "group": "outlet", "reversible": True,
     "title": "Employee roli",
     "does": "Roli umuman yo'q xodimga Employee rolini beradi (butun tashkilot bo'yicha).",
     "api": "POST /auth/admin/users/{id}/roles/"},
    {"key": "node", "group": "outlet", "reversible": True,
     "title": "Guruh bo'limi",
     "does": "Xodimni savol yozilgan Telegram guruhiga mos PRBC bo'limiga qo'shadi (masalan «LOREAL ROP» guruhi → "
             "«LOREAL ROP» bo'limi). Asosiy bo'limi bo'lmasa — shu bo'lim asosiy bo'ladi; bor asosiy bo'lim o'zgarmaydi.",
     "api": "POST /auth/admin/users/{id}/nodes/"},
    {"key": "mapping", "group": "outlet", "reversible": True,
     "title": "1C pozivnoy biriktirish",
     "does": "Xodim yozgan pozivnoyni 1C ro'yxatidan aniq topib, shu bazada (food / nonfood) biriktiradi. To'liq yozilmasa "
             "— mos variantlarni ko'rsatib qayta so'raydi. Boshqa xodimga biriktirilgan pozivnoyga tegmaydi.",
     "api": "PUT /integrations/connections/{id}/employee-mappings/ (to'liq ro'yxat, saqlangach tekshiriladi)"},
    {"key": "refresh_refs", "group": "outlet", "reversible": False,
     "title": "1C ma'lumotnomalarini yangilash",
     "does": "Xodim yozgan pozivnoy 1C ro'yxatida topilmasa — bazaning ma'lumotnomalarini bir marta yangilab, qayta "
             "qidiradi (yangi qo'shilgan savdo vakili). Bir baza uchun soatiga ko'pi bilan bir marta.",
     "api": "POST /integrations/connections/{id}/refresh-refs/?groups=employees"},
    {"key": "telegram_sync", "group": "outlet", "reversible": False,
     "title": "Telegram ma'lumotini yangilash",
     "does": "Savol bergan xodimning Telegram username'i PRBC'dagidan farq qilsa (o'zgartirgan) — PRBC'dagi nusxani "
             "Telegram'dan qayta o'qitadi. Faqat Telegram ma'lumoti (ism, username, rasm) yangilanadi; kirish huquqiga "
             "tegilmaydi.",
     "api": "POST /auth/admin/users/{id}/telegram-sync/"},
    # --- PRBC modullari («PRBC'da vazifalar ko'rinmayapti», «PRBC chat ochilmayapti»)
    {"key": "task_seat", "group": "module", "reversible": True,
     "title": "«Vazifalar» moduli — A'zo",
     "does": "«PRBC'da vazifalar ko'rinmayapti / ochilmayapti» — moduldan ruxsati yo'q xodimga «A'zo» darajasini beradi. "
             "Ruxsati bor bo'lsa — aralashmaydi; menejer/admin darajasiga tegilmaydi.",
     "api": "POST /admin/organization-modules/{org}/task-access/"},
    {"key": "chat_seat", "group": "module", "reversible": True,
     "title": "«Chat» moduli — A'zo",
     "does": "«PRBC chat ochilmayapti» — moduldan ruxsati yo'q xodimga «A'zo» darajasini beradi. Ruxsati bor bo'lsa — "
             "aralashmaydi.",
     "api": "POST /admin/organization-modules/{org}/chat-access/"},
    # --- mijoz arizasi (savolda STIR / JShShIR / 1C kodi)
    {"key": "outlet_resend", "group": "request", "reversible": False,
     "title": "Arizani 1C ga qayta yuborish",
     "does": "Ariza «1C rad etdi» holatida va sababi 1C bazasi band / javob bermagani bo'lsa — arizani 1C ga qayta "
             "yuboradi. Ma'lumot xatosi (bo'linma, ma'lumotnoma) bo'lsa — qayta yubormaydi, nima qilishni yozadi.",
     "api": "POST /integrations/outlet-requests/{id}/send/"},
    {"key": "route_resend", "group": "request", "reversible": False,
     "title": "Mavjud nuqtani marshrutga qayta qo'shish",
     "does": "«Marshrutimga qo'shish» so'rovi 1C da xato bergan va sababi 1C bazasi band / javob bermagani bo'lsa — "
             "so'rovni qayta navbatga qo'yadi. Ma'lumot xatosida qayta yubormaydi.",
     "api": "POST /integrations/route-attachments/{id}/requeue/"},
    # --- «Bu raqam boshqa PRBC akkauntiga bog'langan» (prbc.binding): uchala asosiy amal birga yoqilganda ishlaydi
    {"key": "bind_unlink_old", "group": "binding", "reversible": True,
     "title": "1C xodimini eski akkauntdan uzish",
     "does": "G1–G7 shartlari bajarilganda 1C xodimini eski (1C, «Kutilmoqda», Telegramsiz) akkauntdan uzadi — /staff "
             "dagi «Bog'lanishni uzish». Ortga qaytarishda qayta bog'lanadi.",
     "api": "POST /hr/persons/{id}/unlink/"},
    {"key": "bind_free_phone", "group": "binding", "reversible": True,
     "title": "Eski akkauntdagi raqamni bo'shatish",
     "does": "Eski akkauntning Kirish telefoni maydonini tozalaydi (raqam buzilmaydi; eski qiymat jurnalda saqlanadi). "
             "PRBC bo'sh qiymatni qabul qilmasa — hammasi ortga qaytariladi, mutaxassisga o'tadi.",
     "api": "PATCH /auth/admin/users/{id}/profile/ {phone: \"\"}"},
    {"key": "bind_link_new", "group": "binding", "reversible": True,
     "title": "1C xodimini yangi (Telegram'li) akkauntga bog'lash",
     "does": "1C xodimini xodim Telegram orqali kirgan akkauntga bog'laydi — 1C ma'lumotlari (lavozim, bo'lim) shu "
             "akkauntga o'tadi. Ortga qaytarishda uziladi.",
     "api": "POST /hr/persons/{id}/link/ {employee}"},
    {"key": "bind_set_phone", "group": "binding", "reversible": True,
     "title": "Yangi akkauntga raqamni yozish (ixtiyoriy)",
     "does": "Xodim bot tugmasi orqali tasdiqlagan raqamni yangi akkauntning Kirish telefoniga yozadi. O'chiq bo'lsa — "
             "xodimga «PRBC botida raqamni qayta yuboring» deyiladi.",
     "api": "PATCH /auth/admin/users/{id}/profile/ {phone}"},
    {"key": "bind_archive_old", "group": "binding", "reversible": True,
     "title": "Bo'sh eski akkauntni bloklash (ixtiyoriy)",
     "does": "Bog'lashdan keyin bo'sh qolgan eski akkauntni bloklaydi (o'chirmaydi). Ortga qaytarishda qayta yoqiladi.",
     "api": "POST /auth/admin/users/{id}/active/ {is_active: false}"},
    # --- agent marshruti (N8-2): faqat «Tasdiq bilan (supervayzer)» — PRBC orqali 1C marshrut hujjati muddati
    {"key": "route_extend", "group": "route", "reversible": False, "modes": ["off", "approve"],
     "title": "Marshrut muddatini uzaytirish (supervayzer tasdig'i bilan)",
     "does": "«Marshrut tugagan / nuqtalar chiqmayapti» savolida savol beruvchining muddati tugagan va uzaytiriladigan 1C "
             "marshrut hujjati bo'lsa — yangi tugash sanasi = min(eski tugash + davr uzunligi, eng kech ruxsat etilgan "
             "sana). Kartani agentning supervayzeri oladi (bo'lmasa — admin chati): oldin → keyin sana va hujjat; ✅ "
             "bosilgach bot uzaytiradi. Avtomatik rejimi yo'q.",
     "api": "POST /integrations/route-extensions/ {connection, end_date, documents}"},
    # --- Pro-target (tashqi jamoa, EXT): PRBC'da hech narsa o'zgarmaydi, vazifa ochilmaydi — paket shu guruhda (N8-1)
    {"key": "pt_geotag", "group": "protarget", "reversible": False, "modes": ["off", "auto"],
     "title": "Geoteg — Pro-target'ga to'liq paket",
     "does": "«Geotegni o'zgartirish» savolida bot standart javob o'rniga 4 bandni yig'adi (xato skrinshoti, TT kodi, "
             "lokatsiya, dumaloq video — faqat yetishmaganini so'raydi; savol egasining 30 daqiqa ichidagi rasm / video / "
             "lokatsiyasi shu savolga qo'shiladi). To'liq bo'lsa — guruhda 📦 paket Pro-target @belgisi bilan; 4 ish "
             "soatida hal bo'lmasa — bitta eslatma.",
     "api": "Telegram: shu guruhda xabar (PRBC vazifa ochilmaydi — EXT)"},
    {"key": "pt_moder", "group": "protarget", "reversible": False, "modes": ["off", "auto"],
     "title": "Moderatsiya — Pro-target'ga eslatma",
     "does": "«Nuqta moderatsiyaga yuborildi» savoliga bot odatdagidek javob beradi; agent «hali tasdiqlanmadi» desa — "
             "guruhda 📦 paket (nuqta, kutish vaqti, skrinshot) Pro-target @belgisi bilan; 1 ish soatida hal bo'lmasa — "
             "bitta eslatma.",
     "api": "Telegram: shu guruhda xabar (PRBC vazifa ochilmaydi — EXT)"},
]

# keyingi bosqich: API bor, lekin bot savoldan hali bajarmaydi. Hisobni tasdiqlash (pending -> approve) bu yerda YO'Q:
# xodim PRBC'ga bog'langan guruhga qo'shilganda PRBC o'zi tasdiqlaydi — bot bunga tegmaydi.
PLANNED = []

KEYS = {a["key"] for a in CATALOG}
ACTION_MODES = {a["key"]: tuple(a.get("modes") or ("off", "approve", "auto")) for a in CATALOG}
REVERSIBLE = {a["key"] for a in CATALOG if a["reversible"]}


# Har amal uchun 3 rejim (KOORDINATSIYA L2-1, egasi 29.11: «imkoni boricha, sozlamalar orqali boshqarilsin»):
OFF, APPROVE, AUTO = "off", "approve", "auto"
MODES = (OFF, APPROVE, AUTO)  # o'chiq — faqat aniqlaydi va mas'ulga; tasdiq bilan — mas'ul ✅ bosadi; avtomatik — o'zi
DEFAULT_RULE = {"mode": OFF, "per_hour": 0, "per_day": 0, "work_hours": False, "groups": []}
# bot savolni qayta ishlayotganda: qaysi savol / guruh (guruh cheklovi va jurnal uchun) — runner o'rnatadi
_CTX = contextvars.ContextVar("prbc_action_ctx", default=None)


_APPROVED = contextvars.ContextVar("prbc_action_approved", default=frozenset())


@contextmanager
def context(question=None, group=None):
    """Bot savoli doirasi: allowed() guruh cheklovini shu bo'yicha tekshiradi va «Tasdiq bilan» rejimidagi kerakli
    amallarni ``want`` ga yig'adi (savol uzatilsa — mas'ulga tasdiq kartasi, prbc.approvals). -> doira lug'ati."""
    ctx = {"question": question, "group": group, "want": set()}
    token = _CTX.set(ctx)
    try:
        yield ctx
    finally:
        _CTX.reset(token)


@contextmanager
def approved(keys):
    """Mas'ul ✅ bosgan amallar: shu doirada allowed() ular uchun True (rejim hali ham «Tasdiq bilan» va cheklov yo'q
    bo'lsa). Savol qayta ishlanadi — amallar bajariladi va agentga javob ketadi."""
    token = _APPROVED.set(frozenset(keys or ()))
    try:
        yield
    finally:
        _APPROVED.reset(token)


def off_note(conn, key):
    """Amal bajarilmagani haqidagi izoh (uz, ru): «Tasdiq bilan» — mas'ul tasdiqlasa bot bajaradi; aks holda — mutaxassis."""
    if conn is not None and mode(conn, key) == APPROVE:
        return ("mas'ul tasdiqlasa bot bajaradi", "бот выполнит после подтверждения ответственного")
    return ("avtomatik o'zgartirish o'chiq — mutaxassis bajaradi", "автоматическое изменение выключено — сделает специалист")


def rule(conn, key):
    """Amal qoidasi: rejim, soatlik / kunlik limit (0 — cheksiz), faqat ish vaqtida, guruhlar (bo'sh — hammasi).
    Qoidasi yozilmagan amal — eski «yoqilgan» belgisi (auto_actions: True -> avtomatik)."""
    if conn is None:
        return dict(DEFAULT_RULE)
    rules = getattr(conn, "action_rules", None)
    raw = rules.get(key) if isinstance(rules, dict) else None
    if isinstance(raw, dict):
        r = {**DEFAULT_RULE, **{k: v for k, v in raw.items() if k in DEFAULT_RULE}}
        r["mode"] = r["mode"] if r["mode"] in MODES else OFF
        return r
    acts = getattr(conn, "auto_actions", None)
    legacy = bool(acts.get(key)) if isinstance(acts, dict) else False
    return {**DEFAULT_RULE, "mode": AUTO if legacy else OFF}


def used(key, hours):
    """Bot shu amalni oxirgi `hours` soatda necha marta muvaffaqiyatli bajargani (jurnal bo'yicha)."""
    from django.utils import timezone

    from .models import AccessLog
    since = timezone.now() - timezone.timedelta(hours=hours)
    return AccessLog.objects.filter(action=key, ok=True, source=AccessLog.BOT, at__gte=since).count()


def blocked(conn, key, now=None):
    """Rejim yoqilgan bo'lsa ham hozir bajarib bo'lmaydi — sababi (yoki «»): to'xtatilgan, guruh, ish vaqti, limit."""
    from django.utils import timezone
    if conn is None:
        return "ulanish yo'q"
    if getattr(conn, "actions_paused", False):
        return "hammasi to'xtatilgan"
    r = rule(conn, key)
    ctx = _CTX.get() or {}
    if r["groups"] and ctx.get("group") not in {int(g) for g in r["groups"] if str(g).lstrip("-").isdigit()}:
        return "bu guruhda o'chiq"
    if r["work_hours"]:
        from .control import next_work_moment
        now = now or timezone.now()
        if next_work_moment(conn, now) > now:
            return "ish vaqtidan tashqari"
    if r["per_hour"] and used(key, 1) >= int(r["per_hour"]):
        return f"soatlik limit ({r['per_hour']}) tugadi"
    if r["per_day"] and used(key, 24) >= int(r["per_day"]):
        return f"kunlik limit ({r['per_day']}) tugadi"
    return ""


def mode(conn, key, now=None):
    """Hozirgi amaldagi rejim: qoida rejimi, cheklov (to'xtatilgan / guruh / ish vaqti / limit) bo'lsa — o'chiq."""
    m = rule(conn, key)["mode"]
    if m == OFF or blocked(conn, key, now):
        return OFF
    return m


def allowed(conn, key):
    """Bot amalni hozir o'zi bajarsinmi: rejim «Avtomatik» (cheklov yo'q) yoki «Tasdiq bilan» va mas'ul tasdiqlagan
    (approved doirasi). «Tasdiq bilan» va hali tasdiqlanmagan — bajarilmaydi, savol doirasida «kerak» deb yoziladi.
    Standart — o'chiq."""
    m = mode(conn, key)
    if m == AUTO:
        return True
    if m == APPROVE:
        if key in _APPROVED.get():
            return True
        ctx = _CTX.get()
        if ctx is not None and ctx.get("question"):
            ctx["want"].add(key)
    return False
