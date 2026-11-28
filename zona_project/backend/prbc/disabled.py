"""«Sign-in failed · Account is disabled» — PRBC akkaunti to'xtatilgan: bot PRBC'dan sababini o'qib aniq aytadi.

Xodim PRBC botiga kirmoqchi bo'ladi va «Account is disabled» (akkaunt to'xtatilgan) xatosini ko'radi. Bot (faqat GET):
  1) akkauntni topadi — so'ragan odamning Telegram ID si bo'yicha; skrinshotni boshqa odam (ROP) yuborgan bo'lsa yoki
     topilmasa — matndagi raqam / F.I.Sh. bo'yicha; hech narsa bo'lmasa — bir marta raqam va F.I.Sh. so'raydi;
  2) holatini, qachondan va nima sababdan to'xtatilganini (``blocks``: reason, effective_at, hold) aytadi;
  3) 1C xodimi qaysi akkauntga bog'langanini tekshiradi (/hr/persons/) — boshqa faol akkauntga bog'langan bo'lsa,
     o'sha akkaunt bilan kirish kerakligini aytadi;
  4) kim nima qilishini yozadi. PRBC'da hech narsa o'zgartirilmaydi — qayta yoqish IT mutaxassisi qarori (vazifa bilan).
"""
import logging
import re

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .access import IT, Result, _log, _t, connection, fold, make_client
from .binding import detail, fmt_phone, load_users, phones_in, user_link
from .client import PrbcError, items_of
from .people import phone9, same_person

log = logging.getLogger(__name__)

_RAW = re.compile(r"account\s+is\s+(disabled|blocked|deactivated)|sign[\s-]?in\s+failed", re.I)
# rus/o'zbek matni — PRBC konteksti bilan (ProTarget'ning «Inactive user account» i — boshqa ilova)
_FOLD = re.compile(r"(аккаунт|акаунт|учетн\w*\s+запис\w*|хисоб\w*|профил\w*)\W{0,3}.{0,25}"
                   r"(отключ|заблок|блокл|тухтатил|учирил|o'chiril)")
_CTX = re.compile(r"прбц|prbc|бот")

REASON = {
    "manual": ("PRBC administratori qo'lda to'xtatgan", "остановлен администратором PRBC вручную"),
    "hr": ("1C'da xodim ishdan bo'shatilgan (Kadrlar)", "сотрудник уволен в 1С (Кадры)"),
    "dismissed": ("1C'da xodim ishdan bo'shatilgan (Kadrlar)", "сотрудник уволен в 1С (Кадры)"),
    "left_chat": ("xodim ish guruhidan chiqib ketgan", "сотрудник вышел из рабочей группы"),
    "inactive": ("uzoq vaqt kirilmagan", "долго не было входа"),
    "duplicate": ("bir odamda ikkinchi akkaunt (takror)", "второй аккаунт у одного человека (дубль)"),
}
STATUS = {"disabled": ("To'xtatilgan", "Остановлен"), "pending": ("Kutilmoqda", "Ожидает"), "active": ("Faol", "Активен")}
HEAD = ("🔒 PRBC: «Account is disabled» — tekshirdim.", "🔒 PRBC: «Account is disabled» — проверил.")
ASK = ("Kimning akkaunti ekanini aniqlashim uchun shu xabarga javob qilib xodimning **telefon raqami** va "
       "**ism-familiyasini** yozing.",
       "Чтобы понять, чей это аккаунт, ответьте на это сообщение: **номер телефона** и **ФИО** сотрудника.")


def is_disabled_question(text, ocr=""):
    for s in (text or "", ocr or ""):
        if _RAW.search(s):
            return True
        f = fold(s)
        if _FOLD.search(f) and _CTX.search(f):
            return True
    return False


def _when(value):
    dt = parse_datetime(str(value or "")) if value else None
    if dt is None:
        return ""
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.utc)
    return timezone.localtime(dt).strftime("%d.%m.%Y %H:%M")


def _name(u):
    return (u or {}).get("full_name") or (u or {}).get("telegram_full_name") or ""


def _is_off(u):
    return (u or {}).get("status") == "disabled" or (u or {}).get("is_active") is False


def _asks(question):
    if not question:
        return 0
    from .models import AccessLog
    return AccessLog.objects.filter(question=question, action="disabled_ask").count()


def _strip_name(text):
    """Javobdagi F.I.Sh.: raqam va xizmat so'zlarisiz qolgan matn (2+ so'z bo'lsa)."""
    t = re.sub(r"[\d+()\-]", " ", text or "")
    words = [w for w in re.split(r"\s+", t) if len(w) > 2 and not w.startswith("@")]
    return " ".join(words[:4]) if len(words) >= 2 else ""


