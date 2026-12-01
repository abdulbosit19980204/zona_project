"""«Tasdiq bilan» oqimi (KOORDINATSIYA L2-2): bot savolda «Tasdiq bilan» rejimidagi amal kerakligini aniqladi (prbc.actions
.allowed -> doira ``want``) va savol mas'ulga o'tdi — bot amalni tayyorlaydi va mas'ulga Telegram kartasini yuboradi
(admin chati + mas'ulning o'ziga): hozirgi holat va nima o'zgaradi (oldin → keyin), ✅ Bajarish / ✖ Rad. PRBC vazifasiga
ham izoh. ✅ — savol shu amallar ruxsati bilan qayta ishlanadi (amallar bajariladi, jurnalga yoziladi, agentga javob
ketadi); ✖ — savol xodimda qoladi; 24 soatda javob bo'lmasa — bekor."""
import html
import logging

from django.utils import timezone

from . import actions
from .models import AccessLog, ActionRequest

log = logging.getLogger("prbc")
TTL_HOURS = 24
esc = html.escape


def _titles(keys):
    names = {a["key"]: a["title"] for a in actions.CATALOG}
    return [names.get(k, k) for k in keys]


def _owner(q):
    """Mas'ul (Member / jamoa a'zosi): savol toifasi mas'uli, bo'lmasa tanilgan yozuv mas'uli."""
    from support import engine
    m = engine.category_owner(q.category, group=q.group if q.group_id else None) if q.category else None
    if m is None and q.entry_id and q.entry is not None and q.entry.responsible_id:
        m = q.entry.responsible
    return m


def card_text(req, q, state=""):
    """Karta matni (Telegram HTML). state — yakuniy holat qatori (bajarildi / rad / bekor)."""
    who = q.user.name if q.user_id and q.user else "—"
    group = q.group.title if q.group_id and q.group else ""
    link = q.group.message_link(q.message_id) if q.group_id and q.group else ""
    asked = esc((q.text or q.ocr_text or "(rasm)").strip()[:200])
    lines = ["🛠 <b>Tasdiq kerak — bot bajaradi</b>" if not state else "🛠 <b>Avtomatik amal</b>",
             f"👤 {esc(who)}" + (f" · {esc(group)}" if group else ""),
             (f'💬 <a href="{esc(link)}">«{asked}»</a>' if link else f"💬 «{asked}»"),
             "Amallar: " + ", ".join(esc(t) for t in _titles(req.keys))]
    if req.text:
        lines += ["", "<b>Bot tekshiruvi</b> (hozir → kerak):", esc(req.text[:1500])]
    if state:
        lines += ["", state]
    else:
        lines += ["", f"✅ <b>Bajarish</b> — bot amalni bajaradi va agentga javob beradi. ✖ <b>Rad</b> — savol xodimda "
                      f"qoladi. {TTL_HOURS} soatda javob bo'lmasa — bekor."]
    return "\n".join(lines)


def buttons(req):
    return [[{"text": "✅ Bajarish", "callback_data": f"apr:{req.pk}:ok"},
             {"text": "✖ Rad", "callback_data": f"apr:{req.pk}:no"}]]


def propose(handler, q, keys):
    """Savol uzatildi va «Tasdiq bilan» amallar kerak — so'rov va kartalar. -> ActionRequest yoki None."""
    from .models import Connection
    conn = Connection.get()
    keys = sorted(k for k in set(keys) if actions.mode(conn, k) == actions.APPROVE)
    if not keys or ActionRequest.objects.filter(question=q.pk, status__in=[ActionRequest.PENDING,
                                                                           ActionRequest.RUNNING]).exists():
        return None
    req = ActionRequest.objects.create(question=q.pk, keys=keys, text=(q.answer_text or "").strip()[:3000],
                                       expires_at=timezone.now() + timezone.timedelta(hours=TTL_HOURS))
    body, kb, cards = card_text(req, q), buttons(req), []
    targets = _targets(handler, q, keys)
    for chat in targets:
        try:
            sent = handler.tg.send(chat, body, buttons=kb, timeout=8, retries=0)
            if sent and sent.get("message_id"):
                cards.append([chat, sent["message_id"]])
        except Exception as e:  # noqa: BLE001 — mas'ul botga /start yozmagan bo'lishi mumkin
            log.info("approval card to %s failed: %s", chat, e)
    if not cards and "route_extend" in keys and handler.bot.admin_chat_id and handler.bot.admin_chat_id not in targets:
        try:  # supervayzer botga /start yozmagan — admin chatiga
            sent = handler.tg.send(handler.bot.admin_chat_id, body, buttons=kb, timeout=8, retries=0)
            if sent and sent.get("message_id"):
                cards.append([handler.bot.admin_chat_id, sent["message_id"]])
        except Exception as e:  # noqa: BLE001
            log.info("approval card to admin failed: %s", e)
    ActionRequest.objects.filter(pk=req.pk).update(cards=cards)
    req.cards = cards
    _task_note(q, f"🛠 Bot amalni tayyorladi (tasdiq bilan): {', '.join(_titles(keys))}. ✅ Bajarish — Telegram'dagi "
                  f"tasdiq kartasida (admin chati); {TTL_HOURS} soatda bekor bo'ladi.")
    AccessLog.objects.create(source=AccessLog.BOT, action="approval", ok=True, question=q.pk,
                             text=f"tasdiq so'raldi: {', '.join(keys)}")
    return req


