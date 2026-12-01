"""Operatorlar guruhi (Group.profile = operators), PM 01.12 17:30:
O3 — rasm va ketma-ket qisqa xabarlar («FOOD», «+», «Фергана», AnyDesk raqami) oldingi murojaatning davomi: bitta holat; boshqa filialning
«+» / «bizda ham» xabari — o'sha nosozlikka qo'shimcha (filiallar soni).
O4 — 15 daqiqada 3+ xodim / filial «ishlamayapti» desa — bitta ommaviy nosozlik kartasi (toifa «network» mas'uli va zaxirasi), har biriga
alohida javob emas."""
import html
import re

from django.core.cache import cache
from django.utils import timezone

from . import engine
from .models import MODE_LIVE, Message

WINDOW_MIN = 15
MASS_MIN = 3             # necha xodim
MASS_HOLD_MIN = 60       # ommaviy nosozlik e'lon qilingach shuncha vaqt yangi xabarlar shu kartaga qo'shiladi
BASE_RX = re.compile(r"(?i)^(?:база\s+|baza\s+)?(?:food|non\s?food|фуд|нон\s?фуд|нонфуд|nonfud|dms|дмс|бух|buh)\W*(?:база|baza|da|да)?$")
ANYDESK_RX = re.compile(r"(?i)^(?:any\s?desk|anydesk|эни\s?деск|ани\s?деск|энидеск|анидеск|rustdesk|раст\s?деск)?\W*\d[\d\s]{7,13}$")
PLUS_RX = re.compile(r"(?i)^\W*\++\W*$|^(?:у\s+нас|у\s+меня)\s+(?:тоже|так\s+же|также|то\s+же)|^тоже(?:\s+самое)?\W*$|^(?:biz|men)da\s+(?:ham|xam)\b|^(?:биз|мен)да\s+(?:хам|ҳам)|^(?:shu|шу)\s+(?:ahvol|ахвол|аҳвол|muammo|муаммо)|"
                     r"^такая\s+же\s+(?:проблема|ошибка)")
OUTAGE_RX = re.compile(r"(?i)не\s*работа|не\s+открыва|не\s+запуска|не\s+подключа|не\s+заход|выкид|вылета|завис|нет\s+(?:связи|интернета|доступа)|погас|отключил|"
                       r"ishlama|ochilma|kirma|uzil|qotib|o.?chib|yo.?q\s+internet|internet\s+yo.?q|ишлама|очилма|кирма|узил|котиб|қотиб|учиб|ўчиб")
SUBJECT_RX = re.compile(r"(?i)(?<!\w)1\s?[сc](?!\w)|баз|baza|программ|dastur|дастур|сервер|server|интернет|internet|связь|сеть|рабоч\w+\s+стол|ish\s+stoli|food|фуд|rdp|экран|"
                        r"систем|tizim|тизим|компьютер|kompyuter")


def outage(text):
    """«1С не работает», «Базы не открываются», «1C ishlamayapti» — umumiy tizim nosozligi."""
    t = text or ""
    return bool(len(t) <= 160 and OUTAGE_RX.search(t) and SUBJECT_RX.search(t))


def place(text):
    """Faqat filial / hudud nomi: «Фергана», «Samarqand filiali»."""
    words = [w for w in engine.toks(text or "") if not w.startswith(("filia", "ofis", "office", "baza", "food", "nonfood"))]
    return 1 <= len(words) <= 2 and all(w.startswith(engine.REGION_STEMS) for w in words)


def plus(text):
    return bool(PLUS_RX.search((text or "").strip()))


def fragment(text):
    """Oldingi murojaatga qo'shimcha bo'lak: baza nomi, «+», filial, AnyDesk raqami (savol belgisi yo'q)."""
    t = (text or "").strip()
    return bool(t) and "?" not in t and bool(BASE_RX.match(t) or plus(t) or ANYDESK_RX.match(t) or place(t))


def _open(qs):
    return qs.exclude(stage="dup").exclude(status__in=[Message.IGNORED, Message.CLOSED]).exclude(resolution=Message.YES)


def own_root(bot, chat_id, user, now):
    """Shu xodimning oxirgi WINDOW_MIN daqiqada faol (savol yoki qo'shimchasi bor) ochiq murojaati."""
    since = now - timezone.timedelta(minutes=WINDOW_MIN)
    last = (Message.objects.filter(bot=bot, chat_id=chat_id, user=user, kind__in=[Message.QUESTION, Message.INFO], created_at__gte=since, created_at__lte=now)
            .exclude(stage=Message.ANNOUNCE).select_related("question").order_by("-created_at").first())
    root = last if last is None or last.kind == Message.QUESTION else last.question
    if root is None or root.user_id != user.pk or root.resolution == Message.YES or root.status in (Message.IGNORED, Message.CLOSED):
        return None
    return root


