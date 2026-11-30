"""Zakaz holati 1C'dan (KOORDINATSIYA 1C-2): «zakaz №254966 отменен», «359649/1 отклонен», «yetkazildimi» — bot zakaz
raqamini matn/skrinshotdan oladi va 1C `status-orders` (oxirgi 14 kun) bo'yicha holatini aytadi (1C_API_AVTO_SAVOLLAR §7.3).

- Ro'yxat har yoqilgan 1C bazasidan bir marta olinadi va 30 daqiqa umumiy keshda (Redis) turadi: {sub_order_id: holat}.
- Raqam yo'q bo'lsa — bot bir marta so'raydi. Ilovada «отменен», 1C'da esa zakaz joyida (assembled / completed) —
  «xabar ProTarget tomonidan», Pro-target belgilanadi. Bir soatda ≥3 shunday savol (26.11 kabi ommaviy holat) — admin
  chatiga bitta xabar.
- Faqat o'qish (`onec.client` ruxsat ro'yxati). Ulanish yoqilmagan bo'lsa — hech narsa qilinmaydi."""
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from .client import Client, OneCError
from .models import Connection

log = logging.getLogger("onec")

ORDER_RX = re.compile(r"zakaz|заказ|buyurtma|подзаказ|order", re.I)
STATUS_RX = re.compile(r"otmen|отмен|отклон|bekor|status|статус|не\s+обработ|qabul|yetkaz|доставл|o.?tmay|rad\s+et|"
                       r"не\s+приня|reject|cancel|qayer|где|holat|ketmay|ketdimi|ушел|ушёл|отгруж", re.I)
APP_CANCEL_RX = re.compile(r"otmen|отмен|bekor\s+qil|cancel", re.I)
# ommaviy xabar (NAVBAT 11, M5a): «один за одним», «все / много заказов», «у меня тоже», «ketma-ket», «hamma zakaz», «уведомления»
MASS_TEXT_RX = re.compile(
    r"(один\s+за\s+(одним|другим)|вс[её]\s+заказ|много\s+заказ|у\s+меня\s+тоже|тоже\s+вс|ketma[-\s]?ket|"
    r"hamma\s+zakaz|barcha\s+zakaz|ko'?p\s+zakaz|uvedomleni|уведомлени|увидемлени|сообщения\s+что)", re.I)
INCIDENT_N, INCIDENT_WINDOW = 3, 3600   # bir soatda 3 xil odam — bitta hodisa
# «статус заказа изменен», «о смене статуса» (bildirishnoma ekrani OCR'da ham)
STATUS_CHANGE_RX = re.compile(r"(смен\w*\s+статус|статус\w*\s+(заказ\w*\s+)?(изменен|измене|поменял)|"
                              r"izmen|status\w*\s+o.?zgar)", re.I)
# buyruq yoki klientning o'z bekor qilishi — hodisa emas («Отмените все заказы по этой точке», «Все заказы отменил клиент»,
# «Bekor qilish kerak hamma zakaz», «hamma zakazlarni bekor qilib qo'ying», «Клиент отказался…», «…по его просьбе»; PM 16:45)
NOT_INCIDENT_RX = re.compile(r"(отмените|отменить|bekor\s+qiling|bekor\s+qilib\s+(ber|qo.?y)|bekor\s+qilish\s+kerak|"
                             r"отменил\w*\s+клиент|клиент\w*\s+отмен|клиента\s+отмен|отказал\w*|по\s+(его|её|ее|их)\s+просьб)", re.I)
# hodisaga qo'shilgan odamning davom xabari — faqat status haqida («Вот такая же история», «на скрине тоже», «эти статусы …»);
# yangi muammo / xato / boshqa toifa bo'lsa — oddiy yo'l («Заказ не отправляется, ошибка 500», «Безнал тоже не выходит»)
FOLLOW_RX = re.compile(r"(такая\s+же|то\s*же\s+самое|тоже|скрин|статус|status|отмен|otmen|увидемлени|уведомлени|"
                       r"xuddi\s+shu|men\s+ham)", re.I)
