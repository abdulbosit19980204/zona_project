"""Mijoz (savdo nuqtasi) arizasining PRBC'dagi jonli holati — bot savolga shu bo'yicha javob beradi.

Agent savolida yoki skrinshotida STIR (9 raqam), JShShIR (14 raqam) yoki 1C kodi (UZ-00069292) bo'lsa, PRBC
Integratsiyalar → Savdo nuqtalari ro'yxatidan shu mijozning arizasi o'qiladi (faqat GET) va holati PRBC qo'llanmasi
(12.5 «So'rov holatlari», 12.12 «mavjud mijoz», 12.18 «1C natijasi») bo'yicha tushuntiriladi: ariza qayerda turibdi,
nuqta marshrutga tushdimi, ProTarget'ga yetdimi, bo'linma to'g'rimi va kim nima qilishi kerak.

Shaxsiy ma'lumot (telefonlar, aloqa shaxsi, koordinata) javobga qo'shilmaydi. PRBC'ga hech narsa yozilmaydi."""
import logging
import re
import threading
import time
from datetime import datetime

from .client import Client, PrbcError, items_of

log = logging.getLogger("prbc")

TTL = 120          # bir xil STIR qisqa vaqtda qayta so'ralsa — kesh (guruhda bir necha kishi so'raydi)
TIMEOUT = 8        # guruhdagi odam kutyapti: PRBC javob bermasa — jonli holatsiz davom etiladi
MAX_IDS = 3
MAX_ROWS = 3

_cache: dict = {}
_lock = threading.Lock()

# ------------------------------------------------------------------ identifikatorlar
# STIR / JShShIR 0 va 1 bilan boshlanmaydi (kalendar «1.12 2.12 3.12» → 112212342, klaviatura → 112131415, tovar kodi 000001360; AN25)
_INN = re.compile(r"(?<![\d+_])(\d{3})[ \-]?(\d{3})[ \-]?(\d{3})(?![\d])")
_PINFL = re.compile(r"(?<![\d+_])(\d{14})(?![\d])")
# skrinshotda bo'lingan raqam («138 560 125» — summa) faqat yonida shu belgilardan biri bo'lsa STIR
_INN_NEAR = re.compile(r"(?i)инн|uhh|(?<![a-z])inn|стир|stir|пинфл|pinfl|жшшир|jshsh|ishshr|soliq|identifik|идентифик")
_CODE = re.compile(r"(?<![\w])(?:UZ|УЗ)[ \-]?(\d{4,9})(?![\d])", re.I)  # NONFOOD — 9 raqam: UZ-000010703
_PHONE_BEFORE = re.compile(r"(\+?998|tel|тел|phone|nomer|номер)[\s:.\-]*$", re.I)
_MONEY_AFTER = re.compile(r"^\s*(so.?m|сум|sum|uzs)", re.I)


def find_ids(text, ocr=""):
    """Matndan va skrinshot matnidan (ocr) STIR / JShShIR / 1C kodlari (tartib bilan, takrorsiz). Telefon va summa raqamlari olinmaydi;
    skrinshotda bo'lingan raqam — faqat «ИНН / STIR / ПИНФЛ …» yonida (AN25)."""
    out = []
    _scan(text or "", out, False)
    if ocr:
        _scan(ocr, out, True)
    return out[:MAX_IDS]


def _scan(text, out, screen):
    def add(v):
        if v not in out:
            out.append(v)

    spans = []
    for m in _CODE.finditer(text):
        add("UZ-" + m.group(1).zfill(8))
        spans.append(m.span())
    inside = lambda m: any(a <= m.start() < b for a, b in spans)  # noqa: E731 — UZ-kod ichidagi raqam STIR emas
    near = lambda m: bool(_INN_NEAR.search(text[max(0, m.start() - 40):m.start()] + " " + text[m.end():m.end() + 25]))  # noqa: E731
    fake = lambda m: m.group(0)[0] in "01" and (screen or not near(m))  # noqa: E731 — matnda «INN 123456789» deb yozilgani — avvalgidek
    for m in _PINFL.finditer(text):
        if not inside(m) and not fake(m):
            add(m.group(1))
    for m in _INN.finditer(text):
        before, after = text[max(0, m.start() - 12):m.start()], text[m.end():m.end() + 6]
        if inside(m) or _PHONE_BEFORE.search(before) or _MONEY_AFTER.match(after):
            continue
        if fake(m) or (screen and len(m.group(0)) > 9 and not near(m)):
            continue
        add("".join(m.groups()))


# PRBC «Заявка на точку» ekrani (skrinshot OCR): «1c DMS nonfood · #3862 версия 1 · Создана в1С», «Отправлена в 1С»,
# «Отклонена», «На проверке» — ariza raqami bo'yicha jonli holat (AN7: 28643 da UZ-kod ekranda ko'rinmagan)
REQ_SCREEN_RX = re.compile(r"(?i)([1il]\s*[сc]\s*dms|создана\s*в\s*[1il]\s*[сc]|отправлена\s*в\s*[1il]\s*[сc]|"
                           r"заявк\w*\s+на\s+(торгов\w*\s+)?точк|на\s+проверке|отклонена|торговая\s+точка\s+создана)")
