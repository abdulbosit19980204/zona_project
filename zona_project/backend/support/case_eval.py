"""Suhbatni holatlarga ajratish sinovi (KOORDINATSIYA 0e): PM belgilagan to'plam (eval/suhbat_toplam.json) — har
suhbat bitta agentning ketma-ket xabarlari, har xabarda oltin belgi `case` (A, B, C: shu suhbat ichidagi holat).

Ikki o'lchov, bazaga hech narsa yozilmaydi:
1. **replay** — botning hozirgi qoidalari (`conversation.new_topic`, «rahmat/ishladi» — davom) har xabarga: ochiq holatning
   davomimi yoki yangi holatmi; oltin belgi bilan solishtiriladi. Rasm matni (OCR) bazada bo'lsa — o'sha bilan.
   Standart — AI'siz; `use_ai=True` — noaniq holatlarda AI qarori (limit sarflanadi).
2. **prod** — bazadagi haqiqiy natija: shu xabarlar qaysi savolga tushgan (savol / uning davomi). Bir holatning hamma
   xabarlari bitta savolda va o'sha savolda boshqa holat yo'q bo'lsa — to'g'ri.
Maqsad: to'g'ri guruhlangan xabarlar ≥90%.
"""
import json
import re
from types import SimpleNamespace
from unittest import mock

from . import conversation, engine, resolution
from .models import Message
from .tasks import case_keys

MEDIA = re.compile(r"^\s*<MessageMedia\w*>\s*")


def _parse(m, db):
    raw = m.get("text") or ""
    photo = raw.lstrip().startswith("<MessageMediaPhoto>") or bool(db is not None and db.photo_file_id)
    return MEDIA.sub("", raw).strip(), photo, (db.ocr_text or "") if db is not None else ""


def _new_root(text, ocr, case):
    e = conversation.topic_entry(text) if engine.substantive(text) else None
    return SimpleNamespace(text=text, ocr_text=ocr, entry_id=e.pk if e is not None else None,
                           keys=case_keys(f"{text} {ocr}"), lines=[f"Mijoz: {text or '(rasm)'}"], case=case)


def _decide(root, text, photo, use_ai):
    """-> (yangi holatmi, sabab)."""
    if not text and not photo:
        return False, "bo'sh"
    if text and not photo and resolution.feedback_kind(text):
        return False, "rahmat/ishladi — savol holati"
    with mock.patch.object(conversation, "root_keys", lambda r: r.keys), \
            mock.patch.object(conversation, "context", lambda r, limit=20: "\n".join(r.lines[-limit:])):
        new = conversation.new_topic(text, root, photo, use_ai=use_ai)
    return new, "new_topic"


def _db_rows(items):
    keys = [(it["chat_id"], m["message_id"]) for it in items for m in it["messages"]]
    chats = {c for c, _m in keys}
    rows = {}
    for q in (Message.objects.filter(chat_id__in=chats, message_id__in={m for _c, m in keys})
              .select_related("question").only("id", "chat_id", "message_id", "kind", "stage", "photo_file_id",
                                                "ocr_text", "question_id", "question__kind", "question__stage",
                                                "question__question_id")):
        rows[(q.chat_id, q.message_id)] = q
    return rows


def _root_id(q):
    """Xabar qaysi savolga tushgan: savolning o'zi (takror — asl savol) yoki davom xabarining savoli."""
    if q.kind == Message.QUESTION:
        r = conversation._root(q)
        return r.pk if r is not None else q.pk
    if q.question_id:
        r = conversation._root(q.question)
        return r.pk if r is not None else q.question_id
    return None


def replay(items, rows, use_ai=False):
    total = ok = 0
    errors = []
    for it in items:
        root = None
        for m in it["messages"]:
            db = rows.get((it["chat_id"], m["message_id"]))
            text, photo, ocr = _parse(m, db)
            total += 1
            if root is None:
                root, good = _new_root(text, ocr, m["case"]), True
            else:
                gold_new = m["case"] != root.case
                new, why = _decide(root, text, photo, use_ai)  # jonli botdagidek: qaror matndan, OCR — obyekt kaliti
                good = new == gold_new
                if not good:
                    errors.append({"n": it["n"], "group": it.get("group", ""), "message_id": m["message_id"],
                                   "case": m["case"], "root_case": root.case, "text": (m.get("text") or "")[:160],
                                   "got": "yangi" if new else "davom", "want": "yangi" if gold_new else "davom",
                                   "why": why})
                if new:
                    root = _new_root(text, ocr, m["case"])
                else:
                    root.keys |= case_keys(f"{text} {ocr}")
                    root.lines.append(f"Mijoz: {text or '(rasm)'}")
            ok += good
    return {"total": total, "ok": ok, "pct": round(100 * ok / total, 1) if total else 0, "errors": errors}


def prod(items, rows):
    total = ok = 0
    errors = []
    for it in items:
        roots = {}  # case -> [root id]
        for m in it["messages"]:
            q = rows.get((it["chat_id"], m["message_id"]))
            rid = _root_id(q) if q is not None else None
            if rid is not None:
                roots.setdefault(m["case"], []).append((m, rid))
        for case, pairs in roots.items():
            main = max(set(r for _m, r in pairs), key=[r for _m, r in pairs].count)
            others = {r for c, ps in roots.items() if c != case for _m, r in ps}
            for m, rid in pairs:
                total += 1
                good = rid == main and rid not in others
                ok += good
                if not good:
                    errors.append({"n": it["n"], "group": it.get("group", ""), "message_id": m["message_id"],
                                   "case": case, "text": (m.get("text") or "")[:160], "question": rid, "case_question": main,
                                   "why": "boshqa holat bilan bitta savolda" if rid in others else "holat bo'linib ketgan"})
    return {"total": total, "ok": ok, "pct": round(100 * ok / total, 1) if total else 0, "errors": errors}


def run(path, use_ai=False):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    items = data["items"]
    rows = _db_rows(items)
    return {"suhbatlar": len(items), "xabarlar": sum(len(it["messages"]) for it in items), "bazada": len(rows),
            "replay": replay(items, rows, use_ai), "prod": prod(items, rows)}


def markdown(res, title="Suhbat → holat sinovi (0e)"):
    rp, pr = res["replay"], res["prod"]
    out = [f"# {title}", "",
           f"To'plam: {res['suhbatlar']} suhbat, {res['xabarlar']} xabar (bazada {res['bazada']}).", "",
           f"- **Qoidalar (replay):** {rp['ok']}/{rp['total']} = **{rp['pct']}%** to'g'ri (maqsad ≥90%)",
           f"- **Prod (haqiqiy savollar):** {pr['ok']}/{pr['total']} = **{pr['pct']}%** (bazadagi xabarlar)", "",
           "## Qoidalar xatolari", "", "| # | guruh | xabar | holat | kerak | bot | matn |", "|---|---|---|---|---|---|---|"]
    for e in rp["errors"]:
        out.append(f"| {e['n']} | {e['group']} | {e['message_id']} | {e['root_case']}→{e['case']} | {e['want']} | "
                   f"{e['got']} | {e['text'].replace('|', '/')[:90]} |")
    out += ["", "## Prod xatolari", "", "| # | guruh | xabar | holat | savol | holat savoli | sabab | matn |",
            "|---|---|---|---|---|---|---|---|"]
    for e in pr["errors"]:
        out.append(f"| {e['n']} | {e['group']} | {e['message_id']} | {e['case']} | {e['question']} | "
                   f"{e['case_question']} | {e['why']} | {e['text'].replace('|', '/')[:80]} |")
    return "\n".join(out) + "\n"
