"""Savol vazifalarini to'liq nazorat (SLA): muddat, ikki tomonlama holat va muddati o'tganlar.

- sla_window(): vazifa boshlanishi va muddati — ish vaqtida (standart Du–Sha 09:00–18:00, Toshkent) sla_minutes daqiqa.
  Ish vaqtidan tashqari kelgan savolning muddati keyingi ish kuni boshidan hisoblanadi.
- push_status(): savol holati -> PRBC vazifasi. Savol hal bo'ldi -> Done; xodim javob yozdi / "jarayonda" -> In Progress;
  savol egasi "hal bo'lmadi" dedi (vazifa yopilgandan keyin) -> In Progress (qayta ochiladi). Har o'zgarish — PRBC'da izoh.
- watch_overdue(): muddati o'tgan ochiq vazifa — PRBC'da bitta izoh va ustuvorlik "shoshilinch" (bir marta).
- untasked()/backfill(): odamga uzatilgan, hal bo'lmagan, lekin vazifasi yo'q savollar — vazifa navbatiga.

Hammasi prbc_worker'da ishlaydi (bot PRBC'ni kutmaydi). PRBC'da webhook yo'q — holat davriy so'rov bilan."""
import logging
import re
from datetime import datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from .client import Client, PrbcError
from .models import Change, Connection, Task

log = logging.getLogger("prbc")
TZ = ZoneInfo("Asia/Tashkent")
OPEN = ("new", "in_progress", "review", "")
STATUS_TTL = 6 * 3600
BACKFILL_DAYS = 7


# ------------------------------------------------------------------ muddat (ish vaqti bo'yicha)
def _days(conn):
    return set(conn.work_days or [0, 1, 2, 3, 4, 5])


def _work_bounds(conn, day):
    a = min(int(conn.work_start or 0), 22)
    b = max(int(conn.work_end or 24), a + 1)
    start = datetime.combine(day, dtime(a, 0), TZ)
    end = datetime.combine(day, dtime(23, 59), TZ) if b >= 24 else datetime.combine(day, dtime(b, 0), TZ)
    return start, end


def next_work_moment(conn, at):
    """`at` ish vaqtida bo'lsa — o'zi; bo'lmasa — keyingi ish vaqti boshi."""
    at = at.astimezone(TZ)
    for i in range(15):
        day = (at + timedelta(days=i)).date()
        if day.weekday() not in _days(conn):
            continue
        start, end = _work_bounds(conn, day)
        if i == 0 and at >= end:
            continue
        return max(at, start) if i == 0 else start
    return at


def sla_window(conn, at=None, minutes=None):
    """(boshlanish, muddat) — ish vaqtida `minutes` (standart sla_minutes) daqiqa; kun oxiridan oshsa — ertasiga davom."""
    minutes = int(minutes if minutes is not None else conn.sla_minutes or 10)
    start = next_work_moment(conn, at or timezone.now())
    cur, left = start, minutes
    for _ in range(30):
        _s, end = _work_bounds(conn, cur.date())
        room = (end - cur).total_seconds() / 60
        if left <= room:
            return start, cur + timedelta(minutes=left)
        left -= max(0, room)
        cur = next_work_moment(conn, end + timedelta(minutes=1))
    return start, cur + timedelta(minutes=left)


# ------------------------------------------------------------------ PRBC statuslari (loyiha bo'yicha)
def status_map(conn, client, refresh=False):
    """{"36": {"new": 171, "in_progress": 172, "done": 174, ...}, "none": {...}} — /task-statuses/ dan (6 soat kesh)."""
    cache = dict(conn.statuses or {})
    fresh = cache.get("_at") and (timezone.now().timestamp() - float(cache["_at"])) < STATUS_TTL
    if fresh and not refresh:
        return cache
    out = {"_at": timezone.now().timestamp()}
    try:
        for s in client.pages("/task-statuses/", {"page_size": 200}):
            key = str(s.get("project") or "none")
            cat = s.get("category") or ""
            row = out.setdefault(key, {})
            if cat and (cat not in row or s.get("is_default")):
                row[cat] = s.get("id")
    except PrbcError as e:
        log.warning("task statuses: %s", e)
        return cache
    Connection.objects.filter(pk=conn.pk).update(statuses=out)
    conn.statuses = out
    return out


def status_id(conn, client, project, category):
    m = status_map(conn, client)
    sid = (m.get(str(project or "none")) or {}).get(category)
    if sid is None:
        m = status_map(conn, client, refresh=True)
        sid = (m.get(str(project or "none")) or {}).get(category)
    return sid


def set_status(conn, client, t, category, note=""):
    """PRBC vazifasini `category` holatiga o'tkazadi (+ izoh). Qaytaradi: yangilangan Task yoki None (rad etildi)."""
    from .tasks import _full, _mirror
    sid = status_id(conn, client, t.project_id, category)
    if not sid:
        log.warning("status %s not found for project %s", category, t.project_id)
        return None
    try:
        client.patch(f"/tasks/{t.prbc_id}/", {"status": sid})
    except PrbcError as e:
        log.info("status %s -> %s refused: %s", t.code, category, e)
        sync = {**(t.sync or {}), "status_error": f"{category}: {e}"[:300]}
        Task.objects.filter(pk=t.pk).update(sync=sync)
        return None
    if note:
        try:
            client.comment(t.prbc_id, note)
        except PrbcError as e:
            log.info("status note %s: %s", t.code, e)
    data = _full(client, {"id": t.prbc_id})
    if not data.get("status"):
        Task.objects.filter(pk=t.pk).update(status_category=category, checked_at=timezone.now())
        t.status_category = category
        return t
    return _mirror(data, kind=t.kind)


