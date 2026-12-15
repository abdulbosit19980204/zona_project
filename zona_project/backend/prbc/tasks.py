"""PRBC vazifalari to'g'ridan-to'g'ri API orqali (Telegram botdagi /vazifa buyrug'isiz).

- create(): paneldan yoki boshqa moduldan vazifa yaratish — mas'ul (ijrochi) PRBC user id bo'yicha, kuzatuvchi —
  sozlamadagi (standart: Kamoliddin aka);
- process_support_queue(): support boti «api» rejimida navbatga qo'ygan vazifalarni yaratadi;
- poll(): kuzatiladigan ochiq vazifalar holati (PRBC'da webhook yo'q — davriy so'rov). Bajarilganda hisobot
  (kim yopdi, izohlar, chek-list, sarflangan vaqt) to'ldiriladi va bog'langan savol "hal bo'ldi" bo'ladi.

Hammasi prbc_worker jarayonida ishlaydi — bot faqat navbatga yozadi, PRBC'ni kutmaydi.
"""
import logging
import re
from datetime import datetime, time as dtime, timedelta

from django.db.models import F
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .client import Client, PrbcError, items_of
from .models import Change, Connection, Person, Task

log = logging.getLogger("prbc")
OPEN = ("new", "in_progress", "review", "")
LIVE = ("new", "in_progress", "review")
# AN56 (a): PRBC'da odam yopilgan vazifani qayta ochishi mumkin (ST254 / TASK-3744) — shuncha kun ichida yopilganlar qayta
# tekshiriladi: har biri ko'pi bilan REOPEN_CHECK_MIN daqiqada bir marta, bitta aylanishda REOPEN_LIMIT ta
REOPEN_DAYS, REOPEN_CHECK_MIN, REOPEN_LIMIT = 3, 60, 5
ROLES = {"assignee": "Ijrochi", "co_assignee": "Hamijrochi", "observer": "Kuzatuvchi"}


def _dt(v):
    return parse_datetime(v) if isinstance(v, str) else v


def _people(data):
    out = []
    for a in data.get("assignees") or []:
        u = a.get("user") or {}
        if u.get("id"):
            out.append({"id": u["id"], "name": (u.get("full_name") or "")[:200], "position": (u.get("position") or "")[:200],
                        "role": a.get("role") or "assignee"})
    return out


def _mirror(data, kind=Task.OURS, **extra):
    st = data.get("status") or {}
    people = _people(data)
    pa = data.get("primary_assignee") or next((p for p in people if p["role"] == "assignee"), None) or {}
    assignee = pa.get("full_name") or pa.get("name") or ""
    others = [p["name"] for p in people if p["role"] == "assignee" and p["name"] != assignee]
    project = data.get("project")
    defaults = {
        "code": data.get("code", ""), "title": (data.get("title") or "")[:300], "kind": kind,
        "status_name": (st.get("name") or "")[:60], "status_category": (st.get("category") or "")[:20],
        "project_id": project.get("id") if isinstance(project, dict) else project,
        "project_name": (project.get("name") or "")[:200] if isinstance(project, dict) else "",
        "assignee": (assignee + (f" +{len(others)}" if others else ""))[:200], "due_at": _dt(data.get("due_at")),
        "prbc_created_at": _dt(data.get("created_at")), "prbc_updated_at": _dt(data.get("updated_at")),
        "checked_at": timezone.now(), **extra}
    if "assignees" in data:  # to'liq javob (ro'yxat javobida ijrochilar yo'q — bor ma'lumot o'chirilmaydi)
        defaults["people"] = people
        defaults["watchers"] = ", ".join(p["name"] for p in people if p["role"] == "observer")[:300]
    if "completed_at" in data:
        defaults["completed_at"] = _dt(data.get("completed_at"))
    if data.get("spent_minutes") is not None:
        defaults["spent_minutes"] = int(data["spent_minutes"] or 0)
    t, _ = Task.objects.update_or_create(prbc_id=data["id"], defaults=defaults)
    return t


def default_due(hours=24):
    """Ish kuni oxiri (18:00) — kamida `hours` soatdan keyin."""
    at = timezone.localtime() + timedelta(hours=hours)
    return timezone.make_aware(datetime.combine(at.date(), dtime(18, 0))).isoformat()


def _full(client, data):
    try:
        return {**data, **client.get(f"/tasks/{data['id']}/")}
    except PrbcError:
        return data


def self_id(conn, client=None):
    """Ulangan akkaunt egasining vazifalardagi user id'si: xodimlar ro'yxatida ism bo'yicha (vazifa id'si aniq shu),
    bo'lmasa profil id'si. Profil hali o'qilmagan bo'lsa — bir marta o'qib saqlanadi."""
    me = conn.me or {}
    if not me and client is not None:
        try:
            p = client.profile() or {}
            emp = p.get("employee") if isinstance(p.get("employee"), dict) else {}
            me = {"id": p.get("id"), "full_name": p.get("full_name") or emp.get("full_name") or "",
                  "position": p.get("position") or emp.get("position", "")}
            Connection.objects.filter(pk=conn.pk).update(me=me)
            conn.me = me
        except PrbcError as e:
            log.info("profile: %s", e)
    if me.get("full_name"):
        from .people import name_key
        hit = list(Person.objects.filter(prbc_user__isnull=False, name_key=name_key(me["full_name"]))
                   .values_list("prbc_user", flat=True).distinct()[:2])
        if len(hit) == 1:
            return int(hit[0])
    return int(me["id"]) if str(me.get("id") or "").isdigit() else None


def create(*, title, description="", assignee_ids=(), watcher_ids=None, project=None, priority=None, due_at=None,
           actor="", support_task=None, conn=None, client=None, start_at=None, estimated_minutes=None):
    """Mas'ul — ijrochi (assignee_ids, bo'lmasa standart ijrochilar); kuzatuvchi — ulangan akkaunt egasi (watch_self) va
    sozlamadagi qo'shimcha kuzatuvchilar (task_watchers, standart bo'sh)."""
    conn = conn or Connection.get()
    client = client or Client(conn)
    assignees = [int(x) for x in (list(assignee_ids) or list(conn.task_default_assignees or []))]
    pool = list((conn.task_watchers or []) if watcher_ids is None else watcher_ids)
    if conn.watch_self:
        me = self_id(conn, client)
        if me:
            pool.append(me)
    watchers = list(dict.fromkeys(int(x) for x in pool if int(x) not in assignees))
    data = client.create_task(title=title, description=description, project=project or conn.task_project,
                              assignee_ids=assignees, watcher_ids=watchers, priority=priority, due_at=due_at,
                              start_at=start_at, estimated_minutes=estimated_minutes)
    if not isinstance(data, dict) or not data.get("id"):
        raise PrbcError("PRBC vazifa yaratmadi (javobda id yo'q)", payload=data)
    data = _full(client, data)  # kod, ijrochilar, kuzatuvchilar
    if "assignees" in data:  # watcher_ids qabul qilinmagan bo'lsa — kuzatuvchini alohida qo'shamiz
        have = {p["id"] for p in _people(data) if p["role"] == "observer"}
        missing = [uid for uid in watchers if uid not in have]
        for uid in missing:
            try:
                client.post(f"/tasks/{data['id']}/watchers/", {"user_id": uid})
            except PrbcError as e:
                log.info("watcher %s not added to %s: %s", uid, data["id"], e)
        if missing:
            data = _full(client, data)
    t = _mirror(data, created_by=actor[:150], support_task=support_task)
    Change.objects.create(kind=Change.TASK, text=f"Vazifa yaratildi: {t.code} — {t.title}"[:500], actor=actor[:150],
                          data={"task": t.prbc_id})
    return t


def load_projects(conn, client):
    """PRBC loyihalar ro'yxati -> Connection.projects (kesh)."""
    out = [{"id": p.get("id"), "name": (p.get("name") or "")[:200], "open": p.get("open_count")}
           for p in client.pages("/task-projects/", max_pages=10) if p.get("id")]
    Connection.objects.filter(pk=conn.pk).update(projects=out)
    conn.projects = out
    return out


def _words(s):
    import re
    return {w for w in re.findall(r"\w+", (s or "").lower()) if len(w) >= 3 and not w.isdigit()}


def suggest_project(title, projects):
    """Guruh nomiga eng o'xshash loyiha (umumiy so'zlar soni bo'yicha; teng bo'lsa — taklif yo'q)."""
    g = _words(title)
    if not g:
        return None
    scored = sorted(((len(g & _words(p["name"])), p["id"]) for p in projects), reverse=True)
    if not scored or scored[0][0] == 0 or (len(scored) > 1 and scored[1][0] == scored[0][0]):
        return None
    return scored[0][1]