REQ_NO_RX = re.compile(r"#\s?(\d{3,6})(?!\d)")


def request_ids(text):
    """PRBC ariza ekranidagi raqam(lar): ["#3862"] — faqat ekran belgisi bo'lsa (oddiy «#12» emas)."""
    t = text or ""
    if not REQ_SCREEN_RX.search(t):
        return []
    out = []
    for m in REQ_NO_RX.finditer(t):
        v = "#" + m.group(1)
        if v not in out:
            out.append(v)
    return out[:2]


def _match(row, ident):
    if ident.startswith("#"):
        return str(row.get("id")) == ident[1:]
    vals = {str(row.get(k) or "").strip().upper() for k in ("inn", "pinfl", "dms_outlet_code", "dms_client_code",
                                                              "dms_counterparty_code")}
    return ident.upper() in vals


# ------------------------------------------------------------------ PRBC'dan o'qish
def connection():
    from .models import Connection
    c = Connection.objects.filter(pk=1).first()
    if not c or not c.enabled or not c.phone or not c.password_enc or not getattr(c, "outlet_lookup", True):
        return None
    return c


def lookup(ids, client=None):
    """{id: {"requests": [...], "attachments": [...]}} — faqat aniq mos kelgan arizalar (yangisi birinchi)."""
    out, todo = {}, []
    now = time.time()
    with _lock:
        for i in ids:
            hit = _cache.get(i)
            if hit and now - hit[0] < TTL:
                out[i] = hit[1]
            else:
                todo.append(i)
    if not todo:
        return out
    if client is None:
        conn = connection()
        if conn is None:
            return out
        client = Client(conn)
        client.timeout = TIMEOUT
    for i in todo:
        res = {"requests": [], "attachments": []}
        try:
            data = client.get("/integrations/outlet-requests/", {"q": i.lstrip("#"), "page_size": 10, "ordering": "-updated_at"})
            res["requests"] = [r for r in items_of(data) if _match(r, i)]
            if i.isdigit():
                key = "pinfl" if len(i) == 14 else "inn"
                data = client.get("/integrations/route-attachments/", {key: i, "page_size": 5})
                res["attachments"] = sorted(items_of(data), key=lambda r: r.get("updated_at") or "", reverse=True)
        except PrbcError as e:
            log.warning("PRBC mijoz holati (%s): %s", i, e)
            continue  # keshlanmaydi — keyingi savolda qayta urinadi
        with _lock:
            _cache[i] = (time.time(), res)
        out[i] = res
    return out


# ------------------------------------------------------------------ matnlar
def _t(lang, uz, ru):
    return ru if lang == "ru" else uz


