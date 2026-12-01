"""Pro-target (tashqi jamoa, EXT) uchun paket (KOORDINATSIYA L2-4 / N8-1, PM qarori 30.11). PRBC vazifa ochilmaydi
(EXT qoidasi) — paket SHU GURUHDA Pro-target a'zolari @belgisi bilan yuboriladi.

D2 — geoteg («savdo nuqtasi geolokatsiyasini o'zgartirish»): bot standart javob o'rniga SO'RASH rejimida 4 bandni yig'adi —
skrinshot, TT kodi, lokatsiya, dumaloq video (faqat yetishmaganini so'raydi). Savol egasining 30 daqiqa ichidagi rasm /
video / lokatsiyasi shu savolga qo'shiladi (yangi savol emas). To'liq bo'lsa — 📦 paket; 4 ish soatida hal bo'lmasa — bitta
eslatma guruhda (va ertalabki hisobotda).
D1 — moderatsiya («nuqta moderatsiyaga yuborildi»): bot odatdagidek javob beradi; agent «hali tasdiqlanmadi» desa — 📦 paket
(nuqta, kutish vaqti, skrinshot) Pro-target'ga; 1 ish soatida hal bo'lmasa — bitta eslatma.
Ikkalasi «Avtomatik amallar»da «Pro-target» guruhi (pt_geotag, pt_moder): O'chiq / Avtomatik, standart O'chiq."""
import html
import logging
import re

from django.utils import timezone

from .models import Media, Message

log = logging.getLogger("support")
esc = html.escape
GEOTAG, MODER = "pt_geotag", "pt_moder"
GEOTAG_RX = re.compile(r"geote?g|geolokats|геотег|геолокац", re.I)
MODER_RX = re.compile(r"moderatsiya|модерац", re.I)
WINDOW_MIN = 30           # savol egasining keyingi rasm / video / lokatsiyasi shu savolga qo'shiladi
DEADLINE = {GEOTAG: 240, MODER: 60}  # ish vaqtida, daqiqa
ITEMS = ("photo", "outlet", "location", "video")
LABEL = {"photo": ("xato skrinshoti", "скриншот ошибки"), "outlet": ("savdo nuqtasi (TT) kodi", "код торговой точки (ТТ)"),
         "location": ("geolokatsiyangiz — do'kon ichida turib", "ваша геолокация — стоя в магазине"),
         "video": ("do'konning jonli dumaloq videosi", "живое круглое видео магазина")}
VIDEO_MARK = "🎥 Video"
_UZ_RX = re.compile(r"(?i)\b(uz|уз)[-\s]?\d{4,9}\b")
_CODE_RX = re.compile(r"(?<![\d.,])\d{6,9}(?![\d.,])")  # yozilgan TT kodi (faqat matnda; havola / koordinata emas)
_URL_RX = re.compile(r"https?://\S+")
_MAP_RX = re.compile(r"https://maps\.google\.com/\?q=[\d.,\-]+")


def outlet_code(msgs):
    """TT kodi: UZ-kod (matn yoki skrinshot) yoki agent yozgan 6–9 xonali raqam (havolalarsiz). -> kod yoki «»."""
    for m in msgs:
        hit = _UZ_RX.search(f"{m.text or ''} {m.ocr_text or ''}")
        if hit:
            return hit.group(0)
    for m in msgs:
        hit = _CODE_RX.search(_URL_RX.sub(" ", m.text or ""))
        if hit:
            return hit.group(0)
    return ""


def _lang(q):
    return "ru" if q.lang == "ru" else "uz"


def _t(q, uz, ru):
    return ru if _lang(q) == "ru" else uz


def _conn():
    try:
        from prbc.models import Connection
        return Connection.get()
    except Exception:  # noqa: BLE001
        return None


def allowed(key):
    from prbc import actions
    return actions.allowed(_conn(), key)


def is_ext(entry):
    return bool(entry is not None and entry.responsible_id and entry.responsible.level == "EXT")


def kind_of(entry):
    """Yozuv Pro-target paketi turimi: GEOTAG / MODER / None (mas'uli Pro-target bo'lishi shart)."""
    if not is_ext(entry):
        return None
    head = f"{entry.title} {' '.join((entry.questions or [])[:3])}"
    if GEOTAG_RX.search(head):
        return GEOTAG
    if MODER_RX.search(entry.title or ""):
        return MODER
    return None


def thread(q):
    """Savol va unga qo'shilgan xabarlar (INFO)."""
    return [q, *Message.objects.filter(question=q, kind=Message.INFO).order_by("created_at")]