def project_for(conn, q):
    """Savol kelgan guruhga bog'langan PRBC loyiha; bog'lanmagan bo'lsa — standart loyiha."""
    if q is not None and q.group_id:
        pid = (conn.group_projects or {}).get(str(q.group_id))
        if pid:
            return int(pid)
    return conn.task_project


def task_url(conn, t):
    return f"{(conn.base_url or 'https://prbc.uz').rstrip('/')}/tasks/{t.prbc_id}"


# ----------------------------------------------------------------------------- support boti (api rejimi)
def assignee_ids_for(username, conn=None):
    """Telegram @username -> PRBC user id: sozlamadagi qo'lda moslash, bog'langan mas'ul/kontakt/bot foydalanuvchisi,
    bo'lmasa — zona'dagi xodim ismi PRBC'da yagona bo'lsa."""
    u = (username or "").lstrip("@").lower()
    if not u:
        return []
    amap = {str(k).lstrip("@").lower(): v for k, v in ((conn or Connection.get()).assignee_map or {}).items()}
    if str(amap.get(u, "")).isdigit():
        return [int(amap[u])]
    active = Person.objects.filter(prbc_user__isnull=False).exclude(status=Person.LEFT)
    for p in active.select_related("member", "staff_person", "tg_user"):
        names = {(p.member.telegram if p.member_id else ""), (p.staff_person.telegram if p.staff_person_id else ""),
                 (p.tg_user.username if p.tg_user_id else "")}
        if u in {n.lstrip("@").lower() for n in names if n}:
            return [p.prbc_user]
    from zona.models import Member
    m = Member.objects.filter(telegram__iexact=u).first() or Member.objects.filter(telegram__iexact=f"@{u}").first()
    if m and m.name and not m.is_team:
        qs = active
        for part in m.name.split()[:3]:
            qs = qs.filter(full_name__icontains=part)
        ids = list(qs.values_list("prbc_user", flat=True).distinct()[:2])
        if len(ids) == 1:
            return ids
    # AN52 (a): jamoa kontakti (29627 → @Alisher_1c_prog, «Dasturchilar jamoasi»): xodim kartasi yo'q — kontakt ismi PRBC'da yagona
    # bo'lsa o'sha (XIDIROV ALISHER …); aks holda vazifa mavzu mas'uliga tushib, «bog'lanmagan ijrochi» ro'yxatida qolardi
    from zona.models import TeamContact
    c = (TeamContact.objects.filter(telegram__iexact=u) | TeamContact.objects.filter(telegram__iexact=f"@{u}")) \
        .select_related("member").first()
    if c and c.name and c.member.level != "EXT" and len(c.name.split()) >= 2:
        qs = active
        for part in c.name.split()[:3]:
            qs = qs.filter(full_name__icontains=part)
        ids = list(qs.values_list("prbc_user", flat=True).distinct()[:2])
        if len(ids) == 1:
            return ids
    return []


# savol fayllari va qo'shimcha xabarlari --------------------------------------------------------------------
MAX_FILE = 20 * 1024 * 1024
INFO_MARK = "📎 Savol egasidan qo'shimcha"
EXT = {"photo": ".jpg", "video": ".mp4", "video_note": ".mp4", "animation": ".mp4"}


def _bot_client(q):
    """Savol kelgan Telegram bot (fayl yuklab olish va guruhga yozish uchun) — worker o'zi chaqiradi, bot kutmaydi."""
    from support.telegram import Client as Tg
    from zona.crypto import decrypt
    token = decrypt(q.bot.token_enc) if q.bot_id and q.bot.token_enc else ""
    return Tg(token) if token else None


def _info(q):
    """Savol egasining keyingi qo'shimchalari (aniqlashtirish javobi, "mana skrin"). AN71 (d): faqat savol muallifining xabarlari —
    boshqa odamning rasmi (30461 ← «М» ning moderatsiya skrini) «Savol egasidan qo'shimcha» bo'lib vazifaga tushmasin."""
    from support.models import Message
    qs = Message.objects.filter(question=q, kind=Message.INFO)
    if q.user_id:
        qs = qs.filter(user_id=q.user_id)
    return list(qs.order_by("id"))


def _file_bytes(m, q, cache):
    import os

    from support import slim
    from support.runner import media_dir
    if m.path and not m.slim:  # slim'da path — kichik eskiz: avval Telegram'dagi asli olinadi
        p = os.path.join(media_dir(), m.path)
        if os.path.isfile(p) and os.path.getsize(p) <= MAX_FILE:
            with open(p, "rb") as f:
                return f.read()
    fid = (m.tg_file_ids or {}).get(str(q.bot_id)) if q.bot_id else None
    if not fid and m.slim and m.message_id:
        fid = slim._file_id(m)  # albomdan tashqari: savol xabarining file_id'si
    if fid:
        if "tg" not in cache:
            cache["tg"] = _bot_client(q)
        if cache["tg"] is not None:
            try:
                return cache["tg"].download(fid, max_bytes=MAX_FILE)
            except Exception as e:  # noqa: BLE001 — fayl o'chirilgan yoki juda katta
                log.info("media %s download: %s", m.pk, e)
    if m.path and m.slim and os.path.isfile(m.path):  # Telegram'da ham yo'q — hech bo'lmasa eskiz
        with open(m.path, "rb") as f:
            return f.read()
    return None


def _file_name(m):
    import os
    if m.name and not m.name.startswith("album:"):
        return m.name[:150]
    ext = EXT.get(m.kind) or os.path.splitext(m.path or "")[1]
    return f"savol_{m.message_id or 0}_{m.pk}{ext}"


