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


def scan(client):
    """Oxirgi vazifalar ichidan bizning guruhlardan ochilganlarini nusxalash va savolga bog'lash. -> nechta yangilandi."""
    from support.models import Group

    from .tasks import _dt, _mirror
    chats = set(Group.objects.filter(is_active=True).values_list("chat_id", flat=True))
    ours = set(Task.objects.exclude(kind=GROUP).values_list("prbc_id", flat=True))
    n = details = 0
    for it in items_of(client.get("/tasks/", {"ordering": "-id", "page_size": SCAN_PAGE})):
        if it.get("id") in ours:
            continue
        t = Task.objects.filter(prbc_id=it["id"]).first()
        if "telegram_source" not in it:
            if t is not None and t.prbc_updated_at == _dt(it.get("updated_at")):
                continue  # o'zgarmagan
            if details >= DETAILS_PER_RUN:
                break
            try:
                it = client.get(f"/tasks/{it['id']}/")
            except PrbcError:
                continue
            details += 1
        chat, topic, mid = source_of(it.get("telegram_source"))
        if chat is None or chat not in chats:
            continue
        t = _mirror(it, kind=GROUP)
        link(t, chat, topic, mid)
        n += 1
    return n


def link(t, chat, topic, mid):
    """Vazifa -> savol (bir marta). Savolda boshqa vazifa bo'lmasa — «vazifasi bor» belgisi (PRBC'ga yuborilmaydi)."""
    from support.models import Message, SupportTask
    sync = dict(t.sync or {})
    if sync.get("question"):
        return Message.objects.filter(pk=sync["question"]).first()
    q = None
    m = Message.objects.filter(chat_id=chat, message_id=mid).select_related("question").first() if mid else None
    if m is not None:
        q = m if m.kind == Message.QUESTION else m.question
    if q is None and t.prbc_created_at:
        at = t.prbc_created_at
        near = Message.objects.filter(chat_id=chat, kind=Message.QUESTION, created_at__gte=at - timedelta(minutes=LINK_MIN),
                                      created_at__lte=at + timedelta(minutes=LINK_MIN)).exclude(stage="dup")
        if topic:
            near = near.filter(reply_to_id=topic)
        q = min(near, key=lambda x: abs((x.created_at - at).total_seconds()), default=None)
    sync.update(tg_chat=chat, tg_topic=topic, tg_msg=mid, question=q.pk if q else None)
    Task.objects.filter(pk=t.pk).update(sync=sync)
    if q is not None and not SupportTask.objects.filter(message=q).exists():
        SupportTask.objects.create(message=q, assignee="", title=(t.title or "")[:120], status=SupportTask.SKIPPED,
                                   reason=f"{REASON}{t.code}"[:200],
                                   error=f"PRBC'da guruhdan ochilgan: {t.code} — ijrochini PRBC'da egasi qo'yadi"[:500])
    return q


def unassigned():
    """Ijrochisiz, ochiq guruh vazifalari (hisobot / panel)."""
    return Task.objects.filter(kind=GROUP, assignee="", status_category__in=OPEN).order_by("prbc_created_at")
