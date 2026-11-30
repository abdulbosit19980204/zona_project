"""Xodimga ketgan savolni HOZIRGI dvigatelda AI'siz qayta yurgizish (KOORDINATSIYA NAVBAT 11, M1/M2).

Haftalik o'lchov eski xabarlarni o'sha paytdagi sabab bilan ko'rsatadi; bu modul «bot hozir nima qilardi?» deb so'raydi:
jonli botdagi tartib — bilim bazasi / andoza / qoida / rasm (engine.decide, AI'siz) → jonli karta va bloklar (PRBC, 1C,
aksiya — evaluate.blocks) → mazmunsiz xabarga aniqlovchi savol (clarify.needed). Natija turi:
  standart   — tasdiqlangan javob (andoza, savol-javob, qoida, rasm);
  karta      — jonli PRBC / 1C fakti (ariza holati, zakaz, qoldiq, marshrut);
  aniqlovchi — yetishmagan ma'lumot so'raladi (blok yoki aniqlovchi savol);
  uzatish    — blok so'rovni yig'ib mas'ulga uzatadi (masalan, aksiya);
  yo'q       — javob yo'q (xodimga ketadi);
  ?          — vaqt chegarasidan oshdi / xato (o'lchanmadi).
Bitta og'ir blok (1C sekin) butun ishni to'xtatmasin: har savolga vaqt chegarasi va umumiy byudjet."""
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutTimeout

log = logging.getLogger("support")
ANSWER_KINDS = ("standart", "karta", "aniqlovchi", "uzatish")  # «hozir javob beradi»
ITEM_TIMEOUT = 25    # soniya — bitta savol
BUDGET = 900         # soniya — butun ro'yxat (haftalik fon ishida)


def now_answer(q):
    """-> (tur, izoh). Faqat o'qish: hech narsa yuborilmaydi va saqlanmaydi."""
    from . import clarify, engine
    from .evaluate import blocks
    text = (q.text or "").strip()
    ocr = q.ocr_text or ""
    lang = engine.detect_lang(text or ocr)
    with engine.no_ai():
        d = engine.decide(text or ocr, lang, text=text, ocr=ocr, alert=getattr(q, "alert_text", "") or "", live=False)
    if d is None:
        d = engine.Decision("", None, 0, "", True, [])
    if not d.needs_human and d.text:
        title = d.entry.title[:60] if d.entry is not None else ""
        return "standart", f"{d.stage}:{title}"
    blk = blocks(q, text, ocr, lang, d)
    if blk:
        kind = {"card": "karta", "card_handoff": "uzatish", "ask": "aniqlovchi", "handoff": "uzatish"}.get(blk[0], "")
        if kind:
            return kind, blk[2]
    # jonli botdagidek: mazmunsiz xabar / noma'lum skrinshot — bitta aniqlovchi savol (bir marta so'ralgani hisobga olinmaydi)
    fresh = type("Q", (), {"stage": "", "next_ask_at": None, "text": q.text, "photo_file_id": q.photo_file_id})()
    try:
        if clarify.needed(fresh, d):
            return "aniqlovchi", "clarify"
    except Exception:  # noqa: BLE001
        log.exception("recheck clarify %s", q.pk)
    return "yo'q", ""


def _one(q):
    from django.db import close_old_connections
    try:
        return now_answer(q)
    except Exception as e:  # noqa: BLE001 — bitta savol xatosi ro'yxatni to'xtatmasin
        log.exception("recheck %s", q.pk)
        return "?", str(e)[:80]
    finally:
        close_old_connections()


def recheck(questions, item_timeout=ITEM_TIMEOUT, budget=BUDGET):
    """{savol id: (tur, izoh)}. item_timeout=None — ketma-ket shu oqimda (testlar: test bazasi tranzaksiyasi boshqa oqimga
    ko'rinmaydi); aks holda har savol alohida oqimda, chegaradan oshsa «?» (oqim fonda tugaydi, natija tashlanadi)."""
    from django.db import connection
    if connection.in_atomic_block:  # tranzaksiya ichida (testlar, atomic) — boshqa oqim ma'lumotni ko'rmaydi: ketma-ket
        item_timeout = None
    out = {}
    t0 = time.monotonic()
    for q in questions:
        if time.monotonic() - t0 > budget:
            out[q.pk] = ("?", "byudjet tugadi")
            continue
        if item_timeout is None:
            out[q.pk] = _one(q)
            continue
        ex = ThreadPoolExecutor(max_workers=1)
        fut = ex.submit(_one, q)
        try:
            out[q.pk] = fut.result(timeout=item_timeout)
        except FutTimeout:
            out[q.pk] = ("?", f"{item_timeout} s dan oshdi")
        finally:
            ex.shutdown(wait=False)
    return out


def tally(res):
    """{"answered": N, "left": M, "unknown": K, "by": {tur: soni}}."""
    from collections import Counter
    by = Counter(k for k, _x in res.values())
    return {"answered": sum(by[k] for k in ANSWER_KINDS), "left": by["yo'q"], "unknown": by["?"], "by": dict(by)}
