"""Bot javoblari aniqligini o'lchash (egasining talabi: yuborilgan javoblarning >=90% to'g'ri).

To'plam: oxirgi N kunda xodim javob bergan jonli savollar (savol -> xodimning haqiqiy javobi, kim javob bergani).
Har savolga bot HOZIR nima qilardi (javob yubormasdan): ``engine.decide`` — bilim bazasi, qoida, AI. Baholanayotgan
savolning o'z xodim javobi AI'ga namuna qilib berilmaydi (``engine.EVAL_HOLDOUT``).

Hukm (AI-hakam, xodim javobi bilan solishtirib):
  correct — mazmuni xodim javobi bilan bir xil yoki to'g'ri;  partial — qisman to'g'ri / kam;  wrong — noto'g'ri;
  bot uzatgan bo'lsa (needs_human) — handoff (mas'ul to'g'riligi alohida).
Mas'ul: botning mas'uli (toifa egasi yoki yozuv mas'uli) savolga haqiqatda javob bergan xodim / uning jamoasi bilan mosmi.

Ikki raqam (PM qoidasi, KOORDINATSIYA T6, 29.11):
  «hammasi» — to'plamdagi har savol alohida;
  «mustaqil savollar» — suhbat qoidasi (0e, AI'siz) bo'yicha ochiq savolning davomi bo'lgan xabar o'z ildiz savoli bilan
  bitta holat sifatida baholanadi (matnlari birlashtiriladi); son — holatlar soni. Davom xabarlari JIM chiqarilmaydi.
Bloklar (jonli botdagi aksiya / 1C / PRBC tekshiruvlari, faqat o'qiydiganlari): bot o'zi hal qildi deb faqat ANIQ KARTA
(1C/PRBC fakti) yoki TO'G'RI SO'RASH (yetishmagan ma'lumot) hisoblanadi; «karta + mas'ulga uzatish» va vazifa bilan
uzatish — qamrovga emas, faqat «mas'ul to'g'ri» ga. 1C/PRBC'ga faqat o'qish, natija 1 soat keshda (qayta o'lchov
qayta so'ramaydi). AI-hakam (--judge) bo'lsa — blok javobi ham baholanadi, «wrong» (xodim javobiga zid) qamrovdan chiqadi.
"""
import hashlib
import json
import logging
import os
import re
import time
from collections import Counter
from datetime import timedelta

from django.utils import timezone

from . import engine
from .models import Message

log = logging.getLogger(__name__)

EVAL_DIR = os.environ.get("SUPPORT_EVAL_DIR", "/var/lib/foydali/eval")
BLOCK_TTL = 3600
COVER_BLOCKS = ("card", "ask")  # qamrovga kiradigan blok natijalari
# xodim blok natijasini rad etgan: «Это не тот случай», «это не то», «boshqa holat» (T10, 28317)
STAFF_REJECT_RX = re.compile(
    r"не\s+тот\s+случай|это\s+не\s+то\b|это\s+друго|другой\s+случай|не\s+про\s+то|"
    r"boshqa\s+(holat|narsa|masala|gap)|bu\s+(emas|boshqa)\b|unaqa\s+emas|shunaqa\s+emas", re.I)

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {"verdict": {"type": "string", "enum": ["correct", "partial", "wrong"]},
                   "reason": {"type": "string"}},
    "required": ["verdict", "reason"],
    "additionalProperties": False,
}
JUDGE_SYSTEM = """Sen support bot javoblarining sifat nazoratchisisan. Agentning savoli, mutaxassisning haqiqiy javobi
(to'g'ri deb olinadi) va botning javobi beriladi. Botning javobini baholang:
- correct: bot javobi mutaxassis javobi bilan mazmunan bir xil yoki agentning muammosini to'g'ri hal qiladi;
- partial: yo'nalish to'g'ri, lekin muhim qadam yetishmaydi yoki ortiqcha/umumiy;
- wrong: boshqa muammoga javob, noto'g'ri ko'rsatma, yoki mutaxassis bajargan ishni bot "o'zingiz qiling" deydi.
Mutaxassis javobi aniq holatga yozilgan bo'lsa ("ulab qo'ydim", "tekshirdim, to'g'rilandi"), bot to'g'ri mas'ulga
yo'naltirishi yoki shu ishni tushuntirishi correct/partial hisoblanadi. Qisqa sabab yozing (o'zbekcha)."""