def find_account(users, tg_id=None, text="", ocr=""):
    """-> (user, by). Avval raqam (skrinshot/javob), keyin so'ragan odamning Telegram'i (o'zi to'xtatilgan bo'lsa),
    keyin F.I.Sh. (faqat to'xtatilganlar orasidan, aniq bitta)."""
    for p in phones_in(text, ocr):
        hits = [u for u in users if phone9(u.get("phone")) == p]
        off = [u for u in hits if _is_off(u)]
        if len(off) == 1 or len(hits) == 1:
            return (off or hits)[0], "phone"
    mine = next((u for u in users if tg_id and u.get("telegram_id") == tg_id), None)
    if mine is not None and _is_off(mine):
        return mine, "telegram"
    name = _strip_name(text.split("\n", 1)[1] if "\n" in (text or "") else "")
    if name:
        hits = [u for u in users if _is_off(u) and same_person(_name(u), name)]
        if len(hits) == 1:
            return hits[0], "name"
    return None, ""


def person_for(client, u):
    """1C xodimi (Kadrlar): shu akkauntga bog'langan yoki shu ismli — /hr/persons/?search=<familiya>."""
    surname = re.sub(r"[^\w'‘’ʻ`]", "", (_name(u).split() or [""])[0])
    if len(surname) < 3:
        return None
    try:
        rows = items_of(client.get("/hr/persons/", params={"search": surname}))
    except PrbcError:
        return None
    own = next((p for p in rows if ((p.get("employee") or {}).get("user")) == u.get("id")), None)
    if own:
        return own
    same = [p for p in rows if same_person(p.get("full_name") or "", _name(u))]
    return same[0] if len(same) == 1 else None


