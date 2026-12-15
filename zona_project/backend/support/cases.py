"""Mustaqil holatlar (AN6, 30.11) — ertalabki hisobot, /support holat paneli va bosh sahifa uchun BITTA qoida.

Holat = bitta agentning bitta muammosi. Savollar holatga shunday yig'iladi:
1) suhbat qoidasi (evaluate.root_of, AI'siz): davom xabari / aniqlashtirish javobi — ildiz savol bilan bitta holat;
2) birlashtirish: bir odam, bir guruh, oraliq ≤ MERGE_MIN daqiqa, ikkalasi ham client / visit / route oilasida va
   boshqa identifikator (UZ-kod, zakaz, STIR) yo'q — bitta holat (28625, 28628, 28630, 28632: bitta nuqta muammosi);
3) «savol emas» (rahmat, xodimga gap, so'rovga javob — levels.not_question) sanalmaydi; xodim javobiga reply
   («Уже заказ пробит, накладные вышли» — AN2 b) o'sha savolning holatiga qo'shiladi.

Bot hal qildi — holatda bot javob bergan savol bor, birortasi odamga uzatilmagan, «hal bo'lmadi» yo'q, xodim holatga
mazmunli javob yozmagan (ko'rsatma / izoh — eski «clarify» yozuvlari ham, AN4) va bot javobidan keyin agent yana muammo
yozmagan (28643 → 28644)."""
from datetime import timedelta

from django.core.cache import cache

from .models import Message, Settings

BOT_STAGES = ("template", "faq", "rule", "ai", "image", "prbc")  # holat paneli bilan bir xil
MERGE_MIN = 30
FAMILY = ("client", "visit", "route")


def _cat(q):
    if q.category:
        return q.category
    from . import systems
    try:
        return systems.detect(q.text or "", q.ocr_text or "")["category"] or ""
    except Exception:  # noqa: BLE001
        return ""


def _keys(c):
    from .tasks import case_keys
    out = set()
    for q in c:
        out |= case_keys(f"{q.text or ''} {q.ocr_text or ''}")
    return out


SAME_KEY_HOURS = 24  # bir odam, bir mijoz (UZ-kod), bir toifa — shu muddatda takror yozsa ham bitta holat (AN11: promo 4 marta)


def _fam(cat):
    return "cvr" if cat in FAMILY else cat


def _families(c):
    return {_fam(_cat(q)) for q in c} - {""}


def _family(c):
    cats = {_cat(q) for q in c} - {""}
    return bool(cats) and cats <= set(FAMILY)


def _other_outlet(a, b):
    """Ikkala holatda ham nuqta ma'lum va boshqa-boshqa, keyingisida shikoyat so'zi yo'q — alohida holat (28518 SULAYMONOV /
    28519 ABROROV, 28073 / 28099, 28056 / 28137). «Yana shuqa bolyapti» (28628 → 28652) — bitta muammo."""
    from .levels import REPEAT_COMPLAINT_RX
    from .tasks import outlet_sig, same_outlet
    sa, sb = {outlet_sig(q) for q in a} - {""}, {outlet_sig(q) for q in b} - {""}
    return bool(sa and sb and not any(same_outlet(x, y) for x in sa for y in sb) and not any(REPEAT_COMPLAINT_RX.search(q.text or "") for q in b))