STATUS = {
    "draft": ("⚪", "Qoralama", "Черновик"),
    "pending_review": ("🟡", "Tekshiruv kutilmoqda", "Ожидает проверки"),
    "queued": ("🟡", "1C navbatida", "В очереди 1С"),
    "sending": ("🟡", "1C ga yuborilmoqda", "Отправляется в 1С"),
    "retry": ("🟡", "Qayta urinish", "Повторная попытка"),
    "sent": ("🟢", "1C da yaratildi", "Создана в 1С"),
    "duplicate": ("🟢", "1C da allaqachon bor", "Уже есть в 1С"),
    "failed": ("🔴", "1C rad etdi", "1С отклонила"),
    "rejected": ("🔴", "Tekshiruvchi rad etdi", "Отклонена проверяющим"),
    "cancelled": ("⚪", "Bekor qilindi", "Отменена"),
}
STATUS_NOTE = {
    "draft": ("Ariza hali yuborilmagan. PRBC → Savdo nuqtalari → arizani ochib «Tekshiruvga yuborish»ni bosing.",
              "Заявка ещё не отправлена. PRBC → Торговые точки → откройте заявку и нажмите «Отправить на проверку»."),
    "pending_review": ("Ariza moderator (tekshiruvchi) tasdig'ini kutyapti — tasdiqlangach 1C ga o'zi ketadi. Kutib turing.",
                       "Заявка ждёт подтверждения модератора (проверяющего) — после подтверждения сама уйдёт в 1С. Подождите."),
    "queued": ("Ariza tasdiqlangan, 1C ga yuborish navbatida — odatda bir daqiqada ketadi. Kutib turing.",
               "Заявка подтверждена и стоит в очереди в 1С — обычно уходит в течение минуты. Подождите."),
    "sending": ("Tizim 1C bilan bog'lanyapti — sizdan hech narsa talab qilinmaydi.",
                "Система связывается с 1С — от вас ничего не требуется."),
    "retry": ("1C javob bermadi — tizim o'zi qayta urinadi (pauza 30 soniyadan 1 soatgacha). Sizdan hech narsa talab qilinmaydi.",
              "1С не ответила — система сама повторит попытку (пауза от 30 секунд до 1 часа). От вас ничего не требуется."),
    "rejected": ("Tekshiruvchi arizani rad etdi. Kerak bo'lsa, nuqtada turib yangi ariza yarating.",
                 "Проверяющий отклонил заявку. Если нужно — создайте новую заявку, находясь в точке."),
    "cancelled": ("Ariza bekor qilingan. Kerak bo'lsa, yangi ariza yarating.",
                  "Заявка отменена. Если нужно — создайте новую заявку."),
    "duplicate": ("1C bu nuqtani avvaldan biladi — yangi nuqta yaratilmadi, mavjud nuqta ishlatiladi. Marshrutingizda "
                  "bo'lmasa: formada STIR kiriting → «1C dagi mavjud nuqtalar» ro'yxatidan belgilang → «Marshrutimga qo'shish».",
                  "1С уже знает эту точку — новая не создана, используется существующая. Если её нет в вашем маршруте: "
                  "введите ИНН в форме → отметьте точку в списке «существующих точек в 1С» → «Добавить в мой маршрут»."),
}
ROUTE = {
    "in_route": ("🟢", "Marshrutda", "В маршруте",
                 "nuqta savdo vakilining amaldagi marshrutida, tashrif kunlari bilan.",
                 "точка в действующем маршруте торгового представителя, с днями визита."),
    "no_days": ("🟡", "Kunlarsiz", "Без дней визита",
                "marshrutda bor, lekin tashrif kunlari belgilanmagan — kunlik rejaga tushmaydi. Moderator «Marshrut nazorati»da kunlarni qo'yadi.",
                "точка в маршруте, но дни визита не указаны — в план на день не попадёт. Модератор ставит дни в «Контроле маршрутов»."),
    "not_active": ("🔴", "Hujjat faol emas", "Документ не активен",
                   "nuqta marshrut hujjatida, lekin hujjat o'tkazilmagan yoki muddati tugagan — 1C operatori hujjatni o'tkazadi, "
                   "muddati tugagan bo'lsa moderator «Marshrut muddatlari»da uzaytiradi.",
                   "точка в документе маршрута, но документ не проведён или истёк — оператор 1С проводит документ, "
                   "если истёк — модератор продлевает его в «Сроках маршрутов»."),
    "not_in_route": ("🔴", "Marshrutda yo'q", "Нет в маршруте",
                     "nuqta yaratildi, lekin vakil marshrutida yo'q — moderator «Marshrut nazorati» orqali qaytaradi.",
                     "точка создана, но её нет в маршруте представителя — модератор возвращает её через «Контроль маршрутов»."),
    "other_route": ("🟡", "Boshqa agentda", "У другого агента",
                    "nuqta faqat boshqa savdo vakili marshrutida (supervayzer ko'chirgan bo'lishi mumkin) — supervayzeringizga yozing.",
                    "точка только в маршруте другого представителя (мог перенести супервайзер) — напишите своему супервайзеру."),
    "inactive": ("⚪", "1C'da yopilgan", "Закрыта в 1С",
                 "nuqta 1C'da yopilgan yoki o'chirishga belgilangan.",
                 "точка закрыта или помечена на удаление в 1С."),
}
PROTARGET = {
    "sent": ("🟢", "Yuborildi", "Отправлена",
             "ProTarget nuqtani xatosiz qabul qildi.", "ProTarget принял точку без ошибок."),
    "incomplete": ("🟡", "Qisman", "Частично",
                   "nuqta ProTarget'ga ketdi, lekin turi, shartnomasi yoki «Протаргет» jadvalida kamchilik bor (1C tomoni). "
                   "Odatda nuqta ilovada chiqadi; hali ko'rinmasa — moderatsiya va sinxronlashni kuting: avtomatik 5–10 daqiqa, "
                   "qo'lda tasdiqlansa 1 soatgacha.",
                   "точка ушла в ProTarget, но есть замечания по типу, договору или таблице «Протаргет» (сторона 1С). "
                   "Обычно точка появляется в приложении; если ещё не видно — дождитесь модерации и синхронизации: "
                   "автоматически 5–10 минут, при ручном подтверждении до 1 часа."),
    "failed": ("🔴", "Xato", "Ошибка",
               "ProTarget nuqtani qabul qilmadi — 1C operatori nuqta kartasini qayta saqlashi kerak (shunda qayta yuboriladi).",
               "ProTarget не принял точку — оператору 1С нужно пересохранить карточку точки (тогда она уйдёт повторно)."),
}
SUBDIV = {
    "ok": ("🟢", "To'g'ri", "Верно", "", ""),
    "differs": ("🟡", "Boshqa bo'linma", "Другое подразделение",
                "nuqta boshqa bo'linma marshrutiga tushgan yoki kartada boshqa bo'linma — agent nuqtani ko'rmasligi mumkin; "
                "supervayzer yoki 1C operatori tekshiradi.",
                "точка попала в маршрут другого подразделения или в карточке другое подразделение — агент может её не видеть; "
                "проверяет супервайзер или оператор 1С."),
    "error": ("🔴", "Xato", "Ошибка",
              "1C bo'linmani bu savdo vakiliga tegishli emas deb rad etdi — arizada bo'linmani to'g'rilab qayta yuboring.",
              "1С отклонила подразделение как не относящееся к представителю — исправьте подразделение в заявке и отправьте заново."),
}
ATTACH = {
    "queued": ("🟡", "Navbatda", "В очереди"),
    "sending": ("🟡", "1C ga yuborilmoqda", "Отправляется в 1С"),
    "retry": ("🟡", "1C javob bermadi — tizim qayta urinyapti", "1С не ответила — система повторяет"),
    "sent": ("🟢", "1C dagi marshrutga qo'shildi", "Добавлено в маршрут в 1С"),
    "failed": ("🔴", "1C marshrutga qo'shmadi", "1С не добавила в маршрут"),
    "cancelled": ("⚪", "Bekor qilindi", "Отменено"),
}
# 1C rad etish sabablari (PRBC'dagi haqiqiy xatolar) — tushuntirish va kim nima qiladi
REASONS = [
    (re.compile(r"не относится к сотруднику", re.I),
     "tanlangan bo'linma bu savdo vakiliga tegishli emas",
     "выбранное подразделение не относится к этому торговому представителю",
     "Arizani ochib bo'linmani (savdo vakilining o'z bo'linmasini) to'g'rilab qayta yuboring; bo'linma to'g'ri bo'lsa — "
     "1C operatori vakil kartasini tekshiradi.",
     "Откройте заявку, исправьте подразделение (подразделение самого представителя) и отправьте заново; если "
     "подразделение верное — оператор 1С проверяет карточку представителя."),
    (re.compile(r"не принадлежит указанной организации", re.I),
     "bo'linma tanlangan tashkilotga tegishli emas",
     "подразделение не принадлежит указанной организации",
     "Arizada tashkilot va bo'linmani to'g'rilab qayta yuboring yoki moderatorga yozing.",
     "Исправьте организацию и подразделение в заявке и отправьте заново или напишите модератору."),
    (re.compile(r"REF_NOT_FOUND|Элемент не найден|нет в справочник", re.I),
     "1C ma'lumotnomasida element topilmadi (vakil, bo'linma yoki tashkilot 1C da o'zgargan)",
     "элемент не найден в справочнике 1С (представитель, подразделение или организация изменились в 1С)",
     "PRBC administratori ma'lumotnomalarni yangilaydi va vakil bog'lanishini tekshiradi, so'ng ariza qayta yuboriladi.",
     "Администратор PRBC обновляет справочники и проверяет привязку представителя, затем заявка отправляется заново."),
    (re.compile(r"База занята|HTTP 50[234]|не отвечает|timeout", re.I),
     "1C bazasi o'sha payt band yoki javob bermadi",
     "база 1С была занята или не ответила",
     "Tekshiruvchi «1C ga yuborish» (yoki «Qayta yuborish») bilan qayta jo'natadi.",
     "Проверяющий отправляет заново кнопкой «Отправить в 1С» (или «Отправить повторно»)."),
    (re.compile(r"Запрещено|Создание торговых точек", re.I),
     "1C da savdo vakiliga nuqta yaratish taqiqlangan («Создание торговых точек» = «Запрещено»)",
     "в 1С представителю запрещено создавать точки («Создание торговых точек» = «Запрещено»)",
     "1C operatori ruxsat beradi, so'ng PRBC ma'lumotnomalari yangilanadi va ariza qayta yuboriladi.",
     "Оператор 1С даёт разрешение, затем справочники PRBC обновляются и заявка отправляется заново."),
]