def collect(q):
    """Yig'ilgan bandlar: skrinshot (rasm), TT kodi, lokatsiya, video."""
    msgs = thread(q)
    have = set()
    texts = " ".join(f"{m.text or ''} {m.ocr_text or ''}" for m in msgs)
    if any(m.photo_file_id and VIDEO_MARK not in (m.text or "") for m in msgs):
        have.add("photo")  # fayli bor va video emas (fonda video ham «photo» turida saqlanishi mumkin — belgi bo'yicha)
    if outlet_code(msgs):
        have.add("outlet")
    if "📍" in texts or "maps.google.com/?q=" in texts:
        have.add("location")
    if VIDEO_MARK in texts or Media.objects.filter(message__in=msgs, kind__in=["video", "video_note"]).exists():
        have.add("video")
    return have


def _owner_tags(q, entry):
    from . import engine
    try:
        return engine.owner_tags([engine._person(entry.responsible)], q.lang) if entry is not None else ""
    except Exception:  # noqa: BLE001
        return ""


def _deadline(key, now=None):
    from prbc.control import sla_window
    conn = _conn()
    now = now or timezone.now()
    if conn is None:
        return now + timezone.timedelta(minutes=DEADLINE[key])
    return sla_window(conn, at=now, minutes=DEADLINE[key])[1]


def _log(key, q, ok=True, text=""):
    from prbc.models import AccessLog
    AccessLog.objects.create(source=AccessLog.BOT, action=key, ok=ok, question=q.pk,
                             name=(q.user.name if q.user_id and q.user else "")[:200], text=text[:500])


def _sent(key, q):
    from prbc.models import AccessLog
    return AccessLog.objects.filter(action=key, question=q.pk, ok=True).exists()


def open_geotag(bot, chat_id, user, now=None):
    """Shu odamning yig'ilayotgan geoteg savoli (so'rash bosqichi, ≤30 daqiqa) — keyingi rasm / video / lokatsiya unga."""
    now = now or timezone.now()
    q = (Message.objects.filter(bot=bot, chat_id=chat_id, user=user, kind=Message.QUESTION, stage="ask",
                                status=Message.NEW, created_at__gte=now - timezone.timedelta(minutes=WINDOW_MIN))
         .select_related("entry__responsible").order_by("-created_at").first())
    return q if q is not None and kind_of(q.entry) == GEOTAG else None


def takes(text, photo, loc):
    """Geoteg savoliga qo'shiladigan xabar: rasm / video, lokatsiya, TT kodi yoki qisqa izoh (yangi mavzu emas)."""
    from . import engine
    if photo or loc:
        return True
    t = (text or "").strip()
    return bool(t) and (bool(_UZ_RX.search(t) or _CODE_RX.search(_URL_RX.sub(" ", t))) or not engine.substantive(t))


def ask_text(q, missing, first=True):
    lang = _lang(q)
    items = "\n".join(f"{i}. {LABEL[k][0 if lang == 'uz' else 1]}" for i, k in enumerate(missing, 1))
    if first:
        head = _t(q, "📍 Geotegni (nuqta joylashuvini) o'zgartirish uchun Pro-target'ga quyidagilar kerak — shu yerga "
                     "yuboring:", "📍 Для изменения геотега (местоположения точки) Pro-target нужно — отправьте сюда:")
    else:
        head = _t(q, "✅ Qabul qilindi. Yana kerak:", "✅ Принято. Ещё нужно:")
    return f"{head}\n{items}"