def _mergeable(a, b):
    """a — oldingi holat, b — keyingi, bir odam va bir guruh: (1) ≤ MERGE_MIN va bir toifa oilasi (client / visit / route —
    bitta oila; boshqalari — o'z toifasi), identifikator to'qnashmaydi; yoki (2) ≤ SAME_KEY_HOURS, bir xil mijoz kodi va bir
    toifa (28648, 28651, 28660, 28691 — UZ-00026479 aksiyasi)."""
    last, head = a[-1], b[0]
    if not last.user_id or last.user_id != head.user_id or last.chat_id != head.chat_id:
        return False
    # eng yaqin savolgacha mutlaq oraliq: b holati a ichiga tushsa ham (a = [0, 300], b = [150 daq]) manfiy bo'lmaydi (PM 01.12)
    gap = min(abs(x.created_at - y.created_at) for x in a for y in b)
    fa, fb = _families(a), _families(b)
    ka, kb = _keys(a), _keys(b)
    if _other_outlet(a, b):
        return False
    if gap <= timedelta(minutes=MERGE_MIN) and fa and fb and fa & fb:
        return not (kb - ka) or not ka  # yangi holatda boshqa identifikator — alohida (3 xil klient — 3 holat)
    if gap <= timedelta(hours=SAME_KEY_HOURS) and ka and kb and (ka & kb) and fa & fb:
        return True
    ea, eb = {q.entry_id for q in a if q.entry_id}, {q.entry_id for q in b if q.entry_id}
    if gap <= timedelta(hours=SAME_KEY_HOURS) and ea & eb and not (ka and kb and not ka & kb):
        return True  # bir odamga bir xil standart qayta (28628 → 28652 → 28675) — bitta muammo
    return False


def staff_reply_root(q):
    """AN2 (b): xodim javobiga reply («Уже заказ пробит, накладные вышли» → Eldar'ning «Исправил…») — o'sha savolning
    suhbati (jonli bot endi qo'shimcha qiladi); «?», «hali bo'lmadi» yoki yangi identifikator bo'lsa — None."""
    rid = getattr(q, "reply_to_id", None)
    if not rid or not q.user_id:
        return None
    parent = (Message.objects.filter(bot_id=q.bot_id, chat_id=q.chat_id, message_id=rid, kind=Message.STAFF)
              .select_related("question").first())
    root = parent.question if parent is not None and parent.question_id else None
    if root is None or root.user_id != q.user_id or root.pk == q.pk:
        return None
    from .resolution import NOT_YET
    from .tasks import case_keys
    t = q.text or ""
    if "?" in t or NOT_YET.search(t) or (case_keys(t) - case_keys(f"{root.text or ''} {root.ocr_text or ''}")):
        return None
    return root


def build(qs):
    """Holatlar: [[Message, ...], ...] (yaratilish tartibida)."""
    from . import conversation, engine, evaluate, levels
    window = Settings.load().thread_window or 0
    memo, groups, order, key_of = {}, {}, [], {}
    with engine.no_ai():
        for q in qs.select_related("bot", "user", "group").order_by("created_at"):
            if levels.not_question(q):
                continue
            root = staff_reply_root(q) or evaluate.root_of(q, window, memo)
            if root is not None and root.user_id != q.user_id:
                root = None  # AN11 (4): boshqa odamning savoli — bitta holat emas ({28643 Нарина, 28705 Тима})
            if root is not None and _other_outlet(groups.get(root.pk) or [root], [q]):
                root = None  # suhbat oynasida bo'lsa ham boshqa nuqtaning ekrani — boshqa holat
            if root is None:
                # AN19: shu ish haqida supervayzer / hamkasb yozgan (28763 → 28750) yoki botning shu savol bo'yicha xabariga
                # boshqa odamning izohi (28761 → 28749) — bitta holat
                root = (conversation.colleague_root(q.bot_id, q.chat_id, q.user, q.text, now=q.created_at, open_only=False)
                        if q.user_id else None) or conversation.bot_thread_root(q)
            key = key_of.get(root.pk, root.pk) if root is not None else q.pk
            key_of[q.pk] = key
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append(q)
    merged = []
    for key in order:
        c = groups[key]
        tgt = next((m for m in reversed(merged[-30:]) if _mergeable(m, c)), None)
        if tgt is not None:
            tgt.extend(c)
        else:
            merged.append(list(c))
    return merged