def reporters(bot, chat_id, now):
    """Oxirgi WINDOW_MIN daqiqadagi nosozlik xabarlari: {xodim id: birinchi savol / xabar} va eng birinchi savol."""
    since = now - timezone.timedelta(minutes=WINDOW_MIN)
    users, root = {}, None
    for q in _open(Message.objects.filter(bot=bot, chat_id=chat_id, kind=Message.QUESTION, created_at__gte=since, created_at__lte=now)).order_by("created_at")[:60]:
        if q.user_id and outage(q.text):
            users.setdefault(q.user_id, q)
            root = root or q
    if root is not None:
        for m in Message.objects.filter(question__in=[q.pk for q in users.values()], kind=Message.INFO, created_at__gte=since).order_by("created_at")[:60]:
            if m.user_id and (plus(m.text) or place(m.text) or outage(m.text)):
                users.setdefault(m.user_id, m)
    return users, root


def _key(chat_id):
    return f"support:outage:{chat_id}"


def mass_root(bot, chat_id):
    """E'lon qilingan ommaviy nosozlikning asosiy savoli (hali yopilmagan) yoki None."""
    pk = cache.get(_key(chat_id))
    q = Message.objects.filter(pk=pk, bot=bot).first() if pk else None
    return q if q is not None and q.resolution != Message.YES and q.status != Message.CLOSED else None


def card_text(root, n, group):
    s = engine.Settings.load()
    who = [engine.category_owner("network", s, group=group), engine.category_backup("network", s, group=group)]
    tags = " ".join("@" + m.telegram.lstrip("@") for m in who if m is not None and m.telegram)
    what = " ".join((root.text or "").split())[:120]
    if root.lang == "ru":
        return (f"⚠️ <b>Массовый сбой</b>: за {WINDOW_MIN} минут сообщили {n} — «{html.escape(what)}».\nОтветит: {tags or 'IT'}. "
                "Отдельных ответов каждому не будет — новости в этой ветке; филиал, где так же, напишите «+».")
    return (f"⚠️ <b>Ommaviy nosozlik</b>: {WINDOW_MIN} daqiqada {n} ta xabar — «{html.escape(what)}».\nJavob beradi: {tags or 'IT'}. "
            "Har biringizga alohida javob yozilmaydi — yangilik shu yerda; sizda ham shunday bo'lsa «+» yozing.")


def declare(handler, root, users, group, mode):
    """Ommaviy nosozlik: bitta karta, bitta vazifa (network mas'uli), boshqa shunday savollar — shu savolga."""
    cache.set(_key(root.chat_id), root.pk, MASS_HOLD_MIN * 60)
    if not root.lang:
        root.lang = engine.lang_for(root)
    others = [m.pk for m in users.values() if m.kind == Message.QUESTION and m.pk != root.pk]
    Message.objects.filter(pk__in=others).exclude(status=Message.ANSWERED).update(stage="dup", status=Message.CLOSED, question=root)
    Message.objects.filter(pk=root.pk).update(category="network", problem=f"Ommaviy nosozlik ({len(users)} xodim)"[:300], lang=root.lang)
    if mode != MODE_LIVE:
        return
    handler._safe_send(root.chat_id, card_text(root, len(users), group), reply_to=root.message_id)
    Message.objects.filter(pk=root.pk).exclude(status=Message.ANSWERED).update(status=Message.ESCALATED)
    root.refresh_from_db()
    from . import tasks
    m = engine.category_owner("network", group=group)
    if m is not None:
        tasks.owner_task(root, m, f"outage:{len(users)}", handler.tg)


def handle(handler, msg, group, user, text, photo, mode):
    """Operatorlar guruhidagi xabar: davom (O3) yoki ommaviy nosozlik (O4) bo'lsa — biriktiriladi va xabar qaytariladi; aks holda None."""
    t = (text or "").strip()
    now = timezone.now()
    bot, chat = handler.bot, msg["chat"]["id"]
    hit = outage(t)
    mass = mass_root(bot, chat)
    if mass is not None and mass.user_id != user.pk and (hit or plus(t) or place(t)):
        return handler.on_info(msg, group, user, text, photo, mass, mode)
    own = own_root(bot, chat, user, now)
    if own is not None and (fragment(t) or (photo and not t)):
        return handler.on_info(msg, group, user, text, photo, own, mode)
    if hit or plus(t) or (place(t) and not photo):
        users, root = reporters(bot, chat, now)
        if root is not None and root.user_id != user.pk:
            if user.pk not in users:
                users[user.pk] = None
            n = len(users)
            if n >= MASS_MIN:
                info = handler.on_info(msg, group, user, text, photo, root, mode)
                declare(handler, root, {k: v for k, v in users.items() if v is not None} | ({user.pk: info} if info is not None else {}), group, mode)
                return info
            if not hit:  # «+», «bizda ham», filial nomi — o'sha nosozlikka
                return handler.on_info(msg, group, user, text, photo, root, mode)
    return None