def staff_key(u):
    """Javob bergan xodim -> {ism, jamoa}: umumiy akkaunt — operatori; kontakt — jamoasi; jamoa a'zosi — jamoasi."""
    if u is None:
        return set()
    names = set()
    c = u.contact if u.contact_id else None
    if c is not None:
        if c.operator_id:
            names.add(c.operator.name)
        names.add(c.name)
        if c.member_id:
            names.add(c.member.name)
    if u.member_id:
        names.add(u.member.name)
        if u.member.member_of_id:
            names.add(u.member.member_of.name)
    return {n.strip().lower() for n in names if n}


def sample(days=30, limit=200):
    """Xodim (bot emas) mazmunli javob bergan jonli savollar, yangisidan."""
    since = timezone.now() - timezone.timedelta(days=days)
    out = []
    qs = (Message.objects.filter(kind=Message.QUESTION, source="live", created_at__gte=since)
          .exclude(group__is_test=True)  # test guruh (VAZIFALAR) — egasining sinovi, baholash to'plamiga kirmaydi
          .select_related("user").order_by("-created_at"))
    for q in qs.iterator():
        text = (q.text or "").strip()
        if not q.ocr_text and not engine.learnable_question(text):
            continue
        r = (Message.objects.filter(question=q, kind=Message.STAFF, user__isnull=False)
             .select_related("user__member__member_of", "user__contact__member", "user__contact__operator")
             .order_by("created_at").first())
        if r is None or not engine.learnable_answer(r.text) or engine.not_an_answer(r.text) or engine.is_clarifying(r.text):
            continue
        out.append((q, r))
        if len(out) >= limit:
            break
    return out


def judge(question, staff_answer, bot_answer):
    from zona.ai import service as ai
    from zona.models import AITaskConfig
    msg = (f"AGENT SAVOLI:\n{question[:1500]}\n\nMUTAXASSIS JAVOBI (to'g'ri):\n{staff_answer[:1500]}\n\n"
           f"BOT JAVOBI:\n{bot_answer[:2000]}")
    data, _meta = ai.run(AITaskConfig.SUPPORT, None, "support eval", JUDGE_SYSTEM, msg, JUDGE_SCHEMA)
    return str(data.get("verdict") or "wrong"), str(data.get("reason") or "")[:300]


# ------------------------------------------------------------------ bloklar (jonli botdagi hook zanjiri, faqat o'qish)
def blocks(q, text, ocr, lang, d):
    """-> (tur, matn, manba) yoki None. tur: "card" — aniq 1C/PRBC fakti; "ask" — yetishmagan ma'lumotni so'radi;
    "card_handoff" — fakt + mas'ulga uzatish; "handoff" — blok so'rovni yig'ib mas'ulga uzatdi (aksiya). 1 soat keshda."""
    from django.core.cache import cache
    key = "eval:block:" + hashlib.sha1(f"{q.pk}|{text}|{ocr}|{lang}".encode("utf-8")).hexdigest()
    try:
        hit = cache.get(key)
    except Exception:  # noqa: BLE001 — kesh ishlamasa ham o'lchov davom etadi
        hit = None
    if hit is not None:
        return tuple(hit) if hit else None
    res = _blocks(q, text, ocr, lang, d)
    try:
        cache.set(key, list(res) if res else [], BLOCK_TTL)
    except Exception:  # noqa: BLE001
        pass
    return res


