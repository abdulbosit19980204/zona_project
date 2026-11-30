"""Haftalik standart taklifi (KOORDINATSIYA T14, T2 ning avtomatik shakli): har dushanba 08:00 (Toshkent) — o'tgan 7 kunda
odamga uzatilgan va xodim MAZMUNLI javob bergan savollar klasterlanadi:
  • klaster mavjud tasdiqlangan standartga yaqin — standartga yangi savol ko'rinishlari «tasdiq kutayotgan tahrir»
    (`Entry.pending`) sifatida taklif qilinadi (tasdiqlanmaguncha bot eski ko'rinishlar bilan ishlaydi);
  • yaqin standart yo'q — yangi qoralama (status «Ko'rib chiqilmoqda», uz + ru, mas'ul, umumlashtirilgan ko'rinishlar);
    shunday qoralama avvaldan bo'lsa — unga qo'shiladi (takror qoralama ochilmaydi).
Admin chatiga: «N ta qoralama — tasdiqlang (havola)».

Eval matni so'zma-so'z qo'shilmaydi (o'lchovni «sizdirmaslik»): savol ko'rinishi — savoldan mijozga xos qismlar (salom,
@murojaat, UZ-kod, raqam, pozivnoy, hudud, xodim ismi) olib tashlangan umumiy ibora (`dedupe.generic_phrase`) va u asl
xabarning o'zi bo'lmasligi kerak; Claude ulangan bo'lsa (Anthropic provayderi faol) — AI savol ko'rinishlarini
umumlashtiradi va javobni uz + ru yozadi; AI'siz — xodim javobi o'z tilida, ikkinchi til qoralamada to'ldiriladi.
Test guruhlar, tarix importi, takror va «savol emas» — kirmaydi (`workload.scoped`).
Qo'lda: `python manage.py support_weekly_drafts [--days 7] [--dry] [--send] [--ai/--no-ai]`."""
import logging
import re
from collections import Counter
from datetime import timedelta

from django.utils import timezone

from .models import Entry, Message

log = logging.getLogger("support")
RUN_WEEKDAY, RUN_HOUR = 0, 8   # dushanba 08:00, Toshkent
DAYS = 7                       # L1 o'lchovi — hafta
DRAFT_DAYS = 28                # qoralama nomzodlari — 4 hafta (NAVBAT 11 M2: 7 / 14 kunda har mavzu yakka)
MIN_ANSWER = 25                # xodim javobi shundan qisqa bo'lsa — mazmunli emas («Готово», «ko'raman»)
CLUSTER_SIM = 50               # bir klaster: umumiy iboralar o'xshashligi (0..100)
STANDARD_SIM = 60              # mavjud tasdiqlangan standartga «yaqin»
DRAFT_SIM = 85                 # mavjud qoralama — o'sha holat
MAX_CLUSTERS = 15
MAX_PHRASES = 5
MIN_NEW = 2                    # yangi qoralama faqat kamida shuncha (har xil odam) savolli mavzudan (bittalik — shovqin)
MIN_CONTENT = 3                # iborada kamida shuncha mazmunli so'z («шуни тезлаштириб куриб беринг» — yo'q)
BOT_STAGES = ("template", "faq", "rule", "ai", "image", "prbc")
AUTHOR = "haftalik taklif"
_MENTION = re.compile(r"@\w+")
_UZ_CODE = re.compile(r"(?i)\buz[-\s]?\d{5,}")


def _norm(t):
    return " ".join(re.findall(r"\w+", (t or "").lower()))


def phrase(text):
    """Umumlashtirilgan savol ko'rinishi yoki «»: mijozga xos qismlarsiz, hudud va xodim ismisiz, 14 so'zgacha; asl matnning
    o'zi bo'lsa (umumlashtirilmagan) — «» (eval matni so'zma-so'z qo'shilmaydi)."""
    from . import engine, selflearn
    from .dedupe import generic_phrase
    from .tasks import strip_greeting
    raw = " ".join((text or "").split())
    t = generic_phrase(strip_greeting(raw))
    if not t:
        return ""
    names = engine._staff_first_names()
    keep = []
    for w in t.split():
        tk = engine.toks(w)
        if tk and all(x.startswith(engine.REGION_STEMS) or x in names for x in tk):
            continue
        keep.append(w)
    t = " ".join(keep[:14]).strip(" -—,.;:!?")
    if not t or _norm(t) == _norm(raw) or not selflearn.variant_ok(t) or len(selflearn.content_words(t)) < MIN_CONTENT:
        return ""
    return t[:200]


