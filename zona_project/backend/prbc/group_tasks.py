"""AN39 (PM 02.12 17:30): agentlar guruhdan PRBC'ning o'z /vazifa buyrug'i bilan ochgan vazifalar (J&J — TASK-3465, 3476, 3478):
ijrochisiz, holati New, savolimizga bog'lanmagan; Saidabror guruhda «☑️ / Проверьте» deb bajaradi, PRBC'dagi vazifa egasiz qoladi.

Bu modul PRBC'ga hech narsa YOZMAYDI (ijrochi qo'yish — egasining qarori): faqat o'qiydi —
  • `telegram_source` (guruh, xabar raqami, havola) bizning guruhlarimizdan bo'lgan, biz yaratmagan vazifalar nusxasi (Task.kind = group);
  • vazifa savolga bog'lanadi: o'sha xabar (savol yoki uning qo'shimchasi), bo'lmasa o'sha guruh / mavzudagi ±5 daqiqadagi savol;
    bog'langan savolga «vazifasi bor» belgisi (SupportTask, holati «skipped», PRBC'ga yuborilmaydi) — AN35 hisob vazifasi ochilmaydi;
  • ertalabki hisobotda «Ijrochisiz PRBC vazifalari (guruhdan)» qatori."""
import logging
import re
from datetime import timedelta

from .client import PrbcError, items_of
from .models import Task

log = logging.getLogger("prbc")
GROUP = "group"
URL_RX = re.compile(r"t\.me/c/(\d+)/(?:(\d+)/)?(\d+)")
LINK_MIN = 5            # savolni vaqt bo'yicha topish oralig'i (daqiqa)
SCAN_PAGE = 50          # har aylanishda oxirgi shuncha vazifa ko'riladi
DETAILS_PER_RUN = 20    # ro'yxat javobida telegram_source bo'lmasa — to'liq o'qish chegarasi
OPEN = ("new", "in_progress", "")
REASON = "group-task:"


def source_of(src):
    """telegram_source -> (chat_id, topic, message_id) yoki (None, None, None)."""
    src = src or {}
    m = URL_RX.search(src.get("url") or "")
    if not m:
        return None, None, None
    mid = src.get("message_id") or m.group(3)
    return int("-100" + m.group(1)), int(m.group(2)) if m.group(2) else None, int(mid)


def scan(client, max_pages=4):
    """Oxirgi vazifalar ichidan bizning guruhlardan ochilganlarini nusxalash va savolga bog'lash. -> nechta yangilandi.

    Ro'yxat javobida telegram_source yo'q (prod 03.12) — to'liq o'qish faqat loyihasi guruhimiz nomi bilan bir xil vazifaga
    (J&J agenti vazifasi — «J&J-JOHNSON ROP» loyihasida) va faqat yangi / o'zgarganiga (kesh), PRBC'ga ortiqcha so'rov yo'q."""
    from django.core.cache import cache

    from support.models import Group

    from .tasks import _dt, _mirror
    groups = {(g.title or "").strip().lower(): g.chat_id for g in Group.objects.filter(is_active=True)}
    chats = set(groups.values())
    ours = set(Task.objects.exclude(kind=GROUP).values_list("prbc_id", flat=True))
    n = details = 0
    for it in client.pages("/tasks/", {"ordering": "-id"}, max_pages=max_pages):
        if it.get("id") in ours:
            continue
        t = Task.objects.filter(prbc_id=it["id"], kind=GROUP).first()
        upd = str(it.get("updated_at") or "")
        if "telegram_source" not in it:
            project = it.get("project")
            pname = ((project.get("name") if isinstance(project, dict) else "") or "").strip().lower()
            if t is None and pname not in groups:
                continue  # guruhimiz loyihasi emas
            sy = (t.sync or {}) if t is not None else {}
            if t is not None and t.prbc_updated_at == _dt(it.get("updated_at")) and (sy.get("question") or sy.get("creator")):
                if not sy.get("question") and sy.get("tg_chat"):
                    link(t, sy["tg_chat"], sy.get("tg_topic"), sy.get("tg_msg"), sy.get("creator", ""))  # bazadan qayta urinish
                continue  # o'zgarmagan (bog'lanmagan, muallifi saqlanmagan eski nusxa — bir marta to'liq o'qiladi)
            key = f"prbc:grptask:{it['id']}"
            if t is None and cache.get(key) == upd:
                continue  # tekshirilgan, guruhdan emas
            if details >= DETAILS_PER_RUN:
                break
            try:
                full = client.get(f"/tasks/{it['id']}/")
            except PrbcError:
                continue
            details += 1
            cache.set(key, upd, 7 * 86400)
            it = full
        chat, topic, mid = source_of(it.get("telegram_source"))
        if chat is None or chat not in chats:
            continue
        t = _mirror(it, kind=GROUP)
        link(t, chat, topic, mid, ((it.get("created_by") or {}).get("full_name") or "-")[:150])  # «-» — to'liq o'qilgan, muallif yo'q
        n += 1
    return n


