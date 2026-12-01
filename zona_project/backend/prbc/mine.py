"""Agentning o'z arizalari (KOORDINATSIYA 3d P4): «ariza moderatsiyada qachon o'tadi», «Ожидает проверки» — savolda
UZ-kod / STIR bo'lmasa ham bot savol beruvchining PRBC'dagi so'nggi arizalarini o'qiydi va holatini tushuntiradi.

PRBC: ``GET /integrations/outlet-requests/?created_by=<id>`` — faqat o'qiydi. Savol beruvchi PRBC'ga bog'langan bo'lishi
kerak (1C xodimlari: Telegram → PRBC shaxs; qo'lda moslash). Karta — prbc.outlets kartasi bilan bir xil (holat, 1C,
marshrut, ProTarget, bo'linma, nima qilish kerak). Kod yozilgan savol — prbc.outlets (live_prbc) yo'li."""
import logging
import re
import threading
import time
from datetime import timedelta

from django.utils import timezone

from .client import PrbcError, items_of
from .outlets import TIMEOUT, card, connection, find_ids

log = logging.getLogger("prbc")

ASK_RX = re.compile(r"moderats|модерац|ожидает\s+провер|tasdiql|tasdiq\s+kut|qachon\s+o.?t|когда\s+(пройд|одобр|подтверд)|"
                    r"заявк|ariza|odobr|одобр", re.I)
# PRBC akkaunti / profil tasdig'i («Tasdiq kutilmoqda — hisobni administrator…») — boshqa holat (prbc.access, shablon)
ACCOUNT_RX = re.compile(r"hisob|akkaunt|аккаунт|учетн|учётн|profil|профил|registr|регистр|parol|пароль|login|логин", re.I)
# Skrinshot (OCR) faqat PRBC ekrani bo'lsa savol belgisi: «Ожидает проверки», «Заявка № 3862». ProTarget «отправлена на
# модерацию» / «moderatsiyaga yuborildi» ekrani PRBC arizasi savoli EMAS (AN18: 5 kartadan 4 tasi begona nuqtalar edi)
OCR_RX = re.compile(r"ожидает\s+провер|tekshiruv\s+kutil|заявк\w*\s*(?:№|#)\s*\d{3,6}|ariza\w*\s*(?:№|#)\s*\d{3,6}", re.I)
PT_RX = re.compile(r"(?:торгов\w+\s+точк\w*|savdo\s+nuqtasi)[\s\S]{0,140}?(?:отправлен\w*\s+на\s+модерац|moderatsiyaga\s+yuborildi)", re.I)
PT_NAME_RX = re.compile(r"(?:торговая\s+точка|savdo\s+nuqtasi)\s+(?!торговая\s+точка|savdo\s+nuqtasi)([\s\S]{3,100}?)\s+"
                        r"(?:отправлена|moderatsiyaga)", re.I)
DAYS = 14
MAX_ROWS = 3
FETCH_ROWS = 20  # skrinshotdagi nuqta so'nggi 3 tadan oldingi ariza bo'lishi mumkin
# yuridik shakl va umumiy so'zlar — nom solishtiruvida hisobga olinmaydi / yolg'iz o'zi yetmaydi
_LEGAL = {"masuliyati", "cheklangan", "jamiyat", "jamiyati", "oilaviy", "korxona", "korxonasi", "xususiy", "mchj", "ooo", "yatt", "xk",
          "ogli", "ugli", "oglu", "qizi", "kizi", "qizy", "kyzy", "oglы", "угли", "кизи", "qyzy", "ogly", "ugly",
          "dehqon", "dexqon", "xojaligi", "fermer", "общество", "ответственностью"}
_GENERIC = {"mini", "market", "magazin", "shop", "savdo", "bozor", "supermarket", "servis", "trade", "group", "biznes"}
TTL = 120

_cache: dict = {}
_lock = threading.Lock()


def is_question(text, ocr=""):
    """Ariza holati savoli va unda mijoz kodi / STIR yo'q (bor bo'lsa — prbc.outlets kartasi)."""
    t = f"{text or ''}\n{ocr or ''}"
    if ACCOUNT_RX.search(text or "") or not (ASK_RX.search(text or "") or OCR_RX.search(ocr or "") or PT_RX.search(ocr or "")):
        return False
    return not find_ids(t)


