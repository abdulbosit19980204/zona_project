"""«Dublikat ariza», «ikki marta zayavka», «такая заявка уже есть» — shu STIR / JShShIR (yoki joy) bo'yicha PRBC'dagi
boshqa arizalar (KOORDINATSIYA 3d P5 / T5).

PRBC: ``GET /integrations/outlet-requests/duplicates/?connection=&inn|pinfl=&lat=&lon=`` — faqat o'qiydi. Har yoqilgan
1C bazasi (prbc.existing.bases) so'raladi. Javob: ariza №, nuqta nomi, holati, sanasi, 1C kodi, sababi — agent yangi
ariza ochmaydi, mavjudini kuzatadi. STIR yo'q bo'lsa — bot bir marta so'raydi; raqam faqat skrinshotda bo'lsa va topilmasa
— javob berilmaydi (OCR xato o'qigan bo'lishi mumkin)."""
import logging
import re
import threading
import time
from dataclasses import dataclass

from .client import PrbcError, items_of
from .existing import _client, bases, tax_ids
from .outlets import STATUS

log = logging.getLogger("prbc")

DUP_RX = re.compile(r"dublikat|дубликат|dublicat|duplicate|ikki\s+marta\s+(ariza|zayavk|qo.?sh)|"
                    r"(повторн\w*|двойн\w*)\s+заявк|заявк\w*\s+уже\s+(есть|существует|создан)|"
                    r"такая\s+заявка|(bunday|shu)\s+(ariza|zayavka)\s+(bor|mavjud)|"
                    r"(ariza|zayavka)\s+(allaqachon|oldin)\s+(bor|berilgan|yuborilgan)", re.I)
TTL = 300
MAX_ROWS = 5

_cache: dict = {}
_lock = threading.Lock()


@dataclass
class Result:
    kind: str     # "ask" | "card"
    text: str
    note: str = ""


def _t(lang, uz, ru):
    return ru if lang == "ru" else uz


ORDER_RX = re.compile(r"zakaz|заказ|buyurtma|order", re.I)  # «dublikat zakaz» — boshqa holat (standart #6)


def is_question(text, ocr=""):
    return bool(DUP_RX.search(f"{text or ''}\n{ocr or ''}")) and not ORDER_RX.search(text or "")


def lookup(tax, client=None):
    """[(baza kodi, [qator])] — faqat topilganlari; None — PRBC javob bermadi."""
    now = time.time()
    with _lock:
        hit = _cache.get(tax)
        if hit and now - hit[0] < TTL:
            return hit[1]
    client = client or _client()
    if client is None:
        return None
    try:
        conns = bases(client)
    except PrbcError as e:
        log.warning("PRBC 1C bazalari: %s", e)
        return None
    out, ok = [], False
    for cid, code in conns:
        params = {"connection": cid, ("pinfl" if len(tax) == 14 else "inn"): tax, "page_size": 20}
        try:
            rows = items_of(client.get("/integrations/outlet-requests/duplicates/", params))
        except PrbcError as e:
            log.info("duplicates %s: %s", code, e)
            continue
        ok = True
        if rows:
            out.append((code, rows))
    if not ok:
        return None
    with _lock:
        _cache[tax] = (time.time(), out)
    return out


def _row(r, lang):
    icon, uz, ru = STATUS.get(r.get("status") or "", ("⚪", r.get("status") or "—", r.get("status") or "—"))
    name = " ".join((r.get("outlet_name") or "").split())[:60]
    bits = [f"№{r.get('id')} «{name}»", f"{icon} {_t(lang, uz, ru)}"]
    if r.get("created_at"):
        bits.append(str(r["created_at"])[:10])
    if r.get("dms_outlet_code"):
        bits.append(_t(lang, "1C kodi ", "код 1С ") + r["dms_outlet_code"])
    line = "• " + " · ".join(bits)
    if r.get("fact_address"):
        line += "\n   " + " ".join(r["fact_address"].split())[:90]
    if r.get("reason"):
        code = (r["reason"] or "").strip().lower()
        why = REASON.get(code)
        why = _t(lang, *why) if why else " ".join(r["reason"].split())[:90]
        line += "\n   " + _t(lang, "Nega takror: ", "Почему повтор: ") + why
    return line


# PRBC «reason» kodi -> tushunarli matn (noma'lumi o'zgarmay ko'rsatiladi)
REASON = {
    "inn": ("STIR bir xil", "тот же ИНН"),
    "pinfl": ("JShShIR bir xil", "тот же ПИНФЛ"),
    "location": ("joylashuvi juda yaqin", "очень близкое местоположение"),
    "geo": ("joylashuvi juda yaqin", "очень близкое местоположение"),
    "coords": ("joylashuvi juda yaqin", "очень близкое местоположение"),
    "name": ("nomi o'xshash", "похожее название"),
    "phone": ("telefon raqami bir xil", "тот же телефон"),
}


def card(found, tax, lang="uz"):
    if not found:
        return _t(lang, f"🔁 PRBC'da tekshirildi: {tax} bo'yicha boshqa (takror) ariza yo'q.",
                  f"🔁 Проверено в PRBC: других (повторных) заявок по {tax} нет.")
    lines = [_t(lang, f"🔁 PRBC'da {tax} bo'yicha arizalar bor:", f"🔁 В PRBC уже есть заявки по {tax}:")]
    for code, rows in found:
        if len(found) > 1:
            lines.append(f"{code}:")
        lines += [_row(r, lang) for r in rows[:MAX_ROWS]]
        if len(rows) > MAX_ROWS:
            lines.append(_t(lang, f"…yana {len(rows) - MAX_ROWS} ta", f"…ещё {len(rows) - MAX_ROWS}"))
    lines.append(_t(lang, "👉 Yangi ariza ochmang — mavjudining holatini kuzating (PRBC → Savdo nuqtalari). Rad etilgan bo'lsa — "
                          "sababini tuzatib, o'sha arizani qayta yuboring.",
                    "👉 Новую заявку не создавайте — следите за существующей (PRBC → Торговые точки). Если отклонена — "
                    "исправьте причину и отправьте ту же заявку повторно."))
    return "\n".join(lines)


def ask_text(lang="uz"):
    return _t(lang, "Takror arizani tekshirib beraman — mijozning STIR (9 raqam) yoki JShShIR (14 raqam)ini yozing.",
              "Проверю повторные заявки — напишите ИНН (9 цифр) или ПИНФЛ (14 цифр) клиента.")


def handle(text, ocr="", lang="uz", asked=False, client=None):
    """Result yoki None (bu holat emas / PRBC ishlamayapti — oddiy oqim)."""
    if not is_question(text, ocr):
        return None
    ids = tax_ids(text, ocr)
    if not ids:
        return None if asked else Result("ask", ask_text(lang), "dublikat: STIR so'raldi")
    found = lookup(ids[0], client=client)
    if found is None:
        return None
    if not found and ids[0] not in tax_ids(text):
        return None  # raqam faqat skrinshotdan — «topilmadi» demaymiz
    return Result("card", card(found, ids[0], lang), f"PRBC dublikat: {ids[0][:3]}… — {sum(len(r) for _c, r in found)} ta")