def _blocks(q, text, ocr, lang, d):  # noqa: C901 — runner._process_question hook tartibi
    answered = d is not None and not d.needs_human and bool(d.text)
    standard = answered and d.entry is not None
    raw = "\n".join(x for x in (text, ocr) if x)

    def safe(fn):
        try:
            return fn()
        except Exception:  # noqa: BLE001 — bitta blok xatosi o'lchovni to'xtatmasin
            log.exception("eval blok")
            return None

    if not answered:  # PRBC ariza holati kartasi (engine.live_prbc — jonli botdagidek)
        x = safe(lambda: engine.live_prbc(d, raw, text, ocr, lang))
        if x is not None and x.stage == "prbc" and x.live:
            return ("card", x.live, "prbc.outlets")
    from prbc import address, dupes, existing, mine, routes
    r = safe(lambda: existing.handle(text, ocr, lang, d.entry.title if d is not None and d.entry is not None else ""))
    if r is not None:
        return ("ask" if r.kind == "ask" else "card", r.text, "prbc.existing")
    if not answered:
        card = safe(lambda: mine.handle(text, ocr, q.user, lang))
        if card:
            return ("card", card, "prbc.mine")
    if routes.is_question(text):
        from onec import visits
        card = "\n\n".join(x for x in (safe(lambda: visits.handle(text, q.user, lang)) or "",
                                         safe(lambda: routes.handle(text, q.user, lang)) or "") if x)
        if card:
            return ("card", card, "1c.visits")
    for mod, name in ((dupes, "prbc.dupes"), (address, "prbc.address")):
        r = safe(lambda m=mod: m.handle(text, ocr, lang))
        if r is not None:
            return ("ask" if r.kind == "ask" else "card", r.text, name)
    from onec import orders, stock
    r = safe(lambda: orders.handle(text, ocr, lang, standard=standard))
    if r is not None and not (r.kind == "ask" and standard):
        kind = "ask" if r.kind == "ask" else ("card_handoff" if r.escalate else "card")
        return (kind, r.text, "1c.orders")
    r = safe(lambda: stock.handle(text, ocr, lang))
    if r is not None and not (r[0] == "ask" and standard):
        kind = "ask" if r[0] == "ask" else ("card_handoff" if r[1] else "card")
        return (kind, r[1] if r[0] == "ask" else r[0], "1c.stock")
    if not (standard and not d.entry.creates_task):
        from . import promo, systems
        if systems.detect(text, ocr, d.entry.title if d is not None and d.entry is not None else "")["category"] == "promo":
            info = safe(lambda: promo.analyse(text, ocr, bool(q.photo_file_id), q.user))
            if info is not None:
                if info.missing:
                    return ("ask", promo.ask_text(info, lang, ""), "promo")
                fact = safe(lambda: promo.check(info, text, ocr, lang, q.group.title if q.group_id else ""))
                return ("card_handoff" if fact else "handoff", fact or promo.summary_text(info, lang, ""), "promo")
    return None


# ------------------------------------------------------------------ mustaqil savollar (suhbat ildizi)
def _ancestor(m, window, memo, depth):
    """Savol (Message) suhbatining ildizi: o'zi davom bo'lsa — uning ildizi; takror (dup) — asl savol."""
    from . import conversation
    m = conversation._root(m) or m
    return root_of(m, window, memo, depth + 1) or m


def _reply_author(q):
    """Saqlangan reply muallifi (Message.reply_to_from): "self" / "other" (boshqa agent) / "" (noma'lum, bot, xodim)."""
    from .models import TgUser
    fr = getattr(q, "reply_to_from", None)
    if not fr:
        return ""
    if q.user_id and q.user.tg_id == fr:
        return "self"
    tu = TgUser.objects.filter(tg_id=fr).first()
    return "" if tu is None or tu.is_staff else "other"


def _continues(q, root):
    from . import conversation
    try:
        return not conversation.new_topic(q.text or "", root, bool(q.photo_file_id), use_ai=False)
    except Exception:  # noqa: BLE001
        return False