AGENT_MIN = 30  # o'sha agentning savoli vazifadan shuncha daqiqa oldingacha (TASK-3478: 28970 dan 6 daqiqa keyin ochilgan)


def _same_person(user, full_name):
    """Telegram nomi («Шахноза Юлдошова») va PRBC F.I.Sh. («YULDOSHOVA SHAXNOZA XAMDILLAYEVNA») — kamida 2 ta so'z yoki familiya mos."""
    from zona.search.normalize import fold
    a = {w for w in re.findall(r"[a-z]{3,}", fold(getattr(user, "name", "") or "")) if w}
    b = set(re.findall(r"[a-z]{3,}", fold(full_name or "")))
    common = {x for x in a for y in b if x == y or (len(x) >= 5 and len(y) >= 5 and (x.startswith(y[:5]) or y.startswith(x[:5])))}
    return len(common) >= 2 or any(len(x) >= 6 for x in common)


def link(t, chat, topic, mid, creator=""):
    """Vazifa -> savol (bir marta). Savolda boshqa vazifa bo'lmasa — «vazifasi bor» belgisi (PRBC'ga yuborilmaydi).
    Tartib: o'sha xabar (savol yoki uning qo'shimchasi) → vazifa ochgan agentning (F.I.Sh. bo'yicha) shu guruh / mavzudagi 30 daqiqa
    ichidagi oxirgi savoli → ±5 daqiqadagi istalgan savol."""
    from support.models import Message, SupportTask
    sync = dict(t.sync or {})
    if sync.get("question"):
        return Message.objects.filter(pk=sync["question"]).first()
    q = None
    m = Message.objects.filter(chat_id=chat, message_id=mid).select_related("question").first() if mid else None
    if m is not None:
        q = m if m.kind == Message.QUESTION else m.question
    if q is None and t.prbc_created_at and creator and creator != "-":
        at = t.prbc_created_at
        mine = Message.objects.filter(chat_id=chat, kind=Message.QUESTION, created_at__gte=at - timedelta(minutes=AGENT_MIN),
                                      created_at__lte=at + timedelta(minutes=LINK_MIN)).exclude(stage="dup").select_related("user")
        if topic:
            mine = mine.filter(reply_to_id=topic)
        q = next((x for x in mine.order_by("-created_at") if x.user_id and _same_person(x.user, creator)), None)
    if q is None and t.prbc_created_at:
        at = t.prbc_created_at
        near = Message.objects.filter(chat_id=chat, kind=Message.QUESTION, created_at__gte=at - timedelta(minutes=LINK_MIN),
                                      created_at__lte=at + timedelta(minutes=LINK_MIN)).exclude(stage="dup")
        if topic:
            near = near.filter(reply_to_id=topic)
        q = min(near, key=lambda x: abs((x.created_at - at).total_seconds()), default=None)
    sync.update(tg_chat=chat, tg_topic=topic, tg_msg=mid, question=q.pk if q else None, creator=creator or sync.get("creator", ""))
    Task.objects.filter(pk=t.pk).update(sync=sync)
    if q is not None and not SupportTask.objects.filter(message=q).exists():
        SupportTask.objects.create(message=q, assignee="", title=(t.title or "")[:120], status=SupportTask.SKIPPED,
                                   reason=f"{REASON}{t.code}"[:200],
                                   error=f"PRBC'da guruhdan ochilgan: {t.code} — ijrochini PRBC'da egasi qo'yadi"[:500])
    return q


def unassigned():
    """Ijrochisiz, ochiq guruh vazifalari (hisobot / panel)."""
    return Task.objects.filter(kind=GROUP, assignee="", status_category__in=OPEN).order_by("prbc_created_at")