def card(client, users, u, lang="uz"):
    """-> (matn, eslatma mutaxassisga)."""
    d = detail(client, u["id"]) or u
    st = d.get("status") or ("disabled" if d.get("is_active") is False else "active")
    tg = d.get("telegram_username") or (d.get("telegram") or {}).get("username") or ""
    lines = [_t(lang, *HEAD), "",
             f"👤 {_name(d)} (#{d.get('id')})" + (f" · Telegram @{tg}" if tg else ""),
             ]
    if d.get("primary_node_path") or d.get("primary_node_name"):
        lines.append(_t(lang, "🏢 Bo'lim: ", "🏢 Подразделение: ") + (d.get("primary_node_path") or d.get("primary_node_name")))
    blocks = [b for b in (d.get("blocks") or []) if b.get("in_force", True)]
    since = _when(blocks[0].get("effective_at")) if blocks else ""
    lines.append(_t(lang, "🔴 Holati: ", "🔴 Статус: ") + f"**{_t(lang, *STATUS.get(st, (st, st)))}**"
                 + (_t(lang, f" — {since} dan beri", f" — с {since}") if since else ""))
    reasons = []
    for b in blocks:
        r = str(b.get("reason") or "")
        txt = _t(lang, *REASON[r]) if r in REASON else (r or _t(lang, "ko'rsatilmagan", "не указана"))
        if b.get("hold"):
            txt += f" ({b['hold']})"
        reasons.append(txt)
    if reasons:
        lines.append(_t(lang, "📌 Sabab: ", "📌 Причина: ") + "; ".join(dict.fromkeys(reasons)))
    joined = _when(d.get("date_joined"))
    if joined:
        lines.append(_t(lang, "📅 Akkaunt ochilgan: ", "📅 Аккаунт создан: ") + joined.split(" ")[0])

    todo = []
    p = person_for(client, d)
    other = None
    if p is not None:
        linked = (p.get("employee") or {}).get("user")
        pos = (p.get("employee") or {}).get("position") or ""
        if linked and linked != d.get("id"):
            other = next((x for x in users if x.get("id") == linked), None)
            o = detail(client, linked) if other else None
            o_tg = (o or {}).get("telegram_username") or ""
            o_on = other is not None and not _is_off(o or other)
            lines.append(_t(lang, "🔗 1C'dagi xodim yozuvi ", "🔗 Запись сотрудника в 1С ") + f"«{p.get('full_name')}»"
                         + (f" ({pos})" if pos else "")
                         + _t(lang, f" boshqa PRBC akkauntiga bog'langan: #{linked}", f" связана с другим аккаунтом PRBC: #{linked}")
                         + (f" · Telegram @{o_tg}" if o_tg else "")
                         + (_t(lang, " — u faol.", " — он активен.") if o_on else _t(lang, " — u ham faol emas.", " — он тоже не активен.")))
            if o_on:
                todo.append(_t(lang, f"Ishlash uchun faol akkaunt (#{linked}) bilan kiring"
                                     + (f" — Telegram @{o_tg} orqali" if o_tg else "") + ". Bu akkaunt (takror) to'xtatilgan bo'lishi tabiiy.",
                               f"Для работы входите через активный аккаунт (#{linked})"
                               + (f" — через Telegram @{o_tg}" if o_tg else "") + ". Этот аккаунт (дубль) остановлен закономерно."))
        elif linked == d.get("id"):
            works = all(e.get("status") != "dismissed" and not e.get("dismissal_date") for e in (p.get("employments") or []))
            lines.append(_t(lang, "🔗 1C: ", "🔗 1С: ") + f"«{p.get('full_name')}»"
                         + (_t(lang, " — ishlaydi.", " — работает.") if works else _t(lang, " — ishdan bo'shatilgan.", " — уволен.")))
            if not works:
                todo.append(_t(lang, "1C'da ishdan bo'shatilgan deb turibdi — xato bo'lsa, Kadrlar (HR) bo'limiga murojaat qiling.",
                               "В 1С значится уволенным — если это ошибка, обратитесь в отдел кадров (HR)."))
    elif d.get("employee_active") is False:
        todo.append(_t(lang, "1C'da xodim faol emas — Kadrlar (HR) bo'limiga murojaat qiling.",
                       "В 1С сотрудник не активен — обратитесь в отдел кадров (HR)."))
    if not todo:
        manual = any(str(b.get("reason")) == "manual" for b in blocks)
        todo.append(_t(lang, ("Akkauntni administrator qo'lda to'xtatgan. " if manual else "")
                       + "Ishlashingiz kerak bo'lsa — IT mutaxassisi sababini tekshirib qayta yoqadi.",
                       ("Аккаунт остановлен администратором вручную. " if manual else "")
                       + "Если вам нужно работать — IT-специалист проверит причину и включит снова."))
    lines += ["", _t(lang, "👉 Nima qilish kerak:", "👉 Что делать:")] + [f"• {x}" for x in todo]
    lines += ["", _t(lang, "PRBC'da hech narsa o'zgartirilmadi. ", "В PRBC ничего не изменено. ") + _t(lang, *IT)]
    note = "\n".join(x for x in [
        f"To'xtatilgan akkaunt: {_name(d)} — {user_link(d['id'])}",
        f"Telefon: {fmt_phone(d.get('phone')) or '—'}",
        f"Bloklar: {blocks or '—'}",
        f"1C xodimi bog'langan akkaunt: {user_link(other['id'])}" if other else "",
    ] if x)
    return "\n".join(lines), note


def handle(text, ocr="", tg_id=None, lang="uz", question=None, client=None, conn=None, force=False):
    """-> Result (escalate — aniq natija bilan; ask — raqam/F.I.Sh. kerak) yoki None (bu savol emas / PRBC o'chiq)."""
    if not force and not is_disabled_question(text, ocr):
        return None
    conn = conn or connection()
    if conn is None:
        return None
    try:
        client = client or make_client(conn)
        users = load_users(client)
        u, by = find_account(users, tg_id=tg_id, text=text, ocr=ocr)
        if u is None:
            if question and _asks(question) < 1:
                _log("bot", None, "disabled_ask", True, "To'xtatilgan akkaunt: raqam/F.I.Sh. so'raldi", question=question)
                return Result("ask", "\n".join([_t(lang, *HEAD), "", _t(lang, *ASK)]),
                              note="To'xtatilgan akkaunt: kimniki ekanini aniqlash uchun so'raldi")
            return Result("escalate", "\n".join([_t(lang, *HEAD), "",
                                                _t(lang, "Bu ma'lumot bo'yicha PRBC'da to'xtatilgan akkaunt topilmadi. ",
                                                   "По этим данным остановленный аккаунт в PRBC не найден. ") + _t(lang, *IT)]),
                          note="To'xtatilgan akkaunt topilmadi (raqam/ism yetmadi)")
        body, note = card(client, users, u, lang)
    except PrbcError as e:
        log.warning("PRBC to'xtatilgan akkaunt tekshiruvi: %s", e)
        return None
    _log("bot", u, "disabled_check", True, note, question=question)
    return Result("escalate", body, note=note)