# ------------------------------------------------------------------ savol -> vazifa holati
def _started_by(q, t):
    """Ishni boshlagan ICHKI xodim nomi: mazmunli javob yozgan / qabul qilgan; tashqi jamoa (Eldar, Guzel) nomi yozilmaydi (AN27)."""
    from support.models import Message

    from .tasks import meaningful
    for m in (Message.objects.filter(question=q, kind=Message.STAFF).select_related("user__member", "user__contact__member")
              .order_by("created_at")[:20]):
        if m.user_id and not _external(m.user) and meaningful(m.text, question=q):
            return m.user.staff_name()
    if q.handler_id and q.handler.is_staff and not _external(q.handler):
        return q.handler.staff_name()
    return t.assignee or "xodim"


def _staff_touched(q):
    """Ichki xodim savolga MAZMUNLI javob yozdimi / reaksiya bilan qabul qildimi / "jarayonda" belgiladimi. Bot javobi va
    faqat @belgi («@StargroupSaid») — yo'q (AN12: TASK-3330, 3354 — 25 s da «Ish boshlandi: bot …»). Ichki xodimni @ bilan
    ko'rsatgan xabar — uzatish, ish boshlanmagan («@StargroupSaid Bir korib berasizmi», 28475). Tashqi jamoa (EXT: Eldar,
    Guzel) xabari ham, reaksiyasi ham — yo'q (28695: Said 94 daqiqadan keyin boshlagan)."""
    from support.models import Message
    from support.tasks import mentions_internal

    from .tasks import meaningful
    if q.resolution == Message.WORK:
        return True
    for m in Message.objects.filter(kind=Message.STAFF, question=q).select_related("user__member", "user__contact__member")[:20]:
        if meaningful(m.text, refusal_ok=True, question=q) and not _external(m.user) and not mentions_internal(m.text):
            return True
    return bool(q.accepted_at and q.handler_id and q.handler.is_staff and not _external(q.handler))


def _external(user):
    """Telegram foydalanuvchisi tashqi jamoa (EXT) a'zosimi."""
    if user is None:
        return False
    m = user.member if user.member_id else (user.contact.member if user.contact_id else None)
    return getattr(m, "level", "") == "EXT"


def _when(dt):
    return timezone.localtime(dt).strftime("%d.%m %H:%M") if dt else ""


REDIRECT_GRACE_MIN = 15  # yo'naltirishdan keyin ichki xodim shu vaqt ichida o'zi javob yozsa — yo'naltirish emas (tests_assignee)


def ext_redirect(q, since=None, now=None):
    """AN62 (d1): 30226 — ichki xodimlar (Said, Xusniddin) savolga faqat «@Guzel_Taipova» deb yozgan: ish tashqi jamoaga (Pro-target)
    yo'naltirildi. Ichki xodimning savolga OXIRGI xabari faqat tashqi jamoa a'zosini ko'rsatsa — (xabar, jamoa) yoki None.
    Tashqi jamoaning o'z xabarlari («Dokonning rasimini yuborin») hisobga olinmaydi; keyin ichki xodim mazmunli javob yozsa — None."""
    from support import engine
    from support.models import Message
    qs = Message.objects.filter(question=q, kind=Message.STAFF).select_related("user__member", "user__contact__member")
    if since is not None:
        qs = qs.filter(created_at__gte=since)
    for m in qs.order_by("-created_at")[:15]:
        if m.user_id and _external(m.user):
            continue
        target = engine.handoff_to(m.text or "")
        if target is not None and getattr(target, "level", "") == "EXT":
            grace = (now or timezone.now()) - timedelta(minutes=REDIRECT_GRACE_MIN)
            return (m, target) if m.created_at <= grace else None
        return None
    return None