def _reason(row, lang):
    raw = (row.get("last_error") or "").replace("DMS refused:", "").strip()
    notes = row.get("outcome_notes") or {}
    if not raw and isinstance(notes, dict):
        raw = "; ".join(str(v) for v in notes.values() if v)
    for rx, uz, ru, fix_uz, fix_ru in REASONS:
        if rx.search(raw):
            return _t(lang, uz, ru), _t(lang, fix_uz, fix_ru), raw
    return "", _t(lang, "Arizani tahrirlab qayta yuboring; sabab tushunarsiz bo'lsa — moderatorga yozing.",
                  "Исправьте заявку и отправьте заново; если причина непонятна — напишите модератору."), raw


def _date(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).strftime("%d.%m %H:%M")
    except (TypeError, ValueError):
        return ""


def _notes(row):
    n = row.get("outcome_notes")
    return n if isinstance(n, dict) else {}


def mask_pinfl(v):
    """Guruhga JShShIR to'liq chiqmaydi (shaxsiy identifikator; PM 30.11 14:15): «4130…0035» — tanish uchun yetarli."""
    v = str(v or "")
    return f"{v[:4]}…{v[-4:]}" if len(v) >= 12 else v


# 1C ichki matni («Нет кода в СоответствиеТиповТРТ_Протаргет…», «Строк ТЧ «Протаргет» без кода типа ProTarget: 3») agentga qisqa
# yoziladi; to'liq matn — vazifada (staff_notes, AN18). «(1C tomoni)» / «(сторона 1С)» belgisi saqlanadi (engine.ONEC_SIDE_RX).
_PT_SHORT = (
    (re.compile(r"СоответствиеТипов|без кода типа|не получит тип|кода типа", re.I),
     "nuqta turi 1C'da to'liq belgilanmagan (1C tomoni)", "тип точки не полностью задан в 1С (сторона 1С)"),
    (re.compile(r"договор", re.I), "shartnoma 1C'da to'liq emas (1C tomoni)", "договор в 1С заполнен не полностью (сторона 1С)"),
)


