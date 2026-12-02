"""Kunlik jonli audit (NAVBAT 11 M7, PM 30.11 16:48): har kuni AUDIT_HOUR da kunning HAMMA bot javobi bitta faylga —
EVAL_DIR/javoblar_YYYYMMDD.md (savol matni, rasm matni, bot javobi, xodimning keyingi gapi), shubhalilari tepada:

- xodim bot javobidan keyin mazmunli boshqa gap yozgan (javobni to'ldirgan / tuzatgan);
- agent o'sha savolni qaytargan: 24 soatda shu standart bilan yana savol, «hal bo'lmadi» yoki javobdan keyin yana muammo;
- 👎 / «tekshirish kerak» belgisi (Message.review);
- AI javobi bazadagi yozuvga mos emas (engine.answer_overlap < AI_OVERLAP_MIN yoki yozuvsiz AI javobi).

Admin chatiga: «bugun N javob, shubhali M» + sabablar bo'yicha son + eng shubhali 3 tasi havolasi. Faqat o'qiydi (bazaga
yozmaydi), AI chaqirmaydi."""
import html
import os
from datetime import timedelta

from django.utils import timezone

from .models import Message

AUDIT_HOUR = 18            # Toshkent vaqti
AI_OVERLAP_MIN = 40        # AI javobi so'zlarining shuncha foizi yozuv javobida bo'lmasa — «bazaga mos emas»
BOT_STAGES = ("template", "faq", "rule", "ai", "image", "prbc")
FLAG_LABEL = {"staff": "xodim keyin boshqa gap yozgan", "back": "agent qaytgan", "bad": "👎 / tekshirish",
              "ai": "AI javobi bazaga mos emas", "handoff": "faqat uzatildi"}


def _day_bounds(day):
    from .control_report import day_bounds
    return day_bounds(day)


def window(day):
    """Audit oynasi: kechagi AUDIT_HOUR dan bugungi AUDIT_HOUR gacha (18:00 dan keyingi javoblar ertasi kunga, PM 20:02)."""
    from datetime import datetime, time as dtime

    from .control_report import _tz
    tz = _tz()
    end = datetime.combine(day, dtime(AUDIT_HOUR, 0), tzinfo=tz)
    return end - timedelta(days=1), end


def answers(day):
    """Oynadagi HAMMA bot javobi (jonli, test guruhsiz, takrorsiz): bot guruhga yozgan (bot_reply_id) va javob matni bor —
    keyin xodim javob bergan bo'lsa ham (stage staff / react; PM 20:02: 28719 kabi bot xatolari tushib qolardi)."""
    from django.db.models import Q

    from .control_report import questions
    start, end = window(day)
    return (questions(start, end).exclude(answer_text="").filter(Q(bot_reply_id__isnull=False) | Q(stage__in=BOT_STAGES))
            .select_related("group", "user", "entry").order_by("created_at"))


def flags(q):
    """{belgi: izoh} — shubha sabablari."""
    from prbc.tasks import meaningful

    from . import engine, levels
    from .resolution import NOT_YET
    out = {}
    after = q.answered_at or q.created_at
    staff = [t for t in Message.objects.filter(question=q, kind__in=[Message.STAFF, Message.CLARIFY], created_at__gte=after)
             .order_by("created_at").values_list("text", flat=True)[:5] if meaningful(t, refusal_ok=True, question=q)]
    if staff:
        out["staff"] = staff[0][:300]
    back = []
    if q.resolution == Message.NO:
        back.append("«hal bo'lmadi»")
    if q.user_id and q.entry_id:
        again = (Message.objects.filter(user_id=q.user_id, chat_id=q.chat_id, kind=Message.QUESTION, entry_id=q.entry_id,
                                        created_at__gt=q.created_at, created_at__lte=q.created_at + timedelta(hours=24))
                 .exclude(pk=q.pk).values_list("pk", flat=True)[:3])
        if again:
            back.append("shu standart bilan yana savol: " + ", ".join(f"#{x}" for x in again))
    for t in Message.objects.filter(question=q, kind=Message.INFO, user_id=q.user_id, created_at__gt=after
                                    ).values_list("text", flat=True)[:10]:
        if t and (NOT_YET.search(t) or levels.PROBLEM_RX.search(t)):
            back.append(f"javobdan keyin: «{t[:120]}»")
            break
    if back:
        out["back"] = "; ".join(back)
    if q.review == "wrong":  # 👍 («check») — xato emas (AN23)
        out["bad"] = q.review
    if engine._BOT_HANDOFF_RX.search(q.answer_text or ""):
        out["handoff"] = "bot faqat mas'ulga uzatdi"
    if q.stage == "ai":
        if q.entry is None:
            who = engine.named_staff(q.answer_text or "")
            out["ai"] = f"yozuvsiz AI javobi — bazada yo'q ism: {who.name}" if who is not None else "yozuvsiz AI javobi"
        else:
            ov = engine.answer_overlap(engine._answer_words(q.answer_text), q.entry)
            if ov < AI_OVERLAP_MIN:
                out["ai"] = f"#{q.entry_id} bilan moslik {ov}%"
    return out


