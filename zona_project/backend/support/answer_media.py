"""Javob mediasi: qaysi fayllar, qanday ko'rinishda (fayl / rasm) yuborilishi.

Umumiy sozlama (Settings.media_mode) -> yozuv sozlamasi (Entry.media_mode) -> fayl holati (Entry.media_drafts — chernovik).
Matn va birinchi fayl BITTA xabarda (caption); matn caption chegarasidan uzun bo'lsa — fayl alohida."""
import html
import re
from datetime import timedelta

from django.utils import timezone

from .models import Media, Message

CAPTION_MAX = 1024


def plain(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text or ""))


def visible_len(text):
    """Telegram hisobidagi uzunlik: teglarsiz, UTF-16 birliklarida."""
    return len(plain(text).encode("utf-16-le")) // 2


def mode(entry, settings):
    if entry is None:
        return "off"
    return entry.media_mode or getattr(settings, "media_mode", "") or "file"


def active_ids(entry):
    """Yuboriladigan fayllar (chernoviksiz), tartibi saqlanadi."""
    drafts = set(entry.media_drafts or [])
    return [i for i in entry.attachments or [] if i not in drafts]


def send_kind(media, how):
    return Media.DOCUMENT if how == "file" else media.kind


def cache_key(bot_id, media, how):
    """file_id turga bog'liq: rasm sifatida olingan file_id hujjat bo'lib yuborilmaydi — alohida kalit."""
    return f"{bot_id}:doc" if how == "file" and media.kind != Media.DOCUMENT else str(bot_id)


def shown_recently(q, entry, hours):
    """Shu odam shu chatda shu yozuv javobini yaqinda olganmi (mediani takrorlamaslik uchun)."""
    if not hours or not q.user_id:
        return False
    return (Message.objects.filter(user_id=q.user_id, chat_id=q.chat_id, entry=entry, answered_by__startswith="bot",
                                   answered_at__gte=timezone.now() - timedelta(hours=hours)).exclude(pk=q.pk).exists())


def plan(q, entry, settings, bot_id):
    """-> [{"media", "kind", "name", "file_id", "key"}] (baytlar hali o'qilmagan)."""
    how = mode(entry, settings)
    if how == "off":
        return []
    ids = active_ids(entry)
    if not ids or shown_recently(q, entry, settings.media_repeat_hours):
        return []
    files = {m.id: m for m in Media.objects.filter(id__in=ids)}
    out = []
    for i in ids:
        m = files.get(i)
        if m is None:
            continue
        key = cache_key(bot_id, m, how)
        out.append({"media": m, "kind": send_kind(m, how), "name": nice_name(m), "key": key,
                    "file_id": (m.tg_file_ids or {}).get(key)})
    return out[:max(1, settings.media_max or 1)]


def nice_name(m):
    n = (m.name or f"file{m.id}").removeprefix("answer:")
    return re.sub(r'[\\/\r\n"]+', "_", n)[:80] or f"file{m.id}"


def remember(item, file_id):
    m = item["media"]
    if file_id and (m.tg_file_ids or {}).get(item["key"]) != file_id:
        m.refresh_from_db(fields=["tg_file_ids"])
        m.tg_file_ids = {**(m.tg_file_ids or {}), item["key"]: file_id}
        Media.objects.filter(pk=m.pk).update(tg_file_ids=m.tg_file_ids)