def short_note(text, lang="uz"):
    for rx, uz, ru in _PT_SHORT:
        if rx.search(text or ""):
            return _t(lang, uz, ru)
    return _t(lang, "kartada kamchilik bor (1C tomoni)", "есть замечание по карточке (сторона 1С)")


def staff_notes(text, client=None, limit=3):
    """Vazifa / xodim uchun: bot javobidagi karta (📋 … PRBC) nuqtalari bo'yicha 1C'ning TO'LIQ izohi. [] — karta emas / izoh yo'q."""
    if "📋" not in (text or "") or "PRBC" not in text:
        return []
    ids = [x for x in find_ids(text) if x.startswith("UZ-")][:limit]
    if not ids:
        return []
    out = []
    try:
        for res in lookup(ids, client=client).values():
            for row in (res.get("requests") or [])[:1]:
                for key in ("protarget", "subdivision", "route"):
                    note = _notes(row).get(key)
                    if note and key != "route":
                        out.append(f"{row.get('dms_outlet_code') or row.get('outlet_name') or ''}: {str(note)[:400]}")
    except Exception:  # noqa: BLE001 — izoh qo'shimcha: xatosi vazifani to'xtatmasin
        log.exception("PRBC xodim izohi")
    return out


def describe_request(row, lang="uz"):
    st = row.get("status") or ""
    icon, uz, ru = STATUS.get(st, ("⚪", st, st))
    name = row.get("outlet_name") or row.get("counterparty_name") or row.get("dms_counterparty_name") or "—"
    ids = [x for x in (
        f"{_t(lang, 'STIR', 'ИНН')} {row['inn']}" if row.get("inn") else "",
        f"{_t(lang, 'JShShIR', 'ПИНФЛ')} {mask_pinfl(row['pinfl'])}" if row.get("pinfl") else "",
        f"{_t(lang, '1C kodi', 'код 1С')} {row['dms_outlet_code']}" if row.get("dms_outlet_code") else "",
        (row.get("connection_code") or "").upper(),
    ) if x]
    lines = [f"🏪 «{name}»", " · ".join(ids)]
    who = " · ".join(x for x in (row.get("sales_rep_name"), row.get("territory_name")) if x)
    if who:
        lines.append(_t(lang, "Savdo vakili: ", "Представитель: ") + who)
    when = _date(row.get("sent_at") or row.get("updated_at") or row.get("created_at"))
    lines.append(f"{icon} {_t(lang, 'Ariza', 'Заявка')}: **{_t(lang, uz, ru)}**" + (f" ({when})" if when else ""))
    todo = []
    if st == "failed":
        why, fix, raw = _reason(row, lang)
        lines.append(_t(lang, "Sabab: ", "Причина: ") + (why or raw[:200] or "—") + (f"\n1C: {raw[:200]}" if why and raw else ""))
        todo.append(fix)
    elif st == "rejected" and row.get("review_comment"):
        lines.append(_t(lang, "Izoh: ", "Комментарий: ") + row["review_comment"][:200])
        todo.append(_t(lang, *STATUS_NOTE["rejected"]))
    elif st in STATUS_NOTE:
        todo.append(_t(lang, *STATUS_NOTE[st]))
    if st in ("sent", "duplicate"):
        notes = _notes(row)
        for key, table, label in (("route_state", ROUTE, _t(lang, "Marshrut", "Маршрут")),
                                  ("protarget_state", PROTARGET, "ProTarget"),
                                  ("subdivision_state", SUBDIV, _t(lang, "Bo'linma", "Подразделение"))):
            v = row.get(key)
            if v not in table:
                continue
            ic, l_uz, l_ru, n_uz, n_ru = table[v]
            extra = ""
            if key == "route_state" and notes.get("route"):
                extra = f" ({notes['route']})"
            lines.append(f"{ic} {label}: **{_t(lang, l_uz, l_ru)}**{extra}")
            note = _t(lang, n_uz, n_ru)
            if ic != "🟢" and note:
                todo.append(f"{label}: {note}")
            if key == "protarget_state" and v in ("incomplete", "failed") and notes.get("protarget"):
                lines.append("   " + short_note(str(notes["protarget"]), lang))
            if key == "subdivision_state" and v in ("differs", "error") and notes.get("subdivision"):
                lines.append(f"   1C: {str(notes['subdivision'])[:180]}")
        step = next_step(row, lang)
        if step:
            todo.insert(0, step)  # AN48: kartadagi holat va tashrif kuni bo'yicha keyingi qadam (sozlama yoqilgan bo'lsa)
        if st == "sent" and not todo:
            todo.append(_t(lang, "Hammasi joyida — nuqta 1C da yaratilgan, marshrutda va ProTarget'ga yuborilgan. "
                                 "Qayta qo'shish shart emas: ProTarget'da sinxronizatsiya qiling; baribir ko'rinmasa — "
                                 "ProTarget jamoasi (podklyucheniye/moderatsiya) ko'radi.",
                           "Всё в порядке — точка создана в 1С, в маршруте и отправлена в ProTarget. Повторно добавлять "
                           "не нужно: сделайте синхронизацию в ProTarget; если всё равно не видно — посмотрит команда "
                           "ProTarget (подключение/модерация)."))
        if row.get("outcome_at"):
            lines.append(_t(lang, "1C natijasi olingan: ", "Результат 1С получен: ") + _date(row["outcome_at"]))
    return lines, todo