def supervisor_chat(q):
    """Savol beruvchining supervayzeri Telegram ID'si (kontaktlardagi rahbarlar zanjiri) yoki None."""
    try:
        from support import engine
        sv = engine.supervisor_of(q.user) if q.user_id else None
    except Exception:  # noqa: BLE001
        sv = None
    return sv.telegram_id if sv is not None and sv.telegram_id else None


def _targets(handler, q, keys):
    """Kartani kim oladi: marshrut muddati — agentning supervayzeri (bo'lmasa admin chati); qolganlari — admin chati va
    mas'ul (toifa / yozuv mas'uli)."""
    admin = handler.bot.admin_chat_id
    if "route_extend" in keys:
        sv = supervisor_chat(q)
        return [sv] if sv else ([admin] if admin else [])
    targets = [admin] if admin else []
    try:
        from support.resolution import staff_users
        targets += [u.tg_id for u in staff_users(_owner(q))[:2] if u.tg_id and u.tg_id not in targets]
    except Exception:  # noqa: BLE001 — mas'ul topilmasa ham admin chatiga boradi
        log.exception("approval owner")
    return targets


def _task_note(q, text):
    """PRBC vazifasiga izoh: vazifa hali navbatda — matniga qo'shiladi; ochilgan — PRBC'da izoh."""
    try:
        from support.models import SupportTask
        st = SupportTask.objects.filter(message_id=q.pk).first()
        if st is None:
            return
        if st.status == SupportTask.QUEUED:
            SupportTask.objects.filter(pk=st.pk).update(text=(st.text + "\n\n" + text)[:8000])
            return
        from .client import Client
        from .models import Connection, Task
        t = Task.objects.filter(support_task=st).first()
        if t is not None:
            Client(Connection.get()).comment(t.prbc_id, text)
    except Exception as e:  # noqa: BLE001 — izoh qo'shimcha: tasdiq oqimini to'xtatmasin
        log.info("approval task note q=%s: %s", q.pk, e)


def _edit_cards(handler, req, q, state):
    text = card_text(req, q, state)
    for chat, mid in req.cards or []:
        try:
            handler.tg.edit_text(chat, mid, text, buttons=None, quiet=True)
        except Exception as e:  # noqa: BLE001
            log.info("approval card edit %s/%s: %s", chat, mid, e)


def _question(req):
    from support.models import Message
    return Message.objects.select_related("user", "group", "entry").filter(pk=req.question).first()