def sync_question(conn, client, t, st=None):
    """Savoldagi rasm/fayllar va savol egasining keyingi qo'shimchalari PRBC vazifasiga (faqat hali o'tkazilmaganlari).
    Qaytaradi: (yuklangan fayllar, qo'shilgan izohlar)."""
    from support.adminmsg import media_of
    st = st or t.support_task
    q = st.message if st and st.message_id else None
    if q is None:
        return 0, 0
    from support.models import Media, Message
    sync = dict(t.sync or {})
    sent_media, sent_info = set(sync.get("media") or []), set(sync.get("info") or [])
    sent_dups = set(sync.get("dups") or [])
    files = comments = 0
    dups = list(Message.objects.filter(pk__in=[i for i in (st.duplicates or []) if i not in sent_dups])
                .select_related("user", "group").order_by("id"))
    agents = {q.user_id} if q.user_id else set()
    agents |= set(Message.objects.filter(pk__in=[i for i in (st.duplicates or []) if i in sent_dups]).values_list("user_id", flat=True))
    for dq in dups:  # shu mavzudagi takroriy savol — vazifaga izoh (kim, qaysi guruh, matn)
        sent_dups.add(dq.pk)
        who = (dq.user.name if dq.user_id else "") + (f" · {dq.group.title}" if dq.group_id else "")
        text = (dq.text or dq.ocr_text or "").strip()
        other = bool(dq.user_id) and dq.user_id not in agents
        if dq.user_id:
            agents.add(dq.user_id)
        head = f"🔁 Xuddi shu xato — endi {len(agents)} agentda" if other else "🔁 Shu mavzuda yana savol"  # AN62 (c)
        try:
            client.comment(t.prbc_id, f"{head} ({who}, {timezone.localtime(dq.created_at):%d.%m %H:%M}):"
                                      f"\n{text[:2000] or '(rasm)'}")
            comments += 1
        except PrbcError as e:
            log.info("dup comment %s: %s", t.prbc_id, e)
    if conn.attach_files:
        cache = {}
        extra = [i for i in (st.media_ids or []) if i not in sent_media]
        items = {m.pk: m for m in media_of(q, limit=20)}
        for dq in dups:
            items.update({m.pk: m for m in media_of(dq, limit=5)})
        items.update({m.pk: m for m in Media.objects.filter(pk__in=extra)})
        for m in sorted(items.values(), key=lambda x: x.pk):
            if m.pk in sent_media:
                continue
            data = _file_bytes(m, q, cache)
            sent_media.add(m.pk)  # yuklab bo'lmasa ham qayta urinilmaydi (har 2 daqiqada bir xil xato bo'lmasin)
            if not data:
                continue
            try:
                client.attach(t.prbc_id, _file_name(m), data, m.mime or "")
                files += 1
            except PrbcError as e:
                log.info("attach %s -> %s: %s", m.pk, t.prbc_id, e)
                if e.status in (401, 403, 404, 405):
                    sent_media.discard(m.pk)
                    break
    sent_notes = set(sync.get("notes_sent") or [])
    for note in sync.get("notes") or []:  # AN58 (c): takroriy savoldagi xodim belgisi — vazifaga izoh (support.tasks.dup_note)
        key = f"{note.get('q')}:{(note.get('text') or '')[:60]}"
        if key in sent_notes or not note.get("text"):
            continue
        sent_notes.add(key)
        try:
            client.comment(t.prbc_id, note["text"][:1500])
            comments += 1
        except PrbcError as e:
            log.info("dup note %s: %s", t.prbc_id, e)
    sync["notes_sent"] = sorted(sent_notes)
    infos = _info(q)
    checked = set(sync.get("repeat_codes") or [])
    if not sync.get("created_info_done"):  # vazifa matnida (build_text) tekshirilgan kodlar qayta izoh bo'lmaydi
        from support.tasks import client_codes
        made = st.created_at or timezone.now()
        checked |= set(client_codes(" ".join([q.text or "", q.ocr_text or "", *(f"{i.text or ''} {i.ocr_text or ''}"
                                                                                for i in infos if i.created_at <= made)])))
    for info in infos:
        if info.pk in sent_info:
            continue
        sent_info.add(info.pk)
        text = (info.text or info.ocr_text or "").strip()
        if text and sync.get("created_info_done"):
            try:
                client.comment(t.prbc_id, f"{INFO_MARK} ({timezone.localtime(info.created_at):%d.%m %H:%M}):\n{text[:3000]}")
                comments += 1
            except PrbcError as e:
                log.info("info comment %s: %s", t.prbc_id, e)
    from support.tasks import client_codes, repeat_line
    fresh = [c for c in client_codes(" ".join(f"{i.text or ''} {i.ocr_text or ''}" for i in infos)) if c not in checked]
    if fresh:  # agent keyin yozgan mijoz kodi bo'yicha 7 kunda oldin ham savol bo'lgan — «🔁 takroriy» izohi (AN3)
        checked |= set(fresh)
        rep = repeat_line(q, fresh)
        if rep:
            try:
                client.comment(t.prbc_id, rep[:1500])
                comments += 1
            except PrbcError as e:
                log.info("repeat comment %s: %s", t.prbc_id, e)
    sync.update(media=sorted(sent_media), info=sorted(sent_info), dups=sorted(sent_dups), created_info_done=True,
                repeat_codes=sorted(checked),
                files=int(sync.get("files") or 0) + files, comments=int(sync.get("comments") or 0) + comments)
    Task.objects.filter(pk=t.pk).update(sync=sync)
    t.sync = sync
    return files, comments


def _esc(x):
    import html
    return html.escape(x or "", quote=False)


def notify_group(st, html_text):
    """Guruhdagi savolga javob (reply). Savol o'chirilgan bo'lsa ham yuboriladi (allow_sending_without_reply)."""
    q = st.message if st and st.message_id else None
    if q is None or not q.chat_id or not q.group_id:
        return False
    tg = _bot_client(q)
    if tg is None:
        return False
    try:
        tg.send(q.chat_id, html_text, reply_to=q.message_id)
        return True
    except Exception as e:  # noqa: BLE001
        log.info("group notify %s: %s", st.pk, e)
        return False


def created_text(t, lang):
    who = t.assignee or "—"
    if lang == "ru":
        return f"📌 Создана задача <b>{_esc(t.code)}</b> · ответственный: {_esc(who)}. Сообщим, когда будет выполнено."
    return f"📌 Vazifa ochildi: <b>{_esc(t.code)}</b> · mas'ul: {_esc(who)}. Bajarilganda shu yerda xabar beramiz."


def _human_minutes(minutes, lang):
    h, m = divmod(int(minutes), 60)
    if lang == "ru":
        return (f"{h} ч " if h else "") + f"{m} мин"
    return (f"{h} soat " if h else "") + f"{m} daq."


def done_text(t, lang):
    """Bajarildi: kim yopdi, qancha vaqtda, ijrochi izohlari (bizning avtomatik izohlarimizsiz)."""
    r = t.report or {}
    ru = lang == "ru"
    who = r.get("completed_by") or t.assignee or "—"
    lines = [("✅ <b>Выполнено</b> — " if ru else "✅ <b>Bajarildi</b> — ") + _esc(t.code),
             ("👤 Исполнитель: " if ru else "👤 Bajardi: ") + _esc(who)]
    took = None
    if t.completed_at and t.prbc_created_at:
        took = (t.completed_at - t.prbc_created_at).total_seconds() / 60
    if took is not None and took >= 1:
        lines.append(("⏱ За " if ru else "⏱ ") + _human_minutes(took, lang) + ("" if ru else " ichida"))
    notes = [c for c in r.get("comments") or [] if c.get("text")
             and not c["text"].startswith((INFO_MARK, "🔁", "Inventarizatsiya bo'yicha"))][-3:]
    if notes:
        lines.append("💬 " + ("Комментарий:" if ru else "Izoh:"))
        lines += [f"<blockquote>{_esc((c.get('by') + ': ') if c.get('by') else '')}{_esc(c['text'][:600])}</blockquote>"
                  for c in notes]
    for c in r.get("checklist") or []:
        if c.get("total"):
            lines.append(f"☑ {_esc(c['title'] or ('Чек-лист' if ru else 'Chek-list'))}: {c['done']}/{c['total']}")
    lines.append("Если вопрос не решён — напишите здесь." if ru else "Hal bo'lmagan bo'lsa — shu yerda yozing.")
    return "\n".join(lines)[:4000]


FIND_HOURS = 3


def find_created(client, st, title):
    """Qayta urinishdan oldin: oldingi urinish PRBC'da vazifani yaratgan-u, javob bizga yetmagan bo'lsa (timeout, jarayon
    yiqildi) — o'sha vazifa (sarlavha bir xil, so'nggi FIND_HOURS soatda, tavsifida shu savol havolasi) yoki None."""
    try:
        rows = items_of(client.get("/tasks/", {"search": title[:120], "ordering": "-id", "page_size": 10}))
    except PrbcError as e:
        log.info("find_created %s: %s", st.pk, e)
        return None
    since = timezone.now() - timedelta(hours=FIND_HOURS)
    for r in rows:
        if " ".join((r.get("title") or "").split()) != " ".join(title.split()):
            continue
        created = _dt(r.get("created_at"))
        if created is not None and created < since:
            continue
        full = _full(client, r)
        if st.link and st.link not in (full.get("description") or ""):
            continue
        return _mirror(full, created_by="support-bot", support_task=st)
    return None