DAY_RU = {"mon": "Пн", "tue": "Вт", "wed": "Ср", "thu": "Чт", "fri": "Пт", "sat": "Сб", "sun": "Вс"}
DAY_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def next_step(row, lang="uz", today=None):
    """AN48 (PM 03.12 17:30, standart taklif 1): «Yangi nuqta ProTarget'da chiqmayapti» — kartadagi holat bo'yicha keyingi qadam.
    (a) marshrutda, tashrif kuni bugun emas — kun, «Подключения», «Каталог → kod»; (b) «Нет в маршруте» — «Добавить в мой маршрут».
    Sozlama (Support → Sozlamalar → «PRBC kartasi: keyingi qadam») o'chiq bo'lsa yoki boshqa holat — "" (avvalgi karta)."""
    try:
        from support.models import Settings
        if not Settings.load().card_next_step:
            return ""
    except Exception:  # noqa: BLE001
        return ""
    state = row.get("route_state")
    if state == "in_route":
        days = [d for d in (row.get("visit_days") or []) if d in DAY_RU]
        if not days:
            return ""
        from django.utils import timezone
        now = today or timezone.localtime()
        if DAY_KEYS[now.weekday()] in days:
            return ""  # bugun tashrif kuni — kun sababi emas
        kun = ", ".join(DAY_RU[d] for d in DAY_KEYS if d in days)
        bugun = DAY_RU[DAY_KEYS[now.weekday()]]
        digits = re.sub(r"\D", "", str(row.get("dms_outlet_code") or ""))
        code = digits[-6:] if digits else ""
        kat = _t(lang, f" Bugun zakaz kerak bo'lsa — «Каталог» → nuqta kodini ({code}) yozib qidiring.",
                 f" Если заказ нужен сегодня — «Каталог» → найдите точку по коду ({code}).") if code else ""
        return _t(lang, f"Nuqta marshrutingizda bor — tashrif kuni: {kun}. Bugun {bugun}, shuning uchun bugungi ro'yxatda chiqmaydi. "
                        f"ProTarget → «Подключения» bo'limida {kun} kunini tanlab tekshiring.",
                  f"Точка есть в вашем маршруте — день посещения: {kun}. Сегодня {bugun}, поэтому в сегодняшнем списке её нет. "
                  f"В ProTarget → «Подключения» выберите день {kun}.") + kat
    if state == "not_in_route":
        return _t(lang, "Nuqta 1C'da yaratilgan, lekin marshrutingizga qo'shilmagan. PRBC'da nuqtani belgilang (✓), tashrif kunini tanlang "
                        "va «Добавить в мой маршрут» ni bosing. Keyin ProTarget → «Подключения» → shu kun → «Синхронизировать». "
                        "O'zingiz qo'sha olmasangiz — supervayzeringiz 1C orqali qo'shadi.",
                  "Точка создана в 1С, но не добавлена в ваш маршрут. В PRBC отметьте точку (✓), выберите день посещения и нажмите "
                  "«Добавить в мой маршрут». Затем ProTarget → «Подключения» → этот день → «Синхронизировать». Если не получается — "
                  "ваш супервайзер добавит через 1С.")
    return ""


