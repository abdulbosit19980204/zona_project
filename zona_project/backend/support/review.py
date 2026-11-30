"""Bot javoblarini baholash va tuzatish.

Guruhda: savol egasi 👍 / 👎 bosadi; admin va xodimlar "⚠️ Xato javob" (yoki 👎) bilan xato javobni belgilaydi.
Panelda — alohida ro'yxat: savol, skrinshotlar, guruhdagi havola, bot javobi; to'g'ri javob yoziladi va bitta tugma
bilan guruhdagi bot javobiga reply qilib yuboriladi, xohlasa bilim bazasiga ham (tasdiqlash navbatiga) tushadi.

Holatlar (Message.review): "" — baholanmagan; wrong — xato; check — tekshirish (👍 bosilgan — to'g'riligini tasdiqlash);
ok — to'g'ri deb tasdiqlandi; fixed — to'g'ri javob yozildi.
"""
import html
import logging

from django.utils import timezone

from .models import Message

log = logging.getLogger("support")
WRONG, CHECK, OK, FIXED = "wrong", "check", "ok", "fixed"
OPEN = (WRONG, CHECK)

NOTE = {
    "uz": "🤖 Avto-javob · test rejimi. Fikringiz muhim — 👍 / 👎 bosing, javoblarni shu asosda yaxshilaymiz.",
    "ru": "🤖 Автоответ · тестовый режим. Ваше мнение важно — нажмите 👍 / 👎, по нему мы улучшаем ответы.",
}


def note_html(lang):
    return f"\n\n<i>{html.escape(NOTE['ru' if lang == 'ru' else 'uz'])}</i>"


def ack_buttons(q, settings):
    """"Qabul qilindi / javob beradi: @X" xabari ostida faqat ⚠️ Xato — noto'g'ri mas'ul yoki yo'naltirishni belgilash uchun."""
    if not settings.review_button:
        return None
    return [[{"text": "⚠️ Неверно" if q.lang == "ru" else "⚠️ Xato", "callback_data": f"bad:{q.id}"}]]


def buttons(q, settings):
    """Bot javobi ostidagi tugmalar — bitta ixcham qatorda: 👍 / 👎 (savol egasi) va ⚠️ Xato (har kim: javob yashiriladi,
    tuzatishga tushadi). Guruhda katta-katta tugmalar joy egallamasin."""
    row = []
    if settings.feedback_buttons:
        row += [{"text": "👍", "callback_data": f"fb:{q.id}:1"}, {"text": "👎", "callback_data": f"fb:{q.id}:-1"}]
    if settings.review_button:
        row.append({"text": "⚠️ Неверно" if q.lang == "ru" else "⚠️ Xato", "callback_data": f"bad:{q.id}"})
    return [row] if row else None


# ------------------------------------------------------------------ uzun javobni yig'ish
# Guruh uzun bot javoblari bilan to'lib ketmasin: javob o'qib bo'lingach (Settings.collapse_after daqiqa), birinchi
# qatordan keyingi qismi Telegram'ning bosib ochiladigan iqtibosiga (expandable blockquote) o'raladi — har kim o'zi
# uchun bosib to'liq o'qiydi, ortiqcha tugma kerak emas. Test rejimi izohi yig'ilganda olib tashlanadi.
_TAGS = ("b", "i", "u", "s", "code", "pre", "a", "tg-spoiler")


def _balanced(fragment):
    import re
    for t in _TAGS:
        if len(re.findall(rf"<{t}[\s>]", fragment)) != fragment.count(f"</{t}>"):
            return False
    return True


def collapse_html(text, min_chars=220, min_lines=4):
    """Javob HTML'i -> yig'ilgan ko'rinish. Qisqa javob (yoki allaqachon yig'ilgan) — None."""
    if not text or "<blockquote" in text:
        return None
    for lang in ("uz", "ru"):
        text = text.replace(note_html(lang), "")
    text = text.rstrip()
    visible = len(text.replace("<b>", "").replace("</b>", ""))
    if visible < min_chars and text.count("\n") + 1 < min_lines:
        return None
    head, _, rest = text.partition("\n")
    if not _balanced(head):
        head, rest = "", text
    rest = rest.strip("\n")
    if not rest:
        return None
    return (head + "\n" if head else "") + f"<blockquote expandable>{rest}</blockquote>"