def _staff_answer(q):
    """Savolga xodimning birinchi mazmunli javobi (aniqlashtiruvchi savol, «Готово», qisqa javob — emas) yoki None."""
    from . import engine
    for r in q.staff_replies.filter(kind=Message.STAFF).order_by("created_at")[:5]:
        t = _UZ_CODE.sub("", _MENTION.sub("", r.text or "")).strip()
        if len(t) < MIN_ANSWER or engine.not_an_answer(t) or engine.is_clarifying(t) or not engine.learnable_answer(t):
            continue
        return r, t
    return None


def _covered(q, text):
    """Bot hozir (AI'siz) o'zi javob beradimi — bunday savol taklifga kirmaydi."""
    from . import engine
    try:
        with engine.no_ai():
            d = engine.decide(text, q.lang or engine.detect_lang(text), text=q.text or "", ocr=q.ocr_text or "",
                              alert=q.alert_text or "", live=False)
    except Exception:  # noqa: BLE001
        return False
    return bool(d.entry is not None and not d.needs_human and d.entry.status == Entry.APPROVED)


def candidates(now=None, days=DAYS):
    """[(savol, savol matni, xodim javobi matni, umumiy ibora)] — odamga uzatilgan, xodim mazmunli javob bergan."""
    from .workload import scoped
    now = now or timezone.now()
    qs = (scoped(Message.objects.filter(kind=Message.QUESTION, created_at__gte=now - timedelta(days=days), created_at__lt=now))
          .exclude(stage="dup").exclude(status=Message.IGNORED).exclude(stage__in=BOT_STAGES)
          .select_related("group").order_by("created_at"))
    out = []
    from . import engine
    for q in qs:
        text = (q.text or "").strip()
        if not engine.substantive(text) or not engine.learnable_question(text):
            continue  # izohsiz rasm (OCR matni ibora bo'lolmaydi), salom, «@kimdir ko'rib bering»
        p = phrase(text)
        if not p:
            continue  # umumlashtirib bo'lmadi — so'zma-so'z qo'shilmaydi
        ans = _staff_answer(q)
        if ans is None or _covered(q, text):
            continue
        out.append((q, text, ans[1], p))
    return out


def clusters(items):
    """Ochko'z klasterlash: umumiy ibora (bo'lmasa savol matni) o'xshashligi ≥ CLUSTER_SIM va bir xil toifa."""
    from . import engine, systems
    groups = []
    for it in items:
        key = it[3] or it[1]
        cat = systems.detect(it[1])["category"]
        for g in groups:
            if (not cat or not g["cat"] or cat == g["cat"]) and engine.similarity(key, g["key"]) >= CLUSTER_SIM:
                g["items"].append(it)
                break
        else:
            groups.append({"key": key, "cat": cat, "items": [it]})
    groups.sort(key=lambda g: -len(g["items"]))
    return groups[:MAX_CLUSTERS]


def ai_ready():
    """Claude ulangan (Anthropic provayderi faol, kalit bor) — umumlashtirish va tarjima AI bilan."""
    from zona.models import AIProvider
    return AIProvider.objects.filter(kind="anthropic", is_active=True).exclude(api_key_enc="").exists()


AI_SYSTEM = """Sen StarGroup support botining bilim bazasi muharririsan. Senga bir mavzudagi agent savollari va xodim javoblari
beriladi. Standart javob qoralamasini yoz:
- title — qisqa umumiy sarlavha (o'zbek, lotin);
- questions — 3-5 ta UMUMLASHTIRILGAN savol ko'rinishi (o'zbek va rus aralash bo'lishi mumkin). Agent xabarini so'zma-so'z
  ko'chirma: mijoz nomi, kod, raqam, hudud, ism bo'lmasin;
- answer_uz — xodim javobi mazmunida o'zbekcha (lotin) javob; answer_ru — xuddi shu ruscha. Tugma va bo'lim nomlari ruscha
  qoladi, qavsda o'zbekcha izoh. Yangi ma'lumot qo'shma, faqat xodim aytganini umumlashtir."""
AI_SCHEMA = {"type": "object", "properties": {
    "title": {"type": "string"}, "questions": {"type": "array", "items": {"type": "string"}},
    "answer_uz": {"type": "string"}, "answer_ru": {"type": "string"}},
    "required": ["title", "questions", "answer_uz", "answer_ru"]}


