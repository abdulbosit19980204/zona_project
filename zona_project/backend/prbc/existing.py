"""«Этот ИНН/ПИНФЛ уже есть в 1С» — mijoz 1C'da allaqachon bor: bot shu STIR / JShShIR bo'yicha 1C'dagi kontragentni va
uning nuqtalarini PRBC orqali o'qiydi va javob boshiga qo'yadi (KOORDINATSIYA 3d P2).

PRBC: ``POST /integrations/existing-outlets/lookup/ {connection, inn | pinfl}`` — faqat o'qiydi (1C'da hech narsa
o'zgarmaydi); ``existing_outlets_enabled`` yoqilgan har bir 1C bazasi (food, nonfood) so'raladi. Javobda: kontragent,
nuqtalar (kod, nom, hudud, TT turi, faol/yopiq), kimning marshrutida va qaysi kunlari — agent yangi ariza ochmaydi,
mavjud nuqtani marshrutiga qo'shadi. STIR yozilmagan bo'lsa — bot bir marta so'raydi. Koordinata va telefon javobga
qo'shilmaydi."""
import logging
import re
import threading
import time
from dataclasses import dataclass

from .client import Client, PrbcError, items_of
from .outlets import TIMEOUT, connection, find_ids

log = logging.getLogger("prbc")

EXISTS_RX = re.compile(r"уже\s+(есть|существует)\s+в\s+1\s?[сc]|allaqachon\s+(bor|mavjud)|uje\s+est\s+v\s+1|"
                       r"already\s+exists|есть\s+в\s+1\s?[сc]\s+как\s+контрагент|1\s?[сc].?da\s+(avvaldan\s+)?bor\s+ekan", re.I)
TTL = 600            # bir STIR qisqa vaqtda qayta so'ralsa — kesh
CONN_TTL = 3600      # 1C bazalari ro'yxati
MAX_OUTLETS = 5
DAYS = {"mon": ("Du", "Пн"), "tue": ("Se", "Вт"), "wed": ("Chor", "Ср"), "thu": ("Pay", "Чт"), "fri": ("Ju", "Пт"),
        "sat": ("Sha", "Сб"), "sun": ("Yak", "Вс")}

_cache: dict = {}
_conns = {"at": 0.0, "rows": []}
_lock = threading.Lock()


@dataclass
class Result:
    kind: str     # "ask" — STIR so'raladi; "card" — 1C'dagi holat kartasi
    text: str
    note: str = ""


def _t(lang, uz, ru):
    return ru if lang == "ru" else uz


def is_question(text, ocr="", entry_title=""):
    """«1C'da allaqachon bor» holati: PRBC xabari (skrinshot) yoki savol matni, yoki bot shu shablonni topgan."""
    return bool(EXISTS_RX.search(f"{text or ''}\n{ocr or ''}") or "allaqachon bor" in (entry_title or "").lower())


def tax_ids(text, ocr=""):
    """Faqat STIR (9 raqam) va JShShIR (14 raqam) — lookup UZ-kod bilan ishlamaydi."""
    return [i for i in find_ids(f"{text or ''}\n{ocr or ''}") if i.isdigit()]


def _client():
    conn = connection()
    if conn is None:
        return None
    c = Client(conn)
    c.timeout = TIMEOUT
    return c


def bases(client):
    """existing_outlets_enabled yoqilgan 1C bazalari: [(id, kod)] — 1 soat keshda."""
    now = time.time()
    with _lock:
        if _conns["rows"] and now - _conns["at"] < CONN_TTL:
            return _conns["rows"]
    rows = [(c["id"], c.get("code") or c.get("name") or str(c["id"]))
            for c in items_of(client.get("/integrations/connections/", {"page_size": 50}))
            if c.get("id") and c.get("existing_outlets_enabled") and "copy" not in (c.get("code") or "")]
    with _lock:
        _conns.update(at=now, rows=rows)
    return rows


def lookup(tax, client=None):
    """[(baza kodi, natija)] — faqat topilganlari; None — PRBC'ga ulanib bo'lmadi (javobsiz davom etiladi)."""
    now = time.time()
    with _lock:
        hit = _cache.get(tax)
        if hit and now - hit[0] < TTL:
            return hit[1]
    client = client or _client()
    if client is None:
        return None
    out, ok = [], False
    try:
        conns = bases(client)
    except PrbcError as e:
        log.warning("PRBC 1C bazalari: %s", e)
        return None
    for cid, code in conns:
        body = {"connection": cid, ("pinfl" if len(tax) == 14 else "inn"): tax}
        try:
            r = client.post("/integrations/existing-outlets/lookup/", body)
        except PrbcError as e:
            log.info("existing-outlets %s: %s", code, e)
            continue
        ok = True
        if isinstance(r, dict) and r.get("found"):
            out.append((code, r))
    if not ok:
        return None
    with _lock:
        _cache[tax] = (time.time(), out)
    return out