def describe_attachment(row, lang="uz"):
    st = row.get("status") or ""
    icon, uz, ru = ATTACH.get(st, ("⚪", st, st))
    doc = row.get("route_document_number") or ""
    n = len(row.get("outlets") or [])
    line = (f"{icon} {_t(lang, 'Mavjud nuqtalarni marshrutga qo‘shish', 'Добавление существующих точек в маршрут')}"
            f"{f' ({n})' if n else ''}: **{_t(lang, uz, ru)}**" + (f" — № {doc}" if doc else "")
            + (f" ({_date(row.get('updated_at'))})" if row.get("updated_at") else ""))
    out = [line]
    if st == "failed" and row.get("last_error"):
        out.append("   1C: " + str(row["last_error"])[:200])
    if st == "sent" and row.get("route_posting_pending"):
        out.append(_t(lang, "   Hujjat hali o'tkazilmagan — 1C operatori o'tkazgach nuqtalar ilovada ko'rinadi.",
                      "   Документ ещё не проведён — после проведения оператором 1С точки появятся в приложении."))
    return out


def card(found, lang="uz"):
    """lookup() natijasi -> bitta javob matni (yoki "" — hech narsa topilmadi)."""
    blocks, todos, more = [], [], 0
    for ident, res in found.items():
        reqs = res.get("requests") or []
        for row in reqs[:MAX_ROWS]:
            lines, todo = describe_request(row, lang)
            blocks.append("\n".join(lines))
            todos += [x for x in todo if x not in todos]
        more += max(0, len(reqs) - MAX_ROWS)
        att = (res.get("attachments") or [])[:1]
        if att:
            blocks.append("\n".join(describe_attachment(att[0], lang)))
    if not blocks:
        return ""
    head = _t(lang, "📋 PRBC'dagi holat (jonli tekshiruv):", "📋 Статус в PRBC (проверено сейчас):")
    text = head + "\n\n" + "\n\n".join(blocks)
    if more:
        text += "\n\n" + _t(lang, f"…yana {more} ta ariza bor (PRBC → Savdo nuqtalari).",
                            f"…есть ещё {more} заявк(и) (PRBC → Торговые точки).")
    if todos:
        text += "\n\n👉 " + _t(lang, "Nima qilish kerak:", "Что делать:") + "\n" + "\n".join(f"• {x}" for x in todos)
    return text


TRANSIENT = REASONS[3][0]  # 1C bazasi band / javob bermadi — qayta yuborish yordam beradi


def resend_failed(found, client=None, conn=None, lang="uz", dry=False):
    """«1C rad etdi» + vaqtinchalik sabab (baza band, javob yo'q) -> arizani qayta yuborish (amal «outlet_resend»).
    Ruxsat o'chiq bo'lsa — faqat «kerak» qatori (mutaxassis bajaradi). Qaytaradi: javobga qo'shiladigan qatorlar."""
    from .access import _log
    from .actions import allowed, off_note
    lines = []
    for ident, res in found.items():
        for row in res.get("requests") or []:
            if row.get("status") != "failed" or row.get("can_send") is False:
                continue
            if not TRANSIENT.search(row.get("last_error") or ""):
                continue
            name = row.get("outlet_name") or row.get("counterparty_name") or ident
            if dry or not allowed(conn, "outlet_resend"):
                note = off_note(conn, "outlet_resend")
                lines.append(_t(lang, f"🧪 «{name}»: arizani 1C ga qayta yuborish kerak ({note[0]})",
                                f"🧪 «{name}»: нужно отправить заявку в 1С повторно ({note[1]})"))
                continue
            try:
                if client is None:
                    client = Client(conn)
                    client.timeout = TIMEOUT
                client.post(f"/integrations/outlet-requests/{row['id']}/send/")
                with _lock:
                    _cache.pop(ident, None)
                _log("bot", None, "outlet_resend", True, f"«{name}» (ariza #{row['id']}) 1C ga qayta yuborildi",
                     before={"status": "failed", "error": (row.get("last_error") or "")[:300]}, after={"sent": row["id"]})
                lines.append(_t(lang, f"🔧 «{name}»: ariza 1C ga qayta yuborildi — natija bir necha daqiqada.",
                                f"🔧 «{name}»: заявка повторно отправлена в 1С — результат через несколько минут."))
            except PrbcError as e:
                _log("bot", None, "outlet_resend", False, f"«{name}» (ariza #{row['id']}): {e}")
                lines.append(_t(lang, f"❌ «{name}»: qayta yuborib bo'lmadi — mutaxassis ko'radi.",
                                f"❌ «{name}»: не удалось отправить повторно — посмотрит специалист."))
        # «Marshrutimga qo'shish» so'rovi: 1C xato bergan + vaqtinchalik sabab -> qayta navbat (amal «route_resend»)
        for row in (res.get("attachments") or [])[:1]:
            acts = row.get("actions")
            if row.get("status") != "failed" or (isinstance(acts, list) and "requeue" not in acts):
                continue
            if not TRANSIENT.search(row.get("last_error") or ""):
                continue
            name = row.get("counterparty_name") or ident
            if dry or not allowed(conn, "route_resend"):
                note = off_note(conn, "route_resend")
                lines.append(_t(lang, f"🧪 «{name}»: marshrutga qo'shish so'rovini qayta yuborish kerak ({note[0]})",
                                f"🧪 «{name}»: нужно повторить добавление в маршрут ({note[1]})"))
                continue
            try:
                if client is None:
                    client = Client(conn)
                    client.timeout = TIMEOUT
                client.post(f"/integrations/route-attachments/{row['id']}/requeue/")
                with _lock:
                    _cache.pop(ident, None)
                _log("bot", None, "route_resend", True, f"«{name}» (marshrut so'rovi #{row['id']}) qayta navbatga qo'yildi",
                     before={"status": "failed", "error": (row.get("last_error") or "")[:300]}, after={"requeued": row["id"]})
                lines.append(_t(lang, f"🔧 «{name}»: marshrutga qo'shish 1C ga qayta yuborildi — natija bir necha daqiqada.",
                                f"🔧 «{name}»: добавление в маршрут повторно отправлено в 1С — результат через несколько минут."))
            except PrbcError as e:
                _log("bot", None, "route_resend", False, f"«{name}» (marshrut so'rovi #{row['id']}): {e}")
                lines.append(_t(lang, f"❌ «{name}»: marshrut so'rovini qayta yuborib bo'lmadi — mutaxassis ko'radi.",
                                f"❌ «{name}»: не удалось повторить добавление в маршрут — посмотрит специалист."))
    return lines