def _ai_draft(g):
    from zona.ai import service as ai
    from zona.models import AITaskConfig
    msg = "\n\n".join(f"SAVOL: {t[:400]}\nXODIM JAVOBI: {a[:600]}" for _q, t, a, _p in g["items"][:6])
    data, _meta = ai.run(AITaskConfig.SUPPORT, None, "haftalik qoralama", AI_SYSTEM, msg, AI_SCHEMA)
    raws = {_norm(t) for _q, t, _a, _p in g["items"]}
    qs = [str(x).strip()[:200] for x in data.get("questions") or [] if str(x).strip() and _norm(x) not in raws]
    return {"title": str(data.get("title") or "").strip()[:190], "questions": qs[:MAX_PHRASES],
            "answer": str(data.get("answer_uz") or "").strip(), "answer_ru": str(data.get("answer_ru") or "").strip()}


def _plain_draft(g):
    from . import engine
    phrases = list(dict.fromkeys(p for *_x, p in g["items"] if p))[:MAX_PHRASES]
    answer = max((a for _q, _t, a, _p in g["items"]), key=len)[:1500]
    uz, ru = ("", answer) if engine.detect_lang(answer) == "ru" else (answer, "")
    return {"title": (phrases[0] if phrases else "")[:190], "questions": phrases, "answer": uz, "answer_ru": ru}


def _merge_questions(base, new, cap=60):
    seen = {_norm(x) for x in base}
    out = list(base)
    for p in new:
        if p and _norm(p) not in seen and len(out) < cap:
            out.append(p)
            seen.add(_norm(p))
    return out


def distinct(g):
    """Mavzudagi har xil savol beruvchilar soni: bir odamning (bir suhbatning) takrori 1 ta sanaladi (M2)."""
    return len({(q.user_id and ("u", q.user_id)) or ("q", q.pk) for q, *_x in g["items"]})


def propose(g, use_ai=False, dry=False):
    """Bitta klaster -> («phrases» | «draft» | «draft+» | «skip», yozuv yoki None, qo'shilgan ko'rinishlar soni)."""
    from . import engine
    from .runner import _add_source, learn_owner
    texts = [t for _q, t, _a, _p in g["items"]]
    approved = list(Entry.objects.filter(kind=Entry.FAQ, status=Entry.APPROVED))
    best, score = None, 0
    for t in texts:
        e, s = engine.match_faq(t, approved)
        if e is not None and s > score:
            best, score = e, s
    ids = [q.pk for q, *_x in g["items"]]
    now = timezone.now().isoformat()
    if best is not None and score >= STANDARD_SIM:
        draft = _plain_draft(g)  # mavjud standartga — umumlashtirilgan iboralar (AI shart emas)
        cur = (best.pending or {}).get("questions", best.questions or [])
        merged = _merge_questions(cur, draft["questions"])
        added = len(merged) - len(cur)
        if not added:
            return "skip", best, 0
        if not dry:
            best.pending = {**(best.pending or {}), "questions": merged, "by": AUTHOR, "at": now,
                            "note": f"{len(ids)} ta savol ({DRAFT_DAYS} kun): {', '.join(map(str, ids[:10]))}"}
            best.save(update_fields=["pending", "updated_at"])
        return "phrases", best, added
    draft = _plain_draft(g)
    pool = list(Entry.objects.filter(kind=Entry.FAQ, status__in=[Entry.NEW, Entry.REVIEW]))
    prev, pscore = None, 0
    for t in [*texts, *draft["questions"]]:
        e, s = engine.match_faq(t, pool)
        if e is not None and s > pscore:
            prev, pscore = e, s
    if prev is not None and pscore >= DRAFT_SIM:
        merged = _merge_questions(prev.questions or [], draft["questions"])
        added = len(merged) - len(prev.questions or [])
        if not added:
            return "skip", prev, 0
        if not dry:
            prev.questions = merged
            for q, *_x in g["items"]:
                prev.sources = _add_source(prev.sources, q)
            if prev.status == Entry.NEW:
                prev.status = Entry.REVIEW
            prev.save(update_fields=["questions", "sources", "status", "updated_at"])
        return "draft+", prev, added
    if distinct(g) < MIN_NEW:
        return "skip", None, 0  # bittalik mavzu (bir odamning takrori ham) — yangi qoralama ochilmaydi
    if use_ai and not dry:
        try:
            ai_draft = _ai_draft(g)
            if ai_draft["questions"]:
                draft = ai_draft
        except Exception as e:  # noqa: BLE001 — AI ishlamasa AI'siz qoralama
            log.info("weekly draft ai: %s", e)
    if not draft["questions"]:
        return "skip", None, 0
    if dry:
        return "draft", None, len(draft["questions"])
    e = Entry.objects.create(kind=Entry.FAQ, status=Entry.REVIEW, source="bot", author=AUTHOR,
                             title=draft["title"] or draft["questions"][0][:190], questions=draft["questions"],
                             answer=draft["answer"], answer_ru=draft["answer_ru"], sources=ids[-20:],
                             responsible=learn_owner(texts[0]),
                             claude_note=(f"Haftalik taklif: {len(ids)} ta savol ({DRAFT_DAYS} kun)"
                                          + ("" if draft["answer"] and draft["answer_ru"] else
                                             " — ikkinchi til tarjimasini to'ldiring"))[:300])
    return "draft", e, len(draft["questions"])