FOLLOW_STOP_RX = re.compile(r"(ошибк|oshibk|xato|error|(?<!\d)\d{3}(?!\d)|почему|nega|nimaga|не\s+(отправл|проход|выход|примен))", re.I)
ORDER_WORD_RX = re.compile(r"(zakaz|заказ|закас|статус|status)", re.I)
# skrinshotdagi bildirishnoma: «Статус заказа изменен / Изменился статус заказа на отклонен» (qator bo'linsa ham)
OCR_STATUS_RX = re.compile(r"(статус\w*\s+заказ\w*|заказ\w*\s+статус\w*)[\s\S]{0,60}?(отмен|отклон|изменен)", re.I)
NUM_RX = re.compile(r"(?:№|N[o°]?\s?|zakaz\w*\s*|заказ\w*[:\s]*№?\s*|подзаказ\w*\s*)(\d{5,7}(?:\s*/\s*\d{1,2})?)", re.I)
SUB_RX = re.compile(r"(?<![\d/])(\d{5,7}\s*/\s*\d{1,2})(?![\d])")
DAYS = 14
TTL = 1800
OK_STATES = ("assembled", "completed")
MASS_N, MASS_WINDOW = 3, 3600

_mass = {"at": [], "alerted": 0.0}
_lock = threading.Lock()

TEXTS = {  # 1C_API_AVTO_SAVOLLAR.md §7.3
    "approved": ("Zakaz №{n} 1C'da qabul qilingan, hali jo'natilmagan (yetkazish {d}).",
                 "Заказ №{n} принят в 1С, ещё не отгружен (доставка {d})."),
    "confirmed": ("Zakaz №{n} 1C'da rasmiylashtirilgan (faktura {inv}), omborda yig'ilmoqda.",
                  "Заказ №{n} оформлен в 1С (фактура {inv}), собирается на складе."),
    "assembled": ("Zakaz №{n} yig'ilgan va yetkazishga berilgan ({d}).", "Заказ №{n} собран и передан в доставку ({d})."),
    "completed": ("Zakaz №{n} yetkazilgan.", "Заказ №{n} доставлен."),
    "cancelled": ("Zakaz №{n} 1C'da bekor qilingan. Sababi — Saidabror.", "Заказ №{n} аннулирован в 1С. Причина — Saidabror."),
    "rejected": ("1C zakaz №{n} ni qabul qilmadi. «Повторить отправку»ni bosing; yana rad etilsa — Saidabror.",
                 "1С не приняла заказ №{n}. Нажмите «Повторить отправку»; если снова — Saidabror."),
}
APP_CANCEL_OK = ("1C'da zakaz №{n} joyida: {s}. Ilovadagi «отменен» xabari ProTarget tomonidan — Pro-target ko'radi.",
                 "В 1С заказ №{n} в порядке: {s}. Уведомление «отменён» пришло со стороны ProTarget — посмотрит Pro-target.")


@dataclass
class Result:
    kind: str                 # "ask" | "card"
    text: str = ""
    escalate: bool = False    # mas'ul belgilansin (bekor / rad / ilova «отменен» lekin 1C'da joyida)
    app_cancel_ok: bool = False
    incident: str = ""        # ommaviy zakaz-status: "" | "single" | "first" (bitta xabar) | "known" | "follow" (davom xabari)
    found: list = field(default_factory=list)


def _t(lang, uz, ru):
    return ru if lang == "ru" else uz


def numbers(text):
    """Zakaz raqamlari: «№254966», «zakaz 254966», «359649/1» (5–7 raqam; telefon va STIR emas)."""
    t = text or ""
    out = []
    for m in [*NUM_RX.finditer(t), *SUB_RX.finditer(t)]:
        v = re.sub(r"\s+", "", m.group(1))
        if v not in out:
            out.append(v)
    return out[:3]


def is_question(text, ocr=""):
    """Zakaz holati savoli: savol matnida zakaz va holat so'zi (yoki raqami) bor."""
    t = text or ""
    return bool(ORDER_RX.search(t) and (STATUS_RX.search(t) or numbers(t))) or bool(numbers(t) and STATUS_RX.search(t))


def bases():
    return [c for c in Connection.objects.filter(enabled=True) if c.ready]


def index(conn):
    """{sub_order_id: [status, delivery_date, invoice]} — oxirgi DAYS kun, 30 daqiqa umumiy kesh; None — 1C javob bermadi.
    Kesh odatda fonda isitilgan (warm, prbc_worker har 20 daqiqada) — savolda 1C kutilmaydi."""
    hit = cache.get(f"onec:status-orders:{conn.code}")
    if hit is not None:
        return hit
    return _fetch(conn, background=False)


def warm():
    """Fon: har yoqilgan bazaning zakazlar ro'yxatini qayta olib keshga yozadi (1 baza ~3 s, ~2 MB). Qaytaradi: soni."""
    return sum(1 for conn in bases() if _fetch(conn, background=True) is not None)


