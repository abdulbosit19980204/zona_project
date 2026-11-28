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
DAYS = 14
MAX_ROWS = 3
TTL = 120

_cache: dict = {}
_lock = threading.Lock()


def is_question(text, ocr=""):
    """Ariza holati savoli va unda mijoz kodi / STIR yo'q (bor bo'lsa — prbc.outlets kartasi)."""
    t = f"{text or ''}\n{ocr or ''}"
    if not ASK_RX.search(t) or ACCOUNT_RX.search(text or ""):
        return False
    return not find_ids(t)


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
                                                              "page_size": MAX_ROWS, "created_from": since})
    except PrbcError as e:
        log.warning("PRBC agent arizalari (%s): %s", pid, e)
        return None
    rows = [r for r in items_of(data) if isinstance(r, dict)][:MAX_ROWS]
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
    text_out = card({"mine": {"requests": rows, "attachments": []}}, lang)
    if not text_out:
        return ""
    head_old = "📋 PRBC'dagi holat (jonli tekshiruv):" if lang != "ru" else "📋 Статус в PRBC (проверено сейчас):"
    head_new = (f"📋 Sizning so'nggi arizalaringiz (PRBC, {DAYS} kun, jonli):" if lang != "ru"
                else f"📋 Ваши последние заявки (PRBC, {DAYS} дн., проверено сейчас):")
    return text_out.replace(head_old, head_new, 1)