def root_of(q, window, memo, depth=0):
    """q jonli botda (runner.handle tartibi, AI'siz) ochiq savolning davomi bo'lardimi — ildiz savol (Message) yoki None:
    1) bot so'roviga / xodimning aniqlashtiruvchi savoliga (yoki savol egasining qo'shimchasiga) reply — o'sha savol;
    2) o'z savoliga reply — suhbat qoidasi (conversation.new_topic) qaror qiladi; boshqa odamning savoliga reply — mustaqil;
    3) reply bo'lmasa — shu odamning oxirgi xabari (savol yoki davom) `thread_window` daqiqa ichida bo'lsa — qoida."""
    if q.pk in memo:
        return memo[q.pk]
    memo[q.pk] = None  # tsikldan himoya
    from . import conversation
    root = None
    other = False
    if depth < 5 and q.user_id:
        if q.reply_to_id:
            parent = Message.objects.filter(bot_id=q.bot_id, chat_id=q.chat_id, message_id=q.reply_to_id).first()
            if parent is not None and parent.kind in (Message.CLARIFY, Message.INFO) and parent.question_id:
                root = _ancestor(parent.question, window, memo, depth)
            elif parent is None:
                asked = Message.objects.filter(bot_id=q.bot_id, chat_id=q.chat_id, bot_reply_id=q.reply_to_id,
                                               kind=Message.QUESTION).first()
                if asked is not None and asked.pk != q.pk:
                    root = _ancestor(asked, window, memo, depth)
                else:  # bot saqlamagan xabarga reply — T8 qoidasi (muallif noma'lum bo'lsa — ochiq savol ≤30 daqiqa)
                    author = _reply_author(q)
                    if author == "other":
                        other = True
                    else:
                        cand = conversation.reply_root(q.bot, q.chat_id, q.user, author, q.text or "", now=q.created_at)
                        if cand is not None and cand.pk != q.pk and cand.created_at < q.created_at:
                            root = _ancestor(cand, window, memo, depth)
            elif parent.kind == Message.QUESTION and parent.user_id != q.user_id:
                other = True  # boshqa odamning savoliga reply — bu odamning o'z suhbati emas
            elif parent.kind == Message.QUESTION and parent.pk != q.pk:
                cand = _ancestor(parent, window, memo, depth)
                if _continues(q, cand):
                    root = cand
        if root is None and not other and window:
            last = (Message.objects.filter(bot_id=q.bot_id, chat_id=q.chat_id, user_id=q.user_id,
                                           kind__in=[Message.QUESTION, Message.INFO], created_at__lt=q.created_at,
                                           created_at__gte=q.created_at - timedelta(minutes=window))
                    .exclude(pk=q.pk).exclude(stage=Message.ANNOUNCE).select_related("question").order_by("-created_at").first())
            base = None if last is None else (last if last.kind == Message.QUESTION else last.question)
            if base is not None and base.status != Message.IGNORED and base.user_id == q.user_id:
                cand = _ancestor(base, window, memo, depth)
                if cand.created_at >= q.created_at - timedelta(hours=conversation.MAX_AGE_HOURS) and _continues(q, cand):
                    root = cand
    if root is not None and root.pk == q.pk:
        root = None
    memo[q.pk] = root
    return root


def _decide(text, ocr, alert, lang, use_ai):
    if use_ai:
        return engine.decide(text or ocr, lang, text=text, ocr=ocr, alert=alert, live=False)
    with engine.no_ai():  # jonli botdagidek to'liq yo'l, faqat AI'siz
        return engine.decide(text or ocr, lang, text=text, ocr=ocr, alert=alert, live=False)


def _ids(text):
    """Holat identifikatorlari: UZ-kod, STIR, JShShIR, zakaz raqami (tovar kodisiz)."""
    from .tasks import case_keys
    return case_keys(text or "")


def block_valid(blk, qtext, ocr, staff_text):
    """Blok natijasi qamrovga kiradimi (T10): karta — undagi identifikator (UZ / STIR / zakaz) savolda (matn yoki skrinshot)
    ham bo'lsa; xodim javobi rad («не тот случай», «boshqa holat») bo'lsa — yo'q. -> (ok, sabab)."""
    if not blk or blk[0] not in COVER_BLOCKS:
        return False, ""
    if STAFF_REJECT_RX.search(staff_text or ""):
        return False, "xodim rad etdi"
    if blk[0] == "card":
        card_ids = _ids(blk[1])
        if card_ids and not (card_ids & _ids(f"{qtext or ''} {ocr or ''}")):
            return False, "kartadagi identifikator savolda yo'q"
    return True, ""


def _judge_block(use_judge, question, staff, btext):
    if not use_judge:
        return ""
    try:
        return judge(question, staff, btext)[0]
    except Exception:  # noqa: BLE001
        return "error"