def staff_answer(kind, text, question=None):
    """Xodim xabari holatga mazmunli javobmi: STAFF — mazmunli matn; CLARIFY (eski yozuvlar) — AN4 qoidasi bo'yicha
    aslida ko'rsatma / izoh bo'lsa («переподключите, нельзя внутри магазина фотографировать»)."""
    from prbc.tasks import meaningful

    from . import engine
    if not meaningful(text, refusal_ok=True, question=question):  # «нельзя …», «iloji yo'q», yopiq savolga «Bor» (AN33) ham
        return False
    return kind == Message.STAFF or not engine.is_clarifying(text)


def _asked_again(c):
    """Bir holatda agent bot javobidan keyin yana shu shikoyatni yozgan («Yana shuqa bolyapti», «Nimaga shuqa kop») — 28625 → 28628 →
    28652 → 28675: birinchi javobga 👍 bosgan bo'lsa ham bot hal qilmagan."""
    from . import levels
    first = min((q.answered_at for q in c if q.answered_at), default=None)
    return first is not None and any(q.created_at > first and levels.REPEAT_COMPLAINT_RX.search(q.text or "") for q in c)


def _complained_after(c):
    """Bot javobidan keyin agent shu holatga yana muammo yozgan (28643 → 28644 «клиенты исчезли… не появились»)."""
    from . import levels
    from .resolution import NOT_YET
    for q in c:
        if not q.answered_at:
            continue
        for t in Message.objects.filter(question=q, kind=Message.INFO, user_id=q.user_id,
                                        created_at__gt=q.answered_at).values_list("text", flat=True)[:10]:
            if t and (NOT_YET.search(t) or levels.PROBLEM_RX.search(t)):
                return True
    return False


def _handed_next(c, rows):
    """AN11 (3): shu odamning shu guruhdagi MERGE_MIN ichidagi keyingi savoli odamga ketgan (toifa oilasi bir xil yoki
    birida noma'lum, identifikator to'qnashmaydi) — oldingi javob ham yordam bermagan (28727 → 28731)."""
    last, fam, keys, own = c[-1], _families(c), _keys(c), {q.pk for q in c}
    for q in rows:
        if q.pk in own or q.user_id != last.user_id or q.chat_id != last.chat_id or not last.user_id:
            continue
        if not timedelta(0) < q.created_at - last.created_at <= timedelta(minutes=MERGE_MIN):
            continue
        if not (q.status == Message.ESCALATED or q.stage == "staff"):
            continue
        f2, k2 = _families([q]), _keys([q])
        if (not fam or not f2 or fam & f2) and not (keys and k2 and not keys & k2):
            return True
    return False


def tasked_ids(qs_ids):
    """PRBC vazifasi (SupportTask) ochilgan savollar — asosiy va takrorlar (dublikat)."""
    from .models import SupportTask
    ids = set(qs_ids)
    out = set(SupportTask.objects.filter(message_id__in=ids).values_list("message_id", flat=True))
    for dups in SupportTask.objects.exclude(duplicates=[]).values_list("duplicates", flat=True).order_by("-pk")[:2000]:
        out |= ids & set(dups or [])
    return out


def solved(c, staff=None, tasked=None):
    """Holatni bot hal qildimi: bot javob bergan savol bor, odamga uzatilmagan, «hal bo'lmadi» yo'q, PRBC vazifasi ochilmagan,
    👎 / «noto'g'ri» yo'q, xodimning mazmunli javobi yo'q va bot javobidan keyin agent yana muammo yozmagan (AN11)."""
    if not any(q.stage in BOT_STAGES and q.status != Message.DRAFTED for q in c) or any(q.status == Message.ESCALATED for q in c):
        return False  # AN61: yuborilmagan qoralama (drafted) — bot hal qilmagan
    if any(q.resolution == Message.NO for q in c):
        return False
    if any(q.review == "wrong" or q.feedback == -1 for q in c):
        return False  # 28723; 👍 («check» — tekshirish navbati) xato emas (AN23)
    if _asked_again(c):
        return False
    if (tasked if tasked is not None else tasked_ids([q.pk for q in c])) & {q.pk for q in c}:
        return False  # odamga PRBC vazifasi ochilgan (28657 → TASK-3319, 28660 → TASK-3318)
    rows = staff if staff is not None else list(Message.objects.filter(
        question_id__in=[q.pk for q in c], kind__in=[Message.STAFF, Message.CLARIFY]).values_list("kind", "text"))
    qtext = " ".join(q.text or "" for q in c)
    if any(staff_answer(k, t, qtext) for k, t in rows):
        return False
    return not _complained_after(c)