def run(now=None, days=DAYS, use_ai=None, dry=False, recheck_fn=None):
    """Haftalik taklif: -> {"candidates", "clusters", "drafts", "phrases", "items": [(tur, yozuv id, sarlavha, savollar)],
    "singles": yakka mavzular, "l1": L1 o'lchovi (hozirgi dvigatelda qayta tekshiruv bilan)}. Nomzodlar — DRAFT_DAYS kun;
    hozir standart yoki jonli karta bilan javob oladiganlari chiqariladi (M2)."""
    from . import recheck
    recheck_fn = recheck_fn or recheck.recheck
    use_ai = ai_ready() if use_ai is None else use_ai
    items = candidates(now, DRAFT_DAYS)
    now_res = recheck_fn([it[0] for it in items]) if items else {}
    answered = {pk for pk, (k, _x) in now_res.items() if k in ("standart", "karta")}
    items = [it for it in items if it[0].pk not in answered]
    groups = clusters(items)
    res = {"candidates": len(items), "clusters": len(groups), "drafts": 0, "draft_plus": 0, "phrases": 0, "items": [],
           "ai": use_ai,
           "by_q": {}, "singles": [], "answered_now": len(answered)}
    for g in groups:
        kind, e, n = propose(g, use_ai=use_ai, dry=dry)
        if kind == "skip":
            if e is None and distinct(g) < MIN_NEW:  # yakka mavzu — qoralama emas, PM ro'yxatda ko'radi
                q = g["items"][0][0]
                res["singles"].append({"id": q.pk, "key": g["key"][:90], "cat": g["cat"] or "",
                                       "group": q.group.title[:40] if q.group_id and q.group else "",
                                       "link": q.group.message_link(q.message_id) if q.group_id and q.group else ""})
            continue
        # «draft+» — mavjud qoralamaga ibora qo'shildi (yangi qoralama emas; PM 14:15: xabarda «yangi qoralama 1» chiqardi)
        res["drafts" if kind == "draft" else ("draft_plus" if kind == "draft+" else "phrases")] += 1
        res["items"].append((kind, e.pk if e else None, (e.title if e else g["key"])[:80], len(g["items"]), n))
        for q, *_x in g["items"]:
            res["by_q"][q.pk] = (kind, e.pk if e else None)
    res["l1"] = l1_review(now, days, res["by_q"], recheck_fn=recheck_fn)
    res["l1"]["singles"] = res["singles"]
    if not dry:
        res["l1_file"] = write_l1_report(res["l1"], now)
    return res


PROPOSAL = {"standart yo'q": "yangi standart kerak", "tekshiruv yo'q": "tekshiruv kerak (PRBC / 1C)",
            "kontekst": "aniqlovchi savol / ma'lumot so'rash", "AI yo'q": "AI sozlamasi / limit"}


NOW_LABEL = {"standart": "hozir standart bilan javob beradi", "karta": "hozir jonli karta (PRBC / 1C)",
             "aniqlovchi": "hozir aniqlovchi savol beradi", "uzatish": "hozir mas'ulga yig'ib uzatadi",
             "?": "qayta tekshirilmadi (vaqt)"}