def push_status(conn=None, client=None, limit=40):
    """Biz yaratgan vazifalar: savol holati PRBC'ga. Qaytaradi: o'zgartirilgan vazifalar soni."""
    from support.models import Message
    from support.tasks import ANSWERED_REASON

    from .tasks import support_live
    conn = conn or Connection.get()
    if not conn.sync_status:
        return 0
    client = client or Client(conn)
    n = 0
    qs = (Task.objects.filter(kind=Task.OURS, support_task__message__isnull=False)
          .select_related("support_task__message").order_by("-id"))
    for t in qs.filter(status_category__in=OPEN)[:limit]:
        q = t.support_task.message
        sync = dict(t.sync or {})
        if (t.support_task.reason or "").startswith(ANSWERED_REASON) and not sync.get("answered_done") and q.resolution != Message.NO:
            # AN17 b: ichki mas'ul guruhda javob bergan (28743) — hisob vazifasi javob izohi bilan yopiladi (bir marta)
            a = answered_by_staff(q)
            if a is not None:
                note = (f"✅ {a.user.staff_name() if a.user_id else 'Xodim'} guruhda javob berdi ({_when(a.created_at)}): "
                        f"«{(a.text or '')[:500]}». Vazifa hisob uchun ochildi va yopildi.")
                if set_status(conn, client, t, "done", note):
                    Task.objects.filter(pk=t.pk).update(sync={**sync, "answered_done": True, "pushed": "done",
                                                              "pushed_at": timezone.now().isoformat()})
                    n += 1
                continue
            # faqat va'da («Hozir tekshiraman», «tekshirib koramiz») — vazifa OCHIQ: Done keyingi mazmunli javob yoki «hal bo'ldi»da
            m = Message.objects.filter(question=q, kind=Message.STAFF).select_related("user").order_by("created_at").first()
            if m is not None and not sync.get("answered_wait"):
                try:
                    client.comment(t.prbc_id, f"💬 {m.user.staff_name() if m.user_id else 'Xodim'} javob berdi ({_when(m.created_at)}): "
                                              f"«{(m.text or '')[:300]}». Natijasi kutilmoqda — vazifa ochiq.")
                    sync = {**sync, "answered_wait": timezone.now().isoformat()}
                    Task.objects.filter(pk=t.pk).update(sync=sync)
                    n += 1
                except PrbcError as e:
                    log.info("answered wait %s: %s", t.code, e)
        if not sync.get("redirected"):
            r = ext_redirect(q, since=t.prbc_created_at or t.support_task.created_at)
            if r is not None:  # AN62 (d1): ish tashqi jamoaga yo'naltirildi — vazifa yopiladi, savol ochiq (hal bo'ldi emas)
                m, target = r
                who = m.user.staff_name() if m.user_id else "Xodim"
                note = (f"↪ Yo'naltirildi: {target.name} — {who} guruhda tashqi jamoani ko'rsatdi ({_when(m.created_at)}): "
                        f"«{(m.text or '')[:200]}». Ish tashqi jamoada; savol ochiq qoladi, hal bo'ldi deb belgilanmaydi.")
                if set_status(conn, client, t, "done", note):
                    Task.objects.filter(pk=t.pk).update(sync={**sync, "redirected": {"msg": m.pk, "to": target.name}, "pushed": "done",
                                                              "pushed_at": timezone.now().isoformat()})
                    n += 1
                continue
        solved_q = _solved_question(t, q, sync)
        if solved_q is not None:
            who = solved_q.resolved_by or "savol egasi"
            note = (f"✅ Savol hal bo'ldi ({who}, {_when(solved_q.resolved_at)}). Vazifa avtomatik yopildi — "
                    f"guruhdagi savol holatidan.")
            done = set_status(conn, client, t, "done", note)
            if done:
                Task.objects.filter(pk=t.pk).update(sync={**sync, "pushed": "done", "pushed_at": timezone.now().isoformat()})
                Change.objects.create(kind=Change.TASK, actor="zona", data={"task": t.prbc_id},
                                      text=f"Bajarildi (savol hal bo'ldi): {t.code} — {t.title}"[:500])
                n += 1
            continue
        if not sync.get("swap_hint"):
            hint = swap_hint(t, q)
            if hint:  # AN20 (2): boshqa ichki xodim @ bilan chaqirilgan va javob bergan — ijrochi almashtirilsin (izoh, bir marta)
                try:
                    client.comment(t.prbc_id, hint)
                    sync = {**sync, "swap_hint": timezone.now().isoformat()}
                    Task.objects.filter(pk=t.pk).update(sync=sync)
                    n += 1
                except PrbcError as e:
                    log.info("swap hint %s: %s", t.code, e)
        if sync.get("assignee_why") == "standart ijrochi" and not sync.get("reassigned"):
            route = staff_route(conn, q)  # faqat o'zi javob yozgan yoki xodim uzatgan ichki xodim (@belgi — javob emas)
            pid = route["pid"]
            if pid and pid not in {p_["id"] for p_ in t.people or [] if p_.get("role") == "assignee"}:
                try:
                    t = reassign(conn, client, t, pid, f"👤 Ijrochi almashtirildi — {route['why']}.")
                    sync = {**sync, "reassigned": pid}
                    Task.objects.filter(pk=t.pk).update(sync={**(t.sync or {}), **sync})
                    n += 1
                except PrbcError as e:
                    log.info("reassign %s: %s", t.code, e)
                    sync = {**sync, "reassigned": -1}
                    Task.objects.filter(pk=t.pk).update(sync=sync)
        if (t.support_task.reason or "").startswith("staff-mention:") and not sync.get("reassigned"):
            pid, who = mention_taken_over(conn, t.support_task, q)
            if pid and pid not in {p_["id"] for p_ in t.people or [] if p_.get("role") == "assignee"}:
                # AN47: chaqirilgan xodim 30 daqiqada yozmadi, ishni boshqa ichki xodim oldi — bot ochgan vazifa o'shanga (bir marta)
                try:
                    t = reassign(conn, client, t, pid, f"👤 Ijrochi almashtirildi — chaqirilgan xodim yozmadi, ishni {who} oldi.")
                    sync = {**sync, "reassigned": pid}
                    Task.objects.filter(pk=t.pk).update(sync={**(t.sync or {}), **sync})
                    n += 1
                except PrbcError as e:
                    log.info("mention reassign %s: %s", t.code, e)
                    sync = {**sync, "reassigned": -1}
                    Task.objects.filter(pk=t.pk).update(sync=sync)
        if t.status_category == "new" and _staff_touched(q) and sync.get("pushed") != "in_progress":
            who = _started_by(q, t)
            if set_status(conn, client, t, "in_progress", f"⏳ Ish boshlandi: {who} savolga javob yozdi ({_when(timezone.now())})."):
                Task.objects.filter(pk=t.pk).update(sync={**sync, "pushed": "in_progress"})
                n += 1
    # yopilgan vazifa — savol egasi keyin "hal bo'lmadi" dedi: qayta ochiladi (bir marta har javob uchun)
    since = timezone.now() - timedelta(days=3)
    for t in qs.filter(status_category="done", completed_at__gte=since)[:limit]:
        q = t.support_task.message
        sync = dict(t.sync or {})
        stamp = q.resolved_at.isoformat() if q.resolved_at else ""
        again = _dup_again(t)  # AN9 (a): Done vazifaga yangi takroriy shikoyat / takrorida «hal bo'lmadi» (28691 → TASK-3318)
        if again is not None and again.group_id and again.group.is_test:
            continue  # test guruh (VAZIFALAR) vazifasi qayta ochilmaydi
        if again is not None and sync.get("reopened_for") != f"dup:{again.pk}":
            who = (again.user.name if again.user_id else "") or "agent"
            note = (f"🔁 Yana: {who} ({_when(again.created_at)}) — «{(again.text or again.ocr_text or '(rasm)')[:300]}». "
                    f"Vazifa qayta ochildi.")
            if set_status(conn, client, t, "in_progress", note):
                start, due = sla_window(conn)
                try:
                    client.patch(f"/tasks/{t.prbc_id}/", {"due_at": due.isoformat()})
                except PrbcError:
                    pass
                Task.objects.filter(pk=t.pk).update(due_at=due, report={}, completed_at=None,
                                                    sync=_reopened(sync, f"dup:{again.pk}", t.completed_at))
                support_live(conn, t, "qayta ochildi (takroriy shikoyat)")  # PM 15.12 (4): bot vazifasi ham ochiq
                n += 1
            continue
        if q.resolution == Message.NO and q.resolved_at and t.completed_at and q.resolved_at > t.completed_at \
                and sync.get("reopened_for") != stamp:
            note = f"❌ Savol egasi: hal bo'lmadi ({_when(q.resolved_at)}). Vazifa qayta ochildi."
            if set_status(conn, client, t, "in_progress", note):
                start, due = sla_window(conn)
                try:
                    client.patch(f"/tasks/{t.prbc_id}/", {"due_at": due.isoformat()})
                except PrbcError:
                    pass
                Task.objects.filter(pk=t.pk).update(due_at=due, report={}, completed_at=None,
                                                    sync=_reopened(sync, stamp, t.completed_at))
                support_live(conn, t, "qayta ochildi (savol egasi: hal bo'lmadi)")
                n += 1
    return n