def process_support_queue(conn=None, client=None, limit=10):
    """Support boti «api» rejimida yozgan vazifalar (status=queued) -> PRBC vazifasi: tavsif (savol, agent ma'lumoti,
    havola, qo'shimchalar), mas'ul, kuzatuvchi, savoldagi rasm/fayllar biriktiriladi."""
    from support.models import Settings, SupportTask
    from support.tasks import problem_text
    s = Settings.load()
    if s.task_mode != "api":
        return 0
    conn = conn or Connection.get()
    client = client or Client(conn)
    done = 0
    for st in SupportTask.objects.filter(status=SupportTask.QUEUED, attempts__lt=3).select_related(
            "message", "message__user", "message__group", "message__bot", "entry").order_by("created_at")[:limit]:
        st.attempts += 1
        # urinish PRBC'ga yuborishdan OLDIN yoziladi: javob kelmay qolsa (timeout) yoki jarayon yiqilsa ham keyingi urinish
        # «qayta» ekanini biladi va avval PRBC'da shu vazifa yaratilganmi tekshiradi (0r: TASK-3281 = TASK-3284)
        SupportTask.objects.filter(pk=st.pk).update(attempts=st.attempts)
        from .control import pick_assignees, staff_route
        q = st.message if st.message_id else None
        route = staff_route(conn, q)
        if route["ext"]:
            # xodim savolni tashqi jamoaga (Pro-target) uzatgan — ularga PRBC vazifa ochilmaydi (egasi, 0p 28.11)
            st.status = SupportTask.SKIPPED
            st.error = f"Vazifa ochilmadi: {route['why']} (tashqi jamoaga PRBC vazifa ochilmaydi)."[:250]
            st.save(update_fields=["attempts", "status", "error"])
            continue
        ids, why = pick_assignees(conn, st, q, route)
        from .control import person_tg, unbound
        lost = unbound(conn, st)  # support tanlagan ijrochi PRBC'ga bog'lanmagan (AN24)
        body = "\n".join(line for line in (st.text or "").splitlines() if not line.startswith("/vazifa")).strip()
        title = st.title or "Savol"
        if q is not None:
            title = problem_text(q, title, st.entry)
            extra = [(i.text or "").strip() for i in _info(q) if (i.text or "").strip()]
            if extra:
                body += "\n\nQo'shimcha (savol egasidan):\n" + "\n".join(f"• {x[:500]}" for x in extra[:10])
        from .control import sla_window
        test = bool(q is not None and q.group_id and q.group.is_test)
        start, due = sla_window(conn, at=st.created_at)  # me'yor: ish vaqtida sla_minutes daqiqa (standart 10)
        body += f"\n\n👤 Ijrochi tanlandi: {why}."
        if lost:
            body += f"\n⚠️ @{lost} PRBC'da bog'lanmagan — vazifa unga tushmadi. Egasi: PRBC → Sozlamalar → ijrochi moslashiga qo'shing."
        if test:
            # test guruh (egasining sinovi): vazifa ochiladi, lekin muddat, eslatma va eskalatsiyasiz — shovqin bo'lmasin (T1)
            title = ("[TEST] " + title)[:300]
            start = due = None
            body += "\n\n🧪 TEST guruh — bot sinovi: muddat, eslatma va eskalatsiya yo'q. Javob berish shart emas."
        else:
            body += (f"\n\n⏱ Muddat: {timezone.localtime(due):%d.%m %H:%M} gacha (me'yor — {conn.sla_minutes} daqiqa). "
                     "Savol guruhda hal bo'lsa, vazifa avtomatik yopiladi.")
        from .control import backup_ids
        # toifa zaxira mas'uli — kuzatuvchi (faqat sozlamada yoqilgan bo'lsa)
        extra = [x for x in backup_ids(conn, q) if x not in ids] if conn.watch_backup else []
        if extra:
            body += "\n👥 Zaxira mas'ul kuzatuvchi sifatida qo'shildi."
        kw = dict(title=title, description=body, assignee_ids=ids, actor="support-bot", support_task=st, conn=conn,
                  watcher_ids=[*(conn.task_watchers or []), *extra] if extra else None,
                  client=client, priority=conn.task_priority, start_at=start.isoformat() if start else None,
                  due_at=due.isoformat() if due else None, estimated_minutes=None if test else conn.sla_minutes)
        project = project_for(conn, q)
        try:
            t = find_created(client, st, title) if st.attempts > 1 else None
            if t is not None:
                log.info("support task %s: oldingi urinishda yaratilgan %s olindi", st.pk, t.code)
            try:
                t = t or create(project=project, **kw)
            except PrbcError as e:
                if not project or project == conn.task_project or e.status not in (400, 403):
                    raise
                log.info("project %s refused (%s) — default project", project, e)
                t = create(project=conn.task_project, **kw)  # guruh loyihasiga ruxsat yo'q — standart loyiha
        except PrbcError as e:
            st.status = SupportTask.QUEUED if st.attempts < 3 else SupportTask.FAILED
            st.error = str(e)[:250]
            st.save(update_fields=["attempts", "status", "error"])
            continue
        files = 0
        try:
            files, _ = sync_question(conn, client, t, st)
        except Exception:  # noqa: BLE001 — fayl xatosi vazifani bekor qilmaydi
            log.exception("files for %s", t.prbc_id)
        t.sync = {**(t.sync or {}), "assignee_why": why, **({"unbound": lost} if lost else {})}
        Task.objects.filter(pk=t.pk).update(sync=t.sync)
        st.status, st.sent_at, st.error = SupportTask.SENT, timezone.now(), ""
        if lost:  # SupportTask ijrochisi PRBC'dagi haqiqiy ijrochi bilan bir xil bo'lsin
            real = person_tg(ids[0]) if ids else ""
            if real and real.lower() != lost.lower():
                st.assignee = real
                st.save(update_fields=["assignee"])
        st.reply = (f"{t.code} yaratildi: {task_url(conn, t)}\nMas'ul: {t.assignee or '—'}"
                    + (f" · Kuzatuvchi: {t.watchers}" if t.watchers else "")
                    + (f" · {files} ta fayl biriktirildi" if files else "")
                    + ("" if ids else " (ijrochi PRBC'da topilmadi — standart ijrochi qo'yildi)")
                    + (f" ⚠️ @{lost} PRBC'da bog'lanmagan" if lost else ""))
        st.save(update_fields=["attempts", "status", "sent_at", "error", "reply"])
        if conn.notify_created and q is not None and notify_group(st, created_text(t, q.lang)):
            Task.objects.filter(pk=t.pk).update(sync={**t.sync, "notified": ["created"]})
        done += 1
    return done


# ----------------------------------------------------------------------------- holatni kuzatish va hisobot
def _activity(client, task_id, pages=3):
    try:
        return list(client.pages(f"/tasks/{task_id}/activity/", max_pages=pages))
    except PrbcError as e:
        log.info("activity %s: %s", task_id, e)
        return []


def _task_of(c):
    v = c.get("task")
    return v.get("id") if isinstance(v, dict) else v


def _comments(client, task_id, limit=30):
    """To'liq izohlar. Filtr qo'llab-quvvatlanmasa — boshqa vazifalarniki tashlab yuboriladi."""
    out = []
    try:
        for it in client.pages("/task-comments/", {"task": task_id, "ordering": "created_at"}, max_pages=2):
            if _task_of(it) != task_id:
                continue
            a = it.get("author") or it.get("user") or {}
            out.append({"at": it.get("created_at"), "by": a.get("full_name", "") if isinstance(a, dict) else str(a),
                        "text": (it.get("body") or it.get("text") or "")[:2000]})
            if len(out) >= limit:
                break
    except PrbcError as e:
        log.info("comments %s: %s", task_id, e)
    return out


def _worklog(client, task_id):
    try:
        w = client.get(f"/tasks/{task_id}/worklog/")
    except PrbcError:
        return {}
    if not isinstance(w, dict):
        return {}
    entries = []
    for e in (w.get("entries") or [])[:30]:
        u = e.get("user") or {}
        entries.append({"by": u.get("full_name", "") if isinstance(u, dict) else "",
                        "minutes": e.get("minutes") or e.get("duration_minutes"),
                        "note": (e.get("note") or e.get("comment") or "")[:300],
                        "at": e.get("started_at") or e.get("date") or e.get("created_at")})
    return {"totals": w.get("team") or w.get("mine") or {}, "entries": entries}


def build_report(client, data):
    """Bajarilgan vazifa hisoboti: kim va qachon yopdi, izohlar, chek-list, sarflangan vaqt, ijrochilar, tarix."""
    tid = data["id"]
    acts = _activity(client, tid)
    closed = next((a for a in acts if a.get("verb") == "status_changed"
                   and (a.get("metadata") or {}).get("to_category") == "done"), None)
    comments = _comments(client, tid)
    if not comments:  # izohlar ro'yxati yopiq bo'lsa — tarixdagi qisqa matnlar
        comments = [{"at": a.get("created_at"), "by": (a.get("actor") or {}).get("full_name", ""),
                     "text": (a.get("metadata") or {}).get("excerpt", "")} for a in reversed(acts)
                    if a.get("verb") == "comment_added"]
    checklist = []
    for c in data.get("checklists") or []:
        items = c.get("items") or []
        checklist.append({"title": c.get("title", ""), "done": sum(1 for i in items if i.get("is_done")), "total": len(items),
                          "items": [{"text": i.get("text", ""), "done": bool(i.get("is_done"))} for i in items]})
    due, completed = _dt(data.get("due_at")), _dt(data.get("completed_at"))
    return {
        "completed_at": data.get("completed_at"),
        "completed_by": ((closed or {}).get("actor") or {}).get("full_name", ""),
        "status": (data.get("status") or {}).get("name", ""),
        "spent_minutes": data.get("spent_minutes"), "estimated_minutes": data.get("estimated_minutes"),
        "progress": data.get("progress_percent"),
        "on_time": (completed <= due) if (due and completed) else None,
        "people": _people(data), "comments": comments, "checklist": checklist, "worklog": _worklog(client, tid),
        "history": [{"at": a.get("created_at"), "verb": a.get("verb"), "by": (a.get("actor") or {}).get("full_name", ""),
                     "meta": a.get("metadata") or {}} for a in acts[:40]],
    }


