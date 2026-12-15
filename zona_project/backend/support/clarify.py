"""Noma'lum skrinshot / mazmunsiz xabar -> bitta aniqlovchi savol (KOORDINATSIYA L1-2).

Bot javob topa olmagan (odamga uzatiladigan) va xabarda mazmun yo'q — izohsiz yoki «ko'rib bering» izohli rasm, ekran
tanilmagan; «@kimdir», «Sr-7», «Nma qlshm kere» — darhol xodimga emas: bot bir marta «Nima ishlamayapti?» deb so'raydi,
variantlar tugmada (vizit / zakaz / aksiya / nuqta qo'shish / boshqa). Tugma bosilsa yoki agent qisqa yozsa — savol shu
mazmun bilan odatdagi yo'ldan qayta ishlanadi. 10 daqiqada javob bo'lmasa — xodimga (odatdagi uzatish).
Savolda faqat YETISHMAGANI so'raladi (NAVBAT 11, M4): nima bo'lyapti — doim; ekran rasmi — rasm yuborilmagan bo'lsa;
nuqta (UZ-kod) yoki zakaz raqami — xabarda yo'q bo'lsa. Rasm tanilsa — avval rasm standarti (bu savol berilmaydi).
Sozlama: «Kerakli ma'lumot yo'q bo'lsa avval so'rash» (ask_first_prompt) — o'chirilsa, aniqlovchi savol ham yo'q."""
import html
import logging

from django.utils import timezone

from .models import Message

log = logging.getLogger("support")
TIMEOUT_MIN = 10
# (kalit, tugma uz, tugma ru, savolga qo'shiladigan mazmun uz, ru)
TOPICS = (
    ("visit", "🚶 Vizit", "🚶 Визит", "Vizitni boshlab bo'lmayapti", "Не могу начать визит"),
    ("order", "🛒 Zakaz", "🛒 Заказ", "Zakaz yuborilmayapti", "Заказ не отправляется"),
    ("promo", "🏷 Aksiya / skidka", "🏷 Акция / скидка", "Aksiya / skidka chiqmayapti", "Не работает акция / скидка"),
    ("outlet", "📍 Nuqta qo'shish", "📍 Добавить точку", "Yangi nuqta qo'shib bo'lmayapti", "Не могу добавить новую точку"),
    ("other", "✍️ Boshqa", "✍️ Другое", "", ""),
)
PROMPT = {"uz": "Aniqlashtiring, iltimos: nima ishlamayapti? Tugmani bosing yoki qisqa yozing.",
          "ru": "Уточните, пожалуйста: что не работает? Нажмите кнопку или напишите коротко."}
# yetishmagan bandlar (M4): xabarda bori qayta so'ralmaydi
NEED = {"what": {"uz": "nima bo'lyapti (qaysi bo'lim, qanday xato)", "ru": "что происходит (какой раздел, какая ошибка)"},
        "screen": {"uz": "ekran rasmi", "ru": "скриншот экрана"},
        "case": {"uz": "nuqta (UZ-kod) yoki zakaz raqami", "ru": "точка (UZ-код) или номер заказа"}}


def prompt(q):
    """Aniqlovchi savol matni — faqat yetishmagan bandlar bilan."""
    from .tasks import case_keys
    lang = _lang(q)
    need = ["what"]
    if not q.photo_file_id:
        need.append("screen")
    if not case_keys(f"{q.text or ''} {q.ocr_text or ''}"):
        need.append("case")
    items = ", ".join(NEED[k][lang] for k in need)
    if lang == "ru":
        return f"Уточните, пожалуйста: {items}. Нажмите кнопку или напишите коротко."
    return f"Aniqlashtiring, iltimos: {items}. Tugmani bosing yoki qisqa yozing."
OTHER = {"uz": "Qisqa yozing: nima ishlamayapti (qaysi ilova, qaysi bo'lim, qanday xato)?",
         "ru": "Напишите коротко: что не работает (какое приложение, раздел, какая ошибка)?"}


def _lang(q):
    return "ru" if q.lang == "ru" else "uz"


def contentless(text, photo):
    """Xabarda muammo mazmuni yo'q: rasm izohsiz / izohi mazmunsiz; matn — @murojaat, hudud, «ko'rib bering»."""
    from . import engine
    from .selflearn import content_words
    t = (text or "").strip()
    if not t:
        return bool(photo)
    return not engine.learnable_question(t) or len(content_words(t)) < 2


def needed(q, d):
    """Aniqlovchi savol kerakmi: bot javob topmagan (odamga ketadi), tanilgan yozuv / jonli karta yo'q, xabar mazmunsiz."""
    if not d.needs_human or d.entry is not None or getattr(d, "live", ""):
        return False
    if q.stage == "ask" or q.next_ask_at is not None:
        return False  # bir marta: allaqachon so'ralgan
    from .levels import ASK_ACTION_RX
    if ASK_ACTION_RX.search(q.text or ""):
        return False  # «Кушиб беринг» + skrinshot — amal so'rovi (L2): obyekt rasmda, «nima ishlamayapti?» o'rinsiz
    from .systems import ADMIN_ERR_RX
    if ADMIN_ERR_RX.search(getattr(q, "ocr_text", "") or ""):
        return False  # AN62 (b): «Ошибка 95 … Код ТТ, Локация» — ekranning o'zi xato va ma'lumot (30191 «Nma boldi?»), mas'ulga
    from .engine import UNGROUNDED_NOTE
    if d.note == UNGROUNDED_NOTE:
        return True  # bazada yo'q xato, AI ijrochi to'qigan (AN15): matnli savolda ham avval bir marta aniqlashtiriladi
    return contentless(q.text, bool(q.photo_file_id))