def package_text(q, key, have=None):
    lang = _lang(q)
    who = q.user.name if q.user_id and q.user else "—"
    link = q.group.message_link(q.message_id) if q.group_id and q.group else ""
    msgs = thread(q)
    code = outlet_code(msgs) or "—"
    hit = _MAP_RX.search(" ".join(m.text or "" for m in msgs))
    loc = hit.group(0) if hit else ""
    if key == GEOTAG:
        lines = [_t(q, "📦 <b>Geotegni o'zgartirish — paket to'liq</b>", "📦 <b>Изменение геотега — пакет полный</b>"),
                 f"👤 {esc(who)}" + (f" · <a href=\"{esc(link)}\">{_t(q, 'savol', 'вопрос')}</a>" if link else ""),
                 f"🏷 {_t(q, 'TT kodi', 'Код ТТ')}: {esc(code)}",
                 f"📍 {_t(q, 'Lokatsiya', 'Локация')}: " + (f'<a href="{esc(loc)}">{esc(loc)}</a>' if loc else "✅"),
                 f"🖼 {_t(q, 'Skrinshot', 'Скриншот')}: ✅ · 🎥 {_t(q, 'Video', 'Видео')}: ✅"]
        ask = _t(q, "Iltimos, nuqta geotegini o'zgartiring.", "Пожалуйста, измените геотег точки.")
    else:
        mins = int((timezone.now() - q.created_at).total_seconds() // 60)
        name = (q.answer_text or "").split("Nuqta:")[-1].split("\n")[0].strip(" *") if "Nuqta:" in (q.answer_text or "") else ""
        lines = [_t(q, "📦 <b>Moderatsiya kutilmoqda — Pro-target uchun</b>", "📦 <b>Ожидает модерации — для Pro-target</b>"),
                 f"👤 {esc(who)}" + (f" · <a href=\"{esc(link)}\">{_t(q, 'savol', 'вопрос')}</a>" if link else ""),
                 f"🏪 {_t(q, 'Nuqta', 'Точка')}: {esc(name or code)}",
                 f"⏱ {_t(q, 'Kutmoqda', 'Ожидает')}: {mins} {_t(q, 'daqiqa', 'мин')}",
                 f"🖼 {_t(q, 'Skrinshot', 'Скриншот')}: {'✅' if q.photo_file_id else '—'}"]
        ask = _t(q, "Iltimos, moderatsiyani tekshiring.", "Пожалуйста, проверьте модерацию.")
    tags = _owner_tags(q, q.entry)
    return "\n".join(lines) + "\n\n" + (f"{tags} — " if tags else "") + ask


def _send(handler, q, html_text):
    sent = handler._safe_send(q.chat_id, html_text, reply_to=q.message_id)
    return sent


def on_decision(handler, q, d, prev_stage):
    """D2: geoteg savoli — bandlarni so'rash yoki paket. -> q (bu yo'l bilan hal qilindi) yoki None (odatdagi yo'l)."""
    entry = d.entry if kind_of(d.entry) == GEOTAG else (q.entry if prev_stage == "ask" and kind_of(q.entry) == GEOTAG else None)
    if entry is None or not allowed(GEOTAG):
        return None
    q.entry = entry
    have = collect(q)
    missing = [k for k in ITEMS if k not in have]
    if not missing:
        if _sent(GEOTAG, q):
            return q
        sent = _send(handler, q, package_text(q, GEOTAG, have))
        q.stage, q.status, q.answered_by = GEOTAG, Message.ESCALATED, ""
        q.answer_text = "📦 Pro-target paketi yuborildi (geoteg)"
        q.next_ask_at = _deadline(GEOTAG)
        if sent:
            q.bot_reply_id = sent.get("message_id")
        q.save()
        _log(GEOTAG, q, True, "paket yuborildi: skrinshot, TT kodi, lokatsiya, video")
        return q
    first = prev_stage != "ask"
    prompt = ask_text(q, missing, first=first)
    if first or prompt != (q.answer_text or ""):
        head = ""
        if handler.settings.mention_asker and q.user:
            from . import engine
            head = engine.mention_html(q.user) + ", "
        sent = _send(handler, q, head + esc(prompt))
        if sent:
            q.bot_reply_id = sent.get("message_id")
    from . import clarify
    q.stage, q.status, q.answer_text, q.next_ask_at = "ask", Message.NEW, prompt, clarify.ask_deadline()
    q.save()
    return q


def on_unresolved(handler, q):
    """D1: moderatsiya savoliga agent «hali tasdiqlanmadi» dedi — Pro-target'ga paket va 1 ish soati muddat."""
    if kind_of(q.entry) != MODER or not allowed(MODER) or _sent(MODER, q):
        return False
    sent = _send(handler, q, package_text(q, MODER))
    Message.objects.filter(pk=q.pk).update(stage=MODER, status=Message.ESCALATED, next_ask_at=_deadline(MODER),
                                           **({"bot_reply_id": sent.get("message_id")} if sent else {}))
    _log(MODER, q, True, "paket yuborildi: moderatsiya kutilmoqda")
    return True


def reminders(handler, now=None, limit=20):
    """Muddati o'tgan paketlar (hal bo'lmagan) — bitta eslatma guruhda. -> soni."""
    now = now or timezone.now()
    n = 0
    qs = (Message.objects.filter(bot=handler.bot, kind=Message.QUESTION, stage__in=[GEOTAG, MODER],
                                 status=Message.ESCALATED, next_ask_at__isnull=False, next_ask_at__lte=now,
                                 created_at__gte=now - timezone.timedelta(days=7))
          .exclude(resolution=Message.YES).select_related("entry__responsible", "group", "user")[:limit])
    for q in qs:
        if not Message.objects.filter(pk=q.pk, next_ask_at=q.next_ask_at).update(next_ask_at=None):
            continue
        hours = DEADLINE[q.stage] // 60
        what = _t(q, "geoteg", "геотег") if q.stage == GEOTAG else _t(q, "moderatsiya", "модерация")
        tags = _owner_tags(q, q.entry)
        text = _t(q, f"⏰ {hours} ish soatidan beri hal bo'lmadi ({what}). ", f"⏰ Не решено уже {hours} раб. ч. ({what}). ")
        _send(handler, q, (f"{tags} " if tags else "") + esc(text) + _t(q, "Iltimos, tekshiring.", "Пожалуйста, проверьте."))
        _log(f"{q.stage}_remind", q, True, f"eslatma: {hours} ish soati")
        n += 1
    return n