def report_text(t):
    """Qisqa matn (paneldagi vazifa javobida ko'rinadi)."""
    r = t.report or {}
    bits = [f"{t.code}: {t.status_name or 'Bajarildi'}"]
    who = closed_by(t)[1]  # AN56 (c): bot yopgani — «bot (savol hal bo'ldi)», egasining PRBC nomi emas
    if who:
        bits.append(f"yopdi: {who}")
    if t.completed_at:
        bits.append(f"{timezone.localtime(t.completed_at):%d.%m %H:%M}")
    if r.get("spent_minutes"):
        bits.append(f"{r['spent_minutes']} daq.")
    if r.get("on_time") is False:
        bits.append("muddatidan kech")
    lines = [" · ".join(bits)]
    for c in (r.get("comments") or [])[-3:]:
        if c.get("text"):
            lines.append(f"— {c.get('by') or '?'}: {c['text'][:300]}")
    for c in r.get("checklist") or []:
        if c.get("total"):
            lines.append(f"☑ {c['title']}: {c['done']}/{c['total']}")
    return "\n".join(lines)[:2000]


def _close_support(conn, t):
    """PRBC'da bajarildi -> bizdagi vazifa "bajarildi" + hisobot; bog'langan savol(lar) "hal bo'ldi"."""
    from support.models import Message, SupportTask
    from support.resolution import YES, is_final, mark
    st = SupportTask.objects.filter(pk=t.support_task_id).first()
    if st is None:
        return
    st.status, st.reply = SupportTask.DONE, f"{report_text(t)}\n{task_url(conn, t)}"[:4000]
    st.save(update_fields=["status", "reply"])
    q0 = st.message if st.message_id else None
    sync = dict(t.sync or {})
    if sync.get("redirected"):
        return  # AN62 (d1): tashqi jamoaga yo'naltirilgani uchun yopildi — savol ochiq, guruhga «bajarildi» yozilmaydi
    from support.tasks import ANSWERED_REASON
    if (st.reason or "").startswith(ANSWERED_REASON) and not sync.get("reopened_for"):
        # AN75 (30465 / TASK-3931): hisob vazifasi xodim guruhda javob bergani uchun yopiladi — bu yechim emas («chiqib qayta kirib
        # tekshirib koring»). Savol «hal bo'ldi» qilinmaydi: odatdagi tasdiq yo'li (confirm_after → savol egasidan «hal bo'ldimi?»);
        # «hal bo'lmadi» desa — vazifa qayta ochiladi (control.push_status), shundan keyingi Done — odatdagi vazifa kabi
        return
    already = sync.get("pushed") == "done"  # savol guruhda hal bo'lgani uchun biz yopdik — guruhga qayta yozilmaydi
    if conn.notify_done and q0 is not None and not already and "done" not in (sync.get("notified") or []):
        if notify_group(st, done_text(t, q0.lang)):  # guruhdagi savolga: bajarildi + izohlar
            sync["notified"] = [*(sync.get("notified") or []), "done"]
            Task.objects.filter(pk=t.pk).update(sync=sync)
            st.reply = f"{st.reply}\nGuruhga xabar berildi."[:4000]
            st.save(update_fields=["reply"])
    if not conn.close_on_done:
        return
    by = f"prbc: {t.code} bajarildi" + (f" ({t.completed_by})" if t.completed_by else "")
    ids = [i for i in [st.message_id, *(st.duplicates or [])] if i]
    if q0 is not None:
        # AN67 (d): muallifning shu mavzudagi keyingi, javobsiz savollari (30464) — vazifa bilan birga yopiladi / tasdiq so'raladi
        from support.conversation import open_followups
        extra = [m.pk for m in open_followups(q0, t.completed_at or timezone.now()) if m.pk not in ids]
        if extra:
            ids += extra
            SupportTask.objects.filter(pk=st.pk).update(duplicates=list(dict.fromkeys([*(st.duplicates or []), *extra]))[-50:])
    proof = done_proof(t, ids)
    tg, wait = None, []
    for q in Message.objects.filter(pk__in=ids).select_related("bot", "group").order_by("pk"):
        if q.resolution == YES or is_final(q):
            continue
        if not proof and _askable(q):
            wait.append(q.pk)  # AN3: ijrochi guruhda javob / PRBC'da izoh qoldirmagan — savol egasidan so'raladi
            continue
        mark(q, YES, by)
        if q.confirm_msg_id or q.staff_msg_id:  # "hal bo'ldimi?" tugmalari yopiladi
            from support.resolution import DONE_TEXT, close_prompts
            tg = tg or _bot_client(q)
            close_prompts(tg, q, DONE_TEXT["ru" if q.lang == "ru" else "uz"])
    if wait:
        main = st.message_id if st.message_id in wait else wait[0]
        sync = dict(Task.objects.filter(pk=t.pk).values_list("sync", flat=True).first() or {})
        sync["await"] = {"at": timezone.now().isoformat(), "q": [main, *[i for i in wait if i != main]], "asked": "",
                         "by": by}
        Task.objects.filter(pk=t.pk).update(sync=sync)
        t.sync = sync
        await_agent(conn, rows=[t])  # ish vaqti bo'lsa — darhol so'raladi


# ------------------------------------------------------------------ AN3: PRBC «Done» ≠ hal bo'ldi
SYS_NOTE_RX = re.compile(r"^\s*(⏳|📎|⏰|🔄|🤖|👤|🔁|✅|❌|⚠️|📌)")  # bizning avtomatik izohlarimiz — dalil emas
# «Uni iloji yoq», «manga emas bu», «нельзя» — javob bor, lekin muammo hal bo'lmagan / boshqaga yo'naltirilgan
NOT_DONE_RX = re.compile(r"(?i)(iloji\s*yo|илож\w*\s*й[ўу]|mumkin\s*emas|мумкин\s*эмас|нельзя|невозможно|не\s+получ\w*|"
                         r"не\s+можем|manga\s+emas|менга\s+эмас|не\s+ко\s+мне|не\s+по\s+мне|bo.?lmaydi|бўлмайди|болмайди)")
DONE_WAIT_HOURS = 4    # savol egasi «hal bo'ldimi?» ga shuncha soatda javob bermasa — hal bo'ldi (muddat o'tdi)
DONE_ASK_HOURS = 24    # shuncha vaqtda so'rash imkoni chiqmasa (kechasi, dam kuni, guruh jonli emas) — hal bo'ldi
TIMEOUT_TEXT = {"uz": "⌛ Javob bo'lmadi — vazifa bajarilgan deb yopildi. Hal bo'lmagan bo'lsa — shu yerda yozing.",
                "ru": "⌛ Ответа не было — задача закрыта как выполненная. Если не решено — напишите здесь."}
ASK_PREFIX = {"uz": "✅ {code} bajarildi deb belgilandi. ", "ru": "✅ {code} отмечена выполненной. "}


# va'da / jarayon: «Hozir tekshiraman», «сейчас посмотрю», «tekshirib koramiz», «qo'yaman, kuting» — ish hali qilinmagan (AN17 b).
# Matn apostrofsiz ko'riladi («to'g'rilab qo'yaman» → «togrilab qoyaman»)
APOS_RX = re.compile("['`´‘’ʻʼ]")
# men / biz qilaman, qilyapman — aniq va'da
PROMISE_RX = re.compile(
    r"(?i)(?<!\w)(?:провер|посмотр|сдела|исправ|уточн|добав|решу|реш)(?:ю|у|им|аю|яю)(?!\w)|"
    r"(?<!\w)\w{2,}(?:aman|amiz|ayman|aymiz|yap(?:ti)?man|yapmiz|yabman|vomman|vopman|"
    r"аман|амиз|айман|аймиз|яп(?:ти)?ман|япмиз|вомман|вопман)(?!\w)")
# «hozir», «kuting», «5-10 минут», «keyinroq» — faqat qisqa xabarda (tushuntirish ichidagi «сейчас» va'da emas)
WAIT_RX = re.compile(
    r"(?i)(?<!\w)(?:сейчас|щас|ща|hozir|xozir|ҳозир|хозир|keyinroq|кейинрок|кейинроқ|позже|попозже)(?!\w)|"
    r"kuting|kutib\s+tur|кутинг|кутиб\s+тур|подожд|(?<!\w)жд(?:[её]м|ите)(?!\w)|через\s+(?:\w+\s+)?час|минут(?:у|очку)|\d+\s*(?:минут|мин|minut|min|daqiqa|дақиқа|дакика)")