def collapse_due(tg, now=None, bot_id=None, limit=20):
    """O'qib bo'lingan uzun javoblarni yig'ish (daqiqada bir chaqiriladi). Qaytaradi: nechta yig'ildi."""
    from datetime import timedelta

    from django.db.models import Q

    from .models import Settings
    s = Settings.load()
    if tg is None or not s.collapse_after:
        return 0
    now = now or timezone.now()
    cut = now - timedelta(minutes=s.collapse_after)
    qs = (Message.objects.filter(kind=Message.QUESTION, collapsed_at__isnull=True, answer_hidden=False,
                                 created_at__gte=now - timedelta(days=2))
          .filter(Q(fixed_at__isnull=False, fixed_at__lte=cut) | Q(fixed_at__isnull=True, answered_at__lte=cut))
          .exclude(reply_html=""))
    if bot_id:
        qs = qs.filter(bot_id=bot_id)
    done = 0
    for q in qs.order_by("id")[:limit]:
        short = collapse_html(q.reply_html)
        if short and shown_id(q):
            try:
                tg.edit_text(q.chat_id, shown_id(q), short, buttons=buttons(q, s))
                done += 1
            except Exception as e:  # noqa: BLE001 — o'chirilgan / juda eski / o'zgarmagan: qayta urinilmaydi
                log.info("collapse failed q=%s: %s", q.pk, e)
        Message.objects.filter(pk=q.pk).update(collapsed_at=now)
    return done


def mark(q, value, by, note=""):
    """Holatni yozish. Xato belgisi kuchliroq: tekshirish (👍) xato belgisini yopmaydi; tuzatilgan javobga 👍 — o'zgarmaydi."""
    if value == CHECK and q.review in (WRONG, FIXED, OK):
        return q
    upd = {"review": value, "review_by": (by or "")[:150], "review_at": timezone.now()}
    if note:
        upd["review_note"] = note[:300]
    Message.objects.filter(pk=q.pk).update(**upd)
    for k, v in upd.items():
        setattr(q, k, v)
    return q


HIDDEN = {
    "uz": "♻️ Javob yangilanishga yuborildi — tez orada shu yerda to'g'ri javob yoziladi.",
    "ru": "♻️ Ответ отправлен на обновление — скоро здесь будет правильный ответ.",
}


def _lang(q):
    return "ru" if q.lang == "ru" else "uz"


def shown_id(q):
    """Guruhda hozir ko'rinib turgan oxirgi javob xabari: tuzatilgan javob (bo'lsa) yoki botning javobi."""
    return q.fixed_msg_id or q.bot_reply_id


def _fixed_body(q, text, s):
    head = "✏️ Уточнённый ответ:" if q.lang == "ru" else "✏️ Aniqlashtirilgan javob:"
    return f"<b>{head}</b>\n{html.escape(text)}" + (note_html(q.lang) if s.answer_test_note else "")


def hide(tg, q):
    """Xato degan javob guruhda ko'rsatilmaydi: xabar "yangilanishga yuborildi" ga almashadi (tugmalarsiz).
    Tuzatilgan javob ham qayta xato deb belgilanishi mumkin — u ham yashiriladi (oxirgi ko'rinib turgan javob).
    Asl javob bazada (answer_text / fixed_text) — panelda va xodimlarga ko'rinadi. Qaytaradi: yashirildimi."""
    # bot javob bergan (keyin xodim ham javob yozgan bo'lishi mumkin — answered_by xodim nomiga almashadi);
    # mutaxassisga uzatilgan savoldagi "qabul qilindi" xabari yashirilmaydi
    bot_answered = bool((q.answer_text or "").strip()) and (q.answered_by == "bot" or q.status in (Message.ANSWERED, Message.CLOSED))
    if tg is None or not shown_id(q) or q.answer_hidden or not (bot_answered or q.fixed_msg_id):
        return False
    text = f"<i>{html.escape(HIDDEN[_lang(q)])}</i>"
    try:
        res = tg.edit_text(q.chat_id, shown_id(q), text)
    except Exception as e:  # noqa: BLE001 — xabar o'chirilgan / juda eski bo'lishi mumkin
        log.info("hide answer failed q=%s: %s", q.pk, e)
        return False
    upd = {"answer_hidden": True, **_drop_media(tg, q, res, text)}
    Message.objects.filter(pk=q.pk).update(**upd)
    for k, v in upd.items():
        setattr(q, k, v)
    return True


MEDIA_KEYS = ("photo", "document", "video", "animation")


def _drop_media(tg, q, res, text):
    """M11: xato javob mediali bo'lsa (matn — caption), tahrirdan keyin ham fayl xabarda qoladi — qisqa matnli xabar yuborilib,
    mediali xabar o'chiriladi. Yangi xabar yuborilmasa — eskisi (yashirin caption bilan) qoladi. -> yangilanadigan maydonlar."""
    if not isinstance(res, dict) or not any(res.get(k) for k in MEDIA_KEYS):
        return {}
    old, field = shown_id(q), "fixed_msg_id" if q.fixed_msg_id else "bot_reply_id"
    try:
        sent = tg.send(q.chat_id, text, reply_to=q.message_id)
    except Exception as e:  # noqa: BLE001
        log.info("hide media resend failed q=%s: %s", q.pk, e)
        return {}
    mid = (sent or {}).get("message_id")
    if not mid:
        return {}
    if not tg.delete(q.chat_id, old):
        tg.delete(q.chat_id, mid)  # eskisi o'chmadi (48 soatdan eski) — ikkita «♻️» qolmasin: yangisi olinadi
        return {}
    return {field: mid}