def _fetch(conn, background):
    key = f"onec:status-orders:{conn.code}"
    today = timezone.localdate()
    try:
        rows = Client(conn, background=background).query(
            "status-orders", from_date=(today - timedelta(days=DAYS)).isoformat(), to_date=today.isoformat())
    except OneCError as e:
        log.warning("1C status-orders (%s): %s", conn.code, e)
        return None
    idx = {}
    for r in rows or []:
        sid = str((r or {}).get("sub_order_id") or "").strip()
        if sid:
            idx[sid] = [r.get("status") or "", (r.get("delivery_date") or "")[:10], r.get("invoice_number") or ""]
    cache.set(key, idx, TTL)
    return idx


def _find(num, idx):
    if num in idx:
        return [(num, idx[num])]
    if "/" not in num:
        return sorted(((k, v) for k, v in idx.items() if k.split("/")[0] == num), key=lambda x: x[0])[:5]
    return []


def _date(s):
    try:
        y, m, d = s.split("-")
        return f"{d}.{m}.{y}"
    except ValueError:
        return s or "—"


_incident = {"users": {}, "notified": 0.0}


def is_mass(text, ocr=""):
    """Ommaviy zakaz-status xabari: («отменен» yoki status o'zgarishi) + ommaviy belgi (один за одним, все / много заказов,
    у меня тоже, уведомления…) — matnda yoki skrinshotda; buyruq va klientning o'zi bekor qilgani — emas."""
    t = text or ""
    if NOT_INCIDENT_RX.search(t):
        return False
    if MASS_TEXT_RX.search(t) and (APP_CANCEL_RX.search(t) or STATUS_CHANGE_RX.search(t) or ORDER_WORD_RX.search(t)):
        return True  # matnning o'zida: ommaviy belgi + zakaz / status / «отменен»
    # faqat skrinshot bo'yicha (PM 16:45: «Уведомления» ekrani yetarli bo'lib, 60 kunda 12 ta soxta hodisa): ekranda kamida
    # 2 ta «Статус заказа изменен … отменен / отклонен» va matnda ommaviy yoki zakaz belgisi
    return len(OCR_STATUS_RX.findall(ocr or "")) >= 2 and bool(MASS_TEXT_RX.search(t) or ORDER_WORD_RX.search(t))


def is_follow(text, ocr=""):
    """Hodisaga yozgan odamning davom xabari faqat status haqida bo'lsa — yangi muammo, xato yoki boshqa toifa emas."""
    t = text or ""
    if not FOLLOW_RX.search(f"{t} {ocr or ''}") or FOLLOW_STOP_RX.search(t):
        return False
    try:
        from support import systems
        cat = systems.detect(t)["category"]
    except Exception:  # noqa: BLE001
        cat = ""
    return cat in ("", "order")


def incident(user_id=None, live=False):
    """Bir soatda INCIDENT_N XIL odam ommaviy zakaz-status yozsa — BITTA hodisa: N-chi odamda «first» (mas'ulga va admin
    chatiga bitta xabar), keyingilari «known» (ma'lum, tekshirilyapti); undan oldingilari «single». live=False (haftalik
    qayta tekshiruv, baholash) — holat o'zgarmaydi, faqat hozirgi holat bo'yicha tur qaytadi."""
    now = time.time()
    key = user_id if user_id is not None else f"anon{now}"
    with _lock:
        users = {u: ts for u, ts in _incident["users"].items() if now - ts < INCIDENT_WINDOW}
        if live:
            users[key] = now
            _incident["users"] = users
        n = len(users) + (0 if live or key in users else 1)
        if n < INCIDENT_N:
            return "single"
        if live and now - _incident["notified"] > INCIDENT_WINDOW:
            _incident["notified"] = now
            return "first"
        return "known"


def in_incident(user_id):
    """Shu odam oxirgi soatda ommaviy zakaz-status haqida yozganmi — keyingi xabari («Вот такая же история», «на скрине
    есть заказы») o'sha hodisaning davomi."""
    now = time.time()
    with _lock:
        ts = _incident["users"].get(user_id) if user_id is not None else None
    return ts is not None and now - ts < INCIDENT_WINDOW


def mass_event():
    """Bir soatda ≥3 «ilovada отменен, 1C'da joyida» — True bir marta (soatiga) admin chatiga yozish uchun."""
    now = time.time()
    with _lock:
        _mass["at"] = [x for x in _mass["at"] if now - x < MASS_WINDOW] + [now]
        if len(_mass["at"]) >= MASS_N and now - _mass["alerted"] > MASS_WINDOW:
            _mass["alerted"] = now
            return True
    return False