REFRESH_AFTER = 3600            # 1C natijasi shundan eski bo'lsa — qayta so'raladi; har ariza soatiga bir marta
REFRESH_STATES = ("sent", "duplicate")
_refreshed: dict = {}


def _stale(row):
    from django.utils import timezone
    from django.utils.dateparse import parse_datetime
    at = parse_datetime(row.get("outcome_at") or "") if row.get("outcome_at") else None
    return at is None or (timezone.now() - at).total_seconds() > REFRESH_AFTER


def refresh(found, client):
    """1C'da yaratilgan / mavjud nuqtaning HOZIRGI holati (marshrut, ProTarget, bo'linma) — 1C natijasi eskirgan arizalar
    uchun ``POST /integrations/outlet-requests/{id}/refresh-outcome/`` (KOORDINATSIYA 3d P1). PRBC: «faqat o'qiydi»,
    30 s ichida takror — 429; 1C javob bermasa — 502 (hech narsa o'zgarmaydi). Qaytaradi: yangilangan arizalar soni."""
    n = 0
    if client is None or not hasattr(client, "post"):
        return 0
    for res in found.values():
        rows = res.get("requests") or []
        for i, row in enumerate(rows[:MAX_ROWS]):
            rid = row.get("id")
            if not rid or row.get("status") not in REFRESH_STATES or not _stale(row):
                continue
            with _lock:
                if time.time() - _refreshed.get(rid, 0) < REFRESH_AFTER:
                    continue
                _refreshed[rid] = time.time()
            try:
                new = client.post(f"/integrations/outlet-requests/{rid}/refresh-outcome/", {})
            except PrbcError as e:
                log.info("refresh-outcome %s: %s", rid, e)
                continue
            if isinstance(new, dict) and new.get("id") == rid:
                rows[i] = new  # keshdagi natija ham yangilanadi
                n += 1
    return n


def status_for(text, lang="uz", client=None, ocr=""):
    """Matn/skrinshot matnidan identifikator topib, PRBC holati kartasini qaytaradi ("" — yo'q yoki o'chiq).
    PRBC ariza ekrani skrinshotidagi raqam (#3862) ham identifikator."""
    ids = find_ids(text, ocr)
    ids += [x for x in request_ids("\n".join(x for x in (text, ocr) if x)) if x not in ids]
    if not ids:
        return "", []
    if client is None:
        conn = connection()
        if conn is None:
            return "", ids
        client = Client(conn)
        client.timeout = TIMEOUT
    found = lookup(ids, client=client)
    try:
        refresh(found, client)  # «ProTarget'da chiqmayapti»: kartada 1C'ning hozirgi javobi (eski emas)
    except Exception:  # noqa: BLE001 — qo'shimcha: xatosi holat kartasini to'xtatmasin
        log.exception("PRBC 1C natijasini yangilash")
    text_out = card(found, lang)
    if text_out:
        try:
            extra = resend_failed(found, client=client, conn=connection(), lang=lang)
        except Exception:  # noqa: BLE001 — qo'shimcha amal: xatosi holat kartasini to'xtatmasin
            log.exception("PRBC arizani qayta yuborish")
            extra = []
        if extra:
            text_out += "\n\n" + "\n".join(extra)
    return text_out, ids