def l1_review(now=None, days=DAYS, by_q=None, recheck_fn=None):
    """Xodimga ketgan L1 ning haftalik tahlili (KOORDINATSIYA L1-3): har biri uchun taklif — shu hafta ochilgan qoralama /
    ibora (bo'lsa) yoki sababiga ko'ra «yangi standart / tekshiruv / aniqlovchi savol kerak»; o'tgan hafta bilan solishtirish.
    -> {"cur": levels.summary, "prev": levels.summary, "rows": [{id, text, reason, group, link, proposal}]}."""
    from . import levels
    from .workload import scoped
    now = now or timezone.now()
    by_q = by_q or {}

    def qs(a, b):
        return (scoped(Message.objects.filter(kind=Message.QUESTION, created_at__gte=a, created_at__lt=b))
                .exclude(stage="dup").exclude(status=Message.IGNORED))
    week = timedelta(days=days)
    link = (lambda q: q.group.message_link(q.message_id) if q.group_id and q.group else "")
    cur = levels.summary(qs(now - week, now), limit=500, link=link)
    prev = levels.summary(qs(now - 2 * week, now - week), limit=0)
    # M1: shu savollar HOZIRGI dvigatelda (AI'siz) nima oladi — «yangi standart kerak» faqat hozir ham javobsizlarga
    from . import recheck
    msgs = {m.pk: m for m in Message.objects.filter(pk__in=[it["id"] for it in cur["items"]]).select_related("group", "user")}
    now_res = (recheck_fn or recheck.recheck)([msgs[i] for i in (it["id"] for it in cur["items"]) if i in msgs])
    rows = []
    for it in cur["items"]:
        kind, eid = by_q.get(it["id"], (None, None))
        now_kind, now_why = now_res.get(it["id"], ("?", ""))
        if kind == "phrases":
            prop = f"ibora taklif qilindi → #{eid}"
        elif kind and eid:
            prop = f"qoralama #{eid}"
        elif now_kind in NOW_LABEL:
            prop = NOW_LABEL[now_kind]
        else:
            prop = PROPOSAL.get(it["reason"], "")
        rows.append({**it, "proposal": prop, "now": now_kind, "now_why": now_why})
    return {"cur": cur, "prev": prev, "rows": rows, "recheck": recheck.tally(now_res)}


def _staff_pct(s):
    return round(100 * s["l1_staff"] / s["l1"]) if s["l1"] else None


def l1_share(s):
    """«77 / 129 (60%)» — xodimga ketgan L1 soni va L1 ichidagi ulushi (savollar soni haftadan haftaga o'zgaradi:
    solishtirish ulush bo'yicha)."""
    pct = _staff_pct(s)
    return f"{s['l1_staff']} / {s['l1']} ({pct}%)" if pct is not None else "—"


def l1_trend(cur, prev):
    a, b = _staff_pct(cur), _staff_pct(prev)
    if a is None or b is None:
        return ""
    d = a - b
    return ", o'zgarmadi" if d == 0 else f", {'▼' if d < 0 else '▲'} {abs(d)} p.p."


def recheck_line(rc, total):
    """«77 tadan hozir javob beradi 40 (standart 27, karta 7, aniqlovchi 3, uzatish 3), qoldi 37»."""
    by = rc.get("by", {})
    parts = ", ".join(f"{k} {by[k]}" for k in ("standart", "karta", "aniqlovchi", "uzatish") if by.get(k))
    tail = f"; tekshirilmadi {rc['unknown']}" if rc.get("unknown") else ""
    return f"Hozirgi dvigatelda (AI'siz): {total} tadan hozir javob beradi **{rc['answered']}**" + (f" ({parts})" if parts else "") \
        + f", qoldi **{rc['left']}**{tail}"