PENDING_RX = re.compile(r"(?i)(?<!\w)(?:kutyap|kutayap|кутяп|кутаяп)\w+|(?<!\w)жд[её]м(?:\s+(?:ответ|решен)\w*)?(?!\w)")
WAIT_MAX = 60
_WAIT_WORDS = re.compile(r"(?i)(?:kut|кут)\w*(?:\s+(?:tur|тур)\w*)?|подожд\w*|ждите")
PAST_RX = re.compile(
    r"(?i)(?<!\w)\w{2,}(?:dim|dik|ildi|ingan|ilgan|дим|дик|илди|инган|илган)(?!\w)|сделал|исправил|добавил|включил|открыл|решил|готово|"
    r"(?:tayyor|тайёр|таёр)(?!\s+[bб][ouоуў](?!l?ld|л?лд))|bo.?ldi|бўлди|болди")
# agentga buyruq («Сейчас проверьте», «Hozir tekshirib ko'ring») — natija tayyor; va'da emas
IMPER_RX = re.compile(r"(?i)(?<!\w)\w{2,}(?:йте|ьте|ите)(?!\w)|(?<!\w)(?:проверить|посмотреть|попробовать)(?!\w)|"
                      r"(?<!\w)\w+[^\Wnн](?:ing|inglar|инг|инглар)(?!\w)")
# agentga yo'riqnoma («o'ziz qo'shasiz», «qilsangiz bo'ladi») — izoh, va'da emas
GUIDE_RX = re.compile(r"(?i)(?<!\w)\w{2,}(?:asiz|ysiz|асиз|йсиз)(?!\w)|\w{2,}(?:sangiz|sez|сангиз|сез)\s+[bб]\w{0,2}[lл][aа]")


def promise(text):
    """Xodim xabari va'da / jarayonmi (bajarilgani aytilmagan)."""
    t = APOS_RX.sub("", text or "")
    if PENDING_RX.search(t):
        return True  # «yubordim, javob kutyapmiz» — natija hali yo'q
    if PAST_RX.search(re.sub(r"(?i)буд[еу]т?\s+готов\w*", " ", t)):
        return False
    rest = _WAIT_WORDS.sub(" ", t)
    if PROMISE_RX.search(t):
        return bool(WAIT_RX.search(t)) or not GUIDE_RX.search(rest)  # «Skrinshot tashlaysiz, hozir tekshiramiz» — va'da
    return bool(WAIT_RX.search(t)) and len(t.strip()) <= WAIT_MAX and not (IMPER_RX.search(rest) or GUIDE_RX.search(rest))


# AN33: yopiq savol («С&С га борми кушимча акция?», «kerakmi?», «можно ли …») — xodimning bir so'zli ha / yo'q javobi ham ish (28854: «Bor»)
CLOSED_Q_RX = re.compile(r"(?i)(?<!\w)(?:bormi|борми|yo['ʻ’`]?qmi|йўқми|йукми|mumkinmi|мумкинми|bo['ʻ’`]?ladimi|бўладими|буладими|kerakmi|"
                         r"керакми|есть\s+ли|можно\s+ли|будет\s+ли|нужно\s+ли)(?!\w)|\w(?:mi|ми)\s*\?")
YES_NO_RX = re.compile(r"(?i)^[\W\d_]*(?:bor|бор|yo['ʻ’`]?q|йўқ|йук|ёқ|ha|xa|ҳа|ха|bo['ʻ’`]?ladi|бўлади|булади|mumkin|мумкин|kerak|керак|"
                       r"да|нет|есть|будет|можно|нужно)[\W\d_]*$")


def yes_no(text, question):
    """Xodim javobi yopiq savolga «ha / yo'q» (question — savol matni yoki Message)."""
    qt = question if isinstance(question, str) else (getattr(question, "text", "") or "")
    return bool(YES_NO_RX.match(text or "") and CLOSED_Q_RX.search(qt))


def meaningful(text, refusal_ok=False, question=None):
    """Xodimning mazmunli javobi: savol emas («?» — aniqlashtirish), faqat @belgi / havola / «+» / «ok» emas,
    rad / yo'naltirish emas («iloji yo'q», «manga emas»). refusal_ok=True — rad / izoh ham xodim ishi (holat hisobi, AN6).
    question — savol (matn yoki Message): yopiq savolga «Bor», «Yo'q», «Да», «Нет» ham mazmunli (AN33)."""
    t = (text or "").strip()
    if question is not None and yes_no(t, question):
        return True
    if not t or "?" in t:
        return False
    body = re.sub(r"(@\w+|https?://\S+|t\.me/\S+)", " ", t)
    if len(re.findall(r"[^\W\d_]", body)) < 4:
        return False
    return refusal_ok or not NOT_DONE_RX.search(body)


def done_proof(t, ids):
    """Done'ni tasdiqlovchi dalil: «panel» (admin paneldan yopdi / savol guruhda hal bo'lgani uchun biz yopdik),
    «guruh» (xodimning Done gacha guruhdagi mazmunli javobi), «izoh» (PRBC'dagi inson izohi) yoki ""."""
    from support.models import Message
    sync = t.sync or {}
    if sync.get("pushed") == "done" or sync.get("panel_done"):
        return "panel"
    upto = t.completed_at or timezone.now()
    since = parse_datetime(sync.get("reopened_at") or "") if sync.get("reopened_at") else None  # qayta ochilgan: faqat yangi dalil
    staff = Message.objects.filter(question_id__in=ids, kind=Message.STAFF, created_at__lte=upto)
    for txt, qtext in (staff.filter(created_at__gte=since) if since else staff).values_list("text", "question__text"):
        if meaningful(txt, question=qtext or "") and not promise(txt):  # «ok tekshirib koramiz» — va'da, dalil emas (28780 / TASK-3410, O2)
            return "guruh"
    for c in (t.report or {}).get("comments") or []:
        txt = c.get("text") or ""
        at = parse_datetime(c.get("at") or "") if since and c.get("at") else None
        if since and (at is None or at < since):
            continue
        if not SYS_NOTE_RX.match(txt) and not txt.startswith(INFO_MARK) and meaningful(txt):
            return "izoh"
    return ""


def _redirected(q, since, now=None):
    from .control import ext_redirect
    try:
        return ext_redirect(q, since=since, now=now) is not None
    except Exception:  # noqa: BLE001 — tekshiruv qo'shimcha
        log.exception("ext redirect %s", q.pk)
        return False


def _askable(q):
    """Savol egasidan «hal bo'ldimi?» so'rasa bo'ladimi: jonli savol, guruh test emas, egasi xodim emas."""
    from support.models import Message
    if not q.group_id or q.group.is_test or q.source != "live" or q.user_id is None:
        return False
    return Message.objects.filter(pk=q.pk, user__member__isnull=True, user__contact__isnull=True).exists()