def handle(text, ocr="", lang="uz", asked=False, user_id=None, live=False, standard=False):
    """Result yoki None (1C ulanmagan / bu savol emas / 1C javob bermadi). live=True — jonli bot (hodisa hisoblagichi
    yuradi); haftalik qayta tekshiruv / baholash — live=False. standard=True — bot aniq standart topgan: hodisa kartasi
    uning ustiga qo'yilmaydi (PM 16:45: 28630 «Rad etildi» + bildirishnomalar ekrani)."""
    if not standard and is_mass(text, ocr) and not numbers(text or ""):
        # bitta hodisa — ko'p agent bir xil yozadi: zakaz raqami so'ralmaydi, skrinshotdagi raqamlar misol (M5a)
        st = incident(user_id, live)
        if st == "known":
            return Result("card", _t(lang, "Ma'lum holat: zakazlar statusi ommaviy «отменен» ga o'zgarmoqda — mas'ul xabardor, "
                                           "tekshirilyapti. Zakaz raqamini yuborish shart emas.",
                                     "Известная ситуация: статусы заказов массово меняются на «отменен» — ответственный в курсе, "
                                     "проверяется. Номер заказа присылать не нужно."), incident=st)
        return Result("card", _t(lang, "Zakazlar statusi «отменен» ga o'zgargani bo'yicha mas'ulga uzatildi — zakaz raqami shart emas.",
                                 "Передал ответственному: статусы заказов меняются на «отменен» — номер заказа не нужен."),
                      escalate=True, incident=st)
    if not standard and in_incident(user_id) and is_follow(text, ocr) and not numbers(text or ""):
        # hodisaga yozgan odamning davom xabari — o'sha hodisa, alohida savol / raqam so'rovi emas
        return Result("card", _t(lang, "Qabul qilindi — shu holat (zakaz statuslari) bo'yicha mas'ul tekshirmoqda.",
                                 "Принято — по этой ситуации (статусы заказов) ответственный проверяет."), incident="follow")
    if not is_question(text, ocr):
        return None
    conns = bases()
    if not conns:
        return None
    nums = numbers(f"{text or ''}\n{ocr or ''}")
    if not nums:
        if asked:
            return None
        return Result("ask", _t(lang, "Zakazni 1C'da tekshirib beraman — zakaz raqamini yozing (Детали заказа → Заказ №…).",
                                "Проверю заказ в 1С — напишите номер заказа (Детали заказа → Заказ №…)."))
    app_cancel = bool(APP_CANCEL_RX.search(text or ""))
    lines, found, any_ok, esc, reached = [], [], False, False, False
    for num in nums:
        hits = []
        for conn in conns:
            idx = index(conn)
            if idx is None:
                continue
            reached = True
            hits += _find(num, idx)
        for sid, (st, d, inv) in hits:
            found.append((sid, st))
            if app_cancel and st in OK_STATES:
                s_name = {"assembled": _t(lang, "yig'ilgan, yetkazishda", "собран, в доставке"),
                          "completed": _t(lang, "yetkazilgan", "доставлен")}[st]
                lines.append(_t(lang, *APP_CANCEL_OK).format(n=sid, s=s_name))
                any_ok = esc = True
            elif st in TEXTS:
                lines.append(_t(lang, *TEXTS[st]).format(n=sid, d=_date(d), inv=inv or "—"))
                esc = esc or st in ("cancelled", "rejected")
            else:
                lines.append(_t(lang, f"Zakaz №{sid}: 1C holati «{st}».", f"Заказ №{sid}: статус в 1С «{st}»."))
        if not hits and reached and num in numbers(text):  # raqam savol matnida — topilmadi deyish mumkin
            lines.append(_t(lang, f"Zakaz №{num} 1C'da oxirgi {DAYS} kunda topilmadi — raqamni tekshiring.",
                            f"Заказ №{num} в 1С за последние {DAYS} дн. не найден — проверьте номер."))
    if not reached or not lines:
        return None
    stamp = timezone.localtime().strftime("%H:%M")
    text_out = "🧾 " + "\n🧾 ".join(lines) + "\n\n" + _t(lang, f"1C'da hozir tekshirildi ({stamp})", f"Проверено в 1С сейчас ({stamp})")
    return Result("card", text_out, escalate=esc, app_cancel_ok=any_ok, found=found)