def write_l1_report(l1, now=None):
    """PM uchun fayl: EVAL_DIR/l1_hafta_YYYYMMDD.md (har xodimga ketgan L1 — sabab, taklif, havola). -> yo'l yoki «»."""
    import os

    from .evaluate import EVAL_DIR
    now = now or timezone.now()
    cur, prev = l1["cur"], l1["prev"]
    lines = [f"# L1 — xodimga ketganlar, hafta ({timezone.localtime(now):%d.%m.%Y})", "",
             f"L1: {cur['l1']}, bot o'zi {cur['l1_bot']} ({cur['l1_bot_pct']}%), maqsad {cur['target']}% · "
             f"xodimga ketgan L1: **{l1_share(cur)}** (o'tgan hafta {l1_share(prev)}{l1_trend(cur, prev)}) · L2: {cur['l2']}", "",
             "Sabablar: " + ", ".join(f"{r} {n}" for r, n in cur["reasons"].items()), ""]
    rc = l1.get("recheck")
    if rc:
        lines += [recheck_line(rc, cur["l1_staff"]), ""]
    lines += ["| # | Guruh | Savol | Sabab | Hozir | Taklif |", "|---|---|---|---|---|---|"]
    for r in l1["rows"]:
        ref = f"[{r['id']}]({r['link']})" if r["link"] else str(r["id"])
        text = r["text"].replace("|", "/")[:90]
        lines.append(f"| {ref} | {r['group']} | {text} | {r['reason']} | {r.get('now', '')} | {r['proposal']} |")
    singles = l1.get("singles") or []
    if singles:
        lines += ["", f"## Yakka mavzular ({len(singles)}) — qoralama emas, PM ko'radi", ""]
        lines += [f"- [{x['id']}]({x['link']}) {x['group']}: {x['key']}" if x["link"] else f"- {x['id']} {x['group']}: {x['key']}"
                  for x in singles]
    path = os.path.join(EVAL_DIR, f"l1_hafta_{timezone.localtime(now):%Y%m%d}.md")
    try:
        os.makedirs(EVAL_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except OSError as e:
        log.info("l1 report: %s", e)
        return ""
    return path


def message(res):
    """Admin chatiga: «N ta qoralama — tasdiqlang (havola)» va qisqa ro'yxat."""
    import html

    from .runner import panel_url
    n = res["drafts"] + res.get("draft_plus", 0) + res["phrases"]
    url = panel_url("/support/review")
    head = f"📝 <b>Haftalik standart taklifi</b>: {n} ta qoralama — tasdiqlang"
    head += f' (<a href="{html.escape(url)}">havola</a>)' if url else " (/support/review)"
    lines = [head, f"{res['candidates']} savol ({DRAFT_DAYS} kun; odamga uzatilgan, xodim javob bergan, bot hozir o'zi javob "
                   f"bermaydi) → {res['clusters']} mavzu: yangi qoralama {res['drafts']}"
                   + (f", mavjud qoralamaga ibora {res['draft_plus']}" if res.get("draft_plus") else "")
                   + f", mavjud standartga ibora {res['phrases']}."]
    singles = res.get("singles") or []
    if singles:
        lines.append(f"Yakka mavzular ({len(singles)} — qoralama emas): "
                     + html.escape("; ".join(x["key"][:50] for x in singles[:8])) + (" …" if len(singles) > 8 else ""))
    for kind, eid, title, nq, added in res["items"][:12]:
        what = "ibora +" + str(added) if kind == "phrases" else ("qoralama" if kind == "draft" else "qoralamaga +" + str(added))
        lines.append(f"• #{eid} {html.escape(title)} — {nq} savol, {what}")
    l1 = res.get("l1")
    if l1 and l1["cur"]["l1"]:
        cur, prev = l1["cur"], l1["prev"]
        why = ", ".join(f"{r} {n}" for r, n in cur["reasons"].items() if n)
        lines.append(f"\n<b>L1 xodimga ketgan:</b> {l1_share(cur)} — o'tgan hafta {l1_share(prev)}{l1_trend(cur, prev)} · "
                     f"maqsad: xodimga ≤{100 - cur['target']}%" + (f"\n• sabab: {html.escape(why)}" if why else ""))
        if l1.get("recheck"):
            lines.append("• " + html.escape(recheck_line(l1["recheck"], cur["l1_staff"]).replace("**", "")))
        todo = Counter(r["proposal"] for r in l1["rows"] if r["proposal"])
        if todo:
            lines.append("• taklif: " + html.escape(", ".join(f"{p} — {n}" for p, n in todo.most_common(5)))
                         + " (batafsil — /support, L1 qatori)")
    return "\n".join(lines)


def tick(send, now=None, get=None, put=None, start=None):
    """_periodic'dan: dushanba RUN_HOUR dan keyin, haftada bir marta (fon oqimida — bot kutmaydi). -> boshlandimi."""
    from . import ai_watch
    from .resolution import TZ
    get, put = get or ai_watch._get, put or ai_watch._set
    now = now or timezone.now()
    local = timezone.localtime(now, TZ)
    week = local.strftime("%G-W%V")
    if local.weekday() != RUN_WEEKDAY or local.hour < RUN_HOUR or get("weekly_drafts") == week:
        return False
    put("weekly_drafts", week)

    def job():
        from django.db import close_old_connections
        try:
            res = run(now)
            if res["drafts"] + res["phrases"] or res["l1"]["cur"]["l1_staff"]:
                send(message(res))
        except Exception:  # noqa: BLE001
            log.exception("weekly drafts failed")
        finally:
            close_old_connections()
    if start is not None:
        start(job)
    else:
        import threading
        threading.Thread(target=job, name="weekly-drafts", daemon=True).start()
    return True