def await_agent(conn=None, now=None, rows=None):
    """AN3: «Done», lekin ijrochi javob / izoh qoldirmagan — savol egasidan «hal bo'ldimi?» (ish vaqtida, jonli guruhda);
    javobi (tugma / «rahmat» / «ishlamadi») holatni belgilaydi. DONE_WAIT_HOURS da javob bo'lmasa (so'rash imkoni
    DONE_ASK_HOURS da chiqmasa) — hal bo'ldi (muddat). Asosiy savol hal bo'lsa — takrorlari ham. Qaytaradi: o'zgarishlar."""
    from support.models import MODE_LIVE, Message
    from support.resolution import NO, TZ, WORK, WORK_HOURS, YES, close_prompts, drop_prompts, is_final, mark, \
        prompt_buttons, prompt_text
    from support.workload import is_day_off
    now = now or timezone.now()
    if rows is None:
        rows = Task.objects.filter(kind=Task.OURS, status_category="done", sync__has_key="await",
                                   completed_at__gte=now - timedelta(days=3))
    work = WORK_HOURS[0] <= now.astimezone(TZ).hour < WORK_HOURS[1] and not is_day_off(now)
    n = 0
    for t in rows:
        sync = dict(t.sync or {})
        aw = dict(sync.get("await") or {})
        if not aw.get("q") or aw.get("closed"):
            continue
        start = parse_datetime(aw.get("at") or "") or now
        qs = {q.pk: q for q in Message.objects.filter(pk__in=aw["q"]).select_related("bot", "group", "user")}
        main = qs.get(aw["q"][0])
        rest = [qs[i] for i in aw["q"][1:] if i in qs]
        by = aw.get("by") or f"prbc: {t.code} bajarildi"
        outcome = ""
        if main is None or is_final(main):
            outcome = "stop"
        elif main.resolution != YES and _redirected(main, start, now):
            # AN62 (d1): 30226 — Done (09:52) dan keyin Said / Xusniddin «@Guzel_Taipova»: ish Pro-target'da, savol egasi javob
            # bermadi deb «hal bo'ldi» qilinmaydi (keyingi kun timeout bilan yopilgan edi) — savol ochiq, so'rov tugmalari olinadi
            outcome = "redirected"
            if main.resolution == Message.ASKED:
                Message.objects.filter(pk=main.pk).update(resolution="", resolved_at=None, resolved_by="")
            if main.confirm_msg_id or main.staff_msg_id:
                drop_prompts(_bot_client(main), main)
                Message.objects.filter(pk=main.pk).update(confirm_msg_id=None, staff_msg_id=None)
        elif main.resolution == YES:
            outcome = "yes"  # savol egasi tasdiqladi (tugma / «rahmat»)
        elif main.resolution in (NO, WORK) and main.resolved_at and main.resolved_at >= start:
            outcome = "stop"  # hal bo'lmadi — ish davom etadi (push_status vazifani qayta ochadi)
        elif aw.get("asked"):
            asked = parse_datetime(aw["asked"]) or start
            if now - asked >= timedelta(hours=DONE_WAIT_HOURS):
                outcome = "timeout"
        elif work and main.group_id and main.group.effective_mode() == MODE_LIVE:
            tg = _bot_client(main)
            lang = "ru" if main.lang == "ru" else "uz"
            try:
                sent = tg.send(main.chat_id, ASK_PREFIX[lang].format(code=t.code) + prompt_text(main),
                               reply_to=main.message_id, buttons=prompt_buttons(main)) if tg else None
            except Exception as e:  # noqa: BLE001
                log.info("done ask %s: %s", t.code, e)
                sent = None
            if sent is not None:
                mid = (sent or {}).get("message_id")
                drop_prompts(tg, main, keep=mid)  # oldingi «hal bo'ldimi?» xabari qolmasin
                Message.objects.filter(pk=main.pk).update(resolution=Message.ASKED, confirm_msg_id=mid, staff_msg_id=None,
                                                         next_ask_at=None, remind_count=0)  # xodim eslatilmaydi — Done
                aw["asked"] = now.isoformat()
                n += 1
            elif now - start >= timedelta(hours=DONE_ASK_HOURS):
                outcome = "timeout"
        elif now - start >= timedelta(hours=DONE_ASK_HOURS):
            outcome = "timeout"
        if outcome in ("yes", "timeout"):
            note = by + ("" if outcome == "yes" else f"; savol egasi {DONE_WAIT_HOURS} soatda javob bermadi")
            tg = None
            for q in ([main] if outcome == "timeout" else []) + rest:
                if q is None or q.resolution == YES or is_final(q):
                    continue
                mark(q, YES, note)
                if outcome == "timeout" and (q.confirm_msg_id or q.staff_msg_id):
                    tg = tg or _bot_client(q)
                    close_prompts(tg, q, TIMEOUT_TEXT["ru" if q.lang == "ru" else "uz"])
            n += 1
        if outcome:
            aw["closed"], aw["outcome"] = True, outcome
        sync["await"] = aw
        Task.objects.filter(pk=t.pk).update(sync=sync)
        t.sync = sync
    return n


def poll(conn=None, client=None, limit=30):
    """Kuzatiladigan ochiq vazifalar (biz yaratganlar + 1C'dan "Yangi xodim / Ishdan bo'shash"): holat, ijrochilar,
    kuzatuvchi. Bajarilganda — hisobot to'ldiriladi, bog'langan savol yopiladi. Eng uzoq tekshirilmaganlar birinchi."""
    conn = conn or Connection.get()
    client = client or Client(conn)
    n = 0
    qs = (Task.objects.filter(kind__in=[Task.OURS, Task.HIRE, Task.LEAVE], status_category__in=OPEN)
          | Task.objects.filter(kind=Task.OURS, status_category="done", report={}))
    rows = list(qs.order_by(F("checked_at").asc(nulls_first=True), "id")[:limit])
    now = timezone.now()
    # AN56 (a): yaqinda yopilganlar — PRBC'da qayta ochilganmi (oldin «done» + hisobot bo'lsa umuman o'qilmasdi)
    again = (Task.objects.filter(kind=Task.OURS, status_category="done", support_task__isnull=False,
                                 completed_at__gte=now - timedelta(days=REOPEN_DAYS))
             .exclude(report={}).exclude(pk__in=[t.pk for t in rows])
             .filter(checked_at__lt=now - timedelta(minutes=REOPEN_CHECK_MIN))
             .order_by("checked_at", "id")[:REOPEN_LIMIT])
    for t in [*rows, *again]:
        try:
            data = client.get(f"/tasks/{t.prbc_id}/")
        except PrbcError as e:
            upd = {"checked_at": timezone.now()}
            if e.status == 404:
                upd.update(status_category="cancelled", status_name="O'chirilgan")
            Task.objects.filter(pk=t.pk).update(**upd)
            continue
        before = t.status_category
        t = _mirror(data, kind=t.kind)
        if before == "done" and t.status_category in LIVE:
            _prbc_reopened(conn, t)  # AN56 (a)
        if t.support_task_id and t.status_category in LIVE:
            support_live(conn, t, "PRBC'da ochiq")  # PM 15.12 (4): botda «done» qolganlari tekislanadi
            _sync_assignee(conn, t)  # AN56 (b)
        if t.status_category == "done" and not t.report:
            report = build_report(client, data)
            t.report, t.completed_by = report, (report.get("completed_by") or "")[:200]
            t.save(update_fields=["report", "completed_by", "updated_at"])
            Change.objects.create(person=t.person, kind=Change.TASK, actor="prbc", data={"task": t.prbc_id},
                                  text=(f"Bajarildi: {t.code} — {t.title}"
                                        + (f" ({t.completed_by})" if t.completed_by else ""))[:500])
            if t.support_task_id:
                _close_support(conn, t)
        elif t.status_category != before and t.support_task_id and not (before == "done" and t.status_category in LIVE):
            from support.models import SupportTask
            SupportTask.objects.filter(pk=t.support_task_id).update(
                reply=f"{t.code}: {t.status_name} — {t.assignee} — {task_url(conn, t)}"[:2000])
        if t.status_category in OPEN and t.support_task_id:  # savol egasi keyin yuborgan rasm/izoh ham vazifaga
            try:
                sync_question(conn, client, t)
            except Exception:  # noqa: BLE001
                log.exception("sync question %s", t.prbc_id)
        if t.status_category != before:
            n += 1
    return n


def _prbc_reopened(conn, t):
    """AN56 (a): PRBC'da yopilgan vazifa qayta ochildi (ST254 / TASK-3744: botda «done», PRBC'da In Progress) — bizda ham ochiq:
    bot vazifasi «sent», hisobot tozalanadi (keyingi Done'da qayta yoziladi va «bajarildi» oqimi qayta ishlaydi; guruhga ikkinchi
    «bajarildi» yozilmaydi — `notified`), savol egasidan «hal bo'ldimi?» kutish to'xtaydi. Bot o'zi qayta yopmaydi: faqat qayta
    ochilgandan KEYINgi «hal bo'ldi» (control._solved_question) yoki odamning Done'i."""
    from support.models import SupportTask
    now = timezone.now()
    sync = {k: v for k, v in (t.sync or {}).items() if k not in ("pushed", "pushed_at", "await", "panel_done")}
    sync.update(prbc_reopened=now.isoformat(), reopens=int((t.sync or {}).get("reopens") or 0) + 1, overdue_noted=False)
    Task.objects.filter(pk=t.pk).update(sync=sync, report={}, completed_by="", completed_at=None)
    t.sync, t.report, t.completed_by, t.completed_at = sync, {}, "", None
    if t.support_task_id:
        SupportTask.objects.filter(pk=t.support_task_id).update(
            status=SupportTask.SENT,
            reply=f"{t.code}: {t.status_name} — PRBC'da qayta ochildi {timezone.localtime(now):%d.%m %H:%M} — {t.assignee} — "
                  f"{task_url(conn, t)}"[:2000])
    Change.objects.create(person=t.person, kind=Change.TASK, actor="prbc", data={"task": t.prbc_id},
                          text=f"Qayta ochildi (PRBC): {t.code} — {t.title}"[:500])
    log.info("prbc: %s qayta ochildi", t.code)