def on_button(handler, cb, req_id, val, user, chat_id):
    """✅ / ✖ bosildi. Faqat xodim yoki admin chati."""
    tg = handler.tg
    req = ActionRequest.objects.filter(pk=req_id).first()
    if req is None:
        return tg.answer_callback(cb["id"], "Topilmadi")
    card_chats = {c[0] for c in req.cards or []}
    if not (user.is_staff or (chat_id and (chat_id == handler.bot.admin_chat_id or chat_id in card_chats))):
        # karta kelgan chat (admin chati yoki supervayzerning shaxsiy chati) yoki xodim
        return tg.answer_callback(cb["id"], "Ruxsat yo'q — faqat mas'ul xodim", alert=True)
    q = _question(req)
    if req.status != ActionRequest.PENDING:
        return tg.answer_callback(cb["id"], f"Allaqachon: {req.status}")
    now = timezone.now()
    if req.expires_at <= now:
        expire(handler, req, q)
        return tg.answer_callback(cb["id"], "Muddati o'tgan — bekor qilindi")
    by = user.staff_name() or user.name or str(user.tg_id)
    new = ActionRequest.RUNNING if val == "ok" else ActionRequest.REJECTED
    if not ActionRequest.objects.filter(pk=req.pk, status=ActionRequest.PENDING).update(
            status=new, decided_at=now, decided_by=by[:150]):
        return tg.answer_callback(cb["id"], "Allaqachon ko'rib chiqilgan")
    req.refresh_from_db()
    if val != "ok":
        AccessLog.objects.create(source=AccessLog.BOT, action="approval", ok=False, question=req.question,
                                 text=f"rad etdi: {by}")
        if q is not None:
            _edit_cards(handler, req, q, f"✖ <b>Rad etildi</b> — {esc(by)}. Savol xodimda.")
        return tg.answer_callback(cb["id"], "Rad etildi — savol xodimda")
    tg.answer_callback(cb["id"], "Bajarilmoqda…")
    handler._bg("_approval_continue", req.pk)
    return None


def execute(handler, req_id):
    """Tasdiqlangan amallar: savol shu ruxsat bilan qayta ishlanadi (bot bajaradi va agentga javob beradi)."""
    req = ActionRequest.objects.filter(pk=req_id, status=ActionRequest.RUNNING).first()
    if req is None:
        return None
    q = _question(req)
    if q is None or q.group is None:
        ActionRequest.objects.filter(pk=req.pk).update(status=ActionRequest.FAILED, result="savol topilmadi")
        return None
    from .models import Connection
    conn = Connection.get()
    why = next((actions.blocked(conn, k) for k in req.keys if actions.blocked(conn, k)), "")
    if why or any(actions.rule(conn, k)["mode"] != actions.APPROVE for k in req.keys):
        reason = why or "rejim o'zgargan"
        ActionRequest.objects.filter(pk=req.pk).update(status=ActionRequest.FAILED, result=reason)
        _edit_cards(handler, req, q, f"⚠️ <b>Bajarilmadi</b> — {esc(reason)}. Savol xodimda.")
        return None
    start = timezone.now()
    with actions.approved(req.keys):
        q.stage = ""
        handler.process_question(q, q.group.effective_mode(), skip_ask=True)
    q.refresh_from_db()
    done = AccessLog.objects.filter(question=q.pk, ok=True, action__in=req.keys, at__gte=start).exists()
    status = ActionRequest.DONE if done else ActionRequest.FAILED
    ActionRequest.objects.filter(pk=req.pk).update(status=status, result=(q.answer_text or "")[:3000])
    AccessLog.objects.create(source=AccessLog.BOT, action="approval", ok=done, question=q.pk,
                             text=f"tasdiqladi: {req.decided_by} — {'bajarildi' if done else 'bajarilmadi'}")
    state = (f"✅ <b>Bajarildi</b> — tasdiqladi: {esc(req.decided_by)}. Agentga javob yuborildi." if done else
             f"⚠️ <b>Bajarilmadi</b> (tasdiqladi: {esc(req.decided_by)}) — PRBC holati o'zgargan yoki xato; savol xodimda.")
    _edit_cards(handler, req, q, state + ("\n\n" + esc((q.answer_text or "")[:800]) if q.answer_text else ""))
    _task_note(q, ("✅ Bot bajardi" if done else "⚠️ Bot bajara olmadi") + f" (tasdiqladi: {req.decided_by}).")
    return status


def expire(handler, req, q=None):
    if not ActionRequest.objects.filter(pk=req.pk, status=ActionRequest.PENDING).update(status=ActionRequest.EXPIRED):
        return False
    q = q or _question(req)
    if q is not None:
        _edit_cards(handler, req, q, f"⌛ <b>Muddati o'tdi</b> ({TTL_HOURS} soat) — bekor qilindi. Savol xodimda.")
    return True


def expire_due(handler, now=None):
    """24 soatda tasdiqlanmagan so'rovlar — bekor. -> soni."""
    now = now or timezone.now()
    return sum(1 for req in ActionRequest.objects.filter(status=ActionRequest.PENDING, expires_at__lte=now)[:50]
               if expire(handler, req))