def _one(lines, q, fl):
    t = timezone.localtime(q.created_at)
    grp = q.group.title if q.group_id and q.group else ""
    link = q.group.message_link(q.message_id) if q.group_id and q.group else ""
    lines.append(f"### #{q.pk} · {t:%H:%M} · {grp} · {q.stage}" + (f" · #{q.entry_id}" if q.entry_id else ""))
    if fl:
        lines.append("- ⚠️ " + " | ".join(f"**{FLAG_LABEL[k]}**: {v}" for k, v in fl.items()))
    lines.append(f"- Savol: {(q.text or '').strip()[:500] or '(matnsiz)'}")
    if q.ocr_text:
        lines.append(f"- Rasm matni: {' '.join(q.ocr_text.split())[:300]}")
    lines.append(f"- Bot javobi: {' '.join((q.answer_text or '').split())[:700]}")
    nxt = (Message.objects.filter(question=q, kind__in=[Message.STAFF, Message.CLARIFY]).order_by("created_at")
           .values_list("text", flat=True).first())
    if nxt:
        lines.append(f"- Xodimning keyingi gapi: {' '.join(nxt.split())[:300]}")
    if link:
        lines.append(f"- Havola: {link}")
    lines.append("")


def build(day):
    """-> (markdown, xulosa {total, suspicious, by_flag, top: [(q, flags)]})."""
    rows = [(q, flags(q)) for q in answers(day)]
    sus = sorted([r for r in rows if r[1]], key=lambda r: (-len(r[1]), r[0].created_at))
    ok = [r for r in rows if not r[1]]
    by = {k: sum(1 for _q, f in sus if k in f) for k in FLAG_LABEL}
    lines = [f"# Kunlik audit — {day:%d.%m.%Y} (bot javoblari)", "",
             f"Jami: **{len(rows)}** javob · shubhali: **{len(sus)}** ("
             + ", ".join(f"{FLAG_LABEL[k]} {n}" for k, n in by.items() if n) + ")", ""]
    lines += [f"## Shubhali ({len(sus)})", ""]
    for q, fl in sus:
        _one(lines, q, fl)
    lines += [f"## Qolganlari ({len(ok)})", ""]
    for q, fl in ok:
        _one(lines, q, fl)
    return "\n".join(lines), {"total": len(rows), "suspicious": len(sus), "by_flag": by, "top": sus[:3]}


def write(day, text, path=None):
    from .evaluate import EVAL_DIR
    folder = path or EVAL_DIR
    try:
        os.makedirs(folder, exist_ok=True)
        fp = os.path.join(folder, f"javoblar_{day:%Y%m%d}.md")
        with open(fp, "w", encoding="utf-8") as f:
            f.write(text)
        return fp
    except OSError:
        return ""


def message(day, summ, fp=""):
    from .runner import panel_url
    by = ", ".join(f"{FLAG_LABEL[k]} {n}" for k, n in summ["by_flag"].items() if n)
    lines = [f"🔎 <b>Kunlik audit</b> — {day:%d.%m}: bugun {summ['total']} bot javobi, shubhali <b>{summ['suspicious']}</b>"
             + (f" ({html.escape(by)})" if by else "")]
    for q, fl in summ["top"]:
        link = q.group.message_link(q.message_id) if q.group_id and q.group else ""
        what = html.escape("; ".join(FLAG_LABEL[k] for k in fl))
        title = html.escape((q.text or q.ocr_text or "").strip().replace("\n", " ")[:60])
        lines.append(f'• <a href="{html.escape(link)}">#{q.pk}</a> {title} — {what}' if link else f"• #{q.pk} {title} — {what}")
    url = panel_url("/support/review?view=answers")
    if fp:
        lines.append(f"Fayl: <code>{html.escape(fp)}</code>")
    if url:
        lines.append(f'Panel: <a href="{html.escape(url)}">Bot javoblari</a>')
    return "\n".join(lines)


def tick(send, now=None, get=None, put=None, path=None):
    """_periodic'dan: har kuni AUDIT_HOUR dan keyin bir marta (o'sha kun uchun). -> yuborildimi."""
    from . import ai_watch
    from .control_report import _tz
    get, put = get or ai_watch._get, put or ai_watch._set
    now = now or timezone.now()
    local = timezone.localtime(now, _tz())
    key = local.strftime("%Y-%m-%d")
    if local.hour < AUDIT_HOUR or get("audit_day") == key:
        return False
    put("audit_day", key)
    text, summ = build(local.date())
    fp = write(local.date(), text, path)
    send(message(local.date(), summ, fp))
    return True