def _reopened(sync, stamp, completed_at):
    """Qayta ochilgan vazifaning sync'i: eski yopilish dalillari («panel_done», savol egasini kutish) tozalanadi — keyingi Done
    eskisi bilan «isbotlanmaydi»; reopened_at — yangi dalillar shu vaqtdan; reopened_since — oldingi Done vaqti."""
    out = {k: v for k, v in sync.items() if k not in ("panel_done", "await")}
    out.update(reopened_for=stamp, pushed="in_progress", overdue_noted=False, reopened_at=timezone.now().isoformat(),
               reopened_since=completed_at.isoformat() if completed_at else "")
    return out


def answered_by_staff(q):
    """Savolga ichki xodimning mazmunli, va'da bo'lmagan birinchi javobi («Пролонгация Ноября на Декабрь…») yoki None."""
    from support.models import Message
    from .tasks import meaningful, promise
    for m in Message.objects.filter(question=q, kind=Message.STAFF).select_related("user__member", "user__contact__member").order_by("created_at")[:30]:
        if m.user_id and _external(m.user):
            continue
        if meaningful(m.text, question=q) and not promise(m.text):
            return m
    return None


def swap_hint(t, q):
    """AN20 (2): savol egasi yoki xodim BOSHQA ichki xodimni @ bilan chaqirgan va u keyin mazmunli javob bergan (28780: @IT_StarGroup
    → IT SUPPORT «tekshirib koramiz», vazifa esa Saidabror'da) -> vazifaga izoh matni yoki ""."""
    from support.models import Message
    from support.tasks import _tg_of, mentioned_internal, operator_tg
    from support.models import Settings
    st = t.support_task
    if st is None or q is None:
        return ""
    called = None
    for m in Message.objects.filter(question=q, kind__in=[Message.INFO, Message.STAFF, Message.CLARIFY]).select_related(
            "user__member", "user__contact__member", "user__contact__operator").order_by("created_at")[:40]:
        x = mentioned_internal(m.text)
        if x is not None:
            called = x
        if called is None or m.kind != Message.STAFF or not m.user_id:
            continue
        who = m.user.member or (m.user.contact.member if m.user.contact_id else None)
        if who is None or who.pk != called.pk:
            continue
        from .tasks import meaningful
        if not meaningful(m.text, question=q):
            continue
        tg = operator_tg(_tg_of(called, Settings.load()) or m.user.username)
        if m.user.contact_id and m.user.contact.operator_id:
            tg = (m.user.contact.operator.telegram or "").lstrip("@") or tg
        if not tg or tg.lower() == (st.assignee or "").lstrip("@").lower():
            return ""
        return (f"👤 @{m.user.username or tg} chaqirilgan va javob berdi ({_when(m.created_at)}): «{(m.text or '')[:200]}». "
                f"Ish shu xodimda bo'lsa — ijrochini almashtiring (hozir: @{st.assignee}, taklif: @{tg}).")
    return ""


def _solved_question(t, q, sync):
    """Vazifani yopadigan «hal bo'ldi» savoli yoki None. Takroriy shikoyat bilan qayta ochilgan vazifani (reopened_for = dup:…)
    asosiy savolning oldingi «hal bo'ldi»si YOPMAYDI — faqat oldingi Done'dan keyin kelgan takror savollarning HAMMASI hal bo'lsa
    (yoki PRBC'da odam Done qilsa — poll). Prod dalili: TASK-3292 / 28604 (PM 30.11 21:40)."""
    from django.utils.dateparse import parse_datetime
    from support.models import Message
    # AN56 (a): PRBC'da odam qayta ochgan vazifani undan OLDINgi «hal bo'ldi» qayta yopmaydi (TASK-3744)
    ro = parse_datetime(sync.get("prbc_reopened") or "") if sync.get("prbc_reopened") else None
    if not str(sync.get("reopened_for") or "").startswith("dup:"):
        ok = q.resolution == Message.YES and not (q.resolved_by or "").startswith("prbc:")
        return q if ok and not (ro and (q.resolved_at is None or q.resolved_at <= ro)) else None
    since = parse_datetime(sync.get("reopened_since") or "") if sync.get("reopened_since") else None
    ids = [*(t.support_task.duplicates or []), int(sync["reopened_for"][4:] or 0)]
    rows = [m for m in Message.objects.filter(pk__in=ids)
            if m.pk == int(sync["reopened_for"][4:] or 0) or since is None or m.created_at > since]
    if not rows or any(m.resolution != Message.YES or (m.resolved_by or "").startswith("prbc:") for m in rows):
        return None
    r = max(rows, key=lambda m: m.resolved_at or m.created_at)
    return None if ro and (r.resolved_at or r.created_at) <= ro else r