def count(qs, ttl=0):
    """(holatlar soni, bot hal qilgani). ttl > 0 — natija keshlanadi (savollar o'zgarsa kalit ham o'zgaradi)."""
    from django.db.models import Count, Max
    key = ""
    if ttl:
        fp = qs.aggregate(n=Count("id"), m=Max("id"), s=Count("staff_replies"))
        import hashlib
        sig = hashlib.md5(str(qs.query).encode()).hexdigest()[:16]  # barcha worker'larda bir xil kalit
        key = f"support:cases:{sig}:{fp['n']}:{fp['m']}:{fp['s']}"
        hit = cache.get(key)
        if hit is not None:
            return tuple(hit)
    cs = build(qs)
    staff = {}
    for qid, kind, txt in Message.objects.filter(question_id__in=[q.pk for c in cs for q in c],
                                                 kind__in=[Message.STAFF, Message.CLARIFY]).values_list("question_id", "kind", "text"):
        staff.setdefault(qid, []).append((kind, txt))
    tasked = tasked_ids([q.pk for c in cs for q in c])
    rows = [q for c in cs for q in c]
    res = (len(cs), sum(1 for c in cs if solved(c, [t for q in c for t in staff.get(q.pk, [])], tasked)
                        and not _handed_next(c, rows)))
    if ttl:
        cache.set(key, list(res), ttl)
    return res


def cached(qs, key, fresh=120, keep=24 * 3600, info=None):
    """AN14: (holatlar, bot) keshdan — so'rov kutmaydi. Kesh eskirgan / yo'q bo'lsa hisob FONDA (bitta oqim, qulf bilan)
    yangilanadi va eski qiymat qaytadi; birinchi marta — None (panel keyingi yangilanishda ko'rsatadi). Test tranzaksiyasida
    (fon oqimi ma'lumotni ko'rmaydi) — darhol hisoblanadi. info (dict) — {"at": hisoblangan vaqt, "refreshing"}."""
    import logging
    import threading
    import time

    from django.db import close_old_connections, connection
    info = info if info is not None else {}
    k = f"support:cases:v2:{key}"
    hit = cache.get(k)
    info.update(at=hit["at"] if hit else None, refreshing=False)
    if hit and time.time() - hit["at"] < fresh:
        return tuple(hit["val"])
    if connection.in_atomic_block:
        val = refresh(qs, key, keep)
        info.update(at=time.time())
        return val
    info.update(refreshing=True)
    if cache.add(k + ":lock", 1, 300):
        ids = list(qs.values_list("pk", flat=True))

        def run():
            close_old_connections()
            try:
                refresh(Message.objects.filter(pk__in=ids), key, keep)
            except Exception:  # noqa: BLE001 — hisob xatosi panelni to'xtatmasin
                logging.getLogger("support").exception("cases cached")
            finally:
                cache.delete(k + ":lock")
                close_old_connections()
        threading.Thread(target=run, daemon=True, name="cases-count").start()
    return tuple(hit["val"]) if hit else None


def refresh(qs, key, keep=24 * 3600):
    """Hozir hisoblab keshga yozish (fon oqimi va ish vaqtidagi isitish)."""
    import time
    val = count(qs)
    cache.set(f"support:cases:v2:{key}", {"at": time.time(), "val": list(val)}, keep)
    return val