def buttons(q):
    lang = _lang(q)
    btn = [{"text": t[1] if lang == "uz" else t[2], "callback_data": f"clr:{q.pk}:{t[0]}"} for t in TOPICS]
    return [btn[0:2], btn[2:4], btn[4:5]]


def ask(handler, q):
    """Aniqlovchi savolni yuborish; savol «ask» bosqichida, muddat — next_ask_at (TIMEOUT_MIN = 10 daqiqa). -> q."""
    from . import engine
    lang = _lang(q)
    head = engine.mention_html(q.user) + ", " if handler.settings.mention_asker and q.user else ""
    text = prompt(q)
    body = head + html.escape(text)
    kb = buttons(q)
    sent = handler._pg().finish(body, kb) or handler._safe_send(q.chat_id, body, reply_to=q.message_id, buttons=kb)
    q.stage, q.status, q.answer_text = "ask", Message.NEW, text
    q.next_ask_at = timezone.now() + timezone.timedelta(minutes=TIMEOUT_MIN)
    if sent:
        q.bot_reply_id = sent.get("message_id")
    q.save()
    return q


def on_button(handler, cb, q, key, user):
    """Tugma bosildi: savol egasi (yoki xodim) — mazmun savolga qo'shiladi va qayta ishlanadi; «Boshqa» — yozish so'raladi."""
    tg = handler.tg
    if q is None:
        return tg.answer_callback(cb["id"], "Topilmadi")
    if q.user_id and q.user_id != user.id and not user.is_staff:
        return tg.answer_callback(cb["id"], "Bu tugma savol egasi uchun" if _lang(q) == "uz" else "Кнопка для автора вопроса")
    msg = cb.get("message") or {}
    if q.stage != "ask" or q.status != Message.NEW:
        try:
            tg.edit_buttons(msg.get("chat", {}).get("id"), msg.get("message_id"), None)
        except Exception:  # noqa: BLE001
            pass
        return tg.answer_callback(cb["id"], "Savol allaqachon ko'rib chiqilmoqda")
    topic = next((t for t in TOPICS if t[0] == key), None)
    if topic is None:
        return tg.answer_callback(cb["id"], "Topilmadi")
    lang = _lang(q)
    label = topic[1] if lang == "uz" else topic[2]
    try:
        tg.edit_text(msg.get("chat", {}).get("id"), msg.get("message_id"),
                     html.escape(q.answer_text or PROMPT[lang]) + f"\n→ <b>{html.escape(label)}</b>"
                     + ("\n" + html.escape(OTHER[lang]) if key == "other" else ""), buttons=None, quiet=True)
    except Exception as e:  # noqa: BLE001
        log.info("clarify edit failed: %s", e)
    if key == "other":
        return tg.answer_callback(cb["id"], OTHER[lang][:190])  # yozib yuborsa — odatdagi «ask» davomi
    extra = topic[3] if lang == "uz" else topic[4]
    if key == "promo":
        from . import promo
        if promo.info_question(q.text):  # «Alpengol maxfan?» — aksiya bormi degan savol, «chiqmayapti» emas (28848)
            extra = promo.INFO_EXTRA["ru" if lang == "ru" else "uz"]
    Message.objects.filter(pk=q.pk).update(text=((q.text or "") + "\n" + extra).strip()[:4000], next_ask_at=None)
    tg.answer_callback(cb["id"], "Rahmat!" if lang == "uz" else "Спасибо!")
    handler._bg("_clarify_continue", q.pk)
    return None


def ask_deadline(now=None):
    """Bot ma'lumot so'ragan (promo, 1C, PRBC, ask_first) savolning muddati: Settings.ask_timeout daqiqa; ish vaqtidan tashqari — keyingi
    ish boshi (AN21 a: 28851 — muddatsiz `ask` da vazifa ham, eslatma ham yo'q edi)."""
    from .models import Settings
    from .workload import work_deadline
    return work_deadline(max(1, Settings.load().ask_timeout or TIMEOUT_MIN), now)


def due(now=None, bot_id=None):
    """Muddati o'tgan so'rovlar (javob kelmagan): «ask» bosqichi, holat yangi, next_ask_at oxirgi sutkada o'tgan, hal holati bo'sh."""
    now = now or timezone.now()
    qs = Message.objects.filter(kind=Message.QUESTION, stage="ask", status=Message.NEW, resolution="",
                                next_ask_at__isnull=False, next_ask_at__lte=now, next_ask_at__gte=now - timezone.timedelta(days=1),
                                created_at__gte=now - timezone.timedelta(days=5))
    return qs.filter(bot_id=bot_id) if bot_id else qs


def timeouts(handler, now=None, limit=20):
    """Muddatda javob bo'lmadi (aniqlovchi savol yoki ma'lumot so'rovi) — savol bor ma'lumot bilan qayta ishlanadi. -> soni."""
    n = 0
    for q in due(now, handler.bot.pk)[:limit]:
        if not Message.objects.filter(pk=q.pk, next_ask_at=q.next_ask_at).update(next_ask_at=None):
            continue  # boshqa jarayon olib bo'ldi
        # AN64: 30225 (11.12 19:48) ertasi kuni ham `ask` da qolgan — jurnalda iz yo'q edi; endi har muddat o'tgan savol yoziladi
        logging.getLogger("support").info("ask muddati o'tdi: savol %s (muddat %s) — bor ma'lumot bilan mas'ulga", q.pk, q.next_ask_at)
        handler._bg("_clarify_continue", q.pk, True)
        n += 1
    return n