def run(days=30, limit=200, use_judge=True, out_path=None, progress=None, use_ai=False):
    """use_ai=False — bot javobi faqat bilim bazasi/shablon/qoida bilan (fast, AI so'rovisiz); True — AI ham
    (jonli botdagidek). Hakam (use_judge) har yuborilgan javobga bitta AI so'rovi. AI limiti jonli bot bilan umumiy!"""
    from .models import Settings
    pairs = sample(days, limit)
    engine.EVAL_HOLDOUT.clear()
    engine.EVAL_HOLDOUT.update(q.pk for q, _r in pairs)
    rows = []
    window = Settings.load().thread_window or 0
    memo = {}
    try:
        for i, (q, r) in enumerate(pairs, 1):
            t0 = time.monotonic()
            text = (q.text or "").strip()
            lang = engine.detect_lang(text or q.ocr_text)
            try:
                if use_ai:
                    d = engine.decide(text or q.ocr_text, lang, text=text, ocr=q.ocr_text or "",
                                      alert=q.alert_text or "", live=False)
                else:  # jonli botdagidek to'liq yo'l, faqat AI'siz (fast=True qamrovni kamaytirib ko'rsatardi)
                    with engine.no_ai():
                        d = engine.decide(text or q.ocr_text, lang, text=text, ocr=q.ocr_text or "",
                                          alert=q.alert_text or "", live=False)
            except Exception as e:  # noqa: BLE001 — bitta savol xatosi butun baholashni to'xtatmasin
                log.exception("eval decide %s", q.pk)
                d, err = None, str(e)[:200]
            else:
                err = ""
            if d is None:  # javob topilmadi — jonli oqimdagidek odamga uzatiladi (toifa egasi bilan)
                d = engine.apply_owner(engine.Decision("", None, 0, "", True, []), text, q.ocr_text or "")
            sent = bool(d is not None and not d.needs_human and d.text)
            blk = None if sent else blocks(q, text, q.ocr_text or "", lang, d)
            bok, bwhy = block_valid(blk, text, q.ocr_text or "", r.text)
            bverdict = _judge_block(use_judge, text or (q.ocr_text or "")[:500], r.text, blk[1]) if bok else ""
            covered = sent or bool(bok and bverdict != "wrong")
            root = root_of(q, window, memo)
            owner = d.responsible[0]["name"] if d is not None and d.responsible else ""
            who = staff_key(r.user)
            owner_ok = bool(owner) and owner.strip().lower() in who
            verdict, reason = ("handoff", "") if not sent else ("", "")
            if sent and use_judge:
                try:
                    verdict, reason = judge(text or q.ocr_text[:500], r.text, d.text)
                except Exception as e:  # noqa: BLE001
                    verdict, reason = "error", str(e)[:200]
            rows.append({"id": q.pk, "at": q.created_at.isoformat(), "group": q.group.title if q.group_id else "",
                         "question": (text or q.ocr_text)[:400], "photo": bool(q.photo_file_id),
                         "staff": r.user.staff_name(), "staff_answer": r.text[:600],
                         "stage": d.stage if d is not None else "", "confidence": d.confidence if d is not None else 0,
                         "entry": d.entry.title[:120] if d is not None and d.entry else "",
                         "bot_answer": (d.text if d is not None else "")[:800], "sent": sent,
                         "owner": owner, "owner_ok": owner_ok, "verdict": verdict, "reason": reason, "error": err,
                         "note": (d.note if d is not None else "")[:200],
                         "block": blk[0] if blk else "", "block_src": blk[2] if blk else "",
                         "block_text": (blk[1] if blk else "")[:600], "block_verdict": bverdict or bwhy,
                         "covered": covered, "root": root.pk if root is not None else None,
                         "secs": round(time.monotonic() - t0, 1)})
            if progress:
                progress(i, len(pairs), rows[-1])
        cases = independent(pairs, rows, memo, use_ai, use_judge)
    finally:
        engine.EVAL_HOLDOUT.clear()
    summ = summary(rows)
    summ["independent"] = summary_cases(cases)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"at": timezone.now().isoformat(), "days": days, "summary": summ, "rows": rows, "cases": cases}, f,
                      ensure_ascii=False, indent=1)
    return summ, rows