def _return_media(tg, q, s, res, body):
    """M11: yashirishda mediali xabar matnliga almashgan — javob to'g'ri chiqsa fayl ham qaytadi (runner.reattach)."""
    if q.fixed_msg_id or not q.entry_id or not isinstance(res, dict) or any(res.get(k) for k in MEDIA_KEYS):
        return
    try:
        from .runner import Handler
        Handler(q.bot, tg).reattach(q, q.entry, shown_id(q), body, buttons(q, s))
    except Exception:  # noqa: BLE001 — fayl xatosi matnni qaytarishni to'xtatmasin
        log.exception("restore media q=%s", q.pk)


def restore(tg, q, settings=None):
    """Javob aslida to'g'ri edi — guruhda qayta ko'rsatiladi (oxirgi javob: tuzatilgan yoki asl, tugmalari bilan)."""
    if tg is None or not q.answer_hidden or not shown_id(q):
        return False
    from .engine import to_html
    from .models import Settings
    s = settings or Settings.load()
    if q.fixed_msg_id and (q.fixed_text or "").strip():
        body = _fixed_body(q, q.fixed_text, s)
    else:
        body = to_html(q.answer_text or "") + (note_html(q.lang) if s.answer_test_note else "")
    try:
        res = tg.edit_text(q.chat_id, shown_id(q), body, buttons=buttons(q, s))
    except Exception as e:  # noqa: BLE001
        log.info("restore answer failed q=%s: %s", q.pk, e)
        return False
    _return_media(tg, q, s, res, body)
    Message.objects.filter(pk=q.pk).update(answer_hidden=False, reply_html=body, collapsed_at=None)
    q.answer_hidden = False
    return True


def fix(q, text, by, tg=None, send=True, learn_kb=False):
    """To'g'ri javob: saqlanadi; send — guruhdagi bot javobiga (bo'lmasa savolga) reply qilib bot yuboradi;
    learn_kb — bilim bazasiga (tasdiqlash navbatiga, muhim deb). Tuzatilgan javobni yana tuzatish mumkin (kimdir
    adashgan yoki vazifalar o'zgargan): o'sha xabar yangilanadi. Tuzatilgan javob ostida ham 👍/👎 va ⚠️ Xato javob."""
    from .models import Settings
    s = Settings.load()
    text = (text or "").strip()
    upd = {"fixed_text": text[:4000], "fixed_by": (by or "")[:150], "fixed_at": timezone.now(), "review": FIXED,
           "review_at": timezone.now()}
    if not q.review_by:
        upd["review_by"] = (by or "")[:150]
    sent_id = None
    if send and tg is not None and text:
        body = _fixed_body(q, text, s)
        target = shown_id(q) if (q.answer_hidden or q.fixed_msg_id) else None
        if target:
            # yashirilgan javob (yoki oldingi tuzatish) o'rniga — o'sha xabar yangi javobga aylanadi (ortiqcha xabar yo'q)
            try:
                tg.edit_text(q.chat_id, target, body, buttons=buttons(q, s))
                sent_id = target
                upd["answer_hidden"] = False
            except Exception as e:  # noqa: BLE001 — tahrirlab bo'lmasa, yangi xabar bilan
                if "not modified" in str(e):  # matn o'zgarmagan — xabar allaqachon shu javob
                    sent_id = target
                    upd["answer_hidden"] = False
                else:
                    log.info("fix edit failed q=%s: %s", q.pk, e)
        if sent_id is None:
            try:
                sent = tg.send(q.chat_id, body, reply_to=q.bot_reply_id or q.message_id, buttons=buttons(q, s))
                sent_id = (sent or {}).get("message_id")
            except Exception as e:  # noqa: BLE001
                log.warning("fix send failed q=%s: %s", q.pk, e)
                raise
        upd["fixed_msg_id"] = sent_id
        if sent_id:
            upd["reply_html"], upd["collapsed_at"] = body, None
    Message.objects.filter(pk=q.pk).update(**upd)
    for k, v in upd.items():
        setattr(q, k, v)
    entry = None
    if learn_kb and text:
        from .runner import learn
        entry, _new = learn(q, text, by or "admin", priority=True, source="panel")
    return q, entry