def _dup_again(t):
    """Done vazifaning takror savoli (dublikat) vazifa yopilgandan KEYIN kelgan va hal bo'lmagan, yoki takrorda Done'dan keyin
    «hal bo'lmadi» bosilgan — o'sha xabar (eng oxirgisi) yoki None."""
    from support.models import Message
    st = t.support_task
    if st is None or not st.duplicates or not t.completed_at:
        return None
    rows = list(Message.objects.filter(pk__in=st.duplicates).exclude(status=Message.IGNORED)
                .select_related("user", "group").order_by("-created_at")[:10])
    for m in rows:
        if (m.created_at > t.completed_at and m.resolution != Message.YES
                and not (m.timing or {}).get("mass_ans")):
            return m  # AN76 (a): xodim javobi qayta berilgan takror (mass_ans) — faqat «hal bo'lmadi» bosilsa qayta ochiladi
        if m.resolution == Message.NO and m.resolved_at and m.resolved_at > t.completed_at:
            return m
    return None


def watch_overdue(conn=None, client=None, limit=20):
    """Muddati o'tgan ochiq vazifa — PRBC'da izoh va ustuvorlik "shoshilinch" (bir marta)."""
    conn = conn or Connection.get()
    if not conn.overdue_alert:
        return 0
    client = client or Client(conn)
    n = 0
    now = timezone.now()
    for t in Task.objects.filter(kind=Task.OURS, status_category__in=OPEN, due_at__lt=now).order_by("due_at")[:limit]:
        sync = dict(t.sync or {})
        if sync.get("overdue_noted"):
            continue
        late = int((now - t.due_at).total_seconds() // 60)
        try:
            client.patch(f"/tasks/{t.prbc_id}/", {"priority": 4})
            how = f"{late} daqiqa kechikdi; " if late >= 1 else ""  # «0 daqiqa kechikdi» — noto'g'ri (O2)
            client.comment(t.prbc_id, f"⏰ Muddat o'tdi ({how}me'yor — {conn.sla_minutes} daqiqa). "
                                      f"Iltimos, hal qiling yoki holatni yangilang.")
        except PrbcError as e:
            log.info("overdue %s: %s", t.code, e)
            if e.status in (401, 403, 404):
                sync["overdue_noted"] = True
                Task.objects.filter(pk=t.pk).update(sync=sync)
            continue
        Task.objects.filter(pk=t.pk).update(sync={**sync, "overdue_noted": True})
        n += 1
    return n


# ------------------------------------------------------------------ vazifasi yo'q ochiq savollar
def untasked(days=BACKFILL_DAYS):
    """Odamga uzatilgan (yoki "hal bo'lmadi"), hal bo'lmagan, vazifasi yo'q jonli savollar."""
    from django.db.models import Q
    from support.models import Message
    since = timezone.now() - timedelta(days=days)
    return (Message.objects.filter(kind=Message.QUESTION, source="live", created_at__gte=since, task__isnull=True)
            .exclude(group__creates_tasks=False).exclude(group__redirect_to__isnull=False).exclude(group__is_active=False)
            .exclude(group__is_test=True)  # test guruh — nazorat hisobiga va backfill'ga kirmaydi (T1)
            .filter(Q(status=Message.ESCALATED) | Q(resolution__in=[Message.NO, Message.WORK]))
            .exclude(resolution=Message.YES).exclude(status__in=[Message.IGNORED, Message.CLOSED])
            .select_related("user", "group", "entry", "entry__responsible").order_by("created_at"))


def backfill(days=BACKFILL_DAYS, dry=False, actor=""):
    """Vazifasiz ochiq savollar -> vazifa navbati (worker bir necha soniyada PRBC'da ochadi). Qaytaradi: soni."""
    from support import tasks as st_tasks
    from support.models import Media, SupportTask
    from support.engine import Decision, _person
    rows = list(untasked(days)[:100])
    if dry:
        return len(rows)
    n = 0
    for q in rows:
        e = q.entry
        d = Decision("", e, 0, "", True, [_person(e.responsible)] if e is not None and e.responsible_id else [])
        _need, assignee, reason = st_tasks.decide_task(q, d)
        prev = st_tasks._same_topic(q, d)  # shu odamning shu holati bo'yicha vazifasi bor — takror (0r: 28534/28543)
        if prev is not None:
            if q.pk not in (prev.duplicates or []):  # keyingi backfill'da qayta qo'shilmasin
                SupportTask.objects.filter(pk=prev.pk).update(duplicates=[*(prev.duplicates or []), q.pk][-50:])
            continue
        title = (e.title if e is not None else (q.problem or q.text or q.ocr_text or "Savol").strip().splitlines()[0])[:120]
        text, link = st_tasks.build_text(q, title, assignee)
        media = list(Media.objects.filter(message=q).exclude(path="").values_list("id", flat=True)[:10])
        SupportTask.objects.create(message=q, entry=e, assignee=assignee, title=title, text=text, link=link,
                                   media_ids=media, reason=(reason or "backfill")[:200], created_by=actor[:150] or "backfill")
        n += 1
    return n


def control_summary(conn=None):
    """Nazorat paneli: ochiq, muddati o'tgan, 5 daqiqa ichida tugaydigan, bugun bajarilgan, me'yorda %, o'rtacha vaqt."""
    conn = conn or Connection.get()
    now = timezone.now()
    ours = Task.objects.filter(kind=Task.OURS).exclude(support_task__message__group__is_test=True)  # test guruh — hisobsiz
    open_ = ours.filter(status_category__in=OPEN)
    today = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    week = ours.filter(status_category="done", completed_at__gte=now - timedelta(days=7))
    mins, ok = [], 0
    for c, s, due in week.values_list("completed_at", "prbc_created_at", "due_at"):
        if c and s:
            mins.append((c - s).total_seconds() / 60)
        if c and due and c <= due:
            ok += 1
    mins.sort()
    return {
        "open": open_.count(), "overdue": open_.filter(due_at__lt=now).count(),
        "due_soon": open_.filter(due_at__gte=now, due_at__lt=now + timedelta(minutes=5)).count(),
        "in_progress": open_.filter(status_category="in_progress").count(),
        "done_today": ours.filter(status_category="done", completed_at__gte=today).count(),
        "done_week": len(week), "on_time_pct": round(100 * ok / len(week)) if week else None,
        "median_minutes": round(mins[len(mins) // 2]) if mins else None,
        "untasked": untasked().count(), "sla_minutes": conn.sla_minutes,
    }


# ------------------------------------------------------------------ ijrochi: vazifa kimga tegishli
GENERIC = {"it_stargroup"}  # umumiy akkauntlar — ular javob yozsa ham aniq ijrochi emas


def operator_of(user):
    """Umumiy akkaunt (@IT_StarGroup) -> uning asosiy operatori (Member) yoki None."""
    c = getattr(user, "contact", None) if user is not None and getattr(user, "contact_id", None) else None
    return c.operator if c is not None and c.operator_id else None


def _prbc_of_tg(user, conn):
    """Telegram foydalanuvchi -> PRBC user id (bog'langan shaxs, qo'lda moslash, zona xodimi). Umumiy akkauntdan
    yozilgan javob — uning asosiy operatoriga (sozlamada belgilangan bo'lsa)."""
    from .models import Person
    from .tasks import assignee_ids_for
    op = operator_of(user)
    if op is not None:
        ids = _member_ids(op, conn)
        return ids[0] if ids else None
    if is_external_user(user):
        return None  # tashqi jamoa (Pro-target) a'zosi — PRBC vazifa ijrochisi bo'lmaydi
    if user is None or (user.username or "").lower() in GENERIC:
        return None
    pid = Person.objects.filter(tg_user=user, prbc_user__isnull=False).exclude(status=Person.LEFT) \
        .values_list("prbc_user", flat=True).first()
    if pid and pid != 168:
        return int(pid)
    ids = assignee_ids_for(user.username, conn) if user.username else []
    return ids[0] if ids else None


def is_external_user(user):
    """Telegram foydalanuvchi tashqi jamoadan (level EXT: Pro-target — Guzel, Eldar)."""
    if user is None:
        return False
    if getattr(user, "contact_id", None) and user.contact.member_id:
        return user.contact.member.level == "EXT"
    return bool(getattr(user, "member_id", None) and user.member.level == "EXT")


def _member_ids(m, conn):
    from .tasks import assignee_ids_for
    if m is None or getattr(m, "level", "") == "EXT":
        return []  # tashqi jamoa (Pro-target) — PRBC vazifa ijrochisi / kuzatuvchisi bo'lmaydi
    names = [m.telegram] if getattr(m, "telegram", "") and not getattr(m, "is_team", False) else []
    if getattr(m, "is_team", False) and hasattr(m, "contacts"):
        from support.engine import team_telegrams
        names += team_telegrams(m)  # kontaktlar va jamoaga qo'shilgan yakka xodimlar
    for n in names:
        if (n or "").lstrip("@").lower() in GENERIC:
            continue
        ids = assignee_ids_for(n, conn)
        if ids:
            return ids
    return []


# ------------------------------------------------------------------ xodim javobi: o'zi bajaryaptimi yoki uzatdimi
MENTION_RE = re.compile(r"@([A-Za-z0-9_]{4,32})")
# «manga emas bu», «guruhga yozing», «не ко мне», «к саиду», «buni operatorizga etasz» — xodim savolni o'zi olmadi
REDIRECT_RX = re.compile(
    r"\b(manga|menga|mega|mani|meni)\s+(emas|tegishli\s+emas|aloqa\w*\s+yo.q)|\bmen(ing)?\s+ishim\s+emas|"
    r"\b(man|men)\s+(qilmiman|qilmayman|qilolmayman)|"
    r"guruh\w*\s+(yoz|tashla|jo.nat|yubor)|"
    r"не\s+ко\s+мне|не\s+по\s+адресу|"
    r"(в|во)\s+(общую\s+)?групп\w*\s+(на)?пиш|(на)?пишите\s+в\s+(общую\s+)?групп|"
    r"operator\w*\s+(et|yet|ayt|yoz|murojaat)|оператор\w*\s+(обрат|напиш|скаж)|"
    r"murojaat\s+qiling|обратитесь\s+к|^\W*к\s+\w+\W*$", re.I)
_NAME_REDIRECT_WORDS = 3  # «Eldar», «шухрат», «eldar поможите» — ism bilan uzatish (shuncha so'zgacha)


def _staff_names():
    """Xodim va jamoa kontaktlari ismining birinchi so'zi (lotinga o'girilgan) -> Member yoki TeamContact."""
    from support.engine import toks
    from zona.models import Member, TeamContact
    out = {}
    for obj in [*Member.objects.filter(is_team=False).exclude(name=""),
                *TeamContact.objects.select_related("member", "operator")]:
        w = toks(obj.name or "")
        if w and len(w[0]) >= 3:
            out.setdefault(w[0], obj)
    return out


def _target(conn, username="", obj=None):
    """Uzatilgan odam -> (PRBC id yoki None, ism, tashqi jamoami) yoki None (xodim emas: agent, savol egasining
    hamkasbi — unga murojaat uzatish emas). username — @belgi; obj — ism bo'yicha topilgan Member/TeamContact."""
    from support.models import TgUser
    from zona.models import Member, TeamContact
    from .tasks import assignee_ids_for
    if username:
        u = TgUser.objects.filter(username__iexact=username).select_related(
            "member", "contact__member", "contact__operator").first()
        if u is not None and (u.member_id or u.contact_id):
            ext = is_external_user(u)
            return (None if ext else _prbc_of_tg(u, conn)), (u.name or username), ext
        obj = (Member.objects.filter(telegram__iexact=username).first()
               or Member.objects.filter(telegram__iexact=f"@{username}").first()
               or TeamContact.objects.filter(telegram__iexact=username).select_related("member", "operator").first())
        if obj is None:
            ids = assignee_ids_for(username, conn)  # qo'lda moslash / PRBC'ga bog'langan shaxs
            return (ids[0], username, False) if ids else None
    if obj is None:
        return None
    if isinstance(obj, TeamContact):
        if obj.operator_id:
            ids = _member_ids(obj.operator, conn)
            return (ids[0] if ids else None), obj.name, False
        if obj.member.level == "EXT":
            return None, obj.name, True
        ids = assignee_ids_for(obj.telegram, conn) if obj.telegram else []
        return (ids[0] if ids else None), obj.name, False
    if obj.level == "EXT":
        return None, obj.name, True
    ids = _member_ids(obj, conn)
    return (ids[0] if ids else None), obj.name, False


def reply_kind(conn, q, r, cache=None):
    """Xodim javobi: ("answer", []) — o'zi javob yozdi / ish boshladi; ("redirect", [(pid, ism, tashqi), ...]) —
    boshqa xodimga uzatdi: @belgi, faqat ism («Eldar», «шухрат»), «manga emas», «guruhga yozing» (oxirgilarida
    ro'yxat bo'sh). Savol egasi, javob yozganning o'zi, botlar va xodim bo'lmaganlarni belgilash — uzatish emas."""
    from support.engine import toks
    cache = {} if cache is None else cache
    text = " ".join((r.text or "").split())
    if not text:
        return "answer", []  # rasm / fayl bilan javob — xodim o'zi ishlayapti
    skip = {((r.user.username if r.user_id else "") or "").lower(), ((q.user.username if q.user_id else "") or "").lower()}
    targets = []
    for n in dict.fromkeys(MENTION_RE.findall(text)):
        if n.lower() in skip or n.lower().endswith("bot"):
            continue
        t = _target(conn, username=n)
        if t is not None:
            targets.append(t)
    if targets:
        return "redirect", targets
    words = toks(MENTION_RE.sub(" ", text))
    if REDIRECT_RX.search(text) or (not words and MENTION_RE.search(text)):
        return "redirect", []  # rad etish / faqat @belgi (kimni bo'lsa ham) — javob emas
    if 1 <= len(words) <= _NAME_REDIRECT_WORDS:
        if "names" not in cache:
            cache["names"] = _staff_names()
        hit = next((cache["names"][w] for w in words if w in cache["names"]), None)
        if hit is not None:
            t = _target(conn, obj=hit)
            return "redirect", [t] if t is not None else []
    return "answer", []


MENTION_TAKEOVER_MIN = 30   # AN47: staff-mention vazifasidan keyin shuncha daqiqa ichida boshqa ichki xodim ishni olsa
MENTION_TAKEOVER_HOURS = 3  # faqat yangi vazifalar (eski vazifalarga orqaga tegilmaydi — TASK-3533)


def mention_taken_over(conn, st, q):
    """AN47 (PM 03.12 17:30, 29268 → TASK-3533): `staff-mention` vazifasi ochilgach 30 daqiqa ichida boshqa ichki xodim ishni oldi
    (aniqlashtirdi yoki javob berdi), chaqirilgan xodim esa yozmadi -> (PRBC id, ism) yoki (None, "")."""
    from support.models import Message
    from support.tasks import staff_doer
    if st is None or q is None or st.created_at < timezone.now() - timedelta(hours=MENTION_TAKEOVER_HOURS):
        return None, ""
    called = (st.reason or "").split(":", 1)[1].strip() if ":" in (st.reason or "") else ""
    until = st.created_at + timedelta(minutes=MENTION_TAKEOVER_MIN)
    taker = None
    for m in (Message.objects.filter(question=q, kind__in=[Message.STAFF, Message.CLARIFY], created_at__gte=st.created_at)
              .select_related("user__member", "user__contact__operator").order_by("created_at")[:30]):
        doer = staff_doer(m.user) if m.user_id else None
        if doer is None:
            continue
        if doer.name == called:
            return None, ""  # chaqirilgan xodim o'zi yozdi — ijrochi o'zgarmaydi
        if taker is None and m.created_at <= until:
            taker = m
    if taker is None:
        return None, ""
    pid = _prbc_of_tg(taker.user, conn)
    return (pid, staff_doer(taker.user).name) if pid else (None, "")


def staff_route(conn, q, limit=10):
    """Savolga xodimlar nima qildi: {"pid", "why", "ext"}. O'zi javob yozgan birinchi ichki xodim — ijrochi; bunday
    javob bo'lmasa — oxirgi uzatish: ichki xodimga (pid) yoki tashqi jamoaga (ext=True: PRBC vazifa ochilmaydi).
    Tashqi jamoa a'zosining o'z javobi hisobga olinmaydi (u PRBC ijrochisi emas), uning ichki xodimga uzatishi — olinadi."""
    from support.models import Message
    out = {"pid": None, "why": "", "ext": False}
    if q is None or not q.pk:
        return out
    cache, last = {}, None
    for r in Message.objects.filter(question=q, kind=Message.STAFF).select_related("user").order_by("created_at")[:limit]:
        kind, targets = reply_kind(conn, q, r, cache)
        if kind == "answer":
            pid = _prbc_of_tg(r.user, conn)
            if pid:
                return {"pid": pid, "why": f"savolga javob yozgan: {r.user.name}", "ext": False}
        elif targets:
            last = (r, targets)
    if last is not None:
        r, targets = last
        inner = next(((pid, name) for pid, name, ext in targets if pid and not ext), None)
        if inner is not None:
            who = r.user.name if r.user_id else "xodim"
            return {"pid": inner[0], "why": f"xodim yo'naltirdi ({who}): {inner[1]}", "ext": False}
        ext = next((name for _pid, name, ext in targets if ext), None)
        if ext is not None:
            return {"pid": None, "why": f"xodim tashqi jamoaga yo'naltirdi: {ext}", "ext": True}
    return out


def unbound(conn, st):
    """Support tanlagan ijrochining Telegram'i PRBC'da bog'lanmagan bo'lsa — uning username'i, aks holda "" (AN24: 28819 →
    @stargroupUlugbek jim «standart ijrochi»ga tushgan)."""
    from .tasks import assignee_ids_for
    u = (st.assignee or "").lstrip("@") if st is not None else ""
    return u if u and u.lower() not in GENERIC and not assignee_ids_for(u, conn) else ""


def person_tg(pid):
    """PRBC user id -> Telegram username (bog'langan mas'ul / kontakt / bot foydalanuvchisi) yoki ""."""
    from .models import Person
    p = Person.objects.filter(prbc_user=pid).select_related("member", "staff_person", "tg_user").first() if pid else None
    if p is None:
        return ""
    for u in ((p.member.telegram if p.member_id else ""), (p.staff_person.telegram if p.staff_person_id else ""),
              (p.tg_user.username if p.tg_user_id else "")):
        if u:
            return u.lstrip("@")
    return ""


def pick_assignees(conn, st, q, route=None):
    """(PRBC id'lar, sabab) — _pick_assignees; support tanlagan ijrochi PRBC'ga bog'lanmagan bo'lsa sababda aytiladi (jim o'tmaydi)."""
    ids, why = _pick_assignees(conn, st, q, route)
    miss = unbound(conn, st)
    return ids, f"{why} (tanlangan @{miss} PRBC'da bog'lanmagan)" if miss else why


def _pick_assignees(conn, st, q, route=None):
    """Vazifa kimga tegishli — (PRBC id'lar, sabab). Tartib (KOORDINATSIYA 0p, 2026-11-28):
    1) support qarori — SupportTask.assignee (support/tasks.decide_task: toifa egasi, mavzu mas'uli, @belgilangan xodim);
    2) savolga o'zi javob yozgan ichki xodim (faqat @belgi, «manga emas», «guruhga yozing» — javob emas);
    3) xodim uzatgan ichki xodim; 4) mavzu mas'uli; 5) toifa mas'uli; 6) guruh ijrochisi (sozlama); 7) standart.
    Ilgari xodim javobi va mavzu mas'uli support qaroridan oldin edi — vazifa support tanlagan odamga emas,
    «@Guzel_Taipova» deb uzatgan IT SUPPORT operatoriga yoki noto'g'ri yozuv mas'uliga tushardi (TASK-3283, 3286).
    «Guruhda ko'p javob beradigan xodim» yo'li yo'q (0n)."""
    from support.engine import category_owner
    from .tasks import assignee_ids_for
    if st is not None and st.assignee and st.assignee.lstrip("@").lower() not in GENERIC:
        ids = assignee_ids_for(st.assignee, conn)
        if ids:
            return ids, f"support qarori: @{st.assignee.lstrip('@')}"
    route = route if route is not None else staff_route(conn, q)
    if route["pid"]:
        return [route["pid"]], route["why"]
    if st is not None and st.entry_id and st.entry.responsible_id:
        ids = _member_ids(st.entry.responsible, conn)
        if ids:
            return ids, f"mavzu mas'uli: {st.entry.responsible.name}"
    if q is not None and q.category:
        owner = category_owner(q.category, group=q.group if q.group_id else None)
        ids = _member_ids(owner, conn) if owner is not None else []  # xodim (Member) yoki jamoa a'zosi (ContactOwner)
        if ids:
            return ids, f"toifa mas'uli ({q.category}): {getattr(owner, 'name', '')}"
    if q is not None and q.group_id:
        pid = (conn.group_assignees or {}).get(str(q.group_id))
        if str(pid or "").isdigit():
            return [int(pid)], f"guruh ijrochisi ({q.group.title})"
    ids = [int(x) for x in conn.task_default_assignees or []]
    return ids, "standart ijrochi"


def backup_ids(conn, q):
    """Toifaning zaxira mas'uli (Support sozlamasi) -> PRBC id'lar: vazifada kuzatuvchi bo'ladi."""
    if q is None or not q.category:
        return []
    from support.engine import category_backup
    b = category_backup(q.category, group=q.group if q.group_id else None)
    return _member_ids(b, conn) if b is not None else []


def reassign(conn, client, t, new_id, note=""):
    """PRBC vazifa ijrochisini almashtiradi: yangisi qo'shiladi, eski ijrochi(lar) olib tashlanadi."""
    from .tasks import _full, _mirror
    data = _full(client, {"id": t.prbc_id})
    rows = [a for a in data.get("assignees") or [] if a.get("role") == "assignee"]
    if any((a.get("user") or {}).get("id") == new_id for a in rows):
        return t
    try:
        client.post(f"/tasks/{t.prbc_id}/assignees/", {"user_id": new_id, "role": "assignee"})
    except PrbcError as e:
        if e.status != 400:
            raise
        client.post(f"/tasks/{t.prbc_id}/assignees/", {"user": new_id, "role": "assignee"})
    for a in rows:
        try:
            client.request("DELETE", f"/tasks/{t.prbc_id}/assignees/{a['id']}/")
        except PrbcError as e:
            log.info("remove assignee %s from %s: %s", a.get("id"), t.code, e)
    if note:
        try:
            client.comment(t.prbc_id, note)
        except PrbcError:
            pass
    return _mirror(_full(client, {"id": t.prbc_id}), kind=t.kind)