def independent(pairs, rows, memo, use_ai, use_judge):
    """Mustaqil savollar: davom xabari ildiz savoli bilan bitta holat (matnlar birlashtiriladi) — holatlar ro'yxati."""
    by_id = {r["id"]: r for r in rows}
    groups = {}
    for q, r in pairs:
        root = memo.get(q.pk)
        groups.setdefault(root.pk if root is not None else q.pk, (root if root is not None else q, []))[1].append((q, r))
    out = []
    for rid, (root, members) in groups.items():
        merged = [q for q, _r in members if q.pk != rid]
        if not merged:  # davomi yo'q — o'z natijasi
            row = by_id[rid]
            out.append({"root": rid, "members": [rid], "covered": row["covered"], "owner_ok": row["owner_ok"],
                        "sent": row["sent"], "block": row["block"]})
            continue
        parts = [root, *sorted(merged, key=lambda m: m.created_at)]
        text = "\n".join(x for x in dict.fromkeys((m.text or "").strip() for m in parts) if x)
        ocr = "\n".join(x for x in dict.fromkeys((m.ocr_text or "").strip() for m in parts) if x)
        lang = engine.detect_lang(text or ocr)
        try:
            d = _decide(text, ocr, root.alert_text or "", lang, use_ai)
        except Exception:  # noqa: BLE001
            log.exception("eval case %s", rid)
            d = None
        if d is None:
            d = engine.apply_owner(engine.Decision("", None, 0, "", True, []), text, ocr)
        sent = bool(not d.needs_human and d.text)
        blk = None if sent else blocks(root, text, ocr, lang, d)
        staff = members[0][1]
        bok, _why = block_valid(blk, text, ocr, " ".join(r.text or "" for _q, r in members))
        bverdict = _judge_block(use_judge, text[:500], staff.text, blk[1]) if bok else ""
        owner = d.responsible[0]["name"] if d.responsible else ""
        who = set().union(*(staff_key(r.user) for _q, r in members))
        out.append({"root": rid, "members": [q.pk for q, _r in members], "covered": sent or bool(bok and bverdict != "wrong"), "owner_ok": bool(owner) and owner.strip().lower() in who,
            "sent": sent, "block": blk[0] if blk else ""})
    return out


def summary_cases(cases):
    n = len(cases)
    cov = sum(1 for c in cases if c["covered"])
    hand = [c for c in cases if not c["covered"]]
    return {"cases": n, "covered": cov, "coverage_pct": round(100 * cov / n) if n else 0,
            "merged": sum(len(c["members"]) - (1 if c["root"] in c["members"] else 0) for c in cases),
            "owner_ok_pct_on_handoff": round(100 * sum(c["owner_ok"] for c in hand) / len(hand)) if hand else None}