def _days(days, lang):
    return ", ".join(DAYS.get(d, (d, d))[1 if lang == "ru" else 0] for d in days or [])


def _outlet_line(o, lang):
    name = " ".join((o.get("name") or "").split())
    bits = [f"{o.get('code') or '—'} «{name[:60]}»"]
    if o.get("territory_name"):
        bits.append(o["territory_name"])
    if o.get("outlet_type_name"):
        bits.append(_t(lang, "turi: ", "тип: ") + o["outlet_type_name"])
    bits.append(_t(lang, "faol", "активна") if o.get("active") else _t(lang, "❗ yopiq (faol emas)", "❗ закрыта (неактивна)"))
    line = "• " + " · ".join(bits)
    routes = [r for r in o.get("routes") or [] if r.get("employee_name")]
    if routes:
        parts = [r["employee_name"] + (f" ({_days(r.get('visit_days'), lang)})" if r.get("visit_days") else "")
                 for r in routes[:3]]
        line += "\n   " + _t(lang, "Marshrutda: ", "В маршруте: ") + "; ".join(parts)
    else:
        line += "\n   " + _t(lang, "Hech kimning marshrutida emas", "Ни в чьём маршруте нет")
    if o.get("pending_attachment_id"):
        line += "\n   " + _t(lang, "Marshrutga qo'shish arizasi ko'rib chiqilmoqda", "Заявка на добавление в маршрут на рассмотрении")
    return line


def card(found, tax, lang="uz"):
    """lookup() natijasi -> matn. Topilmasa — STIR'ni tekshirish iltimosi."""
    if not found:
        return _t(lang, f"🔎 1C'da tekshirildi: {tax} bo'yicha kontragent topilmadi. STIR / JShShIR to'g'ri yozilganini "
                        "tekshiring (skrinshotdagi raqam bilan).",
                  f"🔎 Проверено в 1С: по {tax} контрагент не найден. Проверьте, правильно ли указан ИНН / ПИНФЛ "
                  "(сверьте с номером на скриншоте).")
    blocks = []
    for code, r in found:
        cp = r.get("counterparty") or {}
        outlets = r.get("outlets") or []
        cname = " ".join((cp.get("name") or "").replace("null", "").split())  # 1C'da ba'zan «null null»
        if not cname and outlets:
            cname = " ".join((outlets[0].get("name") or "").split())
        head = _t(lang, f"🔎 1C ({code}) da bor: «{cname[:60]}»", f"🔎 Есть в 1С ({code}): «{cname[:60]}»")
        if cp.get("active") is False:
            head += _t(lang, " — ❗ kontragent faol emas", " — ❗ контрагент неактивен")
        lines = [head, _t(lang, f"Nuqtalari: {len(outlets)}", f"Точек: {len(outlets)}")]
        lines += [_outlet_line(o, lang) for o in outlets[:MAX_OUTLETS]]
        if len(outlets) > MAX_OUTLETS:
            lines.append(_t(lang, f"…yana {len(outlets) - MAX_OUTLETS} ta nuqta", f"…ещё {len(outlets) - MAX_OUTLETS} точ."))
        blocks.append("\n".join(lines))
    tail = _t(lang, "👉 Yangi ariza ochmang: kerakli nuqtani kodi bo'yicha marshrutingizga qo'shing (mavjud kartochkadan).",
              "👉 Новую заявку не создавайте: добавьте нужную точку в свой маршрут по её коду (из существующей карточки).")
    return "\n\n".join([*blocks, tail])


def ask_text(lang="uz"):
    return _t(lang, "Klient 1C'da qanday turganini tekshirib beraman — uning STIR (9 raqam) yoki JShShIR (14 raqam)ini yozing.",
              "Проверю, как клиент заведён в 1С — напишите его ИНН (9 цифр) или ПИНФЛ (14 цифр).")


def handle(text, ocr="", lang="uz", entry_title="", asked=False, client=None):
    """Result yoki None (bu holat emas / PRBC ishlamayapti — oddiy oqim)."""
    if not is_question(text, ocr, entry_title):
        return None
    ids = tax_ids(text, ocr)
    if not ids:
        return None if asked else Result("ask", ask_text(lang), "1C'da bor: STIR so'raldi")
    found = lookup(ids[0], client=client)
    if found is None:
        return None
    if not found and ids[0] not in tax_ids(text):
        # raqam faqat skrinshotdan (OCR xato o'qigan bo'lishi mumkin) — PRBC «bor» deb turganda «topilmadi» demaymiz
        return None
    return Result("card", card(found, ids[0], lang), f"1C'da bor: {ids[0][:3]}… — {len(found)} baza")