def screen_outlet(ocr):
    """ProTarget moderatsiya ekranidagi nuqta nomi («Торговая точка Komilova Zumrad отправлена на модерацию!») yoki ""."""
    m = PT_NAME_RX.search(ocr or "") if PT_RX.search(ocr or "") else None
    return " ".join(m.group(1).split()).strip(" «»\"“”") if m else ""


def _words(name):
    from support.tasks import norm_name
    return {w for w in norm_name(name).split() if w not in _LEGAL}


def same_name(a, b):
    """Nuqta nomlari bitta joymi: kirill / lotin va yuridik shakldan qat'i nazar; biri ikkinchisining ichida bo'lsa —
    kamida 2 so'z («Komilova Zumrad» ⊂ «KOMILOVA ZUMRAD ISOYEVNA») va umumiy so'zdan boshqasi ham bo'lishi shart."""
    from support.engine import _damerau1
    x, y = _words(a), _words(b)
    if not x or not y:
        return False
    small, big = (x, y) if len(x) <= len(y) else (y, x)
    if not small - _GENERIC:
        return False
    # skrinshot xato o'qilishi mumkin («CHINPOʻLAT ОС» = «CHINPO‘LAT O‘G‘LI»): so'zlarning ≥ 75% i mos, 1 harf farq — shu so'z
    common = {w for w in small if any(w == v or (min(len(w), len(v)) >= 5 and _damerau1(w, v)) for v in big)}
    if len(small) == 1:
        return x == y
    return len(common) >= 2 and bool(common - _GENERIC) and len(common) >= 0.75 * len(small)


def rows_for(rows, name):
    return [r for r in rows if any(same_name(name, r.get(k)) for k in ("outlet_name", "counterparty_name", "dms_counterparty_name"))]


def recent(pid, client):
    """Shu PRBC foydalanuvchisi oxirgi DAYS kunda yaratgan arizalar (yangisi birinchi) yoki None (PRBC javob bermadi)."""
    now = time.time()
    with _lock:
        hit = _cache.get(pid)
        if hit and now - hit[0] < TTL:
            return hit[1]
    since = (timezone.localdate() - timedelta(days=DAYS)).isoformat()
    try:
        data = client.get("/integrations/outlet-requests/", {"created_by": pid, "ordering": "-updated_at",
                                                              "page_size": FETCH_ROWS, "created_from": since})
    except PrbcError as e:
        log.warning("PRBC agent arizalari (%s): %s", pid, e)
        return None
    rows = [r for r in items_of(data) if isinstance(r, dict)][:FETCH_ROWS]
    with _lock:
        _cache[pid] = (time.time(), rows)
    return rows


def handle(text, ocr="", user=None, lang="uz", client=None):
    """Karta matni yoki "" — bu savol emas / savol beruvchi PRBC'ga bog'lanmagan / arizasi yo'q / PRBC javob bermadi."""
    if user is None or not is_question(text, ocr):
        return ""
    conn = connection()
    if conn is None and client is None:
        return ""
    from .control import _prbc_of_tg
    pid = _prbc_of_tg(user, conn)
    if not pid:
        return ""
    if client is None:
        from .client import Client
        client = Client(conn)
        client.timeout = TIMEOUT
    rows = recent(pid, client)
    if not rows:
        return ""
    name = screen_outlet(ocr)
    if name or PT_RX.search(ocr or ""):
        # ProTarget moderatsiya ekrani: faqat skrinshotdagi nuqtaning o'z arizasi; mos kelmasa — karta yo'q, oddiy standart (AN18)
        rows = rows_for(rows, name)[:1] if name else []
        if not rows:
            return ""
    rows = rows[:MAX_ROWS]
    text_out = card({"mine": {"requests": rows, "attachments": []}}, lang)
    if not text_out:
        return ""
    head_old = "📋 PRBC'dagi holat (jonli tekshiruv):" if lang != "ru" else "📋 Статус в PRBC (проверено сейчас):"
    if name:
        head_new = ("📋 Skrinshotdagi nuqta bo'yicha arizangiz (PRBC, jonli):" if lang != "ru"
                    else "📋 Ваша заявка по точке со скриншота (PRBC, проверено сейчас):")
        return text_out.replace(head_old, head_new, 1)
    head_new = (f"📋 Sizning so'nggi arizalaringiz (PRBC, {DAYS} kun, jonli):" if lang != "ru"
                else f"📋 Ваши последние заявки (PRBC, {DAYS} дн., проверено сейчас):")
    return text_out.replace(head_old, head_new, 1)