def tg_names(pid, conn=None):
    """AN56 (b): PRBC user id -> xodimning Telegram @username'lari (assignee_ids_for'ning teskarisi): xodim kartasi, kontakt,
    bot foydalanuvchisi, keyin sozlamadagi qo'lda moslash (umumiy akkaunt — @IT_StarGroup)."""
    out = []
    for p in Person.objects.filter(prbc_user=pid).select_related("member", "staff_person", "tg_user")[:3]:
        out += [p.member.telegram if p.member_id else "", p.staff_person.telegram if p.staff_person_id else "",
                p.tg_user.username if p.tg_user_id else ""]
    out += [str(k) for k, v in ((conn or Connection.get()).assignee_map or {}).items() if str(v) == str(pid)]
    if not any(out):
        # PM 15.12 (TASK-3434 → XIDIROV ALISHER): jamoa kontakti (@Alisher_1c_prog) — assignee_ids_for'ning AN52 yo'li teskari
        from zona.models import TeamContact
        for c in TeamContact.objects.exclude(telegram="").exclude(member__level="EXT").select_related("member")[:200]:
            if len((c.name or "").split()) >= 2 and assignee_ids_for(c.telegram, conn) == [pid]:
                out.append(c.telegram)
    seen = []
    for u in out:
        u = (u or "").strip().lstrip("@")
        if u and u.lower() not in {s.lower() for s in seen}:
            seen.append(u)
    return seen


def _sync_assignee(conn, t):
    """AN56 (b): PRBC'da asosiy ijrochi qo'lda almashtirilsa (ST257 / TASK-3748: StargroupSaid → Xusniddin) — bot vazifasining
    ijrochisi ham (eslatma, ertalabki hisobot, «kimga uzatilgan»). Har yangi ijrochi bir marta tekshiriladi (`assignee_pid`);
    Telegram'i topilmasa — o'zgarmaydi."""
    from support.models import SupportTask
    name = (t.assignee or "").split(" +")[0]
    pid = next((p["id"] for p in t.people or [] if p.get("role") == "assignee" and p.get("name") == name), None)
    sync = dict(t.sync or {})
    if not pid or (sync.get("assignee_pid") == pid and sync.get("assignee_v") == 2):
        return  # assignee_v 2 — jamoa kontakti ham qidirilgan (PM 15.12: TASK-3434 bir marta qayta tekshiriladi)
    st = SupportTask.objects.filter(pk=t.support_task_id).only("assignee").first()
    if st is None:
        return
    names = tg_names(pid, conn)
    cur = (st.assignee or "").strip().lstrip("@")
    same = bool(cur) and (cur.lower() in {n.lower() for n in names} or pid in assignee_ids_for(cur, conn))
    if not same and names:
        SupportTask.objects.filter(pk=st.pk).update(assignee=names[0][:64])
        log.info("prbc: %s ijrochisi %s -> %s", t.code, cur or "—", names[0])
    sync["assignee_pid"], sync["assignee_v"] = pid, 2
    Task.objects.filter(pk=t.pk).update(sync=sync)
    t.sync = sync


def support_live(conn, t, why=""):
    """PM 15.12 (4), TASK-3816: PRBC'da ochiq vazifaning bot vazifasi «done» bo'lib qolmasin — bot o'zi qayta ochganda ham
    (control: takroriy shikoyat / «hal bo'lmadi»), oldin qolib ketganlari ham (poll har aylanishda tekislaydi)."""
    from support.models import SupportTask
    if not t.support_task_id:
        return 0
    return SupportTask.objects.filter(pk=t.support_task_id, status=SupportTask.DONE).update(
        status=SupportTask.SENT,
        reply=(f"{t.code}: {t.status_name} — {why or 'qayta ochildi'} {timezone.localtime(timezone.now()):%d.%m %H:%M} — "
               f"{t.assignee} — {task_url(conn, t)}")[:2000])


def closed_by(t):
    """AN56 (c): vazifani kim yopdi -> (tur, nom). «bot» — biz PRBC'ga Done yozdik (savol hal bo'ldi / xodim guruhda javob
    berdi / yo'naltirildi): bot PRBC'ga egasining akkaunti bilan kiradi, tarixda «yopdi: egasi» ko'rinardi (7 kunda 93 / 118).
    «self» — ijrochining o'zi, «other» — boshqa odam, «» — noma'lum / yopilmagan."""
    if t.status_category != "done":
        return "", ""
    sync = t.sync or {}
    if sync.get("pushed") == "done":
        why = ("xodim guruhda javob berdi" if sync.get("answered_done") else "yo'naltirildi" if sync.get("redirected")
               else "savol hal bo'ldi")
        return "bot", f"bot ({why})"
    by = (t.completed_by or (t.report or {}).get("completed_by") or "").strip()
    if not by:
        return "", ""
    return ("self" if by.lower() in {n.strip().lower() for n in assignee_names(t)} else "other"), by


def since_q(since):
    from django.db.models import Q
    return Q(prbc_created_at__gte=since) | Q(prbc_created_at__isnull=True, created_at__gte=since)


def assignee_names(t):
    """Vazifa ijrochilari ismi — statistika va ro'yxat filtri uchun bir xil qoida ("—" — ijrochisiz)."""
    return [p["name"] for p in t.people or [] if p.get("role") == "assignee"] or [t.assignee.split(" +")[0] or "—"]


def stats(since=None, kinds=None):
    """Ijrochilar bo'yicha nazorat: jami, bajarilgan, ochiq, muddati o'tgan, muddatida bajarilgan, o'rtacha vaqt."""
    now = timezone.now()
    qs = Task.objects.filter(kind__in=kinds or [Task.OURS, Task.HIRE, Task.LEAVE])
    if since:
        qs = qs.filter(since_q(since))
    rows = {}
    for t in qs.only("people", "assignee", "status_category", "due_at", "completed_at", "prbc_created_at", "report", "sync",
                     "completed_by"):
        how = closed_by(t)[0]
        for name in assignee_names(t):
            r = rows.setdefault(name, {"name": name, "total": 0, "done": 0, "open": 0, "overdue": 0, "late": 0,
                                       "cancelled": 0, "closed_bot": 0, "closed_other": 0, "hours": []})
            r["total"] += 1
            if t.status_category == "cancelled":
                r["cancelled"] += 1
            elif t.status_category == "done":
                r["done"] += 1
                if how in ("bot", "other"):
                    # AN56 (c): bot («savol hal bo'ldi») yoki boshqa odam yopgan — alohida ustun; xodim tezligi va kechikishiga
                    # kirmaydi (yopilish vaqti ijrochining ishi emas)
                    r["closed_bot" if how == "bot" else "closed_other"] += 1
                    continue
                if (t.report or {}).get("on_time") is False:
                    r["late"] += 1
                if t.completed_at and t.prbc_created_at:
                    r["hours"].append((t.completed_at - t.prbc_created_at).total_seconds() / 3600)
            elif t.status_category in OPEN:
                r["open"] += 1
                if t.due_at and t.due_at < now:
                    r["overdue"] += 1
    out = []
    for r in rows.values():
        h = r.pop("hours")
        r["avg_hours"] = round(sum(h) / len(h), 1) if h else None
        r["avg_minutes"] = round(60 * sum(h) / len(h)) if h else None
        out.append(r)
    return sorted(out, key=lambda r: (-r["open"], -r["total"]))


def group_stats(since=None):
    """Guruhlar bo'yicha: savollardan ochilgan vazifalar — jami, bajarilgan, ochiq, muddati o'tgan, bekor qilingan."""
    now = timezone.now()
    # test guruh ([TEST] vazifalari) — nazorat xulosasidagi kabi hisobga kirmaydi (PM 06:45)
    qs = Task.objects.filter(kind=Task.OURS).exclude(support_task__message__group__is_test=True)
    if since:
        qs = qs.filter(since_q(since))
    rows = {}
    for title, cat, due in qs.values_list("support_task__message__group__title", "status_category", "due_at"):
        name = title or "Guruhsiz (panel yoki shaxsiy chat)"
        r = rows.setdefault(name, {"name": name, "total": 0, "done": 0, "open": 0, "overdue": 0, "cancelled": 0})
        r["total"] += 1
        if cat == "done":
            r["done"] += 1
        elif cat == "cancelled":
            r["cancelled"] += 1
        elif cat in OPEN:
            r["open"] += 1
            if due and due < now:
                r["overdue"] += 1
    return sorted(rows.values(), key=lambda r: (-r["total"], r["name"]))