def latest(path=None):
    """Panel uchun: eng so'nggi baholash xulosasi (EVAL_DIR/eval_*.json) yoki None. Eng yangisi — o'zgarish vaqti bo'yicha
    (nom bo'yicha «eval_fast_…» «eval_2026…» dan keyin turardi — panelda eski tezkor o'lchov ko'rinardi, 30.11);
    tezkor o'lchov fayllari (eval_fast_*) — boshqa usul, panelga olinmaydi."""
    import glob
    files = sorted((f for f in glob.glob(os.path.join(path or EVAL_DIR, "eval_*.json"))
                    if not os.path.basename(f).startswith("eval_fast_")), key=os.path.getmtime)
    if not files:
        return None
    try:
        key = (files[-1], os.path.getmtime(files[-1]))
        if _LATEST["key"] == key:  # panel har 30 s so'raydi — fayl o'zgarmaguncha qayta o'qilmaydi
            return _LATEST["value"]
        with open(files[-1], encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    s = data.get("summary") or {}
    ind = s.get("independent") or {}
    _LATEST["key"] = key
    _LATEST["value"] = {"at": data.get("at"), "days": data.get("days"), "questions": s.get("questions"),
            "covered": s.get("covered", s.get("bot_answered")), "coverage_pct": s.get("coverage_all_pct", s.get("coverage_pct")),
            "independent": ind or None, "owner_ok_pct_on_handoff": s.get("owner_ok_pct_on_handoff")}
    return _LATEST["value"]


_LATEST = {"key": None, "value": None}


def summary(rows):
    n = len(rows)
    sent = [r for r in rows if r["sent"]]
    v = Counter(r["verdict"] for r in sent)
    judged = v["correct"] + v["partial"] + v["wrong"]
    covered = [r for r in rows if r.get("covered", r["sent"])]
    hand = [r for r in rows if not r.get("covered", r["sent"])]
    return {"questions": n, "bot_answered": len(sent), "coverage_pct": round(100 * len(sent) / n) if n else 0,
            "covered": len(covered), "coverage_all_pct": round(100 * len(covered) / n) if n else 0,
            "blocks": dict(Counter(r.get("block") for r in rows if r.get("block"))),
            "verdicts": dict(v), "accuracy_pct": round(100 * v["correct"] / judged) if judged else None,
            "accuracy_with_partial_pct": round(100 * (v["correct"] + v["partial"]) / judged) if judged else None,
            "handoff": len(hand),
            "owner_ok_pct_on_handoff": round(100 * sum(r["owner_ok"] for r in hand) / len(hand)) if hand else None,
            "by_stage": dict(Counter(r["stage"] or "-" for r in rows))}


def markdown(summ, rows, limit=40):
    ind = summ.get("independent") or {}
    lines = [f"# Bot aniqligi — baholash ({timezone.localdate():%d.%m.%Y})", "",
             f"- **Hammasi:** {summ['questions']} savol — bot o'zi hal qilardi **{summ.get('covered', summ['bot_answered'])}** "
             f"({summ.get('coverage_all_pct', summ['coverage_pct'])}%): bilim bazasi {summ['bot_answered']} "
             f"({summ['coverage_pct']}%) + bloklar (aniq karta / to'g'ri so'rash)",
             f"- **Mustaqil savollar:** {ind.get('cases', '—')} holat — bot o'zi hal qilardi **{ind.get('covered', '—')}** "
             f"({ind.get('coverage_pct', '—')}%); ildizga qo'shilgan davom xabarlari: {ind.get('merged', 0)}; uzatilganlarda "
             f"mas'ul to'g'ri {ind.get('owner_ok_pct_on_handoff')}%",
             f"- Bloklar: {summ.get('blocks', {})} (qamrovga faqat card va ask; card_handoff / handoff — faqat mas'ul)",
             f"- Yuborilgan javoblar aniqligi: **{summ['accuracy_pct']}%** to'g'ri; qisman bilan {summ['accuracy_with_partial_pct']}%"
             f" — hukmlar: {summ['verdicts']}",
             f"- Uzatilganlarda mas'ul to'g'ri: {summ['owner_ok_pct_on_handoff']}%", f"- Bosqichlar: {summ['by_stage']}", "",
             "## Xato javoblar", "", "| # | Savol | Xodim javobi | Bot javobi | Sabab |", "|---|---|---|---|---|"]
    def cell(s):
        return " ".join(str(s).split()).replace("|", "/")[:160]
    for r in [r for r in rows if r["verdict"] == "wrong"][:limit]:
        lines.append(f"| {r['id']} | {cell(r['question'])} | {cell(r['staff_answer'])} | {cell(r['bot_answer'])} | "
                     f"{cell(r['reason'])} |")
    lines += ["", "## Qisman", "", "| # | Savol | Xodim javobi | Bot javobi | Sabab |", "|---|---|---|---|---|"]
    for r in [r for r in rows if r["verdict"] == "partial"][:limit]:
        lines.append(f"| {r['id']} | {cell(r['question'])} | {cell(r['staff_answer'])} | {cell(r['bot_answer'])} | "
                     f"{cell(r['reason'])} |")
    blk = [r for r in rows if r.get("block")]
    lines += ["", "## Bloklar (PM tekshirsin: xodim javobiga zid emasmi)", "",
              "| # | Blok | Qamrov | Savol | Xodim javobi | Bot (blok) |", "|---|---|---|---|---|---|"]
    for r in blk[:limit]:
        lines.append(f"| {r['id']} | {r['block_src']} · {r['block']} | {'✅' if r['covered'] else '—'}"
                     f"{' ' + r['block_verdict'] if r.get('block_verdict') else ''} | {cell(r['question'])} | "
                     f"{cell(r['staff_answer'])} | {cell(r['block_text'])} |")
    merged = [r for r in rows if r.get("root")]
    lines += ["", "## Davom xabarlari (ildiz savoli bilan bitta holat)", "", "| # | Ildiz | Savol |", "|---|---|---|"]
    for r in merged[:limit]:
        lines.append(f"| {r['id']} | {r['root']} | {cell(r['question'])} |")
    return "\n".join(lines) + "\n"
