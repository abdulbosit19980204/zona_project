"""Bot jarayoni: har bir yoqilgan bot uchun alohida oqim, Telegram'dan long-polling.

Admin paneldagi o'zgarishlar (yoqish/o'chirish, rejim, token) qayta ishga tushirmasdan ~10 soniyada kuchga kiradi.
Xabar avval bazaga yoziladi, keyin qayta ishlanadi: jarayon qayta ishga tushsa ham savol yo'qolmaydi.
"""
import logging
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from django.conf import settings as dj_settings
from django.db import close_old_connections, transaction
from django.utils import timezone

from zona import conf
from zona.crypto import decrypt

from . import contacts, conversation, engine, ocr, resolution, review, slim, stopwatch, systems, translit, vision
from .levels import REPEAT_COMPLAINT_RX
from .models import (MODE_COLLECT, MODE_LIVE, MODE_OFF, MODE_SHADOW, Bot, Entry, EntryVersion, Group, HistoryJob,
                     Media, Message, Settings, TgUser)
from .telegram import ANSWER_RETRIES, ANSWER_TIMEOUT, Client, TelegramError

log = logging.getLogger("support")
APPROVER_LEVELS = {"L2", "L3", "LEAD", "BIZ"}


SURE_IMAGE = 94  # rasm ishonchi (vision.confidence): shundan yuqori — ekran deyarli aynan bir xil


def media_dir():
    base = os.environ.get("ZONA_SUPPORT_MEDIA") or str(Path(str(dj_settings.DATABASES["default"]["NAME"])).parent / "support-media")
    return Path(base)


def panel_url(path):
    base = (conf.get("FRONTEND_URL") or "").rstrip("/")
    return f"{base}{path}" if base.startswith("http") else ""


# ====================================================================== bitta yangilanishni qayta ishlash
class NullClient:
    """Tarixni o'qishda: hech kimga hech narsa yuborilmaydi."""

    def send(self, *a, **k):
        return None

    def typing(self, *a, **k):
        pass

    def edit_buttons(self, *a, **k):
        pass

    def answer_callback(self, *a, **k):
        pass

    def download(self, *a, **k):
        raise TelegramError("tarix rejimida yuklab bo'lmaydi")


# Bir odamga bir xil javob takrorlanmasin (M8, PM 30.11 16:48: 28628 → 28652 → 28675 — @kiyomov007 ga bir kunda 3 marta
# moderatsiya matni): shu agent shu standartni 24 soatda 1 marta olgan bo'lsa — 2-marta qisqa holat (jonli karta bo'lsa —
# karta), 2 va undan ko'p marta olgan bo'lsa — 3-marta standart takrorlanmaydi, savol mas'ulga uzatiladi
REPEAT_COMPLAINT_HOURS = 24


# Javob kutayotgan agentning takror xabari (M9: 28698 «Ответьте пожалуйста я тут стою до сих пор» — jim qo'shimcha bo'lib
# yopilib qolgan): odamga uzatilgan, hal bo'lmagan savolga shunday xabar — guruhda mas'ulga eslatma (savolga 30 daqiqada bir)
NUDGE_RX = re.compile(
    r"(?i)(ответьте|отвечайте|ответа\s+нет|до\s+сих\s+пор|(?<!\w)жду(?!\w)|ждём|ждем|сколько\s+ждать|когда\s+ответ|"
    r"стою|kutyapman|kutib\s+turibman|kutvoman|javob\s+(bering|yo.?q)|turibman|qachon\s+javob|кутяпман|жавоб\s+беринг)")
NUDGE_EVERY_MIN = 30
FOREIGN = "foreign"  # AN71: boshqa muallifning reply rasmi — on_info → _info_to_question
NUDGE_TEXT = {"uz": "⏰ {who} — agent javob kutyapti: savol {ago} oldin yozilgan ({at}).",
              "ru": "⏰ {who} — агент ждёт ответа: вопрос задан {ago} назад ({at})."}


def _order_delete(text):
    from onec.stock import order_delete
    return order_delete(text)


# AN58 (PM 10.12 13:00): 29995 «Удалит килиш керак Андижон ср2» + nuqta kartasi («Информация UZ-00053842») — rasm o'xshashligi
# bo'yicha aksiya standarti (2372) berildi va Saidabrorga vazifa; Saidabror: «Bu ishlarni supervayzerlar qila oladi». Izohda o'chirish /
# olib tashlash so'ralsa — javob rasm turidan emas (matn bo'yicha), rasm shu javobga o'rgatilmaydi; standart tasdiqlanguncha uzatish, vazifasiz
REMOVE_RX = re.compile(r"(?i)(?<!\w)(?:(?:удал(?:ить|ите|и|ит|ять|яйте|ение|ения)|udalit|убер(?:и|ите)|убрать|delete)(?!\w)|"
                       r"o?['ʻ`’]?chir(?:ib(?!\w)(?!\s+(?:qo|қ[уў]|к[уў])\S*(?:di|ди|gan|ган)(?!\w))|ing(?:lar)?|ish|ilsin|sin|asiz)(?!\w)|"
                       r"[ўу]чир(?:иб(?!\w)(?!\s+(?:қ[уў]|к[уў])\S*(?:ди|ган)(?!\w))|инг(?:лар)?|иш|илсин|син)(?!\w)|"
                       r"(?:olib|chiqarib)\s+tashla|(?:олиб|чиқариб|чикариб)\s+ташла)")


# «учириб хам билмаяпман», «o'chirib bo'lmayapti», «удалить не могу» — o'chira olmaslik (muammo, 30459), so'rov emas
CANT_RX = re.compile(r"(?i)^\W*(?:(?:хам|ҳам|ham)\s+)?(?:(?:бил|bil|б[уў]л|bo.?l|ол|olm|ўл)\w*?(?:ма|ma)|не\s+(?:мог|получ|уда[её]т|выход))")


def outlet_remove(text):
    """Nuqtani (yoki boshqa yozuvni) o'chirish / olib tashlash so'rovi; zakazni o'chirish — AN65 (o'z yo'li)."""
    t = text or ""
    if _order_delete(t):
        return False
    return any(not CANT_RX.match(t[m.end():m.end() + 40]) for m in REMOVE_RX.finditer(t))


MODERATION_WAIT_MIN = 60  # AN72 (a): moderatsiya kartasi «qo'lda tasdiqlansa 1 soatgacha» deydi
NOT_SEEN_RX = re.compile(r"(?i)(к[уў]рин\w*ма|ko.?rin\w*ma|не\s+(видн|вид[иеа]т|появ|отобра)|не\s+вижу|ещ[её]\s+нет|"
                         r"пока\s+нет|hali\s+(yo.?q|chiqma)|хали\s+(й[ўу]қ|йук|чиқма|чикма))")


def ext_wait(root, now=None):
    """AN72 (a): 30432 — tashqi jamoa ishi bo'lgan, vazifa ochmaydigan yozuv (moderatsiyaga yuborildi, mas'ul Pro-target) javobidan keyin
    MODERATION_WAIT_MIN ichida «Хали куринмади» — kutish: kartadagi «ProTarget: Qisman … (1C tomoni)» belgisi bo'lsa ham 1C tomoni
    egasiga vazifa ochilmaydi (3 daqiqada TASK-3910 Saidabrorga ketgan edi). Muddatdan keyin — avvalgidek."""
    e = root.entry if root.entry_id else None
    if e is None or e.creates_task or not e.responsible_id or e.responsible.level != "EXT":
        return False
    at = root.answered_at or root.created_at
    if at is None or (now or timezone.now()) - at >= timezone.timedelta(minutes=MODERATION_WAIT_MIN):
        return False
    # faqat «hali ko'rinmadi» shikoyati (AN36: 28877 «Навоий sr3» — ma'lumot, kartadagi 1C tomoni egasiga vazifa avvalgidek)
    last = (Message.objects.filter(question=root, kind=Message.INFO, user_id=root.user_id).order_by("-created_at")
            .values_list("text", flat=True).first())
    return bool(last and NOT_SEEN_RX.search(last))


def not_solved_task(q, tg=None):
    """AN9 (b): agent «hal bo'lmadi» dedi, vazifa yo'q — handler (ichki xodim) yoki toifa egasiga vazifa; EXT bo'lsa yo'q."""
    try:
        from . import tasks
        if hasattr(q, "task"):
            return None
        member = None
        h = q.handler if q.handler_id else None
        if h is not None and h.is_staff:
            # umumiy akkaunt (@IT_StarGroup) — operatori (AN35 (3), 29017); keyin xodimning o'zi / kontakt jamoasi
            member = (h.contact.operator if h.contact_id and h.contact.operator_id else None) or                 (h.member if h.member_id else (h.contact.member if h.contact_id else None))
        if member is None and engine.ONEC_SIDE_RX.search(q.answer_text or "") and not ext_wait(q):
            member = engine.onec_side_owner()  # kartada 1C tomoni kamchiligi — toifadan oldin (AN16); moderatsiya kutishida — yo'q (AN72 a)
        if member is None and q.category:
            member = engine.category_owner(q.category, group=q.group if q.group_id else None)
        if member is None or getattr(member, "level", "") == "EXT" or getattr(member, "is_team", False) and not member.telegram:
            return None
        return tasks.owner_task(q, member, f"not-solved:{member.name}", tg)
    except Exception:  # noqa: BLE001
        log.exception("not solved task failed")
        return None


REPEAT_SHORT = {"uz": "ℹ️ Bu — yuqoridagi holatning o'zi ({at} dagi javob): {line}\nYana takrorlansa — mas'ulga uzataman.",
                "ru": "ℹ️ Это та же ситуация, что и выше (ответ в {at}): {line}\nЕсли повторится — передам ответственному."}

# AN37 (PM 02.12 17:30): «o'sha holat» faqat shu Toshkent kuni ichida va ≤ 3 soat (28885 kechagi 17:15 javobiga bog'langan edi);
# oldingi javobdan REPEAT_FRESH_MIN daqiqa o'tib yana yozilsa yoki oldingi javob o'zi «o'sha holat» bo'lsa — hal bo'lmagan: mas'ulga
# (28870: kartadan 34 daqiqa keyin yana skrin). Undan tez qayta yuborish (28916, 5 daqiqa) — avvalgidek qisqa holat
REPEAT_SHORT_HOURS = 3
REPEAT_FRESH_MIN = 10


def is_repeat_short(text):
    t = (text or "").lstrip()
    return t.startswith(REPEAT_SHORT["uz"][:30]) or t.startswith(REPEAT_SHORT["ru"][:30])


def repeat_verdict(prev, at):
    """Shu agentning oldingi (eng yangisi birinchi) bot javoblari -> "" (to'liq javob: oldingi kun / 3 soatdan eski), "short" (qisqa
    holat), "human" (hal bo'lmagan — mas'ulga)."""
    from .resolution import TZ
    day0 = timezone.localtime(at, TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    since = max(at - timezone.timedelta(hours=REPEAT_SHORT_HOURS), day0)
    recent = [x for x in prev if x.created_at >= since]
    if not recent:
        return ""
    last = recent[0]
    if is_repeat_short(last.answer_text) or at - last.created_at >= timezone.timedelta(minutes=REPEAT_FRESH_MIN):
        return "human"
    return "short"


CARD_LINE_RX = re.compile(r"(🏪[^\n]+|(?:Ariza|Заявка|Marshrut|Маршрут|ProTarget|Bo'linma|Подразделение): \*\*[^*\n]+\*\*)")


def card_sig(text):
    """Jonli PRBC kartasining mazmuni (nuqta va holatlar; vaqt va izohsiz) — «karta o'zgardimi» solishtiruvi."""
    return tuple(CARD_LINE_RX.findall(text or "")) if "📋" in (text or "") else ()


def repeat_card(q, d):
    """AN18 / M8: shu odam 24 soatda aynan shu kartani olgan (nuqta va holatlar bir xil) — karta takrorlanmaydi: 1-takror qisqa
    holat, 2-takror mas'ulga (28746 → 28748: 4 daqiqada 25 qatorli karta qayta). -> True — o'zgartirildi."""
    sig = card_sig(d.live)
    if not sig or not q.user_id or d.needs_human:
        return False
    line = " · ".join(sig[:3])[:300]  # qisqa holat qatori (shu qator bilan berilgan oldingi qisqa javob ham takror)
    at = q.created_at or timezone.now()
    prev = [x for x in Message.objects.filter(user_id=q.user_id, chat_id=q.chat_id, kind=Message.QUESTION, answered_by__startswith="bot",
                                              created_at__gte=at - timezone.timedelta(hours=REPEAT_COMPLAINT_HOURS), created_at__lt=at)
            .exclude(pk=q.pk).exclude(stage="dup").order_by("-created_at")[:8]
            if card_sig(x.answer_text) == sig or line in (x.answer_text or "")]
    if not prev:
        return False
    when = timezone.localtime(prev[0].created_at).strftime("%H:%M")
    if len(prev) >= 2:
        d.needs_human = True
        d.note = f"takroriy: shu karta 24 soatda {len(prev)} marta berilgan — mas'ulga. {d.note or ''}"[:300]
        return True
    verdict = repeat_verdict(prev, at)
    if not verdict:
        return False  # oldingi kun yoki 3 soatdan eski — to'liq karta (AN37)
    if verdict == "human":
        d.needs_human = True
        d.note = f"takroriy: shu karta {when} da berilgan, agent yana yozdi — hal bo'lmagan, mas'ulga (AN37). {d.note or ''}"[:300]
        return True
    d.text = REPEAT_SHORT["ru" if q.lang == "ru" else "uz"].format(at=when, line=line)
    d.live, d.repeat = "", 1
    d.note = f"takroriy: shu karta #{prev[0].pk} ({when}) da berilgan — qisqa holat. {d.note or ''}"[:300]
    return True


OPEN_TASK_SHORT = {"uz": "ℹ️ Bu muammo {code} vazifasida — {who} ko'rmoqda. Yangi nuqta bo'lsa, kodini (UZ-…) shu yerga yozing.",
                   "ru": "ℹ️ Эта проблема уже в задаче {code} — ей занимается {who}. Если новая точка — напишите её код (UZ-…) сюда."}


# AN67 (d) / AN54 (i), PM 15.12: muallifning shu mavzudagi vazifasi — yopilgan (qayta ochiladi) yoki ochiq (takror)
CLOSED_TASK_SHORT = {"uz": "🔁 {code} qayta ochildi — mas'ul {who}. Yangi xabaringiz vazifaga qo'shildi, hal bo'lgach shu yerga yoziladi.",
                     "ru": "🔁 Задача {code} снова открыта — ответственный {who}. Ваше сообщение добавлено в задачу, когда решится — напишем здесь."}
FOLLOW_CLOSED_HOURS = 48
FOLLOW_OPEN_HOURS = 2


def task_followup(q, d):
    """AN67 (d) / AN54 (i), PM 15.12: muallifning shu guruhdagi vazifasi bor va yangi savol o'sha mavzuda (conversation.topic_match) —
    umumiy ko'rsatma berilmaydi, savol o'sha vazifaga takror (d.mass — tasks._mass_task, yangi vazifa yo'q):
    (d) vazifa 48 soat ichida bajarilgan (30649 → TASK-3924; bot faq 74 bergan edi) — vazifa qayta ochiladi (prbc.control._dup_again:
    «🔁 Yana: …», yangi muddat, rasm), agentga «TASK-… qayta ochildi, mas'ul — @…» (mas'ulga ham eslatma);
    (i) vazifa ochiq, savoli 2 soat ichida (30528 / ST348 → 30570 / ST354 — ikkinchi vazifa TASK-3955 ochilgan edi) — «TASK-… da».
    Jonli karta (PRBC / 1C) javobi o'zgarmaydi — faqat bog'lanadi."""
    if d is None or not q.user_id or not q.chat_id or q.stage == "ask" or getattr(d, "mass", 0):
        return d
    if q.group_id and q.group.is_test:
        return d
    from prbc.models import Task as PrbcTask

    from .conversation import topic_match
    from .models import SupportTask
    at = q.created_at or timezone.now()
    rows = (SupportTask.objects.filter(message__user_id=q.user_id, message__chat_id=q.chat_id,
                                       created_at__gte=at - timezone.timedelta(hours=FOLLOW_CLOSED_HOURS), created_at__lt=at)
            .exclude(message_id=q.pk).exclude(status__in=[SupportTask.FAILED, SupportTask.SKIPPED])
            .select_related("message").order_by("-created_at")[:5])
    for st in rows:
        t = PrbcTask.objects.filter(support_task=st).first()
        if t is None or st.message is None:
            continue
        if t.status_category in ("new", "in_progress", "review"):
            if st.message.created_at < at - timezone.timedelta(hours=FOLLOW_OPEN_HOURS):
                continue
            closed = False
        elif t.status_category == "done" and t.completed_at and t.completed_at >= at - timezone.timedelta(hours=FOLLOW_CLOSED_HOURS):
            closed = True
        else:
            continue
        if not topic_match(q, st.message):  # toifa oilasi: 30601 to'lov (TASK-3961 ochiq) → 30701 zakaz — bitta holat
            continue
        from zona.models import Member
        tg = (st.assignee or "").lstrip("@")
        m = Member.objects.filter(telegram__iexact=tg).first() if tg else None
        # vazifa ijrochisi — yangi savolga mos kelgan yozuv mas'uli emas (16.12: 30727 TASK-3931 «mas'ul Pro-target (@ganiyevxusniddin)»)
        name = ((m.name if m else "") or t.assignee
                or (d.entry.responsible.name if d.entry is not None and d.entry.responsible_id else "") or tg or "mas'ul")
        who = f"{name} (@{tg})" if closed and tg and tg.lower() not in name.lower() else name  # qayta ochildi — ijrochiga eslatma
        code = t.code or "PRBC"
        d.mass = st.pk  # savol o'sha vazifaga takror (maybe_create → _mass_task), yangi vazifa ochilmaydi
        d.followup = code
        if not d.live:
            lang = "ru" if q.lang == "ru" else "uz"
            d.text = (CLOSED_TASK_SHORT if closed else OPEN_TASK_SHORT)[lang].format(code=code, who=who)
            d.needs_human, d.repeat = False, 1
            if d.entry is None:
                d.stage = "prbc"  # PRBC vazifasi holati — taxmin emas (engine.allowed)
        d.note = ((f"qayta murojaat (AN67 d): {code} bajarilgan — takror, vazifa qayta ochiladi. " if closed else
                   f"ochiq vazifa (AN54 i): {code} — takror, yangi vazifa yo'q. ") + (d.note or ""))[:300]
        return d
    return d


MASS_SHORT = {"uz": "ℹ️ Bu ommaviy holat — shu muammo bo'yicha {n} ta savol. {who} tekshirmoqda, vazifa {code}. Hal bo'lgach shu yerga yoziladi.",
              "ru": "ℹ️ Это массовый случай — по этой проблеме уже {n} вопроса(ов). Проверяет {who}, задача {code}. Когда решится — напишем здесь."}


# AN76 (b), PM 15.12: ommaviy holat e'loni (panel → Javob berish → Ommaviy holat e'lonlari)
NOTICE_MIN_LEN = 300
NOTICE_START_RX = re.compile(r"^\W*(уважаем\w*|hurmatli|внимание|diqqat|e'lon|эълон|объявлени\w*)", re.IGNORECASE)
NOTICE_STOP = {"уважаемые", "торговые", "представители", "пожалуйста", "hurmatli", "внимание", "которые", "которых", "сейчас", "просим",
               "обращаться", "вопросам", "работы", "результате", "проведённой", "проведенной"}
NOTICE_OFFER = ("📣 Xodim e'loni — {who}, {group}:\n«{text}»\n\nOmmaviy holat qilib qo'yilsinmi? Tugma panelda o'chiq qoralama ochadi: "
                "kalit so'zlar va guruhlarni tekshirib, yoqing (matn mas'ul tasdig'idan keyin).")


def notice_candidate(text):
    """Xodimning uzun e'loni («Уважаемые торговые представители! В результате…», ≥ 300 belgi) — ommaviy holat taklifi."""
    t = (text or "").strip()
    return len(t) >= NOTICE_MIN_LEN and bool(NOTICE_START_RX.match(t))


def notice_words(text, limit=6):
    """E'lon matnidan kalit so'z taklifi (qoralama uchun; admin tekshiradi): uzun, takrorlanmaydigan so'zlar."""
    out = []
    for w in re.findall(r"[^\W\d_]{7,}", (text or "").lower()):
        if w not in NOTICE_STOP and w not in out:
            out.append(w)
        if len(out) >= limit:
            break
    return out


def notice_for(q, now=None):
    """AN76 (b): faol e'lon (muddat ichida, guruh mos) va savol matni / skrinshotida kalit so'zlardan biri — MassNotice yoki None."""
    from .models import MassNotice
    now = now or timezone.now()
    rows = list(MassNotice.objects.filter(active=True, starts_at__lte=now, ends_at__gt=now).prefetch_related("groups")[:20])
    if not rows:
        return None
    t = engine.fold(f"{q.text or ''}\n{q.ocr_text or ''}")
    for n in rows:
        gids = {g.pk for g in n.groups.all()}
        if gids and q.group_id not in gids:
            continue
        if any((k or "").strip() and engine.fold(k.strip()) in t for k in (n.keywords or [])):
            return n
    return None


# AN76 (a), PM 15.12: bitta aksiya bo'yicha xodim javob bergan — keyingi savollarga o'sha javob (yangi vazifa yo'q)
PROMO_ANSWER = {"uz": "ℹ️ Bu aksiya ({promo}) bo'yicha {who} {hm} da javob berdi: «{ans}». Savolingiz {code} ga qo'shildi.",
                "ru": "ℹ️ По этой акции ({promo}) {who} ответил(а) в {hm}: «{ans}». Ваш вопрос добавлен к {code}."}
PROMO_MASS_MAX = 150  # oynadagi savollar (guruh bo'yicha) — kalit shu qadarida solishtiriladi
_NOT_ANSWER_RX = re.compile(r"^(rahmat|raxmat|спасибо|благодарю|spasibo|ok|ок|хорошо|xop|xo'p|ha|да|yes|\W*)$", re.IGNORECASE)


def meaningful_answer(text):
    """Xodimning mazmunli javobi: kamida 5 harf, faqat @chaqiruv / «???» / «rahmat» emas, savol bilan tugamaydi («Kodini yozing?» emas)."""
    t = re.sub(r"@\w+", "", text or "").strip()
    if len(re.sub(r"[\W\d_]", "", t)) < 5 or _NOT_ANSWER_RX.match(t) or t.endswith("?"):
        return False
    return True


def staff_who(m):
    """Javob bergan xodimning nomi: jamoa kontakti / a'zo / Telegram nomi."""
    u = m.user if m.user_id else None
    if u is not None:
        for name in ((u.contact.name if u.contact_id else ""), (u.member.name if u.member_id else ""), u.real_name, u.name):
            if (name or "").strip():
                return name.strip()
    return (m.answered_by or "").strip() or "xodim"


def promo_mass(q, d, settings):
    """AN76 (a), PM 15.12: MDLZ «200+43» Alpen Gold — 30533 (12:14) ga Saidabror 12:18 da «Limit tugagan» deb javob berdi (TASK-3948 bajarildi),
    keyin yana 5 savol (30562, 30568 + 30594, 30669, 30681), har biri alohida vazifa yoki ko'rsatma oldi. Kalit — guruh + aksiya
    (promo.promo_key: «200+43» / «14,95%» + brend, matn birinchi, keyin skrinshot), standart id emas.
    Shu guruhda settings.mass_answer_hours ichida shu aksiya bo'yicha savolga xodim mazmunli javob bergan bo'lsa — bot o'sha javobni beradi,
    savol birinchi vazifaga takror (d.mass, yangi vazifa yo'q; bajarilgan vazifa qayta ochilmaydi — prbc.control._dup_again, faqat
    «hal bo'lmadi» bosilsa). Javob hali yo'q, lekin shu aksiya bo'yicha ≥ settings.mass_count savol va birinchisining vazifasi ochiq —
    «ommaviy holat, mas'ul tekshirmoqda» (MASS_SHORT). Qaytaradi: yangi Decision yoki None (odatdagi yo'l)."""
    hours = getattr(settings, "mass_answer_hours", 0) or 0
    if hours <= 0 or not q.chat_id or q.stage == "ask" or q.kind != Message.QUESTION or getattr(d, "mass", 0):
        return None
    if q.group_id and q.group.is_test:
        return None
    from . import promo, systems
    key = promo.promo_key(q.text or "", q.ocr_text or "")
    if key is None:
        return None
    title = d.entry.title if d is not None and d.entry is not None else ""
    if systems.detect(q.text or "", q.ocr_text or "", title)["category"] != "promo" and not promo.PLUS_RX.search(engine.fold(q.text or "")):
        return None  # «Вот же ответ 200+43» — «N+M» naqshining o'zi aksiya
    from prbc.models import Task as PrbcTask

    from .models import SupportTask
    at = q.created_at or timezone.now()
    rows = list(Message.objects.filter(chat_id=q.chat_id, kind=Message.QUESTION, created_at__gte=at - timezone.timedelta(hours=hours),
                                       created_at__lt=at).exclude(pk=q.pk).exclude(status=Message.IGNORED)
                .only("pk", "text", "ocr_text", "created_at").order_by("-created_at")[:PROMO_MASS_MAX])
    same = [m.pk for m in rows if promo.same_promo(key, promo.promo_key(m.text or "", m.ocr_text or ""))]
    if not same:
        return None
    st = (SupportTask.objects.filter(message_id__in=same).exclude(status__in=[SupportTask.FAILED, SupportTask.SKIPPED])
          .order_by("created_at").first())
    t = PrbcTask.objects.filter(support_task=st).first() if st is not None else None
    code = (t.code if t is not None and t.code else "") or "PRBC"
    lang = "ru" if q.lang == "ru" else "uz"
    label = " · ".join(x for x in key if x)
    ans = next((r for r in Message.objects.filter(question_id__in=same, kind=Message.STAFF).select_related("user", "user__contact",
                                                                                                        "user__member")
                .order_by("created_at")[:20] if meaningful_answer(r.text)), None)
    entry = d.entry if d is not None and d.entry is not None and d.entry.answer_mode != "off" else None
    resp = list(d.responsible) if d is not None else []
    if ans is not None:
        local = timezone.localtime(ans.created_at)
        hm = local.strftime("%H:%M") if local.date() == timezone.localtime(at).date() else local.strftime("%d.%m %H:%M")
        line = re.sub(r"\s+", " ", re.sub(r"@\w+", "", ans.text or "")).strip()[:200]
        text = PROMO_ANSWER[lang].format(promo=label, who=staff_who(ans), hm=hm, ans=line,
                                         code=code if st is not None else ("задаче" if lang == "ru" else "vazifa"))
        if st is None:  # vazifa ochilmagan (xodim guruhda javob bergan) — qo'shiladigan vazifa yo'q
            text = text.rsplit(". ", 1)[0] + "."
        nd = engine.Decision("prbc", entry, 100, text, False, resp, note=(f"ommaviy holat (AN76 a): aksiya {label} — xodim javobi #{ans.pk} "
                                                                          f"({hm}), {len(same)} ta oldingi savol; {code} ga takror")[:300])
        nd.mass_ans = ans.pk
        nd.no_task = True
    else:
        need = settings.mass_count or 0
        if need < 2 or len(same) + 1 < need or st is None:
            return None
        if t is not None and t.status_category not in ("new", "in_progress", "review", ""):
            return None  # vazifa yopilgan, javob guruhda yo'q — odatdagi yo'l
        owner = d.entry.responsible if d is not None and d.entry is not None and d.entry.responsible_id else None
        who = (owner.name if owner is not None else "") or (t.assignee if t is not None else "") or st.assignee or "mas'ul"
        nd = engine.Decision("prbc", entry, 100, MASS_SHORT[lang].format(n=len(same) + 1, who=who, code=code), False, resp,
                             note=f"ommaviy holat (AN76 a): aksiya {label} — {len(same) + 1} ta savol, javob hali yo'q; {code} ga takror"[:300])
    if st is not None:
        nd.mass = st.pk  # savol birinchi vazifaga takror (tasks._mass_task), yangi vazifa ochilmaydi
    nd.repeat = 1
    return nd


def mass_incident(q, d, settings):
    """AN57 (PM 09.12): 2371 «не найдены активные маршруты доставки» — 09.12 da bir guruhda 7 savol, 3 vazifa, bot bir xil ko'rsatmani
    takrorladi (Said: «почти у всех ТТ?» — «Да»). Bitta guruhda bitta standart (creates_task) bo'yicha settings.mass_window daqiqada
    ≥ settings.mass_count savol va birinchisining vazifasi ochiq — ko'rsatma qayta yozilmaydi: qisqa «ommaviy holat, <mas'ul> tekshirmoqda,
    vazifa TASK-…»; yangi vazifa yo'q (o'sha vazifaga takror, d.mass); chegaraga yetgan birinchi marta mas'ul @ bilan chaqiriladi."""
    if (d is None or d.entry is None or d.needs_human or d.live or not d.entry.creates_task or not q.chat_id or q.stage == "ask"
            or getattr(d, "mass", 0)):
        return d
    need, win = settings.mass_count or 0, settings.mass_window or 0
    if need < 2 or win <= 0:
        return d
    from prbc.models import Task as PrbcTask

    from .models import SupportTask
    at = q.created_at or timezone.now()
    prev = list(Message.objects.filter(chat_id=q.chat_id, kind=Message.QUESTION, entry_id=d.entry.pk,
                                       created_at__gte=at - timezone.timedelta(minutes=win), created_at__lt=at)
                .exclude(pk=q.pk).exclude(status=Message.IGNORED).values_list("pk", flat=True)[:50])
    n = len(prev) + 1
    if n < need:
        return d
    st = (SupportTask.objects.filter(message_id__in=prev).exclude(status__in=[SupportTask.FAILED, SupportTask.SKIPPED])
          .order_by("created_at").first())
    if st is None:
        return d
    t = PrbcTask.objects.filter(support_task=st).first()
    if t is not None and t.status_category not in ("new", "in_progress", "review", ""):
        return d  # PRBC'da yopilgan — odatdagi yo'l
    resp = d.entry.responsible if d.entry.responsible_id else None
    who = resp.name if resp is not None else ((t.assignee if t is not None else "") or st.assignee or "mas'ul")
    if n == need and resp is not None and resp.telegram:
        who = f"{who} (@{resp.telegram.lstrip('@')})"  # chegaraga yetgan birinchi marta — mas'ulga bitta chaqiruv
    code = t.code if t is not None and t.code else "PRBC"
    d.text = MASS_SHORT["ru" if q.lang == "ru" else "uz"].format(n=n, who=who, code=code)
    d.repeat, d.mass = 1, st.pk
    d.note = (f"ommaviy holat (AN57): guruhda {n} ta savol {win} daqiqada — vazifa {code} ga takror. " + (d.note or ""))[:300]
    return d


def open_task_repeat(q, d):
    """AN57 (a): 30006 … 30041 — bitta agent (E-Navoi SR1) 24 soatda 2371 bo'yicha 5 marta yozdi, bot ko'rsatmani yana 2 marta to'liq yozdi.
    Shu agent + shu standart bo'yicha ochiq vazifa (asosiy savol + takrorlar ≥ 2) bo'lsa — uchinchisidan boshlab ko'rsatma qayta yozilmaydi:
    qisqa «Bu muammo TASK-… da, <mas'ul> ko'rmoqda»; savol o'sha vazifaga takror (tasks._same_topic). Boshqa nuqta kodi — avvalgidek."""
    if (d is None or d.entry is None or d.needs_human or d.live or not q.user_id or q.stage == "ask" or not d.entry.creates_task
            or getattr(d, "mass", 0)):
        return d
    from prbc.models import Task as PrbcTask

    from .models import SupportTask
    from .tasks import _keys_of
    at = q.created_at or timezone.now()
    st = (SupportTask.objects.filter(message__user_id=q.user_id, message__chat_id=q.chat_id, entry_id=d.entry.pk,
                                     created_at__gte=at - timezone.timedelta(hours=REPEAT_COMPLAINT_HOURS))
          .exclude(status__in=[SupportTask.FAILED, SupportTask.SKIPPED]).select_related("message").order_by("-created_at").first())
    if st is None or 1 + len(st.duplicates or []) < 2:
        return d
    mine, theirs = _keys_of(q), _keys_of(st.message)
    if mine and theirs and not mine & theirs:
        return d  # boshqa nuqta — alohida holat
    t = PrbcTask.objects.filter(support_task=st).first()
    if t is not None and t.status_category not in ("new", "in_progress", "review", ""):
        return d  # PRBC'da yopilgan — odatdagi yo'l (qayta ochish / yangi vazifa)
    who = (d.entry.responsible.name if d.entry.responsible_id else "") or (t.assignee if t is not None else "") or st.assignee or "mas'ul"
    code = t.code if t is not None and t.code else "PRBC"
    d.text = OPEN_TASK_SHORT["ru" if q.lang == "ru" else "uz"].format(code=code, who=who)
    d.repeat = 1
    d.note = (f"takroriy (AN57): shu standart bo'yicha ochiq vazifa {code} — qisqa javob, savol takror. " + (d.note or ""))[:300]
    return d


def repeat_complaint(q, d):
    """M8: shu agentga shu standart 24 soatda necha marta berilgan: 1 — qisqa holat (jonli karta bo'lsa — o'zgarmaydi,
    karta yangi ma'lumot), ≥ 2 — mas'ulga (needs_human). Asl javob bilan bir xil matn uchinchi marta yuborilmaydi."""
    if d is not None and (getattr(d, "followup", "") or getattr(d, "mass_ans", 0)):
        return d  # AN67 (d) / AN54 (i) / AN76 (a): vazifaga bog'landi yoki xodim javobi berildi — qisqa javob o'zgarmaydi
    if d is not None and q.stage != "ask" and d.live and repeat_card(q, d):
        return d
    if d is None or d.needs_human or d.entry is None or not q.user_id or q.stage == "ask":
        return d
    at = q.created_at or timezone.now()
    prev = list(Message.objects.filter(user_id=q.user_id, chat_id=q.chat_id, kind=Message.QUESTION, entry_id=d.entry.pk,
                                       status=Message.ANSWERED, answered_by="bot",
                                       created_at__gte=at - timezone.timedelta(hours=REPEAT_COMPLAINT_HOURS), created_at__lt=at)
                .exclude(pk=q.pk).exclude(stage="dup").order_by("-created_at")[:5])
    if not prev:
        return d
    from .tasks import outlet_sig, same_outlet
    complaint = bool(REPEAT_COMPLAINT_RX.search(q.text or ""))
    mine = outlet_sig(q, d.entry)
    if not complaint and mine:
        # PM 20:02: kuniga 3 nuqta qo'shgan agent — har biri o'z nuqtasi; boshqa nuqta (OCR nomi / UZ-kod) bo'lsa takror emas
        prev = [x for x in prev if not outlet_sig(x, d.entry) or same_outlet(outlet_sig(x, d.entry), mine)]
        if not prev:
            return d
    last = prev[0]
    when = timezone.localtime(last.created_at).strftime("%H:%M")
    if len(prev) >= 2:
        d.needs_human = True
        d.note = (f"takroriy: shu standart 24 soatda {len(prev)} marta berilgan (oxirgisi #{last.pk}, {when}) — mas'ulga. "
                  + (d.note or ""))[:300]
        return d
    verdict = repeat_verdict(prev, at)
    if not verdict:
        return d  # oldingi kun yoki 3 soatdan eski — to'liq javob (AN37, 28885)
    if verdict == "human":
        d.needs_human = True
        d.note = (f"takroriy: shu standart #{last.pk} ({when}) da berilgan, agent yana yozdi — hal bo'lmagan, mas'ulga (AN37). "
                  + (d.note or ""))[:300]
        return d
    if d.live:
        return d  # jonli karta — yangi ma'lumot, o'zi qisqa holat
    lines = [x.strip() for x in (d.text or "").split("\n") if x.strip()]
    line = (lines[0] if lines else d.entry.title or "")[:200]
    d.text = REPEAT_SHORT["ru" if q.lang == "ru" else "uz"].format(at=when, line=line)
    d.repeat = 1  # engine.vary qayta to'liq variantga almashtirmasin
    d.note = (f"takroriy: shu standart #{last.pk} ({when}) da berilgan — qisqa holat. " + (d.note or ""))[:300]
    return d


class Handler:
    def __init__(self, bot: Bot, client: Client, history=False, executor=None):
        self.bot = bot
        self.tg = client
        self.executor = executor     # savollarni parallel qayta ishlash (OCR/qidiruv boshqa xabarlarni to'xtatmasin)
        self.history = history       # guruh tarixi: faqat yig'ish va o'rganish, hech narsa yuborilmaydi
        self.photo_bytes = {}        # tarixda oldindan yuklangan rasmlar: message_id -> bytes
        self.settings = Settings.load()

    @staticmethod
    def when(msg):
        return msg.get("_date") or timezone.now()

    def _stamp(self, obj, msg):
        """Aniq vaqt: xabar Telegram'da yuborilgan payt (bot uni qachon qayta ishlaganidan qat'i nazar).
        Javob tezligi shu paytdan hisoblanadi — tarmoq yoki navbat kechikishi ham hisobga kiradi."""
        sent = msg.get("date")
        if self.history or not sent:
            return
        import datetime as _dt
        at = _dt.datetime.fromtimestamp(int(sent), tz=_dt.timezone.utc)
        lag = (obj.created_at - at).total_seconds() if obj.created_at else 0
        if 0 < lag < 2 * 86400:
            Message.objects.filter(pk=obj.pk).update(created_at=at)
            obj.created_at = at

    # ---------------------------------------------------------------- kirish nuqtasi
    def handle(self, upd):
        if "my_chat_member" in upd:
            return self.on_membership(upd["my_chat_member"])
        if "callback_query" in upd:
            return self.on_callback(upd["callback_query"])
        if "message_reaction" in upd:
            return self.on_reaction(upd["message_reaction"])
        if "chat_member" in upd:  # guruhga kimdir qo'shildi / chiqdi — u kim ekanini oldindan bilib olamiz
            return self.on_member(upd["chat_member"])
        msg = upd.get("message")
        if not msg:
            return None
        chat = msg.get("chat") or {}
        sender = msg.get("from") or {}
        if sender.get("is_bot"):
            if chat.get("type") in ("group", "supergroup"):
                from . import tasks
                tasks.capture_reply(msg)
            return None
        if chat.get("type") == "private":
            return self.on_private(msg)
        if chat.get("type") in ("group", "supergroup"):
            from .secrets_mask import mask_message
            return self.on_group(mask_message(msg))  # parol bazaga, o'rganishga va AI'ga tushmaydi (O5)
        return None

    def on_member(self, data):
        """Guruh a'zosi o'zgardi (qo'shildi, chiqdi, admin bo'ldi): foydalanuvchi bazaga yoziladi va Telegram ID bo'yicha
        xodim kartasiga bog'lanadi — u birinchi savolini yozganda allaqachon tanilgan bo'ladi."""
        u = ((data.get("new_chat_member") or {}).get("user")) or {}
        if not u.get("id") or u.get("is_bot"):
            return None
        return engine.identify(u["id"], u.get("username", ""), _full_name(u))

    # ---------------------------------------------------------------- guruhga qo'shilish
    def on_membership(self, data):
        chat = data.get("chat") or {}
        if chat.get("type") not in ("group", "supergroup"):
            return None
        status = (data.get("new_chat_member") or {}).get("status", "")
        group, _ = Group.objects.get_or_create(bot=self.bot, chat_id=chat["id"], defaults={"title": chat.get("title", "")})
        group.title = chat.get("title", group.title)
        group.is_active = status in ("member", "administrator")
        group.is_admin = status == "administrator"
        group.save()
        if self.bot.admin_chat_id:
            state = "qo'shildi" if group.is_active else "chiqarildi"
            self._safe_send(self.bot.admin_chat_id, f"ℹ️ Bot guruhga {state}: <b>{engine.html.escape(group.title)}</b>"
                                                    f"\nRejim: {group.get_mode_display()} (panelda o'zgartiriladi)")
        return group

    # ---------------------------------------------------------------- xodim reaksiyasi
    def on_reaction(self, data):
        """Xodim savolga (yoki uning zanjiridagi xabarga) istalgan emoji qo'ydi — savolni qabul qildi (qisman javob):
        odatdagidek keyin savol egasidan "hal bo'ldimi?" so'raladi. Reaksiya olib tashlansa — e'tiborsiz.
        Telegram reaksiyalarni faqat bot guruhda admin bo'lsa yuboradi."""
        if self.history or not self.settings.react_accept:
            return None
        chat = data.get("chat") or {}
        sender = data.get("user") or {}
        if chat.get("type") not in ("group", "supergroup") or not sender or sender.get("is_bot") or not data.get("new_reaction"):
            return None
        user = engine.identify(sender["id"], sender.get("username", ""), _full_name(sender))
        if not user.is_staff:
            return None
        q = resolution.target_of(self.bot, chat["id"], data.get("message_id"))
        if q is None or q.kind != Message.QUESTION or q.user_id == user.id or q.source != "live":
            return None
        return resolution.accept(q, user, react=True)

    # ---------------------------------------------------------------- shaxsiy chat
    def on_private(self, msg):
        sender = msg["from"]
        user = engine.identify(sender["id"], sender.get("username", ""), _full_name(sender))
        text = (msg.get("text") or "").strip()
        if msg.get("contact") or text.startswith("/start"):
            r = self.on_bind_private(msg, user, text)  # «raqam boshqa PRBC akkauntiga bog'langan» — raqamni tasdiqlash
            if r is not None or msg.get("contact"):
                return r
        if text.startswith("/id"):
            return self._safe_send(msg["chat"]["id"], f"Chat ID: <code>{msg['chat']['id']}</code>")
        if text.startswith("/kontakt") or text.startswith("/contact") or (
                text and not text.startswith("/") and self.settings.contact_lookup):
            return self.on_contact_lookup(msg, user, text.split(" ", 1)[1] if text.startswith("/") and " " in text else
                                          ("" if text.startswith("/") else text))
        if text.startswith("/start") or text.startswith("/admin"):
            if user.is_staff and user.staff_level() == "LEAD" and not self.bot.admin_chat_id:
                Bot.objects.filter(pk=self.bot.pk).update(admin_chat_id=msg["chat"]["id"])
                self.bot.admin_chat_id = msg["chat"]["id"]
                return self._safe_send(msg["chat"]["id"], "✅ Bu chat admin chat sifatida belgilandi: soya rejimidagi "
                                                          "javoblar va tasdiqlash so'rovlari shu yerga keladi.")
            hello = self.bot.welcome or ("Assalomu alaykum! Men support botman: guruhdagi savollarga javob beraman. "
                                         "Savolingizni guruhda yozing (rasm bilan ham bo'ladi).")
            return self._safe_send(msg["chat"]["id"], engine.html.escape(hello))
        return None

    # ---------------------------------------------------------------- kontakt qidiruvi
    LOOKUP_ROLES = {"ROP", "RSM", "ASM", "KAM", "SVR"}

    def can_lookup(self, user, chat_id):
        """Telefon raqamlari: bizning xodimlar, admin chat va rahbar darajasidagi dala xodimlari (agentlarga emas)."""
        if chat_id == self.bot.admin_chat_id or user.is_staff:
            return True
        return bool(user.staff_person_id and user.staff_person.role in self.LOOKUP_ROLES)

    def on_contact_lookup(self, msg, user, query):
        chat_id = msg["chat"]["id"]
        esc = engine.html.escape
        if not self.settings.contact_lookup:
            return None
        if not self.can_lookup(user, chat_id):
            return self._safe_send(chat_id, "🔒 Kontakt ma'lumotlari faqat xodimlar va rahbarlar uchun.")
        try:
            self.tg.typing(chat_id)
        except Exception:  # noqa: BLE001
            pass
        results, q, how = contacts.smart_search(query, deadline=15.0)
        if q.empty and how != "ai":
            return self._safe_send(chat_id, "🔎 <b>Kontakt qidiruvi</b>\nBrend, lavozim, hudud yoki ism yozing. Masalan:\n"
                                            "• <i>L'Oréal ROP</i>\n• <i>Jizzax supervayzeri</i>\n• <i>Heinz SVR Toshkent</i>\n"
                                            "• <i>Saidabror telefoni</i>")
        if not results:
            return self._safe_send(chat_id, f"Topilmadi: <i>{esc(contacts.describe(q))}</i>\n"
                                            "Brend nomi (BIC, Heinz, JJ, L'Oréal), lavozim (ROP, RSM, SVR, agent) yoki hududni tekshiring.")
        if how in ("yaqin", "ai"):
            note = "🤖 AI so'rovni shunday tushundi" if how == "ai" else "🔎 Aniq moslik yo'q — eng yaqin natijalar"
            self._safe_send(chat_id, f"{note}: <i>{esc(contacts.describe(q))}</i>")
        if len(results) > 6:
            lines = [f"🔎 <b>{len(results)} ta topildi</b> ({esc(contacts.describe(q))}). Aniqroq yozing — masalan, hudud yoki ism qo'shing:"]
            for r in results[:15]:
                lines.append(f"• {esc(r['name'])} — {esc(r['role'])} · {esc(r['brand'])}"
                             + (f" · {esc(r['place'] or r['unit'])}" if (r['place'] or r['unit']) else "")
                             + (f" · <code>{esc(r['phone'])}</code>" if r["phone"] else ""))
            return self._safe_send(chat_id, "\n".join(lines))
        for r in results:
            self._safe_send(chat_id, contacts.card_html(r))
            phone = "".join(ch for ch in (r["phone"] or "") if ch.isdigit() or ch == "+")
            if len(phone) >= 9:
                parts = r["name"].split()
                try:
                    self.tg.send_contact(chat_id, phone, parts[0] if parts else r["name"], " ".join(parts[1:3]),
                                         contacts.vcard(r))
                except TelegramError as e:
                    log.warning("send_contact failed: %s", e)
        return results

    # ---------------------------------------------------------------- guruh xabari
    def on_group(self, msg):
        g = Group.objects.filter(bot=self.bot, chat_id=msg["chat"]["id"]).only("id", "profile").first()
        with engine.group_profile(g):  # toifa mas'uli, yozuvlar va EXT qoidasi — guruh profili bo'yicha (O1)
            return self._on_group(msg)

    def _on_group(self, msg):
        chat, sender = msg["chat"], msg["from"]
        group, created = Group.objects.get_or_create(bot=self.bot, chat_id=chat["id"],
                                                     defaults={"title": chat.get("title", "")})
        if created or group.title != chat.get("title", group.title):
            group.title = chat.get("title", group.title)
        if chat.get("username") and group.username != chat["username"]:
            group.username = chat["username"]
        if not self.history:
            group.last_message_at = timezone.now()
        group.save()
        mode = MODE_COLLECT if self.history else group.effective_mode()
        user = engine.identify(sender["id"], sender.get("username", ""), _full_name(sender))
        if not self.history:  # faollik hisobi (har bir guruh xabari) — xodimlar ishini tahlil qilish uchun
            from django.db.models import F as _F
            TgUser.objects.filter(pk=user.pk).update(msg_count=_F("msg_count") + 1, last_msg_at=timezone.now())
            try:  # kunlik faollik: xodimlar ish grafigi va statistikasi
                from . import activity
                activity.record(user, group, timezone.now())
            except Exception:  # noqa: BLE001 — hisob xatosi xabarni qayta ishlashni to'xtatmasin
                log.exception("activity record failed")
        text = (msg.get("text") or msg.get("caption") or "").strip()
        loc = "" if text else conversation.location_text(msg)  # lokatsiya — suhbatning bir qismi (matn sifatida)
        text = text or loc
        media = _media_of(msg) or (("history", "photo", "", "image/jpeg") if msg["message_id"] in self.photo_bytes else None)
        photo = media[0] if media else None
        self.media_meta = media
        reply_to = (msg.get("reply_to_message") or {}).get("message_id")
        if group.redirect_to_id and not self.history and not user.is_staff and not sender.get("is_bot") and (text or photo):
            # eski guruh: savollarga javob berilmaydi — yozgan odamga yangi guruh havolasi (uning tilida)
            return self.on_redirect(msg, group, user, text)
        if mode == MODE_OFF:
            return None
        if mode == MODE_LIVE and not self.history and self.settings.thanks_reaction and resolution.ack_word(text):
            # "tayyor / готово / ✅ / rahmat" — kimdan bo'lmasin (xodim yoki agent) 👍: ko'rildi, qabul qilindi
            self._bg("_react_once", chat["id"], msg["message_id"])
        if text.startswith("/kontakt") or text.startswith("/contact"):
            # telefon raqamlari guruhga chiqarilmaydi
            uname = self.bot.username or "bot"
            return self._safe_send(chat["id"], engine.html.escape(f"Kontakt qidiruvi faqat shaxsiy chatda: @{uname} ga yozing."),
                                   reply_to=msg["message_id"])
        if text.startswith("/"):
            # boshqa botlarga buyruq (/vazifa — PRBC vazifasi, /start@... va h.k.): savol ham, suhbat davomi ham,
            # xodim javobi ham emas — bot javob bermaydi va o'rganmaydi
            return None
        if user.is_staff:
            return self.on_staff(msg, group, user, text, reply_to)

        # savol egasining "rahmat / готово / ishladi" yoki "ishlamadi" xabari — savol holati (hal bo'ldi / bo'lmadi)
        if text and not photo and not self.history:
            fb = resolution.feedback_kind(text)
            if fb:
                q = resolution.target(self.bot, chat["id"], user, reply_to, fb)
                if q is None and reply_to:  # botning saqlanmagan xabariga («Bajarildi — TASK-…») «Хал бумади бу» (8055, O2)
                    own = self._bot_message_question(chat["id"], reply_to)
                    q = own if own is not None and own.user_id == user.pk else None
                if q is not None:
                    return self.on_feedback(msg, group, user, text, q, fb, mode)
                if fb == resolution.YES:
                    # AN2 (a): «Спасибо. Следующим заказом проверим» — ochiq savol yo'q (oxirgisi allaqachon hal bo'lgan):
                    # yangi savol ham, vazifa ham emas — oxirgi sutkadagi savoliga qo'shiladi, AI'siz (👍 yuqorida)
                    last = (Message.objects.filter(bot=self.bot, chat_id=chat["id"], user=user, kind=Message.QUESTION,
                                                   created_at__gte=timezone.now() - timezone.timedelta(hours=24))
                            .exclude(stage="dup").order_by("-created_at").first())
                    if last is not None:
                        info, _c = Message.objects.get_or_create(
                            bot=self.bot, chat_id=chat["id"], message_id=msg["message_id"],
                            defaults={"group": group, "user": user, "text": text[:4000], "kind": Message.INFO,
                                      "question": last, "status": Message.CLOSED, "reply_to_id": reply_to,
                                      "source": "history" if self.history else "live"})
                        return info

        # savol egasining qo'shimcha ma'lumoti: xodimning aniqlashtiruvchi savoliga yoki botning so'roviga javob
        reply_other = False
        fresh = False  # AN1: yopilgan / eski savolga reply qilingan YANGI muammo — yangi savol sifatida
        orig = None  # yangi savol bo'lmay qolsa (savol emas) — xabar yo'qolmasin: shu savolga qo'shimcha (PM 16:45)
        if reply_to:
            parent = Message.objects.filter(bot=self.bot, chat_id=chat["id"], message_id=reply_to).first()
            reask = self._reask_root(chat["id"], user, parent, reply_to, text, photo, mode)
            if reask is not None:
                # 16.12: «До сих пор не решили проблему», «Кто то может это решить? Этот вопрос весит с утра», «Shu savol javobsiz
                # qoldi, hal qiberila» — savol zanjiriga reply; yangi savol («savolingiz aniq emas») va yangi vazifa emas
                return self._continue_case(msg, group, user, text, photo, reask, mode)
            q = None
            if parent and parent.kind == Message.CLARIFY and parent.question_id and parent.question.user_id != user.pk:
                from . import levels
                if (text and levels.THANKS_RX.search(text) and not photo
                        and not (levels.PROBLEM_RX.search(text) or levels.asks(text))):
                    # 28472: boshqa agentning minnatdorchiligi («…вышло правильно, Спасибо большое») — savol emas, qo'shimcha
                    return self.on_info(msg, group, user, text, photo, parent.question, mode)
                reply_other = True  # boshqa agentning savoliga xodim aniqlashtirishi — bu odamning o'z savoli (28467)
            elif parent and parent.kind in (Message.CLARIFY, Message.INFO) and parent.question_id:
                if photo and parent.question.user_id != user.pk:
                    # AN71 (a): boshqa odamning savoliga (uning qo'shimchasiga) reply qilingan rasm — alohida savol (AN17 a yo'li)
                    return self.on_info(msg, group, user, text, photo, parent.question, mode, asked=FOREIGN)
                q = parent.question
            elif parent and parent.kind == Message.STAFF and parent.question_id and parent.question.user_id == user.pk:
                # AN2 (b): xodim javobiga reply. Muammo / so'rov belgisi yo'q («Уже заказ пробит, накладные вышли») — o'sha
                # savolga qo'shimcha; belgi bor: yopilgan / eski savol — AN1 (yangi savol), ochiq — suhbat qoidasi (REOPEN …)
                root = parent.question
                if not self._has_issue_mark(root, text) and not (photo and engine.learnable_question(text or "")):
                    return self.on_info(msg, group, user, text, photo, root, mode)
                if self._reply_is_new_issue(root, text, photo) and self._case_continues(root, parent, text, photo, mode, staff=True):
                    return self._continue_case(msg, group, user, text, photo, root, mode)  # AN42: 29029 ← 28856
                if self._reply_is_new_issue(root, text, photo):
                    fresh, orig = True, root
                else:
                    act = conversation.action(root, text, photo, use_ai=not self.history, force=True)  # o'sha suhbat
                    if act and root.resolution == Message.YES and self._short_complaint(root, text, photo):
                        act = conversation.REOPEN  # yopilgan savolga «Спасибо, удалите», «Чикмаяпти» — YES qolmasin (PM 01.12)
                    if act:
                        return self.on_followup(msg, group, user, text, photo, root, act, mode)
            elif not parent:
                q = Message.objects.filter(bot=self.bot, chat_id=chat["id"], bot_reply_id=reply_to,
                                           kind=Message.QUESTION).first()
                if q is not None and photo and q.user_id != user.pk:
                    # AN71 (a): 30445 / 30461 — «М» (boshqa agent) bot javobiga reply qilib moderatsiya skrinini yubordi, u aksiya
                    # savoliga qo'shilib, uni «ma'lumot xabari» bilan yopdi va PRBC vazifasiga tushdi. Begona rasm — alohida savol
                    # (_info_to_question: shu odamning keyingi rasmlari ham o'sha yangi savolga — AN17 a)
                    return self.on_info(msg, group, user, text, photo, q, mode, asked=FOREIGN)
            via_clarify = bool(parent and parent.kind == Message.CLARIFY)
            if (q and not parent and q.user_id == user.pk and self._reply_is_new_issue(q, text, photo)
                    and self._case_continues(q, None, text, photo, mode, staff=False)):
                return self._continue_case(msg, group, user, text, photo, q, mode)  # AN42: bot javobiga ertasi kun «нету / не исправлен»
            if q and self._reply_is_new_issue(q, text, photo, via_clarify=via_clarify):
                if via_clarify and mode == MODE_LIVE and self._short_complaint(q, text, photo):
                    # «Чикмаяпти», «не выходит», «iwlamadi» — yangi savol emas, shu savol qayta ochiladi (PM 30.11 23:00)
                    return self.on_followup(msg, group, user, text, photo, q, conversation.REOPEN, mode)
                q, fresh, orig = None, True, q
            if q and not parent and photo and self._bot_reply_complaint(q, text, None, mode) and engine.learnable_question(text or ""):
                q, fresh, orig = None, True, q  # 3636: bot javobiga rasm + «не выходит …» — yangi ekran, o'z javobi (jim qo'shimcha emas)
            if q and not parent and self._bot_reply_complaint(q, text, photo, mode):
                act = conversation.action(q, text, photo, use_ai=False, force=True)
                if act:
                    act = conversation.REOPEN if q.resolution == Message.YES else act
                    return self.on_followup(msg, group, user, text, photo, q, act, mode)
            if q:
                return self.on_info(msg, group, user, text, photo, q, mode)
            if not parent and q is None and not fresh:
                # bot saqlamagan xabarga reply (T8): muallifi o'zi / noma'lum bo'lsa va yangi identifikator yo'q — ochiq
                # savolining davomi; boshqa agentning xabariga reply — alohida savol
                author = self._reply_author(msg, sender)
                sroot = self._staff_thread_root(chat["id"], user, msg) if not self.history else None
                if (sroot is not None and self._reply_is_new_issue(sroot, text, photo)
                        and self._case_continues(sroot, None, text, photo, mode)):
                    # AN42: bazada saqlanmagan xodim xabariga ertasi kun «нету / как исправить» (29029 → 461, Eldar) — o'sha savol
                    return self._continue_case(msg, group, user, text, photo, sroot, mode)
                origin = self._bot_message_question(chat["id"], reply_to) if not author and not self.history else None
                if (origin is not None and origin.user_id != user.pk and (text or "").strip() and not photo
                        and not conversation.issue_mark(origin, text)):
                    return self.on_info(msg, group, user, text, photo, origin, mode)  # AN19 b: 28761 → 28749
                if author == "other":
                    reply_other = True
                else:
                    root = conversation.reply_root(self.bot, chat["id"], user, author, text,
                                                   now=self.when(msg) if self.history else None)
                    act = conversation.action(root, text, photo, use_ai=False, force=True) if root is not None else ""
                    if act:
                        return self.on_followup(msg, group, user, text, photo, root, act, mode)
            if parent and parent.kind == Message.QUESTION and parent.user_id == user.pk and photo and not self.history:
                from django.core.cache import cache
                if cache.get(f"support:newscreen:{chat['id']}:{user.pk}") == parent.pk:
                    return self.on_info(msg, group, user, text, photo, parent, mode)  # AN17 a: 28740 → 28739
            if parent and parent.kind == Message.QUESTION and parent.user_id != user.pk:
                reply_other = True  # boshqa odamning savoliga reply — bu odamning o'z suhbati emas
            elif parent and parent.kind == Message.QUESTION and parent.user_id == user.pk:
                root = conversation._root(parent)
                act = conversation.action(root, text, photo, use_ai=not self.history) \
                    if root.status not in (Message.IGNORED, Message.CLOSED) else ""
                if act:  # o'z savoliga reply — o'sha suhbatning davomi
                    return self.on_followup(msg, group, user, text, photo, root, act, mode)

        mgid = str(msg.get("media_group_id") or "")
        if mgid:
            first = Message.objects.filter(bot=self.bot, chat_id=chat["id"], media_group_id=mgid, kind=Message.QUESTION).first()
            if first:  # albomning keyingi rasmi — o'sha savolga qo'shiladi, alohida javob bo'lmaydi
                return self._album_part(first, msg, text)
            info = Message.objects.filter(bot=self.bot, chat_id=chat["id"], media_group_id=mgid, kind=Message.INFO).first()
            if info and info.stage == Message.ANNOUNCE:
                return info  # e'lon albomining keyingi rasmi — alohida savol emas (M12 d)
            if info and info.question_id:  # suhbat davomidagi albom — qolgan rasmlar ham o'sha savolga
                return self._album_part(info.question, msg, text)
        if not reply_other and not self.history and mode == MODE_LIVE:
            from . import protarget
            groot = protarget.open_geotag(self.bot, chat["id"], user)
            if groot is not None and protarget.takes(text, photo, loc):
                # geoteg paketi yig'ilmoqda (Pro-target, N8-1): rasm / video / lokatsiya / TT kodi — shu savolga, yangi savol emas
                return self.on_followup(msg, group, user, text, photo, groot, conversation.ASK, mode)
        merged = self._merge_recent(chat, user, msg, text, photo)
        if merged is not None:  # skrinshot va alohida izoh (bir muallif, bir necha soniya) — bitta savol, bitta javob
            return merged
        if not reply_other and (self.settings.thread_window or 0):
            # bitta mavzu — bitta suhbat: ochiq savolning davomi (lokatsiya, rasmlar, "hali ham shunday") alohida savol emas
            root = conversation.open_root(self.bot, chat["id"], user, self.settings.thread_window,
                                           now=self.when(msg) if self.history else None)
            if root is not None:
                act = conversation.action(root, text, photo, use_ai=not self.history)
                if act:
                    return self.on_followup(msg, group, user, text, photo, root, act, mode)
        if group.profile == Group.OPERATORS and not fresh and not self.history and mode != MODE_COLLECT and not loc:
            from . import operators
            got = operators.handle(self, msg, group, user, text, photo, mode)
            if got is not None:  # davom xabari yoki ommaviy nosozlik — alohida savol emas (O3, O4)
                return got
        if photo and not fresh and not self.history and mode == MODE_LIVE and not loc and not mgid:
            got = conversation.asked_photo_root(self.bot, chat["id"], user, text, reply_to=reply_to)
            if got is not None and got[0].stage == "ask" and got[0].status == Message.NEW:
                return self.on_followup(msg, group, user, text, photo, got[0], conversation.ASK, mode)  # bot so'ragan ma'lumot
            if got is not None and got[1] == "asked":  # AN30: bot so'ragan skrinshot (28858 → 28859) — o'sha savolga qo'shimcha
                return self.on_info(msg, group, user, text, photo, got[0], mode, asked=got[1])
        if not fresh and not self.history and mode == MODE_LIVE and not loc:
            root = conversation.clarify_info_root(self.bot, chat["id"], user, text, bool(photo))
            if root is not None:  # AN54 (i): xodim aniqlashtirgandan keyin qisqa ma'lumot (30688 «311730201 Fast muno») — o'sha holatga
                return self.on_followup(msg, group, user, text, photo, root, conversation.ATTACH, mode)
        if not fresh and not reply_other and not self.history and mode == MODE_LIVE and not loc:
            root = conversation.pending_root(self.bot, chat["id"], user, text, bool(photo))
            if root is not None:  # AN67 / AN60 (4): «когда решите», «javob berilmadi», «hal bo'lmadi» dan keyingi qayta yozish — o'sha savol
                return self._pending_followup(msg, group, user, text, photo, root, mode)
        if not fresh and not reply_other and not self.history and mode == MODE_LIVE and not loc:
            root = conversation.same_case_root(self.bot, chat["id"], user, text, bool(photo))
            if root is not None:  # AN27: «Тушунмадим?» (yopilgan savol), «Новая чихмаяпти» (ochiq savolning takrori) — o'sha holat
                act = conversation.REOPEN if root.resolution == Message.YES else (
                    conversation.action(root, text, photo, use_ai=False, force=True) or conversation.ATTACH)
                return self.on_followup(msg, group, user, text, photo, root, act, mode)
        if not fresh and not self.history and mode == MODE_LIVE and not loc:
            root = conversation.colleague_root(self.bot, chat["id"], user, text)
            if root is not None:  # AN19 a: supervayzer / hamkasb shu ish haqida yozdi — o'sha holatga (vazifaga izoh bo'ladi)
                act = conversation.action(root, text, photo, use_ai=False, force=True) or conversation.ATTACH
                if act in (conversation.REOPEN, conversation.REANSWER) and not conversation.issue_mark(root, text):
                    act = conversation.ATTACH  # ma'lumot — savolni qayta ochmaydi
                return self.on_followup(msg, group, user, text, photo, root, act, mode)
        if not fresh and not self.history and mode == MODE_LIVE and not loc:
            root = conversation.done_task_root(self.bot, chat["id"], user, text)
            if root is not None:  # AN32: kechagi Done vazifa bo'yicha «тт не исправлены» (28856 → TASK-3403) — o'sha vazifa qayta ochiladi
                return self._done_complaint(msg, group, user, text, photo, root)
        if loc:
            return None  # suhbatsiz yolg'iz lokatsiya — savol emas
        if fresh and orig is not None and not engine.is_question(text, bool(photo)):
            return self.on_info(msg, group, user, text, photo, orig, mode)  # yangi savol emas — yo'qolmasin (PM 16:45)
        if not self.history and engine.announcement(text):
            return self._announce(msg, group, user, text, photo, reply_to)
        if not self.history and mode == MODE_LIVE:
            held = self._take_fragment(chat["id"], user)
            if held and held not in text:
                text = (held + "\n" + text).strip()  # «Ассалому алайкум. Самарканд к33.» + keyingi xabar — bitta savol (AN28)
            elif (text and not photo and not fresh and not reply_to and (self.settings.merge_window or 0)
                  and not getattr(self, "fragment_due", False) and engine.GREETING_ANY_RX.search(text) and engine.greet_region(text)):
                return self._hold_fragment({"message": msg}, chat["id"], user, text)
        if not engine.is_question(text, bool(photo)):
            if text and not photo and not self.history:
                Handler._recent_text[(chat["id"], user.pk)] = (time.time(), text)  # keyingi rasmga izoh bo'lishi mumkin
            return None
        if photo and not text and not self.history:
            prev_text = Handler._recent_text.pop((chat["id"], user.pk), None)
            if prev_text and time.time() - prev_text[0] <= (self.settings.merge_window or 0):
                text = prev_text[1]
        q, created = Message.objects.get_or_create(
            bot=self.bot, chat_id=chat["id"], message_id=msg["message_id"],
            defaults={"group": group, "user": user, "text": text[:4000], "photo_file_id": photo or "",
                      "reply_to_id": reply_to, "reply_to_from": self._reply_from(msg), "kind": Message.QUESTION,
                      "media_group_id": mgid,
                      "source": "history" if self.history else "live"})
        if not created:
            return q  # takroriy yangilanish
        self._stamp(q, msg)
        if self.history:
            q.created_at = self.when(msg)
            Message.objects.filter(pk=q.pk).update(created_at=q.created_at)
        if self.executor is not None:
            meta, data = getattr(self, "media_meta", None), self.photo_bytes.get(q.message_id)
            # albom/izoh kutish — taymer bilan: worker uxlab o'tirmaydi, boshqa savollar shu vaqtda javob oladi
            wait = 1.5 if mgid else 0.0
            if text and not photo and not engine.substantive(text) and (self.settings.merge_window or 0):
                wait = 3.5  # qisqa matn — ortidan rasm kelishi mumkin
            # yolg'iz rasm kutmaydi: tanilgan ekran darhol javob oladi (tanilmasa — _process_question o'zi kechiktiradi)
            recv = max(0, int((time.time() - (msg.get("date") or time.time())) * 1000))
            meta_t = {"recv": recv, "wait": int(wait * 1000)}
            if wait:
                timer = threading.Timer(wait, self._submit, args=(q.pk, mode, meta, data, meta_t))
                timer.daemon = True
                timer.start()
            else:
                self.executor.submit(self._process_async, q.pk, mode, meta, data, {**meta_t, "queued": time.time()})
            return q
        self.process_question(q, mode)
        return q

    _recent_text: dict = {}  # (chat, user) -> (vaqt, matn): savol deb olinmagan qisqa izoh (keyin rasm kelishi mumkin)

    _redirected = {}  # (chat_id, user) -> oxirgi eslatma vaqti: albom / ketma-ket xabarlarga bitta eslatma
    REDIRECT_GAP = 600

    def on_redirect(self, msg, group, user, text):
        key = (group.chat_id, user.pk)
        now = time.time()
        if now - Handler._redirected.get(key, 0) < self.REDIRECT_GAP:
            return None
        target = Group.objects.select_related("bot").filter(pk=group.redirect_to_id).first()
        if target is None:
            return None
        link = group.invite_link or invite_link(target, self.tg if target.bot_id == self.bot.pk else None)
        Handler._redirected[key] = now
        html_text = redirect_text(user, text, target.title, link)
        sent = self._safe_send(group.chat_id, html_text, reply_to=msg["message_id"])
        if sent:
            from django.db.models import F as _F
            Group.objects.filter(pk=group.pk).update(redirect_count=_F("redirect_count") + 1)
        return sent

    def _merge_recent(self, chat, user, msg, text, photo):
        """Shu muallifning bir necha soniya oldingi savoli bilan birlashtirish: rasm + keyin izoh yoki matn + keyin rasm."""
        win = self.settings.merge_window or 0
        if not win or self.history or msg.get("media_group_id"):
            return None
        prev = (Message.objects.filter(bot=self.bot, chat_id=chat["id"], user=user, kind=Message.QUESTION,
                                       created_at__gte=timezone.now() - timezone.timedelta(seconds=win)).order_by("-id").first())
        if prev is None:
            return None
        if text and not photo and prev.photo_file_id and not engine.substantive(prev.text):
            if prev.status != Message.NEW and engine.substantive(text):
                return None  # rasmga javob berib bo'lingan, bu esa aniq yangi savol — alohida javob beriladi
            Message.objects.filter(pk=prev.pk).update(text=(prev.text + "\n" + text).strip()[:4000])
            return prev
        if photo and not prev.photo_file_id and not engine.substantive(text):
            if not Message.objects.filter(pk=prev.pk, status=Message.NEW, stage="").update(photo_file_id=photo):
                if self.settings.thread_window and not (prev.status == Message.ANSWERED and prev.answered_by == "bot"):
                    return None  # mutaxassis kutilmoqda — rasm suhbat davomi sifatida yoziladi (zanjirda ko'rinadi)
                self._album_part(prev, msg, text)  # savolga javob berilgan — rasm faqat saqlanadi (ikkinchi javob yo'q)
            elif text:
                Message.objects.filter(pk=prev.pk).update(text=(prev.text + "\n" + text).strip()[:4000])
            return prev
        return None

    def _album_part(self, q, msg, text):
        """Albom (bir vaqtda yuborilgan bir nechta rasm/video): fayl o'sha savolga biriktiriladi, izoh matnga qo'shiladi.
        Yuklash fon oqimida — asosiy sikl (yangi xabarlarni qabul qilish) hech qachon kutib qolmaydi."""
        meta = _media_of(msg) or (("history", "photo", "", "image/jpeg") if msg["message_id"] in self.photo_bytes else None)
        if meta and not Media.objects.filter(message=q, kind=meta[1]).filter(name=f"album:{msg['message_id']}").exists():
            def fetch():
                close_old_connections()
                try:
                    data = self.photo_bytes.get(msg["message_id"]) or self.tg.download(meta[0], max_bytes=(8 if meta[1] == "photo" else 20) * 1024 * 1024)
                    part = vision.store(data, kind=meta[1], name=f"album:{msg['message_id']}", mime=meta[3], source=q.source, message=q)
                    if meta[0] and meta[0] != "history":  # asli Telegram'da: keyin serverda saqlamasdan olish mumkin
                        Media.objects.filter(pk=part.pk).update(tg_file_ids={str(self.bot.pk): meta[0]})
                    if self.history and meta[1] == "photo" and self.settings.ocr_enabled:
                        # tarix: har bir rasmdagi matn (xato xabari) ham savolga — o'rganishda hech narsa tashlanmaydi
                        txt = ocr.read_text(data)
                        if txt:
                            from django.db.models import Value
                            from django.db.models.functions import Concat
                            Message.objects.filter(pk=q.pk).update(ocr_text=Concat("ocr_text", Value("\n---\n" + txt[:3000])))
                except TelegramError as e:
                    log.warning("album part failed: %s", e)
                finally:
                    if self.executor is not None:
                        close_old_connections()
            if self.executor is not None and not self.history:
                threading.Thread(target=fetch, name="support-album", daemon=True).start()
            else:
                fetch()
        if text and text not in q.text:
            Message.objects.filter(pk=q.pk).update(text=(q.text + "\n" + text).strip()[:4000])
        return q

    def _later(self, wait, qid, mode, meta, data, meta_t):
        timer = threading.Timer(wait, self._submit, args=(qid, mode, meta, data, meta_t))
        timer.daemon = True
        timer.start()

    def _submit(self, qid, mode, meta, data, meta_t):
        """Taymerdan keyin navbatga qo'yish. Pool yopilgan bo'lsa (bot oqimi qayta ishga tushdi) — savol yo'qolmasin."""
        try:
            self.executor.submit(self._process_async, qid, mode, meta, data, {**meta_t, "queued": time.time()})
        except RuntimeError:
            self._process_async(qid, mode, meta, data, {**meta_t, "queued": time.time()})

    def _process_async(self, qid, mode, meta, data, timing=None):
        """Fon oqimida: alohida Handler (holat aralashmasin), o'z DB ulanishi."""
        close_old_connections()
        try:
            h = Handler(self.bot, self.tg)
            t = dict(timing or {})
            if "queued" in t:
                t["queue"] = int((time.time() - t.pop("queued")) * 1000)  # bo'sh worker kutilgan vaqt
            h.timing = t
            if not t.get("deferred"):
                base = {k: v for k, v in t.items() if k in ("recv", "wait")}
                h.defer = lambda: self._later(3.0, qid, mode, meta, data, {**base, "deferred": 1, "wait": base.get("wait", 0) + 3000})
            h.media_meta = meta
            if data is not None:
                h.photo_bytes[0] = data
            q = Message.objects.select_related("user", "group").get(pk=qid)
            if data is not None:
                h.photo_bytes[q.message_id] = data
            h.process_question(q, mode)
        except Exception:  # noqa: BLE001
            log.exception("question %s failed", qid)
        finally:
            close_old_connections()

    @staticmethod
    def _bare(q):
        """Toifasi ham, yozuvi ham yo'q, hali yopilmagan savol — egasi noma'lum (AN17 d)."""
        return not q.category and not q.entry_id and q.resolution != Message.YES

    @staticmethod
    def _bare_owner(q):
        """AN17 (d): toifasiz savol egasi — uni guruhda aniqlashtirgan ichki xodim (28812: Xusniddin «qaysi region sr nechisiz»),
        bo'lmasa birinchi liniya — IT support operatori (AN15 standarti)."""
        for c in (q.staff_replies.filter(kind=Message.CLARIFY, user__isnull=False)
                  .select_related("user__member", "user__contact__operator").order_by("-created_at")[:10]):
            u = c.user
            m = (u.contact.operator if u.contact_id and u.contact.operator_id else None) or (u.member if u.member_id else None)
            if m is not None and m.level != "EXT" and not m.is_team:
                return m
        m = engine.category_owner("other", group=q.group if q.group_id else None) or engine._first_line()
        return m if m is not None and getattr(m, "level", "") != "EXT" else None

    @staticmethod
    def _polite(text):
        """«rahmat», «Salom», «tushundim», «Принято» — mazmunli ish javobi emas."""
        from . import levels
        left = re.sub(r"(?i)\w*(?:tushund|тушунд|понял|принят)\w*", " ", levels.THANKS_RX.sub(" ", text or ""))
        return engine.greeting_only(text) or len(re.findall(r"[^\W\d_]", left)) < 4

    def _announce_to_question(self, a, user, text):
        """M12 (d): ichki xodim e'longa mazmunli javob yozdi («Исправил, проверьте») — demak bu ish edi: e'lon savolga aylanadi, javob
        va vazifa AN17 (d) yo'li bilan. EXT, «rahmat», «ok» — yo'q (None)."""
        from prbc.tasks import meaningful
        p = user.member or (user.contact.member if user.contact_id else None)
        it = bool(user.contact_id and user.contact.operator_id)
        if not (it or (p is not None and p.level != "EXT")) or not meaningful(text) or self._polite(text):
            return None
        Message.objects.filter(pk=a.pk).update(kind=Message.QUESTION, status=Message.ESCALATED, stage="", problem="", lang=engine.detect_lang(a.text))
        return Message.objects.select_related("user", "group").get(pk=a.pk)

    def _answered_task(self, q, user, text):
        """AN17 (b): bot ma'lumot so'ragan savolga ichki mas'ul (yoki umumiy IT support akkaunti) mazmunli javob berdi, vazifa yo'q —
        hisob uchun vazifa ochiladi va javob izohi bilan Done bo'ladi (prbc.control.push_status, reason «answered:»).
        (d): toifasiz va yozuvsiz savolga istalgan ichki xodim javob bersa ham — egasi _bare_owner. EXT javobi, test guruh,
        aniqlashtirish — yo'q. AN35: bot javob bergan / uzatilgan savolni ichki xodim yopsa ham — ijrochi o'sha xodim."""
        try:
            from prbc.tasks import meaningful

            from . import tasks
            mark = bool(tasks.DONE_MARK_RX.search(text or ""))  # «☑️», «✅» — yakun belgisi (AN35, 28974)
            if not meaningful(text, question=q) and not mark:  # «Bor» yopiq savolga — ham javob (AN33, 28854)
                return None
            m = user.member if user.member_id else None
            it = bool(user.contact_id and user.contact.operator_id)
            if tasks.unbound_staff(user) or tasks.REDIRECT_RX.search(text or ""):
                return None  # AN41: bog'lanmagan xodim (TASK-3485) yoki yo'naltirish — vazifa boshqaga tushirilmaydi
            if self._bare(q):
                if self._polite(text) and not mark:
                    return None  # «rahmat», «Salom», «tushundim» — ish emas
                p = m or (user.contact.member if user.contact_id else None)
                if not it and (p is None or p.level == "EXT"):
                    return None
                # AN73 (30390 «☑️», 30439 «Buni qayta tekwiring»): javobni o'zi yozgan ichki xodim (umumiy akkaunt emas) — ijrochi o'zi;
                # toifasiz savolda «egasi» (aniqlashtirgan / IT support operatori) faqat umumiy akkaunt javobida
                owner = (None if it else tasks.staff_doer(user)) or self._bare_owner(q)
                return tasks.owner_task(q, owner, f"{tasks.ANSWERED_REASON}{owner.name}", self.tg) if owner is not None else None
            # AN35 (PM 02.12 17:30): bot javob bergan / EXT toifali savolni ham ichki xodim yopsa — ijrochi ishni qilgan xodim
            # (toifa egasi emas; umumiy akkauntda — operator). «Проверьте», «☑️» — yakun; va'da («Hozir tekshiraman») — vazifa ochiq
            # qoladi (prbc.control «Natijasi kutilmoqda»)
            doer = tasks.staff_doer(user)
            if doer is None or not tasks.reply_kind(text, q):
                return None  # xushmuomala gap / so'roq / yo'naltirish — ish emas; yopilgandan keyingi ish javobi — ish (AN44 (2))
            return tasks.owner_task(q, doer, f"{tasks.ANSWERED_REASON}{doer.name}", self.tg)
        except Exception:  # noqa: BLE001 — hisob vazifasi xodim javobini to'xtatmasin
            log.exception("answered task failed")
            return None

    def _picked_task(self, q, user):
        """AN54 (g): 30058 (J&J, toifa order → Pro-target) — Saidabror «Какой точка ?» deb aniqlashtirdi, agent javob berdi, keyin 2,5 soat
        jim: vazifa yo'q edi. Toifa egasi tashqi jamoa bo'lgan uzatilgan savolni ichki xodim aniqlashtirsa — u qabul qilgan (handler) va vazifa
        unga (sabab picked:…). Pro-target xodimi aniqlashtirsa — yo'q; vazifa bor / savol yopilgan — yo'q."""
        try:
            from . import systems, tasks
            if hasattr(q, "task") or q.resolution == Message.YES or q.status != Message.ESCALATED or tasks.unbound_staff(user):
                return None  # bot javob bergan savolda aniqlashtirish — vazifa yakuniy javobda (AN35)
            doer = tasks.staff_doer(user)
            if doer is None:
                return None
            cat = q.category or systems.detect(q.text or "", q.ocr_text or "")["category"]
            owner = engine.category_owner(cat, group=q.group if q.group_id else None) if cat else None
            if owner is None or getattr(owner, "level", "") != "EXT":
                return None  # ichki toifa egasi / toifasiz — o'z yo'li (vazifa yakuniy javobda, AN17 d)
            Message.objects.filter(pk=q.pk, handler__isnull=True).update(handler=user)
            return tasks.owner_task(q, doer, f"picked:{doer.name}", self.tg)
        except Exception:  # noqa: BLE001 — vazifa xatosi xodim xabarini to'xtatmasin
            log.exception("picked task failed")
            return None

    def _mention_task(self, q, text):
        try:
            from . import tasks
            from . import levels
            m = tasks.mentioned_person(text)
            thanks = levels.THANKS_RX.search(text or "") and not (levels.asks(text) or levels.PROBLEM_RX.search(text or ""))
            if m is not None and not thanks:  # «@StargroupSaid rahmat» — uzatish emas
                tasks.owner_task(q, m, f"staff-mention:{m.name}", self.tg)
        except Exception:  # noqa: BLE001 — vazifa xatosi xodim javobini to'xtatmasin
            log.exception("mention task failed")

    def on_feedback(self, msg, group, user, text, q, fb, mode):
        """Savol egasi natijani aytdi: xabar zanjirga yoziladi, savol holati belgilanadi; "rahmat" — 👍 reaksiya."""
        s = self.settings
        a, created = Message.objects.get_or_create(
            bot=self.bot, chat_id=msg["chat"]["id"], message_id=msg["message_id"],
            defaults={"group": group, "user": user, "text": text[:4000], "kind": Message.FEEDBACK, "question": q,
                      "status": Message.CLOSED, "reply_to_id": (msg.get("reply_to_message") or {}).get("message_id"),
                      "source": "live"})
        if not created:
            return a
        self._stamp(a, msg)
        if resolution.is_final(q):
            # admin yakuniy qaror qilgan: xabar suhbatda saqlanadi, holat o'zgarmaydi; "rahmat" — 👍, qarama-qarshi bo'lsa — adminga
            if mode == MODE_LIVE:
                if fb == Message.YES and s.thanks_reaction and q.resolution == Message.YES:
                    self._bg("_feedback_net", q.pk, fb, msg["chat"]["id"], msg["message_id"], text, True)
                elif fb != q.resolution:
                    resolution.notify_unresolved(self.tg, q, self.bot.admin_chat_id,
                                                 f"savol egasi: {text[:150]} (siz {'hal bo‘ldi' if q.resolution == Message.YES else 'hal bo‘lmadi'} deb yopgansiz)")
            return a
        resolution.mark(q, fb, "savol egasi")
        if fb == Message.NO and mode == MODE_LIVE:
            not_solved_task(q, self.tg)  # vazifasiz savolda «hal bo'lmadi» — toifa egasi / handler'ga vazifa (AN9 b)
            try:  # moderatsiya hali tasdiqlanmadi — Pro-target'ga paket (N8-1, D1)
                from . import protarget
                protarget.on_unresolved(self, q)
            except Exception:  # noqa: BLE001
                log.exception("protarget moder package failed")
        if fb == Message.YES and q.answered_by == "bot" and q.feedback == 0:
            Message.objects.filter(pk=q.pk).update(feedback=1)
            if q.entry_id:
                from django.db.models import F as _F
                Entry.objects.filter(pk=q.entry_id).update(likes=_F("likes") + 1)
        if mode == MODE_LIVE:  # reaksiya va xabarlar — fon oqimida
            self._bg("_feedback_net", q.pk, fb, msg["chat"]["id"], msg["message_id"], text, bool(s.thanks_reaction))
        return a

    _reacted = set()
    _react_lock = threading.Lock()

    def _react_once(self, chat_id, message_id):
        """Bitta xabarga bir marta 👍 (umumiy kalit so'z va savol yopish yo'li bir-birini takrorlamasin)."""
        with Handler._react_lock:
            if (chat_id, message_id) in Handler._reacted:
                return
            Handler._reacted.add((chat_id, message_id))
            if len(Handler._reacted) > 5000:
                Handler._reacted.clear()
        if hasattr(self.tg, "react"):
            try:
                self.tg.react(chat_id, message_id, "👍")
            except Exception as e:  # noqa: BLE001 — guruhda reaksiya taqiqlangan bo'lishi mumkin
                log.info("reaction failed: %s", e)

    def _feedback_net(self, qid, fb, chat_id, message_id, text, react):
        q = Message.objects.select_related("user", "group").get(pk=qid)
        if fb == Message.YES:
            if react:
                self._react_once(chat_id, message_id)
        else:
            resolution.notify_unresolved(self.tg, q, self.bot.admin_chat_id, text)
        resolution.close_prompt(self.tg, q, fb)

    # birinchi shaxs («В следующий раз проверю», «ko'raman») — so'rov emas
    _SELF_RX = re.compile(r"(?i)(провер|посмотр)(ю|им)\b|tekshiraman|текшираман|ko.?raman|кўраман|qilaman|қиламан")

    def _has_issue_mark(self, root, text, photo=None):
        """Xabarda muammo / so'rov / savol belgisi yoki yangi identifikator bormi (AN2 b)."""
        from . import levels
        from .tasks import case_keys
        t = self._SELF_RX.sub(" ", text or "")
        if ("?" in t or resolution.NOT_YET.search(t) or levels.PROBLEM_RX.search(t) or levels.REQUEST_RX.search(t)
                or levels.asks(t)):
            return True
        return bool(case_keys(t) - case_keys(f"{root.text or ''} {root.ocr_text or ''}"))

    CONTINUE_DAYS = 3  # AN42: savol zanjiridagi xodim / bot xabariga shu kun ichidagi reply — o'sha savolning davomi
    NOT_SOLVED_RX = re.compile(r"(?i)((?<!\w)нету(?!\w)|нет\s+ответа|ответа\s+(\w+\s+)?нет|как\s+(это\s+)?исправ\w*|hal\s+bo.?lmadi|"
                               r"hali\s*ham|xali\s*ham|javob\s+yo.?q|жавоб\s+й[ўу]қ|до\s+сих\s+пор|всё\s+ещё|все\s+еще)")

    OTHER_OBJECT_RX = re.compile(r"(?i)(друг(ой|ого|ому|ая|ой|ие|их)\s+(клиент|точк|магазин|агент)\w*|boshqa\s+(klient|kilent|mijoz|nuqta|"
                                 r"do.?kon|dokon|agent)\w*|бошқа\s+(клиент|нуқта|дўкон)\w*)")

    def _case_continues(self, root, parent, text, photo, mode, staff=True):
        """AN42 (PM 03.12 10:40): savol egasi yopilgan / eski (AN1 bo'yicha yangi savol bo'lardi) savol zanjiridagi xodim xabariga (staff)
        yoki bot javobiga 3 kun ichida reply qildi va
        boshqa obyekt (UZ-kod, zakaz, STIR) yo'q — yangi savol emas, o'sha savolning davomi. Xodim xabariga: «нету / не исправлен /
        как исправить / hal bo'lmadi / hali ham» belgisi bilan (boshqa mavzudagi / boshqa klient haqidagi yangi muammo avvalgidek yangi
        savol, AN1). Rasm — avvalgi qoida (OCR'dan keyin)."""
        from .tasks import case_keys
        if self.history or mode != MODE_LIVE or photo or not (text or "").strip() or root.kind != Message.QUESTION:
            return False
        if root.status == Message.IGNORED or resolution.is_final(root):
            return False
        since = timezone.now() - timezone.timedelta(days=self.CONTINUE_DAYS)
        if (parent.created_at if parent is not None else root.created_at) < since:
            return False
        if case_keys(text) - case_keys(f"{root.text or ''} {root.ocr_text or ''}") - conversation.root_keys(root):
            return False  # boshqa nuqta / zakaz — yangi holat
        if self.OTHER_OBJECT_RX.search(text):
            return False  # «у другого клиента», «boshqa nuqtada» — yangi muammo (AN1 / AN2 b)
        return bool(self.NOT_SOLVED_RX.search(text) or conversation.NOT_FIXED_RX.search(text))

    # qayta murojaat: savol hali hal bo'lmagani / javobsiz qolgani haqida (yangi muammo tavsifi emas)
    REASK_RX = re.compile(
        r"(?i)(javobsiz\s+qol|жавобсиз\s+қол|javob\s+(yo.?q|bermad|berilmad)|hal\s+bo.?lmad|hali\s*ham|xali\s*ham|"
        r"до\s+сих\s+пор|вс[её]\s+ещ[её]\s+не|кто[\s-]*(то|нибудь)\s+(может|сможет)\s+(это\s+)?(решить|помочь|ответить)|"
        r"может\s+кто[\s-]*(то|нибудь)\s+(решить|помочь|ответить)|никто\s+не\s+(ответ|реш|помог|смотр)\w*|"
        r"(вопрос|проблема)\s+(до\s+сих\s+пор\s+)?(висит|весит|не\s+решен\w*)|(висит|весит)\s+с\s+утра|"
        r"(нет|нету)\s+ответа|ответа\s+(\w+\s+)?нет|со\s+своей\s+стороны)")
    MINE_RX = re.compile(r"(?i)((?<!\w)у\s+(меня|нас)(?!\w)|(?<!\w)(menda|bizda|менда|бизда)(?!\w))")
    REASK_MAX = 240

    def _reask_root(self, chat_id, user, parent, reply_to, text, photo, mode):
        """16.12 (30779, 30867, 30844, 30838): savol zanjiridagi xabarga — savolning o'ziga, qo'shimchasiga / aniqlashtirishga /
        xodim javobiga yoki botning (saqlanmagan ham) xabariga — reply qilib «до сих пор не решили», «кто-то может решить? вопрос
        висит с утра», «javobsiz qoldi, hal qiberila», «проверьте со своей стороны». Bu o'sha savolga qayta murojaat (AN67 d,
        supervayzer / boshqa agent yozsa ham): savol qayta ochiladi / vazifasiga qo'shiladi. Avval yangi savol bo'lib, bot «savolingiz
        aniq emas» deb so'rardi, AN78 esa shikoyat matni sarlavhali yangi vazifa ochardi. Yangi identifikator (UZ-kod, zakaz, STIR),
        rasm, «у меня / menda» (boshqa agentning o'z muammosi) yoki boshqa obyekt — avvalgi yo'l."""
        t = (text or "").strip()
        if self.history or mode != MODE_LIVE or photo or not t or len(t) > self.REASK_MAX or not self.REASK_RX.search(t):
            return None
        if self.OTHER_OBJECT_RX.search(t):
            return None
        if parent is not None:
            root = parent if parent.kind == Message.QUESTION else parent.question
        else:
            root = (Message.objects.filter(bot=self.bot, chat_id=chat_id, bot_reply_id=reply_to, kind=Message.QUESTION).first()
                    or self._bot_message_question(chat_id, reply_to))
        if root is None or root.kind != Message.QUESTION or root.status == Message.IGNORED or root.stage in ("dup", "ask"):
            return None
        if root.user_id != user.pk and self.MINE_RX.search(t):
            return None  # «у меня тоже до сих пор не выходит» — boshqa agentning o'z holati
        if resolution.is_final(root) or root.created_at < timezone.now() - timezone.timedelta(days=self.CONTINUE_DAYS):
            return None
        from .tasks import case_keys
        if case_keys(t) - case_keys(f"{root.text or ''} {root.ocr_text or ''}") - conversation.root_keys(root):
            return None
        return root

    def _continue_case(self, msg, group, user, text, photo, root, mode):
        """AN42: davom — savolga qo'shimcha, savol qayta ochiladi (hal bo'ldi → hal bo'lmadi; vazifa Done bo'lsa — qayta ochiladi,
        yo'q bo'lsa — AN9 b / AN35 egasi), yangi AI javobi va qayta ma'lumot so'rash yo'q; guruhda mas'ulga eslatma."""
        info = self.on_followup(msg, group, user, text, photo, root, conversation.REOPEN, mode)
        root.refresh_from_db()
        if root.status != Message.ESCALATED and not resolution.is_final(root):
            Message.objects.filter(pk=root.pk).update(status=Message.ESCALATED)  # xodim javob bergan savol ham — odam navbatiga
            root.status = Message.ESCALATED
        self._nudge(root, text, force=True)
        return info

    def _reply_is_new_issue(self, q, text, photo, via_clarify=False):
        """AN1: bot so'rovi (ask) emas, savol yopilgan («hal bo'ldi») yoki REPLY_OPEN_MIN dan eski — reply'da mazmunli matn,
        yangi identifikator (UZ-kod, zakaz, STIR) yoki rasm bo'lsa bu YANGI muammo (28561: 23 soat oldin yopilgan moderatsiya
        javobiga «рассрочка причисление» + skrinshot — jim yutilgan edi). «Ҳал қилдик, раҳмат!» — yangi savol emas.
        via_clarify — xodimning aniqlashtiruvchi savoliga javob (PM 16:45, 28731): savol ochiq bo'lsa — doim qo'shimcha; yopilgan
        bo'lsa yangi savol faqat matnda muammo / so'rov belgisi bo'lsa (kod, rasm, «Sr-N», «минуту» — javob)."""
        from .tasks import case_keys
        if q.stage == "ask" or self.history:
            return False
        if via_clarify:
            if q.resolution != Message.YES:
                return False
            from . import levels
            t = self._SELF_RX.sub(" ", text or "")
            return bool(levels.PROBLEM_RX.search(t) or levels.REQUEST_RX.search(t) or levels.asks(t))
        closed = q.resolution == Message.YES
        old = timezone.now() - q.created_at > timezone.timedelta(minutes=conversation.REPLY_OPEN_MIN)
        if not (closed or old):
            return False
        t = (text or "").strip()
        if t and resolution.feedback_kind(t) == "yes":
            return False  # «hal qildik, rahmat» — yopuvchi gap
        from . import levels
        if t and levels.THANKS_RX.search(t) and not (levels.PROBLEM_RX.search(t) or levels.asks(t)):
            return False  # «Видимо вы отвязали, вышло правильно. Спасибо большое» — minnatdorchilik (28472)
        new_ids = case_keys(t) - case_keys(f"{q.text or ''} {q.ocr_text or ''}")
        return bool(engine.learnable_question(t) or new_ids or photo)

    def _bot_reply_complaint(self, q, text, photo, mode):
        """Botning javobiga reply: «2marta tekshirib qayta kiritim baribir bolmadi» (28731) — muammo belgisi bor, javob
        allaqachon berilgan (bot so'ragan ma'lumot emas)."""
        from . import levels
        t = text or ""
        return (not self.history and mode == MODE_LIVE and not photo and q.stage != "ask" and q.status == Message.ANSWERED
                and q.answered_by == "bot" and bool(levels.PROBLEM_RX.search(t) or resolution.NOT_YET.search(t)))

    def _short_complaint(self, q, text, photo):
        """Yopilgan savolga qisqa shikoyat / so'rov («Чикмаяпти», «Спасибо, удалите», «Rahmat, parol yuboring»): o'zi savol bo'la
        olmaydi, yangi identifikator va rasm yo'q."""
        from . import levels
        from .tasks import case_keys
        t = self._SELF_RX.sub(" ", text or "")
        if photo or not (levels.PROBLEM_RX.search(t) or resolution.NOT_YET.search(t) or levels.asks(t)):
            return False
        return not (engine.is_question(t, False) and engine.learnable_question(t)) and not (
            case_keys(t) - case_keys(f"{q.text or ''} {q.ocr_text or ''}"))

    # AN28: salom + hudud bo'lagi — FRAGMENT_SEC kutiladi: shu odamning keyingi xabari bilan bitta savol; kelmasa — odatdagi yo'l (clarify)
    FRAGMENT_SEC = 60
    _fragments: dict = {}
    _fragments_lock = threading.Lock()

    def _take_fragment(self, chat_id, user):
        with Handler._fragments_lock:
            got = Handler._fragments.pop((chat_id, user.pk), None)
        return got["text"] if got and time.time() - got["at"] <= self.FRAGMENT_SEC + 5 else ""

    def _hold_fragment(self, upd, chat_id, user, text):
        key, at = (chat_id, user.pk), time.time()
        with Handler._fragments_lock:
            Handler._fragments[key] = {"at": at, "text": text}
        if self.executor is not None:
            t = threading.Timer(self.FRAGMENT_SEC, self._fragment_timeout, args=(key, at, upd))
            t.daemon = True
            t.start()
        return None

    def _fragment_timeout(self, key, at, upd):
        """Keyingi xabar kelmadi — bo'lak o'zi savol sifatida ishlanadi (bot aniqlovchi savol beradi)."""
        with Handler._fragments_lock:
            got = Handler._fragments.get(key)
            if not got or got["at"] != at:
                return  # keyingi xabarga qo'shilgan
            Handler._fragments.pop(key, None)
        close_old_connections()
        try:
            h = Handler(self.bot, self.tg, executor=self.executor)
            h.fragment_due = True
            h.handle(upd)
        except Exception:  # noqa: BLE001 — bo'lak yo'qolmasin
            log.exception("fragment timeout")
        finally:
            close_old_connections()

    def _announce(self, msg, group, user, text, photo, reply_to):
        """E'lon (M12): bot jim, lekin xabar bazada qoladi (info, yopiq, stage «elon») — xato bo'lsa ertalabki nazoratda ko'rinadi."""
        a, created = Message.objects.get_or_create(
            bot=self.bot, chat_id=msg["chat"]["id"], message_id=msg["message_id"],
            defaults={"group": group, "user": user, "text": text[:4000], "photo_file_id": photo or "", "kind": Message.INFO,
                      "status": Message.CLOSED, "stage": Message.ANNOUNCE, "reply_to_id": reply_to, "problem": "e'lon — savol emas",
                      "media_group_id": str(msg.get("media_group_id") or "")})
        if created:
            self._stamp(a, msg)
        return a

    def on_info(self, msg, group, user, text, photo, q, mode, asked=""):  # noqa: C901
        """Savol egasi so'ralgan ma'lumotni yubordi: zanjirga qo'shiladi; bot o'zi so'ragan bo'lsa — qayta javob beradi."""
        info, created = Message.objects.get_or_create(
            bot=self.bot, chat_id=msg["chat"]["id"], message_id=msg["message_id"],
            defaults={"group": group, "user": user, "text": text[:4000], "photo_file_id": photo or "",
                      "kind": Message.INFO, "question": q, "status": Message.CLOSED,
                      "reply_to_id": (msg.get("reply_to_message") or {}).get("message_id"),
                      "source": "history" if self.history else "live"})
        if not created:
            return info
        kind = (getattr(self, "media_meta", None) or (None, None))[1]
        if kind in ("video", "video_note"):
            from .protarget import VIDEO_MARK
            info.text = ((info.text or "") + "\n" + VIDEO_MARK).strip()[:4000]
            Message.objects.filter(pk=info.pk).update(text=info.text)
        self._stamp(info, msg)
        if self.history:
            info.created_at = self.when(msg)
            Message.objects.filter(pk=info.pk).update(created_at=info.created_at)
        elif mode == MODE_LIVE:
            self._nudge(q, text)  # «Ответьте … до сих пор» — mas'ulga eslatma (M9)
            if "@" in (text or ""):
                self._mention_task(q, text)  # AN35 (2): agent bot javobidan keyin «@ganiyevxusniddin» — o'sha ichki xodimga vazifa (EXT — yo'q)
        # rasm yuklash, OCR va qayta javob — fon oqimida (yangi xabarlarni qabul qilish kutib qolmaydi)
        self._bg("_info_work", info.pk, q.pk, mode, bool(photo), asked)
        return info

    def _pending_followup(self, msg, group, user, text, photo, root, mode):
        """AN67 / AN60 (4): ochiq savol haqida qayta so'rash — o'sha savolga qo'shimcha (PRBC vazifasiga izoh), mas'ulga bitta eslatma,
        vazifa yo'q bo'lsa — ochiladi (EXT emas). «Xato» belgilangan / javob berilgan savol — qayta ochiladi."""
        act = conversation.REOPEN if root.status == Message.ANSWERED else conversation.ATTACH
        info = self.on_followup(msg, group, user, text, photo, root, act, mode)
        root.refresh_from_db()
        if "@" in (text or "") and not hasattr(root, "task"):
            self._mention_task(root, text)  # AN60 / AN62 (a): agent savoliga javoban «@StargroupSaid» — o'sha ichki xodimga vazifa
            root.refresh_from_db()
        if not hasattr(root, "task"):
            not_solved_task(root, self.tg)
            root.refresh_from_db()
        self._nudge(root, text, force=True)
        return info

    def _nudge(self, q, text, force=False):
        """Odamga uzatilgan, hal bo'lmagan savolga agentning «javob kutyapman» xabari — guruhda mas'ulni eslatadi.
        force — AN42: qayta ochilgan savol (xodim xabariga ertasi kun «нету / не исправлен») — iborasiz ham."""
        from django.core.cache import cache
        if not (force or NUDGE_RX.search(text or "")) or q.status != Message.ESCALATED or q.resolution == Message.YES:
            return False
        if q.group_id and q.group.is_test:
            return False
        key = f"support:nudge:{q.pk}"
        if not cache.add(key, 1, NUDGE_EVERY_MIN * 60):
            return False  # yaqinda eslatilgan
        who = ", ".join(resolution.staff_mentions(q)) or ("Мутахассис" if q.lang == "ru" else "Mutaxassis")
        lang = "ru" if q.lang == "ru" else "uz"
        body = NUDGE_TEXT[lang].format(who=who, ago=resolution.elapsed(q), at=timezone.localtime(q.created_at).strftime("%H:%M"))
        self._safe_send(q.chat_id, body, reply_to=q.message_id)
        return True

    def _info_work(self, info_id, qid, mode, photo, asked=""):
        info = Message.objects.get(pk=info_id)
        q = Message.objects.select_related("user", "group").get(pk=qid)
        if photo:
            m = self._fetch_media(info)
            if m and m.kind == Media.PHOTO and self.settings.ocr_enabled:
                self._ocr(info, m)
            info.save(update_fields=["photo_path", "ocr_text", "error"])
        if asked == FOREIGN:  # AN71 (a): begona muallifning rasmi — o'z savoli
            return self._info_to_question(info, q, mode) if mode == MODE_LIVE and not self.history else None
        if asked and photo and mode == MODE_LIVE and not self.history:
            return self._asked_photo(info, q, asked, mode)
        if photo and mode == MODE_LIVE and not self.history and self._reply_other_screen(info, q):
            return self._info_to_question(info, q, mode)
        if q.stage == "ask" and mode == MODE_LIVE:
            Message.objects.filter(pk=q.pk).update(next_ask_at=None)  # javob keldi — muddat bekor (timeouts ikkinchi marta olmasin)
            q.next_ask_at = None
            q.text = (q.text + "\n" + (info.text or "")).strip()[:4000]
            if info.ocr_text:  # skrinshot matni — matnga emas (sarlavhaga brauzer OCR'i va pochta tushardi: TASK-3449)
                q.ocr_text = ((q.ocr_text or "") + "\n" + info.ocr_text).strip()
            self.process_question(q, mode, skip_ask=True)

    # bot javobiga reply qilingan boshqa ekran: klient / vizit / marshrut mavzusidagi savolga — zakaz, yetkazish, to'lov, aksiya ekrani
    SCREEN_CATS = ("order", "delivery", "payment", "promo", "price", "stock", "product")

    def _reply_other_screen(self, info, q):
        """AN17 (a): ochiq savolda botning javobiga reply qilingan rasm (28739: moderatsiya javobiga «Для данной ТТ не найдены
        активные маршруты доставки») boshqa TASDIQLANGAN yozuvga mos va toifa oilasi boshqa — bu yangi savol (muallif boshqa
        odam bo'lsa ham). Bot so'ragan rasm (ask), geoteg paketi, shu mavzudagi rasm — qo'shimcha."""
        from . import cases
        if (q.stage == "ask" or not q.bot_reply_id or info.reply_to_id != q.bot_reply_id or not (info.ocr_text or "").strip()
                or not (q.answered_by or "").startswith("bot") or q.status != Message.ANSWERED):
            return False
        if cases._fam(cases._cat(q)) != "cvr":
            return False
        raw = "\n".join(x for x in (info.text, info.ocr_text) if x)
        try:
            with engine.no_ai():
                d = engine.decide(raw, q.lang or "uz", text=info.text or "", ocr=info.ocr_text or "", fast=True)
        except Exception:  # noqa: BLE001 — tanish xatosi xabarni yo'qotmasin: odatdagi qo'shimcha
            log.exception("other screen")
            return False
        if d is None or d.needs_human or d.entry is None or d.entry.pk == q.entry_id or d.entry.status != Entry.APPROVED \
                or d.stage not in ("template", "image", "faq"):
            return False
        return systems.detect(info.text or "", info.ocr_text or "", d.entry.title)["category"] in self.SCREEN_CATS

    @staticmethod
    def _other_object(photo_msg, root):
        """Rasm (izoh + OCR) va savolda UZ-kod / zakaz / STIR bor va ular kesishmaydi — boshqa obyekt (AN17 a: yangi savol)."""
        from .tasks import case_keys
        mine = case_keys(f"{photo_msg.text or ''} {photo_msg.ocr_text or ''}")
        theirs = case_keys(f"{root.text or ''} {root.ocr_text or ''}")
        for t, o in (Message.objects.filter(question=root, kind=Message.INFO).exclude(pk=photo_msg.pk)
                     .values_list("text", "ocr_text")[:10]):
            theirs |= case_keys(f"{t or ''} {o or ''}")  # rasmning o'zi (allaqachon qo'shimcha) hisobga kirmaydi
        return bool(mine and theirs and not mine & theirs)

    def _asked_photo(self, info, q, why, mode):
        """AN30: bot so'ragan skrinshot (OCR o'qilgan). Boshqa obyekt (UZ-kod, zakaz) — yangi savol (avvalgidek, AN17 a); aks holda
        o'sha savolga qo'shimcha."""
        if self._other_object(info, q):
            log.info("info %s: so'ralgan rasmda boshqa obyekt -> yangi savol (ildiz %s)", info.pk, q.pk)
            return self._info_to_question(info, q, mode)
        log.info("info %s: rasm savol %s ga qo'shimcha (%s)", info.pk, q.pk, why)
        return self._photo_followup(info, q)

    def _photo_followup(self, info, root):
        """Qo'shimcha rasm: vazifa bo'lsa — vazifaga fayl va «📎 Savol egasidan qo'shimcha» izohi (PRBC sinxroni), yangi vazifa yo'q;
        bot javob bergan va vazifa yo'q — skrin bilan bir marta qayta javob (bo'lmasa — mutaxassisga, _reanswer)."""
        from .models import SupportTask
        task = SupportTask.objects.filter(message=root).exclude(status=SupportTask.SKIPPED).first()
        if task is None and root.status == Message.ANSWERED and root.answered_by == "bot":
            return self._reanswer(root.pk, info.pk)
        return info

    def _family_root(self, q):
        """AN30: bot rasm so'ramagan, lekin izohsiz / qisqa izohli skrinshot (OCR) shu odamning 30 daqiqadagi ochiq MATNLI savoli bilan bir toifa
        oilasida (PRBC yangi nuqta ↔ kirish / dostup; klient / vizit / marshrut) va boshqa obyekt yo'q -> o'sha savol, aks holda None."""
        if not (q.ocr_text or "").strip() or q.media_group_id:
            return None
        got = conversation.asked_photo_root(self.bot, q.chat_id, q.user, q.text, reply_to=q.reply_to_id, now=q.created_at)
        if got is None or (got[0].stage == "ask" and got[0].status == Message.NEW):
            return None
        root = got[0]
        if root.photo_file_id or (root.ocr_text or "").strip():
            return None  # rasmli savoldan keyingi yangi ekran — o'z mantig'i (takror ekran «☝️», boshqa ekran — alohida javob)
        cat = systems.detect(q.text or "", q.ocr_text or "")["category"]
        root_cat = root.category or systems.detect(root.text or "", root.ocr_text or "")["category"]
        if cat in ("", "other") or conversation.photo_family(cat) != conversation.photo_family(root_cat) or self._other_object(q, root):
            return None
        return root

    def _question_to_info(self, q, root):
        """Savol deb olingan skrinshot — ochiq savolning qo'shimchasi (AN30): javob, vazifa yo'q; fayl va OCR o'sha savolga."""
        Message.objects.filter(pk=q.pk).update(kind=Message.INFO, question=root, status=Message.CLOSED, stage="thread", lang=q.lang,
                                               ocr_text=q.ocr_text, alert_text=q.alert_text, photo_path=q.photo_path)
        log.info("savol %s -> savol %s ga qo'shimcha (bir toifa oilasidagi skrinshot)", q.pk, root.pk)
        q.refresh_from_db()
        return self._photo_followup(q, root)

    def _info_to_question(self, info, q, mode):
        """Qo'shimcha xabar yangi savolga aylanadi (odatdagi yo'l: standart + mas'ul + vazifa). Shu odamning 10 daqiqadagi keyingi
        rasmlari (28740, 28741) shu savolga qo'shiladi — ketma-ket 3 rasm bitta savol."""
        from django.core.cache import cache
        key = f"support:newscreen:{info.chat_id}:{info.user_id}"
        if not cache.add(key, info.pk, 600):
            root = Message.objects.filter(pk=cache.get(key) or 0, kind=Message.QUESTION).first()
            if root is not None and root.pk != info.pk:
                Message.objects.filter(pk=info.pk).update(question=root)
                return root
        Message.objects.filter(pk=info.pk).update(kind=Message.QUESTION, question=None, status=Message.NEW, stage="")
        info.refresh_from_db()
        log.info("info %s -> yangi savol (boshqa ekran), ildiz %s", info.pk, q.pk)
        return self.process_question(info, mode)

    DONE_AGAIN = {"uz": "🔁 Bu {code} vazifasi bo'yicha (bajarildi deb yopilgan edi) — vazifa qayta ochiladi, {who} ko'radi.",
                  "ru": "🔁 Это по задаче {code} (была закрыта как выполненная) — задача будет открыта снова, посмотрит {who}."}

    def _done_complaint(self, msg, group, user, text, photo, root):
        """AN32: Done vazifa savoliga shikoyat — yangi savol / Pro-target'ga yo'naltirish emas: o'sha vazifaning takrori (stage «dup»).
        prbc.control.push_status (AN9 a) vazifani qayta ochadi va izoh yozadi («🔁 Yana: …»), ijrochi — vazifaniki (toifa mas'uli emas)."""
        from prbc.models import Task

        from .models import SupportTask
        q, created = Message.objects.get_or_create(
            bot=self.bot, chat_id=msg["chat"]["id"], message_id=msg["message_id"],
            defaults={"group": group, "user": user, "text": text[:4000], "photo_file_id": photo or "", "kind": Message.QUESTION,
                      "status": Message.CLOSED, "stage": "dup", "question": root,
                      "reply_to_id": (msg.get("reply_to_message") or {}).get("message_id"), "reply_to_from": self._reply_from(msg),
                      "lang": engine.detect_lang(text), "source": "live"})
        if not created:
            return q
        self._stamp(q, msg)
        if photo:
            self._album_part(q, msg, "")  # rasm — vazifaga fayl (takror savol fayllari sinxronda)
        st = SupportTask.objects.filter(message=root).first()
        if st is not None and q.pk not in (st.duplicates or []):
            SupportTask.objects.filter(pk=st.pk).update(duplicates=list(dict.fromkeys([*(st.duplicates or []), q.pk]))[-50:])
        t = Task.objects.filter(support_task=st).first() if st is not None else None
        log.info("savol %s: Done vazifa %s ga shikoyat (ildiz %s)", q.pk, getattr(t, "code", "?"), root.pk)
        if t is not None:  # chaqiruv faqat jonli rejimda
            lang = "ru" if q.lang == "ru" else "uz"
            body = self.DONE_AGAIN[lang].format(code=t.code, who=(t.assignee or "mas'ul").split()[0].title())
            self._safe_send(q.chat_id, engine.html.escape(body), reply_to=q.message_id)
        return q

    def _bg(self, method, *args):
        """Og'ir ish (tarmoq, OCR, AI) — worker'da, alohida Handler bilan (holat aralashmasin). Testda/tarixda — darhol."""
        if self.executor is None:
            return getattr(self, method)(*args)

        def run():
            close_old_connections()
            try:
                getattr(Handler(self.bot, self.tg), method)(*args)
            except Exception:  # noqa: BLE001
                log.exception("%s failed", method)
            finally:
                close_old_connections()
        try:
            self.executor.submit(run)
        except RuntimeError:  # pool yopilgan (bot oqimi qayta ishga tushdi) — ish yo'qolmasin
            run()
        return None

    # ---------------------------------------------------------------- suhbat: bitta mavzu, bir nechta xabar
    def on_followup(self, msg, group, user, text, photo, root, act, mode):
        """Ochiq savolning davomi: alohida savol ochilmaydi, xabar suhbatga (savol zanjiriga) yoziladi.

        APPEND — savol hali ishlanmoqda: matn/rasm o'sha savolga qo'shiladi (bitta javob);
        ASK — bot ma'lumot so'ragan edi: javob bilan qayta ishlanadi;
        ATTACH — mutaxassis kutilmoqda: faqat saqlanadi (bot qayta "qabul qilindi" yozmaydi);
        REOPEN — xodim javob bergan, odam hali yozyapti: savol yana "javob kutmoqda";
        REANSWER — bot javob bergan, odam davom etdi: butun suhbat bilan bir marta qayta javob, bo'lmasa mutaxassisga."""
        meaningful = bool(text) and (bool(engine.meaningful(text)) or text.startswith("📍"))
        if act == conversation.APPEND and not self.history:
            if photo:
                return self._album_part(root, msg, text)
            if meaningful and text not in (root.text or ""):
                Message.objects.filter(pk=root.pk).update(text=((root.text or "") + "\n" + text).strip()[:4000])
            return root
        if act == conversation.ASK:
            return self.on_info(msg, group, user, text, photo, root, mode)
        info, created = Message.objects.get_or_create(
            bot=self.bot, chat_id=msg["chat"]["id"], message_id=msg["message_id"],
            defaults={"group": group, "user": user, "text": text[:4000], "photo_file_id": photo or "",
                      "kind": Message.INFO, "question": root, "status": Message.CLOSED, "stage": "thread",
                      "media_group_id": str(msg.get("media_group_id") or ""),
                      "reply_to_id": (msg.get("reply_to_message") or {}).get("message_id"),
                      "source": "history" if self.history else "live"})
        if not created:
            return info
        self._stamp(info, msg)
        if not self.history and mode == MODE_LIVE:
            self._nudge(root, text)  # mutaxassis kutilayotganda «Ответьте … до сих пор» — mas'ulga eslatma (M9)
        if self.history:
            # tarix: har bir xabar suhbatda saqlanadi (Telegram vaqti bilan); mazmunli matn savolga ham qo'shiladi —
            # xodim javobi butun suhbat bo'yicha o'rganiladi
            Message.objects.filter(pk=info.pk).update(created_at=self.when(msg))
            if act == conversation.APPEND and meaningful and text not in (root.text or ""):
                Message.objects.filter(pk=root.pk).update(text=((root.text or "") + "\n" + text).strip()[:4000])
        if photo:
            self._album_part(root, msg, "")  # fayl savolga biriktiriladi (panelda, tasdiqlashda va vazifada ko'rinadi)
        if act == conversation.REOPEN:
            if root.resolution == Message.YES and not self.history and not resolution.is_final(root):
                resolution.mark(root, Message.NO, "savol egasi")  # yopilgan edi — shikoyat yo'qolmasin: eslatma, «Javob kutmoqda» (AN2 b)
            if Message.objects.filter(pk=root.pk, status=Message.ANSWERED).update(status=Message.ESCALATED) and mode == MODE_LIVE:
                self._reopen_task(root.pk)  # bot javobi yetmadi — mas'ulga PRBC vazifasi (avval ochilmagan bo'lsa)
        elif act == conversation.REANSWER and mode == MODE_LIVE:
            self._bg("_reanswer", root.pk, info.pk)
        return info

    def _reopen_task(self, root_id):
        """Qayta ochilgan savol: AI'siz — yozuv va toifa mas'uli bo'yicha vazifa (decide_task qoidalari, EXT'ga yo'q)."""
        try:
            from . import tasks
            root = Message.objects.select_related("group", "entry").get(pk=root_id)
            with engine.group_profile(root.group if root.group_id else None):
                tasks.maybe_create(root, self._root_decision(root), self.tg)
        except Exception:  # noqa: BLE001 — vazifa xatosi suhbatni to'xtatmasin
            log.exception("reopen task failed")

    @staticmethod
    def _root_decision(root, d=None):
        """Davomdan keyin odamga o'tgan savol vazifasi — ildizning yozuvi va toifa egasi bo'yicha (EXT bo'lsa — vazifa yo'q), davom
        matnidagi AI taxmini (birinchi liniya) emas: AN36 — 28877 / 28941 «Навоий sr3», «@anarbekoov Korinmadi» dan keyin Pro-target
        ishi Xusniddinga tushgan. Jonli kartada 1C tomoni kamchiligi — 1C tomoni egasi (AN16). Ildiz toifasiz va yozuvsiz — d."""
        if d is not None and root.entry_id is None and not root.category:
            return d
        dd = engine.Decision("", root.entry if root.entry_id else None, 0, "", True, [])
        engine.apply_owner(dd, root.text or "", root.ocr_text or "")
        if engine.ONEC_SIDE_RX.search(root.answer_text or "") and not ext_wait(root):
            m = engine.onec_side_owner()
            if m is not None:
                dd.responsible, dd.owner = [engine._person(m)], True
        if engine.operators_now():
            engine._no_ext(dd, root.text or "", root.ocr_text or "")
        return dd

    def _reanswer(self, root_id, info_id):
        """Bot javobidan keyin odam davom etdi ("нету его, там только 400"): butun suhbat bilan AI qayta javob beradi.
        Bir savolga bir marta; AI ishonmasa yoki yana yozilsa — savol mutaxassisga o'tadi."""
        root = Message.objects.select_related("user", "group").get(pk=root_id)
        with engine.group_profile(root.group if root.group_id else None):
            return self._reanswer_in(root, info_id)

    def _reanswer_in(self, root, info_id):
        info = Message.objects.get(pk=info_id)
        settings = self.settings
        if root.status != Message.ANSWERED or root.answered_by != "bot":
            return None
        # «o'sha holat» javobidan keyin agent yana yozdi — hal bo'lmagan: AI qayta javob bermaydi, mas'ulga (AN37 (2))
        first = not root.staff_replies.filter(kind=Message.INFO, stage="re").exists() and not is_repeat_short(root.answer_text)
        Message.objects.filter(pk=info.pk).update(stage="re" if first else "thread")
        lang = engine.detect_lang(info.text or root.text)
        d = None
        if first:
            self.tg.typing(root.chat_id)
            raw = "\n".join(x for x in (root.text, info.text) if x)
            d = engine.followup(raw, lang, conversation.context(root), asker=_asker(root), previous=root.answer_text,
                                ocr="\n".join(x for x in (root.ocr_text, info.ocr_text) if x), entry=root.entry)
        if d is not None and not d.needs_human and d.text and engine.allowed(d, settings):
            body = engine.to_html(self._script(root, d.text), "" if settings.answer_test_note else settings.signature)
            if settings.answer_test_note:
                body += review.note_html(engine.detect_lang(info.text or root.text))
            buttons = review.buttons(root, settings)
            sent = self._safe_send(root.chat_id, body, reply_to=info.message_id, buttons=buttons)
            if sent:
                Message.objects.filter(pk=root.pk).update(answer_text=d.text, answered_at=timezone.now(), stage="ai",
                                                          bot_reply_id=sent.get("message_id"), confidence=d.confidence,
                                                          reply_html=body, collapsed_at=None)
                if d.entry is not None and self._bare(root):  # toifasiz ildiz: javob tuzilgan yozuv va uning toifasi (AN17 d)
                    Message.objects.filter(pk=root.pk).update(entry=d.entry)
                    systems.apply(root, d.entry, save=True)
            return sent
        # bot yordam bera olmadi — mutaxassis butun suhbatni ko'radi
        Message.objects.filter(pk=root.pk).update(status=Message.ESCALATED)
        root.status = Message.ESCALATED
        if settings.escalation_ack:
            ack = ("Понятно — специалист посмотрит 🙌" if lang == "ru" else "Tushunarli — mutaxassis ko'rib chiqadi 🙌")
            self._safe_send(root.chat_id, engine.html.escape(ack), reply_to=info.message_id)
        d = d or engine.Decision("", None, 0, "", True, [])
        if d.claim:
            Message.objects.filter(pk=root.pk).update(timing={**(root.timing or {}), "claim": 1})
        if settings.drafts_to_admin:
            self._send_draft(root, d, escalated=True)
        try:
            from . import tasks
            tasks.maybe_create(root, self._root_decision(root, d), self.tg)
        except Exception:  # noqa: BLE001
            log.exception("followup task failed")
        return None

    def process_question(self, q, mode, skip_ask=False):
        t0 = time.monotonic()
        marks = {}
        from prbc import actions as prbc_actions
        try:
            # PRBC amallari: guruh cheklovi va jurnal shu savol bo'yicha (prbc.actions.context, L2-1)
            with engine.group_profile(q.group if q.group_id else None), \
                    prbc_actions.context(question=q.pk, group=q.group_id) as act_ctx, stopwatch.collect() as spans:
                try:
                    res = self._process_question(q, mode, skip_ask, marks)
                finally:
                    marks.update({f"d_{k}": v for k, v in spans.items()})  # decide ichidagi bosqichlar (AN10)
                if act_ctx["want"] and mode == MODE_LIVE and not self.history:
                    self._propose_actions(q, act_ctx["want"])
                return res
        finally:
            pg = getattr(self, "progress", None)
            if pg is not None and not marks.get("deferred"):
                pg.stop()
            marks["work"] = int((time.monotonic() - t0) * 1000)
            try:
                # AN71 (c): 30445 — 16:12 dagi birinchi ishlov o'lchovi 16:22 dagi qayta ishlovda (begona rasm) ustidan yozilgan, 10 daqiqa
                # jimlik sababini aniqlab bo'lmadi. Endi birinchi o'lchov «first» da qoladi va har savol natijasi jurnalga yoziladi
                old = Message.objects.filter(pk=q.pk).values_list("timing", flat=True).first() or {}
                new = {**getattr(self, "timing", {}), **marks}
                if old.get("work") is not None:
                    new["first"] = old.get("first") or {k: v for k, v in old.items() if k != "first"}
                Message.objects.filter(pk=q.pk).update(timing=new)
                cur = Message.objects.filter(pk=q.pk).values_list("stage", "status", "bot_reply_id").first() or ("", "", None)
                log.info("savol %s: stage=%s status=%s javob=%s %d ms", q.pk, cur[0] or "-", cur[1], "ha" if cur[2] else "yo'q", marks["work"])
            except Exception:  # noqa: BLE001 — o'lchov javobni to'xtatmasin
                pass

    def _process_question(self, q, mode, skip_ask, marks):
        settings = self.settings
        unapproved = mode in (MODE_SHADOW, MODE_COLLECT)
        media, image, deferred_ocr = None, None, False
        tick = t_start = time.monotonic()
        self._t_reply, self._send_tries = None, 0
        self._ocr_future, self._ocr_media = None, None
        pg = self.progress = Progress(self.tg, q, mode == MODE_LIVE and settings.progress_messages and not self.history,
                                      existing=(q.timing or {}).get("ph"))
        if pg.enabled:
            q.lang = engine.lang_for(q)
            t_pg = time.monotonic()
            pg.begin()  # har bir savolga darhol reply va animatsiya
            marks["m_begin"] = int((time.monotonic() - t_pg) * 1000)  # AN59: «media» ichida — oraliq xabar yuborish

        def mark(name):
            nonlocal tick
            now = time.monotonic()
            marks[name] = marks.get(name, 0) + int((now - tick) * 1000)
            tick = now
        if q.photo_file_id:
            pg.phase("photo")
            media = self._fetch_media(q, deadline=self._media_deadline(q, mode))
            dl = self._last_download()
            if dl:  # AN59: «media» nimadan iborat — getFile, yuklash, urinishlar, muddat o'tdimi
                marks.update({f"m_{k}": v for k, v in dl.items()})
                if dl.get("late"):
                    log.warning("savol %s: rasm %s s da yuklanmadi — javob matn bo'yicha (getFile %s ms, yuklash %s ms)",
                                q.pk, self._media_deadline(q, mode), dl.get("file", "-"), dl.get("dl", "-"))
            if (media and media.kind == Media.PHOTO and settings.ocr_enabled and not q.ocr_text and not media.ocr_text
                    and not self.history and self._bg_ocr()):
                # AN10 (2): to'liq matn rasm yuklangan zahoti fonda — tanish, qizil yozuv va AI bilan parallel
                # (izoh kutilsa (defer) ham davom etadi, qayta ishlashda o'sha natija olinadi)
                self._ocr_future, self._ocr_media = self._start_ocr(q, media), media.pk
        images, photos = [], []
        t_match = time.monotonic()
        if media and settings.image_match:
            # albomdagi HAR BIR rasm alohida tanib olinadi (turli mavzudagi ekranlar bo'lishi mumkin)
            photos = sorted(Media.objects.filter(message=q, kind=Media.PHOTO).exclude(dhash="")[:10], key=_album_order)
            # bazadan qayta olingan nusxa o'rniga — xotiradagi obyekt (slim rasmning baytlari shunda; aks holda OCR bo'sh)
            photos = [media if m.pk == media.pk else m for m in photos]
            best = None
            for idx, m in enumerate(photos):
                entry, dist, _ex = vision.match(m, settings.image_threshold, include_unapproved=unapproved)
                if entry and engine.visible(entry):
                    images.append((entry, vision.confidence(dist), idx))
                    if best is None or dist < best[1]:
                        best, media = (entry, dist), m
            if best:
                image = (best[0], vision.confidence(best[1]))
            marks["m_match"] = int((time.monotonic() - t_match) * 1000)  # AN59: ekranni tanish
        removal = bool(q.photo_file_id) and outlet_remove(q.text)  # AN58: izohli rasm (29995) — matnli so'rovlar avvalgidek
        if removal and images:
            # AN58: «o'chirib bering» + nuqta kartasi — rasm turi bo'yicha javob emas (29995 → 2372 aksiya); ekran faqat OCR uchun
            images, image = [], None
            marks["remove"] = 1
        mark("media")
        if (not (q.text or "").strip() and media is not None and not images and (settings.merge_window or 0)
                and mode == MODE_LIVE and getattr(self, "defer", None) and not q.media_group_id):
            marks["ph"] = pg.id  # izoh kutilyapti — animatsiya davom etadi, qayta ishlashda o'sha xabar ishlatiladi
            self.defer()  # ekran tanilmadi — izoh kelishini 3 s kutamiz (worker band bo'lmaydi), keyin qayta ishlanadi
            marks["deferred"] = 1
            return q
        q.lang = engine.lang_for(q)
        if mode == MODE_LIVE:
            self.tg.typing(q.chat_id)
        d = None
        if (self._ocr_future is None and media and media.kind == Media.PHOTO and settings.ocr_enabled and not q.ocr_text
                and not media.ocr_text and not self.history and self._bg_ocr()):
            # albomda tanilgan boshqa rasm tanlangan bo'lsa — o'sha rasmning matni fonda
            self._ocr_future, self._ocr_media = self._start_ocr(q, media), media.pk
        if media and media.kind == Media.PHOTO and settings.ocr_enabled and not q.alert_text and not self.history:
            self._alert(q, media)  # qizil xato yozuvi: bor bo'lsa — javob shu bo'yicha, tez yo'l emas
            mark("alert")
        leader = engine.is_leader(q.user)
        if media and media.kind == Media.PHOTO and not q.ocr_text:
            strong = engine.substantive(q.text) and not q.alert_text and not engine.symptom_only(q.text)  # AN62 (b): sababi ekranda
            # OCR'siz tez javob faqat ekran deyarli aynan bir xil bo'lsa: o'xshash xato oynalari (bir xil dizayn, boshqa
            # matn) adashtirmasin — aks holda avval ekrandagi matn o'qiladi (1–2 s) va matn hal qiladi
            exact = image and image[1] >= SURE_IMAGE
            if strong or (exact and not image[0].extract and len({e.pk for e, _c, _i in images}) == 1):
                # tez yo'l: aniq matnli savol yoki tanilgan ekran — OCR'ni kutmasdan javob, OCR keyin (tahlil uchun)
                d = engine.decide(q.text or "", q.lang, allow_unapproved=unapproved, text=q.text, images=images, fast=True,
                                  leader=leader, live=not self.history)
                deferred_ocr = d is not None and mode == MODE_LIVE
                mark("decide")
            if settings.ocr_enabled and not deferred_ocr:
                if mode == MODE_LIVE and not self.history and engine.substantive(q.text):
                    # AN10 (2): matnli savolda to'liq OCR ko'pi bilan OCR_TEXT_WAIT kutiladi (29344: 10,9 s) — u rasm yuklangan
                    # zahoti fonda boshlangan; ulgurmasa javob matn (va qizil yozuv) bo'yicha, OCR javobdan keyin (tahlil uchun).
                    # Umuman kutmaslik bo'lmaydi: «Кушиб беринг Навоий СР3» + moderatsiya ekrani — javob faqat ekran matnidan
                    pg.phase("photo")
                    deferred_ocr = not self._ocr_wait(q, media, OCR_TEXT_WAIT)
                    mark("ocr")
                elif mode == MODE_LIVE and not self.history and (images or (q.alert_text and (q.text or "").strip())):
                    # AN53 / AN59: izohsiz (yoki alomatli) rasm — to'liq OCR ko'pi bilan OCR_PHOTO_WAIT (30068: 25,3 s); ulgurmasa —
                    # tanilgan ekran (yoki matn + qizil yozuv) bo'yicha javob, OCR javobdan keyin (tahlil uchun). Hech narsa yo'q — kutiladi
                    pg.phase("photo")
                    deferred_ocr = not self._ocr_wait(q, media, OCR_PHOTO_WAIT)
                    if deferred_ocr:
                        marks["ocr_late"] = 1
                        log.warning("savol %s: OCR %s s da tugamadi — javob ekran turi / qizil yozuv bo'yicha", q.pk, OCR_PHOTO_WAIT)
                    mark("ocr")
                else:
                    pg.phase("photo")
                    self._ocr(q, media)
                    mark("ocr")
        if d is None and media is not None and not images and mode == MODE_LIVE and not self.history:
            root = self._family_root(q)
            if root is not None:  # AN30: o'sha toifa oilasidagi skrinshot — ochiq savolga qo'shimcha, yangi savol / vazifa emas
                pg.drop()
                return self._question_to_info(q, root)
        if d is None:
            raw = "\n".join(x for x in (q.text, q.ocr_text) if x).strip()
            if not raw and not images:
                pg.drop()
                q.status = Message.IGNORED
                q.save()
                return q
            q.lang = engine.lang_for(q)
            pg.phase("think")
            d = engine.decide(raw, q.lang, allow_unapproved=unapproved, text=q.text, ocr=q.ocr_text, images=images,
                              asker=_asker(q), fast=True, alert=q.alert_text, leader=leader, live=not self.history)  # avval tez (shablon/baza)
            if d is None and self.history:
                # tarix: eski savolga AI taklifi kerak emas (o'rganish xodimning haqiqiy javobidan) — tez va
                # AI kunlik limiti jonli guruhlardagi javoblar uchun qoladi
                d = engine.Decision("", None, 0, "", True, [])
            if d is None:
                pg.phase("write")  # AI kutilayotganda matn almashib turadi
                from zona.ai.providers import deadline as _ai_deadline, track as _ai_track
                # bitta savolga AI jami: jonli — live_ai_seconds (AN10 (2): butun zanjir 8 s, 29344 da 25,4 s edi), boshqa
                # rejimda AI_QUESTION_SECONDS (ichki chaqiruvlar ham shu muddat ichida; AN10: 28677 — 62 s)
                limit = engine.live_ai_seconds() if mode == MODE_LIVE else engine.AI_QUESTION_SECONDS
                tried = []
                try:
                    with _ai_deadline(limit), _ai_track() as tried:
                        d = engine.decide(raw, q.lang, allow_unapproved=unapproved, text=q.text, ocr=q.ocr_text, images=images,
                                          asker=_asker(q), alert=q.alert_text, leader=leader, live=not self.history)
                finally:
                    pg.stop()
                    if tried:
                        marks["d_ai_models"] = tried[:10]  # [model, ms, javob berdimi] — har urinish (AN10 (2) o'lchovi)
            mark("decide")
        if len(photos) <= 1 and not removal:  # AN58: o'chirish so'rovidagi rasm boshqa javobning namunasi bo'lib qolmasin
            self._autolabel(media, d)
        try:
            self._t_start = t_start
            if mode == MODE_LIVE and not self.history:
                acc = self._notice(q, d)  # AN76 (b): ommaviy holat e'loni (kalit so'z) — e'lon matni, vazifa yo'q
                if acc is None:
                    acc = self._promo_mass(q, d)  # AN76 (a): shu aksiya bo'yicha guruhda xodim javob bergan — o'sha javob, vazifaga takror
                if acc is None:
                    acc = self._outlet_access(q, d)  # «yangi tochka qo'sha olmayapman» — PRBC ruxsatlari (prbc.access)
                if acc is None:
                    acc = self._existing_outlets(q, d, skip_ask)  # «ИНН уже есть в 1С» — 1C'dagi nuqtalar (prbc.existing)
                if acc is None:
                    acc = self._my_requests(q, d)  # «ariza qachon o'tadi» — kodsiz: agentning o'z arizalari (prbc.mine)
                if acc is None:
                    acc = self._my_route(q, d)  # «19 nuqta o'rniga 4», «marshrut tugagan» — 1C marshrut (prbc.routes)
                if acc is None:
                    acc = self._prbc_lookup(q, d, skip_ask, "dupes")  # «dublikat ariza» — PRBC'dagi takror arizalar
                if acc is None:
                    acc = self._prbc_lookup(q, d, skip_ask, "address")  # «tuman tanlab bo'lmayapti» — lokatsiya bo'yicha
                if acc is None:
                    acc = self._order_status(q, d, skip_ask)  # «zakaz №… отменен» — 1C'dagi holati (onec.orders)
                if acc is None:
                    acc = self._stock_check(q, d, skip_ask)  # «недостаточно остатка», «tovar yo'q» — 1C qoldiq (onec.stock)
                if acc is None:
                    acc = self._promo_check(q, d, skip_ask)  # aksiya so'rovi: yetishmagan ma'lumot (support.promo)
                mark("acc")  # AN40 (3): PRBC / 1C tekshiruvlari — «send» (Telegram'ga javob) dan alohida
                if acc == "asked":
                    return q
                if acc is not None:
                    d = acc
            if hasattr(self.tg, "stats_begin"):
                self.tg.stats_begin()  # PM 15.12: «send» ichidagi Telegram vaqti (s_net / s_wait / s_calls), qolgani — bot ichi
            if removal and not (d.entry is not None and REMOVE_RX.search(" ".join([d.entry.title or "", *(d.entry.triggers or [])]))):
                # AN58: standart («Nuqtani o'chirish», mas'ul supervayzer) tasdiqlanguncha — uzatish, vazifasiz, mas'ul belgilanmaydi
                d = engine.Decision("", None, 0, "", True, [], note=("o'chirish so'rovi — standart yo'q, uzatish vazifasiz (AN58). "
                                                                     + (d.note or ""))[:300])
                d.no_task = True
            if d.stage == "ai" and not d.needs_human and d.entry is None and _order_delete(q.text):
                # AN65: zakazni o'chirish so'rovi — AI javobi (qoldiq, umumiy maslahat) yechim emas: mas'ulga, «bot hal qildi» emas
                d.needs_human, d.note = True, ("zakazni o'chirish so'rovi — mas'ulga (AN65). " + (d.note or ""))[:300]
            if mode == MODE_LIVE and not self.history:
                d = mass_incident(q, d, self.settings)  # AN57: guruhda bir standart bo'yicha ≥ N savol — ommaviy holat
                d = task_followup(q, d)  # AN67 (d) / AN54 (i): muallifning shu mavzudagi vazifasi — qayta ochish / takror
                d = open_task_repeat(q, d)  # AN57 (a): 3-marta shu standart, vazifa ochiq — qisqa «TASK-… da»
                d = repeat_complaint(q, d)  # «Yana shuqa bo'lyapti» — bir xil standart qayta: mas'ulga (28652 → 28675)
            if getattr(d, "notice", 0):
                marks["notice"] = d.notice  # AN76 (b): e'lon matni berildi
            if getattr(d, "mass_ans", 0):
                marks["mass_ans"] = d.mass_ans  # AN76 (a): xodim javobi qayta berildi (bajarilgan vazifa shu sabab qayta ochilmaydi)
            if d.claim and d.needs_human:
                marks["claim"] = 1  # AI bajarilmagan ishni tasdiqlagan — javob o'rniga odamga (ertalabki hisobotda soni)
            res = self._respond(q, d, mode, skip_ask)
            if getattr(self, "_t_reply", None):
                marks["reply"] = int((self._t_reply - t_start) * 1000)  # qayta ishlash boshidan guruhga javob ketguncha
            if getattr(self, "_send_tries", 0):
                marks["send_tries"] = self._send_tries  # AN40 (3): javob nechta Telegram urinishida yetdi
            st = self.tg.stats_end() if hasattr(self.tg, "stats_end") else None
            if isinstance(st, dict):
                marks.update({f"s_{k}": v for k, v in st.items() if v})
            mark("send")
            if mode == MODE_LIVE and q.stage not in ("dup", "ask"):
                from . import tasks
                tasks.maybe_create(q, d, self.tg)  # PRBC vazifasi: mas'ulga eslatma (bot o'zi yozadi)
            return res
        finally:
            if deferred_ocr and settings.ocr_enabled:
                self._ocr(q, media)
                Message.objects.filter(pk=q.pk).update(ocr_text=q.ocr_text, alert_text=q.alert_text)

    def _outlet_access(self, q, d):
        """«Yangi tochka qo'sha olmayapman»: bot PRBC'da xodimning 4 shartini tekshiradi va to'g'rilaydi (prbc.access).
        Qaytaradi: None — bu savol emas / o'chiq (oddiy oqim); "asked" — pozivnoy so'raldi; yoki yangi Decision."""
        try:
            from prbc import access, binding
            u = q.user
            r = binding.handle(q.text or "", q.ocr_text or "", tg_id=u.tg_id if u else None,
                               username=u.username if u else "", name=(u.real_name or u.name) if u else "",
                               lang=q.lang, question=q.pk)
            if r is not None and r.kind == "contact":
                return self._bind_ask(q, r)
            if r is None:  # «Account is disabled» — akkaunt to'xtatilgan: sababi va sanasi PRBC'dan (prbc.disabled)
                from prbc import disabled
                r = disabled.handle(q.text or "", q.ocr_text or "", tg_id=u.tg_id if u else None, lang=q.lang,
                                    question=q.pk)
            if r is None:
                r = access.handle(q.text or "", q.ocr_text or "", tg_id=u.tg_id if u else None,
                                  username=u.username if u else "",
                                  group_title=q.group.title if q.group_id else "", lang=q.lang, asked=q.stage == "ask",
                                  question=q.pk)
            if r is None:  # «PRBC'da vazifalar ko'rinmayapti», «PRBC chat ochilmayapti» — modul ruxsati (prbc.modules)
                from prbc import modules
                r = modules.handle(q.text or "", q.ocr_text or "", tg_id=u.tg_id if u else None,
                                   username=u.username if u else "", lang=q.lang, question=q.pk)
        except Exception:  # noqa: BLE001 — tekshiruv qo'shimcha: xatosi javobni to'xtatmasin
            log.exception("PRBC ruxsat tekshiruvi")
            return None
        if r is None:
            return None
        if r.kind == "ask":
            if self.timed_out:
                return None  # so'ralgan, muddatda javob yo'q — qayta so'ralmaydi, oddiy oqim (AN21)
            body = engine.to_html(r.text)
            head = engine.mention_html(q.user) + ", " if self.settings.mention_asker and q.user else ""
            sent = self._pg().finish(head + body) or self._safe_send(q.chat_id, head + body, reply_to=q.message_id)
            from . import clarify
            q.stage, q.status, q.answer_text, q.next_ask_at = "ask", Message.NEW, r.text, clarify.ask_deadline()
            if sent:
                q.bot_reply_id = sent.get("message_id")
            q.save()
            return "asked"
        if r.kind == "escalate":
            # AN54 (a) / (f): 29857, 30064, 30091 — karta «avtomatik bog'lab bo'lmaydi … IT mutaxassisi ko'rib chiqadi» bilan tugagan, savol
            # toifasiz va mas'ulsiz qolgan, vazifa ochilmagan. Endi toifa login, mas'ul — kirish toifasi egasi (Xusniddin), vazifa darhol
            m = engine.category_owner("login", group=q.group if q.group_id else None)
            resp = [engine._person(m)] if m is not None and getattr(m, "level", "") != "EXT" else list(d.responsible)
            if not q.category:
                Message.objects.filter(pk=q.pk).update(category="login")
                q.category = "login"
            out = engine.Decision("prbc", None, 100, r.text, True, resp, note=r.note, live=r.text)
            out.owner = bool(resp) and m is not None
            return out
        return engine.Decision("prbc", None, 100, r.text, False, [], note=r.note)

    @staticmethod
    def _reply_from(msg):
        """Reply qilingan xabar muallifining Telegram ID'si (yoki None)."""
        return ((msg.get("reply_to_message") or {}).get("from") or {}).get("id")

    def _bot_message_question(self, chat_id, message_id):
        """Botning saqlanmagan xabari (uzatish, «hal bo'ldimi?», tuzatish, eslatma) qaysi savol haqida — telegram.Client.send eslab
        qolgan reply zanjiri bo'yicha (3 kun); topilmasa None."""
        from .telegram import replied_to
        mid = message_id
        for _ in range(4):
            mid = replied_to(chat_id, mid)
            if not mid:
                return None
            m = Message.objects.filter(bot=self.bot, chat_id=chat_id, message_id=mid).select_related("question").first()
            if m is not None:
                q = m if m.kind == Message.QUESTION else m.question
                return q if q is not None and q.kind == Message.QUESTION else None
        return None

    def _staff_thread_root(self, chat_id, user, msg):
        """AN42: reply qilingan (bazada saqlanmagan) xabar muallifi xodim — savol egasining 3 kun ichidagi, shu xodim ishtirok etgan
        oxirgi savoli (29029: Eldarning 461-xabari, Eldar 28856 zanjirida 452 da javob bergan) yoki None."""
        from django.db.models import Q
        fr = (msg.get("reply_to_message") or {}).get("from") or {}
        if not fr.get("id") or fr.get("is_bot") or user is None or fr["id"] == user.tg_id:
            return None
        staff = TgUser.objects.filter(tg_id=fr["id"]).first()
        if staff is not None and not staff.is_staff:
            return None  # boshqa agentning xabari — avvalgidek alohida savol
        # muallif bazada yo'q (prod 29029: 461 muallifi 9136836377 hech qachon yozmagan) — savol egasining xodim javob bergan
        # savoli; davom faqat «нету / как исправить» belgisi bilan (_case_continues)
        cond = Q(staff_replies__user=staff) if staff is not None else Q(staff_replies__kind__in=[Message.STAFF, Message.CLARIFY])
        since = timezone.now() - timezone.timedelta(days=self.CONTINUE_DAYS)
        return (Message.objects.filter(bot=self.bot, chat_id=chat_id, user=user, kind=Message.QUESTION, created_at__gte=since)
                .filter(cond).exclude(stage="dup").exclude(status=Message.IGNORED).order_by("-created_at").first())

    def _reply_author(self, msg, sender):
        """Bot saqlamagan xabarga reply — muallif: "self" (o'zi), "other" (boshqa agent), "" (noma'lum, bot yoki xodim)."""
        fr = (msg.get("reply_to_message") or {}).get("from") or {}
        if not fr.get("id"):
            return ""
        if fr["id"] == sender.get("id"):
            return "self"
        if fr.get("is_bot"):
            return ""
        tu = TgUser.objects.filter(tg_id=fr["id"]).first()
        return "" if tu is not None and tu.is_staff else "other"

    def _ask_once(self, q, d, text):
        """Bot ma'lumot so'raydi (bir marta): guruhga yozadi, savol «ask» bosqichida — javob kelgach qayta ishlanadi."""
        from . import systems
        head = engine.mention_html(q.user) + ", " if self.settings.mention_asker and q.user else ""
        body = head + engine.to_html(text)
        sent = self._pg().finish(body) or self._safe_send(q.chat_id, body, reply_to=q.message_id)
        from . import clarify
        q.stage, q.status, q.answer_text, q.entry, q.confidence = "ask", Message.NEW, text, d.entry, d.confidence
        q.next_ask_at = clarify.ask_deadline()  # agent javob bermasa — bor ma'lumot bilan mas'ulga (AN21 a)
        systems.apply(q, d.entry)
        if sent:
            q.bot_reply_id = sent.get("message_id")
        q.save()
        return "asked"

    def _existing_outlets(self, q, d, skip_ask):
        """«Этот ИНН/ПИНФЛ уже есть в 1С» (prbc.existing, KOORDINATSIYA 3d P2): STIR bo'yicha 1C'dagi kontragent va
        nuqtalari (turi, faolligi, kimning marshrutida) — javob boshiga; STIR yo'q bo'lsa — bir marta so'raladi.
        Qaytaradi: None — bu holat emas / PRBC javob bermadi; "asked"; yoki Decision."""
        try:
            from prbc import existing
            r = existing.handle(q.text or "", q.ocr_text or "", q.lang, d.entry.title if d.entry is not None else "",
                                asked=skip_ask or q.stage == "ask")
        except Exception:  # noqa: BLE001 — tekshiruv qo'shimcha: xatosi javobni to'xtatmasin
            log.exception("1C'dagi nuqtalar")
            return None
        if r is None:
            return None
        if r.kind == "ask":
            return self._ask_once(q, d, r.text)
        return self._with_card(d, r.text, r.note)

    def _prbc_lookup(self, q, d, skip_ask, kind):
        """PRBC o'qish (KOORDINATSIYA 3d P5 / P6, T5): «dupes» — shu STIR bo'yicha takror arizalar (prbc.dupes); «address» —
        yuborilgan lokatsiya bo'yicha viloyat / tuman (prbc.address). Ma'lumot yo'q bo'lsa — bir marta so'raladi.
        Qaytaradi: None — bu holat emas / PRBC javob bermadi; "asked"; yoki Decision."""
        if d.stage == "prbc" or d.live:
            return None
        try:
            if kind == "dupes":
                from prbc import dupes as mod
            else:
                from prbc import address as mod
            r = mod.handle(q.text or "", q.ocr_text or "", q.lang, asked=skip_ask or q.stage == "ask")
        except Exception:  # noqa: BLE001 — tekshiruv qo'shimcha: xatosi javobni to'xtatmasin
            log.exception("PRBC %s", kind)
            return None
        if r is None:
            return None
        if r.kind == "ask":
            return self._ask_once(q, d, r.text)
        return self._with_card(d, r.text, r.note)

    @staticmethod
    def _with_card(d, card, note, stage="prbc"):
        """PRBC / 1C jonli kartasi javob boshiga: bot javobi bo'lsa — ustiga, bo'lmasa karta o'zi javob."""
        if d.text and not d.needs_human:  # shablon («marshrutingizga qo'shib olasiz») yoki PRBC ariza kartasi — ostida
            d.text, d.live = f"{card}\n\n{d.text}", card
            d.note = (note + ". " + d.note)[:300]
            return d
        return engine.Decision(stage, None if d.draft else d.entry, 100, card, False, list(d.responsible), note=note, live=card)

    def _order_status(self, q, d, skip_ask):
        """«Zakaz №254966 отменен», «359649/1 отклонен» (onec.orders, KOORDINATSIYA 1C-2): 1C'dagi holati. Raqam yo'q —
        bir marta so'raladi; bekor/rad yoki «ilovada отменен, 1C'da joyida» — mas'ul belgilanadi. None — 1C ulanmagan."""
        try:
            from onec import orders
            standard = d is not None and d.entry is not None and not d.needs_human
            r = orders.handle(q.text or "", q.ocr_text or "", q.lang, asked=skip_ask or q.stage == "ask",
                              user_id=q.user_id, live=not self.history, standard=standard)
        except Exception:  # noqa: BLE001 — tekshiruv qo'shimcha: xatosi javobni to'xtatmasin
            log.exception("1C zakaz holati")
            return None
        if r is None:
            return None
        if r.kind == "ask":
            if not d.needs_human and d.entry is not None:
                return None  # bot aniq standart topgan («Заказ не оформлен: остаток» va h.k.) — raqam so'ralmaydi
            return self._ask_once(q, d, r.text)
        if r.incident == "follow" and not self.history:
            # hodisaga yozgan odamning davom xabari — alohida savol emas: o'sha hodisa savoliga qo'shimcha (PM 16:45)
            root = (Message.objects.filter(bot=self.bot, chat_id=q.chat_id, user_id=q.user_id, kind=Message.QUESTION, stage="onec",
                                           created_at__gte=timezone.now() - timezone.timedelta(seconds=orders.INCIDENT_WINDOW))
                    .exclude(pk=q.pk).order_by("-created_at").first())
            if root is not None:
                Message.objects.filter(pk=q.pk).update(kind=Message.INFO, question=root, status=Message.CLOSED, stage="thread")
                self._safe_send(q.chat_id, engine.html.escape(r.text), reply_to=q.message_id)
                return "asked"
        if r.incident == "first" and self.bot.admin_chat_id:
            # M5a: bir soatda 3+ agent raqamsiz «zakazlar отменен» deb yozdi — BITTA hodisa, mas'ulga bitta xabar
            self._safe_send(self.bot.admin_chat_id, engine.html.escape(
                f"⚠️ Hodisa: bir soatda {orders.INCIDENT_N}+ ta «zakazlar statusi отменен» xabari (turli agentlar). "
                f"Keyingilariga bot «ma'lum, tekshirilyapti» deb javob beradi. Oxirgisi: {(q.text or '')[:120]}"))
        if r.app_cancel_ok and orders.mass_event() and self.bot.admin_chat_id:
            # 26.11 kabi: bir soatda ≥3 agent «отменен» deb yozdi, 1C'da zakazlar joyida — ProTarget tomonidagi holat
            self._safe_send(self.bot.admin_chat_id, engine.html.escape(
                f"⚠️ Bir soatda {orders.MASS_N}+ ta «zakaz отменен» savoli — 1C'da zakazlar joyida (yig'ilgan/yetkazilgan). "
                f"Ilovadagi xabar ProTarget tomonidan, Pro-target'ga ayting. Oxirgisi: {', '.join(s for s, _ in r.found)}"))
        out = self._with_card(d, r.text, "1C: zakaz holati", stage="onec")
        if r.escalate:
            out.needs_human = True  # bekor/rad yoki ProTarget xabari — mas'ul (toifa egasi) belgilanadi, 1C kartasi ustida
        return out

    def _stock_check(self, q, d, skip_ask):
        """«Заказ не оформлен: недостаточно остатка» (1C-1) va «tovar programmada yo'q» (1C-3) — onec.stock: 1C'dagi
        qoldiq (va ombor aniq bo'lsa narx). Narx 0 / qoldiq 0 — mas'ul belgilanadi. None — 1C ulanmagan / kesh yo'q."""
        try:
            from onec import stock
            r = stock.handle(q.text or "", q.ocr_text or "", q.lang, asked=skip_ask or q.stage == "ask")
        except Exception:  # noqa: BLE001 — tekshiruv qo'shimcha: xatosi javobni to'xtatmasin
            log.exception("1C qoldiq")
            return None
        if r is None:
            return None
        if r[0] == "ask":
            if not d.needs_human and d.entry is not None:
                return None  # bot aniq standart topgan — tovar kodi so'ralmaydi
            return self._ask_once(q, d, r[1])
        out = self._with_card(d, r[0], "1C: qoldiq / tovar", stage="onec")
        if r[1]:
            out.needs_human = True  # narx yo'q / qoldiq 0 — toifa mas'uli (Saidabror) belgilanadi
        return out

    def _my_requests(self, q, d):
        """«Ariza moderatsiyada qachon o'tadi» — kodsiz (prbc.mine, KOORDINATSIYA 3d P4): savol beruvchining PRBC'dagi
        so'nggi arizalari holati. Qaytaradi: None — bu holat emas / bog'lanmagan / arizasi yo'q; yoki Decision."""
        if d.stage == "prbc" or d.live:
            return None  # kod bilan PRBC kartasi allaqachon bor
        try:
            from prbc import mine
            card = mine.handle(q.text or "", q.ocr_text or "", q.user, q.lang)
        except Exception:  # noqa: BLE001 — tekshiruv qo'shimcha: xatosi javobni to'xtatmasin
            log.exception("agent arizalari")
            return None
        return self._with_card(d, card, "PRBC: savol beruvchining arizalari") if card else None

    def _my_route(self, q, d):
        """«Agentda 19 nuqta o'rniga 4», «marshrut tugagan» (prbc.routes, KOORDINATSIYA 3d P3): savol beruvchining 1C
        marshrut hujjati — muddati, nuqtalar soni; tugagan bo'lsa supervayzer uzaytiradi. None — bu holat emas / yo'q."""
        if d.stage == "prbc" or d.live:
            return None
        try:
            from prbc import routes
            if not routes.is_question(q.text or ""):
                return None
            card = routes.handle(q.text or "", q.user, q.lang)  # PRBC: savol beruvchining marshrut muddati
            from onec import visits
            days = visits.handle(q.text or "", q.user, q.lang)  # 1C-4: kunlar bo'yicha nuqtalar (matndagi pozivnoy ham)
        except Exception:  # noqa: BLE001 — tekshiruv qo'shimcha: xatosi javobni to'xtatmasin
            log.exception("agent marshruti")
            return None
        card = "\n\n".join(x for x in (days, card) if x)
        return self._with_card(d, card, "1C/PRBC: marshrut") if card else None

    def _notice(self, q, d):
        """AN76 (b): ommaviy holat e'loni — bot e'lon matnini beradi, PRBC vazifa ochilmaydi, e'lon hisoblagichi +1."""
        try:
            if q.stage == "ask" or self._duplicate_of(q, d):
                return None
            n = notice_for(q)
        except Exception:  # noqa: BLE001
            log.exception("ommaviy holat e'loni")
            return None
        if n is None:
            return None
        from django.db.models import F

        from .models import MassNotice
        MassNotice.objects.filter(pk=n.pk).update(hits=F("hits") + 1)
        text = n.text_ru if q.lang == "ru" and (n.text_ru or "").strip() else n.text
        nd = engine.Decision("prbc", None, 100, text, False, [], note=f"ommaviy holat e'loni (AN76 b): #{n.pk} «{n.title}»"[:300])
        nd.no_task, nd.notice, nd.repeat = True, n.pk, 1
        return nd

    def _notice_offer(self, msg, group, user, text):
        """AN76 (b) (2): xodimning uzun e'loni — admin chatiga «Ommaviy holat qilib qo'yilsinmi?» tugmasi (bir marta)."""
        from django.core.cache import cache
        admin = self.bot.admin_chat_id
        if not admin or not notice_candidate(text) or (group is not None and group.is_test):
            return False
        key = f"support:ntc:{msg['chat']['id']}:{msg['message_id']}"
        if not cache.add(key, (text or "")[:4000], 3 * 86400):
            return False
        body = NOTICE_OFFER.format(who=user.staff_name(), group=(group.title if group is not None else msg["chat"]["id"]),
                                   text=text.strip()[:700] + ("…" if len(text.strip()) > 700 else ""))
        btn = [[{"text": "📣 Ommaviy holat qilib qo'yish (qoralama)", "callback_data": f"ntc:{msg['chat']['id']}:{msg['message_id']}"}]]
        try:
            self.tg.send(admin, body, html=False, buttons=btn)
        except Exception as e:  # noqa: BLE001
            log.info("notice offer: %s", e)
        return True

    def _notice_draft(self, cb, rest, user, chat_id):
        """AN76 (b) (2): admin chatidagi tugma — o'chiq qoralama (matn, guruh, 24 soat, kalit so'z taklifi)."""
        from django.core.cache import cache

        from .models import MassNotice
        if not (user.is_staff or chat_id == self.bot.admin_chat_id):
            return self.tg.answer_callback(cb["id"], "Faqat xodim yoki admin chati")
        cid, _, mid = rest.partition(":")
        try:
            cid, mid = int(cid), int(mid)
        except ValueError:
            return self.tg.answer_callback(cb["id"], "Xato tugma")
        text = cache.get(f"support:ntc:{cid}:{mid}")
        src = Message.objects.filter(bot=self.bot, chat_id=cid, message_id=mid).first()
        text = text or (src.text if src is not None else "")
        if not text:
            return self.tg.answer_callback(cb["id"], "E'lon matni topilmadi (eskirgan)")
        old = MassNotice.objects.filter(source=src).first() if src is not None else None
        if old is None:
            first = re.split(r"[\n.!]", text.strip(), maxsplit=1)[0][:80] or "E'lon"
            old = MassNotice.objects.create(title=first, keywords=notice_words(text), text=text[:4000], source=src, active=False,
                                            ends_at=timezone.now() + timezone.timedelta(hours=24), created_by=user.staff_name()[:150])
            g = Group.objects.filter(bot=self.bot, chat_id=cid).first()
            if g is not None:
                old.groups.add(g)
        try:
            m = cb.get("message") or {}
            self.tg.edit_text(m["chat"]["id"], m["message_id"], engine.html.escape(
                f"📝 Qoralama #{old.pk} ochildi (o'chiq). Panel → Sozlamalar → Javob berish → «Ommaviy holat e'lonlari»: kalit so'zlar, "
                f"guruhlar va matnni tekshirib, yoqing."))
        except Exception as e:  # noqa: BLE001
            log.info("notice draft edit: %s", e)
        return self.tg.answer_callback(cb["id"], f"Qoralama #{old.pk}")

    def _promo_mass(self, q, d):
        """AN76 (a): promo_mass — albomning takror rasmi emas; xatosi javobni to'xtatmaydi."""
        try:
            if self._duplicate_of(q, d):
                return None
            return promo_mass(q, d, self.settings)
        except Exception:  # noqa: BLE001
            log.exception("aksiya ommaviy holati")
            return None

    def _promo_check(self, q, d, skip_ask):
        """Aksiya / skidka so'rovi (support.promo, KOORDINATSIYA 3c): nuqta, aksiya, hudud (va «ishlamayapti»da tovar)
        yetishmasa — bitta xabarda faqat yetishmayotganini so'raydi (bir marta); to'liq bo'lsa yoki so'ralgandan keyin —
        nima qabul qilinganini aytib, toifa mas'uliga (Saidabror) shu ma'lumot bilan uzatadi (PRBC vazifa ochiladi).
        Qaytaradi: None — aksiya so'rovi emas; "asked"; yoki yangi Decision."""
        from . import promo, systems
        if not self.settings.ask_first_prompt or d.stage == "prbc":
            return None
        if not d.needs_human and d.entry is not None and not d.entry.creates_task:
            return None  # bot aniq holatni standart bilan hal qilgan (xato ekrani, «ikki aksiya birga ishlamaydi»)
        try:
            if systems.detect(q.text or "", q.ocr_text or "", d.entry.title if d.entry is not None else "")["category"] != "promo":
                return None
            if self._duplicate_of(q, d):
                return None  # albomning takror rasmi — oldingi savolga qo'shiladi (_respond), qayta so'ralmaydi
            info = promo.analyse(q.text or "", q.ocr_text or "", bool(q.photo_file_id), q.user)
        except Exception:  # noqa: BLE001 — tekshiruv qo'shimcha: xatosi javobni to'xtatmasin
            log.exception("aksiya tekshiruvi")
            return None
        if info is None:
            return None
        if info.intent == "info" and not d.needs_human:
            return None  # «… maxfan?» — bot javob topgan (yozuv yoki AI): so'rov kerak emas
        owner = d.responsible[0].get("name", "") if d.responsible else ""
        if info.missing and not skip_ask and q.stage != "ask":
            return self._ask_once(q, d, promo.ask_text(info, q.lang, owner))
        if not (info.outlet or info.promo or info.product):
            # so'ralgan, lekin nuqta ham, aksiya ham, tovar ham yo'q — bo'sh karta chiqmaydi (28848 → TASK-3450); mas'ulga belgi bilan
            q._no_data = True
            return engine.Decision("", d.entry, d.confidence, "", True, list(d.responsible), note="aksiya: ma'lumot berilmadi",
                                   owner=bool(d.responsible))
        reason = promo.check(info, q.text or "", q.ocr_text or "", q.lang, q.group.title if q.group_id else "")  # 1C: TT yopilgan, TT turi, qoldiq (3c b)
        text = promo.summary_text(info, q.lang, owner) + (f"\n\n{reason}" if reason else "")
        note = "aksiya: " + (("yetishmadi — " + ", ".join(info.missing)) if info.missing else "ma'lumot to'liq")
        return engine.Decision("promo", d.entry, d.confidence or 100, text, True, list(d.responsible), note=note,
                               owner=bool(d.responsible), live=text, task_card=getattr(d, "task_card", ""))

    # ---------------------------------------------------------------- «raqam boshqa akkauntga bog'langan» (prbc.binding)
    BIND_START = "bind"

    def _bind_ask(self, q, r):
        """Raqamni tasdiqlash kerak: guruhda — botning shaxsiy chatiga o'tish tugmasi; u yerda request_contact."""
        body = engine.to_html(r.text)
        head = engine.mention_html(q.user) + ", " if self.settings.mention_asker and q.user else ""
        kb = None
        if self.bot.username:
            label = "📱 Отправить номер" if q.lang == "ru" else "📱 Raqamni yuborish"
            kb = [[{"text": label, "url": f"https://t.me/{self.bot.username.lstrip('@')}?start={self.BIND_START}{q.pk}"}]]
        else:
            body += engine.html.escape("\n\n" + ("Напишите боту в личные сообщения: /start" if q.lang == "ru"
                                                   else "Botga shaxsiy chatda /start deb yozing."))
        sent = self._pg().finish(head + body, kb) or self._safe_send(q.chat_id, head + body, reply_to=q.message_id,
                                                                     buttons=kb)
        q.stage, q.status, q.answer_text = "bind", Message.NEW, r.text
        if sent:
            q.bot_reply_id = sent.get("message_id")
        q.save()
        return "asked"

    def _bind_open(self, tg_id, qid=None):
        """Shu xodimning raqam kutayotgan savoli (3 kun ichida)."""
        qs = Message.objects.filter(bot=self.bot, kind=Message.QUESTION, stage="bind", status=Message.NEW,
                                    user__tg_id=tg_id, created_at__gte=timezone.now() - timezone.timedelta(days=3))
        if qid:
            qs = qs.filter(pk=qid)
        return qs.select_related("user", "group").order_by("-created_at").first()

    @staticmethod
    def _contact_kb(lang):
        label = "📱 Отправить номер" if lang == "ru" else "📱 Raqamni yuborish"
        return {"keyboard": [[{"text": label, "request_contact": True}]], "resize_keyboard": True,
                "one_time_keyboard": True}

    def on_bind_private(self, msg, user, text):
        """Shaxsiy chat: «/start bind<id>» -> raqam tugmasi; kontakt -> G1 (o'z raqami) va savol qayta ishlanadi."""
        from prbc import binding
        chat_id = msg["chat"]["id"]
        contact = msg.get("contact")
        if not contact:
            arg = text.split(" ", 1)[1].strip() if " " in text else ""
            rest = arg[len(self.BIND_START):]
            q = self._bind_open(user.tg_id, int(rest) if rest.isdigit() else None)
            if q is None:
                return None
            ask = ("📱 Нажмите кнопку ниже — бот получит ваш номер из Telegram (вводить не нужно). Только свой номер."
                   if q.lang == "ru" else "📱 Pastdagi tugmani bosing — bot raqamingizni Telegram'dan oladi (yozish shart "
                                          "emas). Faqat o'zingizning raqamingiz.")
            return self._send_markup(chat_id, ask, self._contact_kb(q.lang))
        q = self._bind_open(user.tg_id)
        if q is None:
            return self._send_markup(chat_id, "Ochiq so'rov topilmadi — savolingizni guruhda yozing.",
                                     {"remove_keyboard": True})
        ok = binding.record_contact(q.pk, user.tg_id, contact, name=user.real_name or user.name)
        if not ok:
            _v, bad = binding.verified_phone(q.pk)
            if bad < binding.MAX_ASK:
                again = ("⚠️ Это не ваш контакт. Нажмите кнопку «📱 Отправить номер» — только свой номер."
                         if q.lang == "ru" else "⚠️ Bu sizning kontaktingiz emas. «📱 Raqamni yuborish» tugmasini bosing — "
                                                "faqat o'zingizning raqamingiz.")
                return self._send_markup(chat_id, again, self._contact_kb(q.lang))
        if ok:
            done = ("✅ Номер получен, проверяю в PRBC — ответ будет в группе." if q.lang == "ru"
                    else "✅ Raqam qabul qilindi, PRBC'da tekshiryapman — javob guruhda bo'ladi.")
        else:
            done = "Посмотрит специалист." if q.lang == "ru" else "Mutaxassis ko'rib chiqadi."
        self._send_markup(chat_id, done, {"remove_keyboard": True})
        self._bg("_bind_continue", q.pk, chat_id)
        return q

    def _propose_actions(self, q, keys):
        """«Tasdiq bilan» rejimidagi PRBC amali kerak va savol mas'ulga o'tdi — mas'ulga tasdiq kartasi (L2-2).
        Tasdiqlangan qayta ishlashda (approved doirasi) yangi so'rov ochilmaydi."""
        from prbc import actions as prbc_actions
        if prbc_actions._APPROVED.get():
            return None
        status = Message.objects.filter(pk=q.pk).values_list("status", flat=True).first()
        if status not in (Message.ESCALATED, Message.DRAFTED, Message.ANSWERED):
            return None  # javob berilgan savol ham: marshrut kartasi javob, uzaytirish — supervayzer tasdig'i bilan
        try:
            from prbc import approvals
            return approvals.propose(self, q, keys)
        except Exception:  # noqa: BLE001 — tasdiq kartasi qo'shimcha: savol baribir mas'ulda
            log.exception("approval propose failed q=%s", q.pk)
            return None

    def _approval_continue(self, req_id):
        """Mas'ul ✅ bosdi: amallar bajariladi va agentga javob (prbc.approvals.execute)."""
        from prbc import approvals
        return approvals.execute(self, req_id)

    clarified = False  # aniqlovchi savol (mavzu tugmasi) allaqachon berilgan — yana so'ralmaydi
    timed_out = False  # so'ralgan ma'lumot muddatda kelmadi (AN21 a): qayta so'ralmaydi, bor ma'lumot bilan mas'ulga

    def _clarify_continue(self, qid, timeout=False):
        """Aniqlovchi savolga tugma bilan javob keldi (timeout=False): mavzu ma'lum — savol odatdagi yo'ldan, kerak bo'lsa promo / 1C
        o'z so'rovini bir marta beradi (AN22). Muddat o'tdi (timeout=True): bor ma'lumot bilan, qayta so'ralmaydi."""
        q = Message.objects.select_related("user", "group").filter(pk=qid).first()
        if q is None or q.group is None or q.stage != "ask" or q.status != Message.NEW:
            return None  # agent matn bilan javob berib, savol allaqachon qayta ishlangan
        self.clarified, self.timed_out = True, timeout
        if timeout:
            q._unanswered = q.answer_text or ""  # vazifa matnida: bot nimani so'ragan edi
            q.next_ask_at = None
        else:
            q.stage = ""
        try:
            return self.process_question(q, q.group.effective_mode(), skip_ask=timeout)
        except Exception:  # AN64: muddat o'tgan savol qayta ishlanmay qolsa — sababi jurnalda bo'lsin
            log.exception("ask davomi (savol %s, muddat=%s) qayta ishlanmadi", qid, timeout)
            raise

    def _bind_continue(self, qid, chat_id):
        """Raqam keldi (yoki urinishlar tugadi): savol guruhda qayta ishlanadi, natija shaxsiy chatga ham."""
        q = Message.objects.select_related("user", "group").get(pk=qid)
        if q.group is None:
            return None
        q.stage = ""
        self.process_question(q, q.group.effective_mode(), skip_ask=True)
        q.refresh_from_db()
        if q.answer_text and q.stage != "bind":
            self._safe_send(chat_id, engine.to_html(q.answer_text))
        return q

    def _send_markup(self, chat_id, text, markup):
        try:
            return self.tg.send(chat_id, engine.html.escape(text), markup=markup)
        except TelegramError as e:
            log.warning("send failed: %s", e)
            return None

    def _duplicate_of(self, q, d):
        """Shu xodim qisqa vaqt ichida (album_window) shu savolni yuborgan va javob olgan/uzatilgan bo'lsa — takror."""
        if not q.user_id or self.history:
            return None
        since = q.created_at - timezone.timedelta(seconds=self.settings.album_window or 90)
        prev = (Message.objects.filter(bot=self.bot, chat_id=q.chat_id, user_id=q.user_id, kind=Message.QUESTION,
                                       created_at__gte=since).exclude(pk=q.pk).order_by("-created_at").first())
        if not prev:
            return None
        if d.entry and prev.entry_id == d.entry.id and prev.status == Message.ANSWERED:
            return prev
        if (d.entry is None and not (q.text or "").strip() and d.needs_human and not d.live
                and prev.status in (Message.ESCALATED, Message.ANSWERED, Message.NEW) and not self._other_screen(q, prev)):
            return prev  # tanilmagan matnsiz qo'shimcha rasm — oldingi savolning davomi
        return None  # boshqa turdagi ekran — alohida javob

    @staticmethod
    def _other_screen(q, prev):
        """Ikki rasm turli ekran: ekran turlari farq qiladi yoki yangi rasmda o'z matni (OCR) bor va oldingisidan boshqa.
        Masalan 28.11: 1C «Таблица ProTarget» va PRBC «This number belongs to another account» — ikki xil savol."""
        a = Media.objects.filter(message=q, kind=Media.PHOTO).values_list("screen_id", flat=True).first()
        b = Media.objects.filter(message=prev, kind=Media.PHOTO).values_list("screen_id", flat=True).first()
        if a and b and a != b:
            return True
        mine, theirs = (q.ocr_text or "").strip(), (prev.ocr_text or "").strip()
        return bool(engine.substantive(mine) and mine[:200] != theirs[:200])

    _answered: dict = {}  # (chat, user, yozuv) -> (vaqt, savol id): parallel kelgan bir xil rasmlar ikkalasi javob olmasin
    _answered_lock = threading.Lock()

    def _claim(self, q, entry):
        """Shu odamga shu javob (yozuv) yaqinda berilganmi; bo'lmasa — band qiladi. Qaytaradi: oldingi savol yoki None."""
        if entry is None or not q.user_id or self.history:
            return None
        key, now = (q.chat_id, q.user_id, entry.pk), time.time()
        win = self.settings.album_window or 90
        with Handler._answered_lock:
            old = Handler._answered.get(key)
            if old and now - old[0] < win and old[1] != q.pk:
                return Message.objects.filter(pk=old[1]).first()
            Handler._answered[key] = (now, q.pk)
        return None

    def _respond(self, q, d, mode, skip_ask):
        settings = self.settings
        if mode == MODE_LIVE and not self.history:
            from . import protarget
            if self.timed_out:
                if protarget.kind_of(d.entry) == protarget.GEOTAG:
                    d.needs_human = True  # bandlar kelmadi — shu standart qayta yuborilmaydi, Pro-target'ga odatdagi uzatish (vazifasiz)
                got = None
            else:
                got = protarget.on_decision(self, q, d, q.stage)  # Pro-target geoteg: bandlarni yig'ish / paket (N8-1)
            if got is not None:
                return got
        if mode == MODE_LIVE:
            # qoralama yozuvi (d.draft) — javob emas: «chiqmayapti baribir» oldingi javobning takrori deb yopilmasin
            prev = None if d.draft else self._duplicate_of(q, d) or (None if d.parts else self._claim(q, d.entry))
            if prev:
                self._dup_note(q, prev)
                q.status, q.stage, q.question = Message.CLOSED, "dup", prev
                q.save()
                return q
        q.stage, q.entry, q.confidence = d.stage, d.entry, d.confidence
        q.answer_text = d.text
        q.problem = resolution.problem_of(q, d.entry)  # har bir savol — qisqa muammo (jurnal va tahlil uchun)
        systems.apply(q, d.entry)  # ilova / manba / toifa (tez qoidalar; AI tahlili keyin aniqlashtiradi)
        from . import tags as _tags
        _tags.apply(q)  # teglar (savol turlari): aksiya, vizit, PRBC, 1C...
        if d.entry and not d.draft:
            Entry.objects.filter(pk=d.entry.pk).update(uses=d.entry.uses + 1, last_used_at=timezone.now())

        if mode == MODE_COLLECT:
            q.status = Message.NEW  # faqat yig'ildi: javob taklifi tahlil uchun saqlanadi
            q.save()
            return q
        if mode == MODE_SHADOW:
            q.status = Message.DRAFTED
            q.save()
            if settings.drafts_to_admin:
                self._send_draft(q, d)
            return q

        # jonli rejim
        if d.needs_human and settings.ask_first_prompt and not skip_ask and not self.clarified:
            from . import clarify
            if clarify.needed(q, d):  # noma'lum skrinshot / mazmunsiz xabar — avval bitta aniqlovchi savol (L1-2)
                return clarify.ask(self, q)
        ask = engine.ask_first_text(d.entry, q.lang, q.text or "")  # faqat yetishmagan bandlar (T15)
        if ask and engine.info_given(d.entry.ask_first, q.text or ""):
            ask = ""  # so'raladigan ma'lumot xabarda bor — qayta so'ramaymiz, javob va mas'ulga vazifa
        if ask and settings.ask_first_prompt and not skip_ask and not q.photo_file_id and not d.needs_human:
            # xodimlar odatda avval so'raydigan ma'lumotni bot o'zi so'raydi; javob kelgach qayta ishlanadi
            ask_html = engine.to_html(self._script(q, ask))
            sent = self._pg().finish(ask_html) or self._safe_send(q.chat_id, ask_html, reply_to=q.message_id)
            from . import clarify
            q.stage, q.status, q.next_ask_at = "ask", Message.NEW, clarify.ask_deadline()
            q.answer_text = ask
            if sent:
                q.bot_reply_id = sent.get("message_id")
            q.save()
            return q
        if not d.needs_human and d.text and not engine.allowed(d, settings):
            # o'rganish rejimi: bot taklifi saqlanadi (panelda va admin chatida), guruhga faqat "qabul qilindi"
            q.status = Message.DRAFTED
            q.save()
            ack = ("Ваш вопрос принят — ответит специалист 🙌" if q.lang == "ru" else "Savolingiz qabul qilindi — mutaxassis javob beradi 🙌")
            if settings.mention_responsible and d.responsible and d.responsible[0].get("telegram"):
                ack += " " + engine.owner_tags(d.responsible, q.lang)
            if settings.escalation_ack:
                kb = review.ack_buttons(q, settings)
                sent = (self._pg().finish(engine.html.escape(ack), kb)
                        or self._safe_send(q.chat_id, engine.html.escape(ack), reply_to=q.message_id, buttons=kb))
                if sent:
                    Message.objects.filter(pk=q.pk).update(bot_reply_id=sent.get("message_id"))
            else:
                self._pg().drop()
            if settings.drafts_to_admin:
                self._send_draft(q, d)
            d.needs_human = True  # PRBC vazifasi va tahlil uchun — odam javob beradi
            return q
        if not d.needs_human and d.text and len(d.parts) > 1:
            return self._respond_parts(q, d, settings)
        member = self._owner_member(d)
        if not d.needs_human and d.text and member is not None and (self._addressed(q, member) or self._handoff_answer(d)):
            # agent so'rovni mas'ulning o'ziga yo'llagan (yoki javob — "X bajaradi"): takrorlamasdan — yetkazildi,
            # yuklamasi va taxminiy vaqt; savol nazoratga olinadi (xodimdan "bajarildimi?", agentdan "hal bo'ldimi?")
            body = resolution.handoff_text(q, member, ask_first=engine.ask_first_text(d.entry, q.lang, q.text or "", thanks=False) if d.entry else "")
            head = engine.mention_html(q.user) + ", " if settings.mention_asker and q.user else ""
            html_text = head + body
            sent = self._pg().finish(html_text) or self._safe_send(q.chat_id, html_text, reply_to=q.message_id)
            q.status, q.stage, q.answered_by = Message.ESCALATED, "handoff", ""
            if sent:
                q.bot_reply_id = sent.get("message_id")
            q.save()
            resolution.track(q, handler=resolution.staff_users(member).exclude(username="").first()
                             or resolution.staff_users(member).first(), s=settings)
            return q
        if not d.needs_human and d.text:
            body = self._script(q, engine.vary(d, q.lang, settings))
            line = engine.responsible_line(d.responsible, q.lang) if d.stage == "rule" else ""
            if line and settings.mention_responsible:
                body += "\n\n" + line
            buttons = review.buttons(q, settings)
            html_text = self._decorate(q, d, engine.to_html(body, settings.signature))
            sent = self._send_answer(q, html_text, d.entry, buttons)
            if sent:
                q.status, q.answered_by, q.answered_at = Message.ANSWERED, "bot", timezone.now()
                q.bot_reply_id = sent.get("message_id")
                q.reply_html, q.collapsed_at = html_text, None
            q.save()
            if sent and d.owner and member is not None:
                # toifa mas'uli bajaradigan so'rov (masalan, aksiya): bot ko'rsatma berdi, lekin ishni mas'ul qiladi —
                # nazoratga olinadi: vaqt o'tib mas'uldan "bajarildimi?" so'raladi
                resolution.track(q, handler=resolution.staff_users(member).exclude(username="").first(), s=settings)
            return q

        q.status = Message.ESCALATED
        q.save()
        # odamga uzatilgan savol ochiq qolib ketmasin: vaqt o'tib mas'ul / xodimdan so'raladi, yechim chiqquncha
        resolution.track(q, handler=resolution.staff_users(member).exclude(username="").first() if member else None,
                         s=settings)
        if settings.escalation_ack or d.live:
            ack = ("Ваш вопрос принят." if q.lang == "ru" else "Savolingiz qabul qilindi.")
            tags = (engine.owner_tags(d.responsible, q.lang) if settings.mention_responsible and d.responsible
                    and d.responsible[0].get("telegram") else "")
            from .workload import is_day_off, offday_ack
            if is_day_off():  # dam kuni: mutaxassislar yo'q — bot qidirganini va ish kuni eslatishini aytadi
                ack = offday_ack(q.lang, tags)
            elif tags:
                ack += (" Ответит: " if q.lang == "ru" else " Javob beradi: ") + tags
            if d.live:  # PRBC'dagi tekshiruv natijasi (nima topildi, nima qilindi) — xodim ham ko'radi
                ack = d.live + "\n\n" + ack
            from . import tasks
            many = tasks.clients_line(tasks.case_clients(q), q.lang)
            if many:  # bitta xabarda bir nechta mijoz — har biri alohida holat (T4)
                ack = many + "\n" + ack
            kb = review.ack_buttons(q, settings)  # noto'g'ri mas'ul / yo'naltirish ham "⚠️ Xato javob" bilan belgilanadi
            # AN10 (1), PM 03.12 17:30: uzatish xabari progress-xabar tahririsiz, to'g'ridan-to'g'ri va qisqa timeout bilan (5 s × 2) —
            # progress tahriri navbat qulfini (10 s) va 12 s × urinishlarni kutib 33 s gacha cho'zilardi (29028, 29035)
            self._pg().drop()
            sent = self._safe_send(q.chat_id, engine.html.escape(ack), reply_to=q.message_id, buttons=kb, timeout=5, retries=1)
            if sent:
                Message.objects.filter(pk=q.pk).update(bot_reply_id=sent.get("message_id"))
        else:
            self._pg().drop()
        if settings.drafts_to_admin:
            self._send_draft(q, d, escalated=True)
        return q

    # ---------------------------------------------------------------- xodim javobi -> o'rganish
    def on_staff(self, msg, group, user, text, reply_to):
        """Xodim savolga (yoki savol egasining qo'shimcha ma'lumotiga) reply qildi.

        Aniqlashtiruvchi savol ("STIR yuboring", "skrin tashlang?") javob deb olinmaydi — zanjirda saqlanadi va
        keyin "javobdan oldin so'raladigan ma'lumot" sifatida o'rganiladi. Yakuniy javob — bilim bazasiga nomzod.
        """
        if not text:
            return None
        if not self.history:
            self._notice_offer(msg, group, user, text)  # AN76 (b): uzun e'lon — admin chatiga ommaviy holat taklifi
        loose = False
        if not reply_to:
            # reply qilmasdan yozdi: guruhda javob kutayotgan yagona odam bo'lsa — o'sha savolga (o'rganilmaydi)
            if self.history or len(text.strip()) < 8:
                return None
            q = conversation.staff_target(self.bot, msg["chat"]["id"], text, self.settings.thread_window)
            if q is None:
                return None
            loose = True
        else:
            parent = Message.objects.filter(bot=self.bot, chat_id=msg["chat"]["id"], message_id=reply_to).first()
            if not parent:
                return None
            if parent.kind == Message.INFO and parent.stage == Message.ANNOUNCE and not parent.question_id and not self.history:
                parent = self._announce_to_question(parent, user, text) or parent
            q = parent if parent.kind == Message.QUESTION else parent.question
        if not q or q.kind != Message.QUESTION:
            return None
        settings = self.settings
        staff_name = user.staff_name()
        clarify = settings.learn_clarifications and engine.is_clarifying(text)
        a, created = Message.objects.get_or_create(
            bot=self.bot, chat_id=msg["chat"]["id"], message_id=msg["message_id"],
            defaults={"group": group, "user": user, "text": text[:4000], "question": q, "reply_to_id": reply_to,
                      "kind": Message.CLARIFY if clarify else Message.STAFF, "status": Message.CLOSED,
                      "stage": "clarify" if clarify else "staff", "source": "history" if self.history else "live"})
        if not created:
            return a
        self._stamp(a, msg)
        when = self.when(msg) if self.history else a.created_at  # xodim javobi Telegram vaqti bilan
        if self.history:
            a.created_at = when
            Message.objects.filter(pk=a.pk).update(created_at=when)
        elif not loose:
            self._mention_task(q, text)  # «@StargroupSaid ga yozing» — vazifasiz savol shu ichki xodimga (AN9 b, 28677)
        if clarify:
            if not self.history and not loose:
                self._picked_task(q, user)  # AN54 (g): EXT toifali savolni ichki xodim aniqlashtirib oldi
            return a
        target = engine.handoff_to(text)
        if engine.is_handoff(text) or target is not None:
            # boshqa xodimga yo'naltirish ("@operator", "К Саиду", "Eldar можете помочь") — savol hali javob kutadi.
            # Matn javob sifatida o'rganilmaydi; lekin kimga tegishli ekani o'rganiladi (bilim bazasida mas'ul) va
            # eslatmalar endi shu mas'ulni belgilaydi
            if target is not None and not self.history:
                tu = (TgUser.objects.filter(member=target).first()
                      or (TgUser.objects.filter(username__iexact=target.telegram.lstrip("@")).first() if target.telegram else None)
                      or TgUser.objects.filter(contact__member=target).exclude(username="").first())
                if tu is not None:
                    Message.objects.filter(pk=q.pk).update(handler=tu)
            if target is not None and settings.learn_from_staff and not loose:
                learn(q, engine.HANDOFF_UZ.format(n=target.name), staff_name, source="history" if self.history else "staff",
                      responsible=target, answer_ru=engine.HANDOFF_RU.format(n=target.name))
            return a
        if not self.history:
            # xodim javob berdi — savolni qabul qilgan; "hal bo'lmadi" / "jarayonda" bo'lsa — savol egasidan qayta so'raladi
            resolution.accept(q, user, now=when)
        asked = q.stage == "ask"  # bot ma'lumot so'ragan, agent javobidan oldin xodim o'zi javob berdi (28743)
        corrected = q.status == Message.ANSWERED and q.answered_by == "bot"
        if q.status != Message.ANSWERED or corrected:
            q.status, q.stage, q.answered_by, q.answered_at = Message.ANSWERED, "staff", staff_name, when
            q.save()
        if not self.history and (asked or not loose):  # taxminiy bog'langan (reply'siz) javob — kirmaydi; AN35: bot javob bergan ham
            self._answered_task(q, user, text)
        if loose:
            return a  # bog'lanish taxminiy — bilim bazasiga o'rganilmaydi
        if settings.learn_from_staff and corrected and q.entry_id and not self.history and len(text.strip()) >= 15:
            from . import selflearn
            if selflearn.on_correction(q, user, text):  # AI yozuvni xodim tuzatishi bilan yaxshilaydi
                return a
        if settings.learn_from_staff:
            asks = list(q.staff_replies.filter(kind=Message.CLARIFY).order_by("created_at").values_list("text", flat=True))
            from .tasks import staff_doer
            # AN38 (3): mas'ul — javob bergan ichki xodim (umumiy akkaunt — operatori), tashqi jamoa — o'z jamoasi; bo'lmasa toifa egasi
            owner = staff_doer(user) or (user.contact.member if user.contact_id and user.contact.member_id else None)
            entry, new = learn(q, text, staff_name, priority=corrected, ask_first="\n".join(asks),
                               source="history" if self.history else "staff", responsible=owner)
            if new and not self.history and len(text.strip()) >= 25 and not engine.ANSWER_HINT.fullmatch(text.strip()):
                from . import selflearn
                from .tasks import unbound_staff
                # AN38 (e): bog'lanmagan xodim yoki aniq holat raqamlari (summa, hujjat, UZ-kod) — avto-tasdiq yo'q, navbatga (#2499)
                if (selflearn.trusted(user, settings) and not unbound_staff(user)
                        and not CASE_NUMBER_RX.search(text)):  # ishonchli xodim — darhol tasdiqlanadi
                    approve(entry, f"avto: {staff_name}")
                    new = False
            if new and settings.notify_candidates and not self.history:
                self._send_candidate(entry, q, staff_name)
            if entry and settings.image_autolabel:
                vision.label(Media.objects.filter(message=q, kind=Media.PHOTO), entry, staff_name, auto=True)
        return a

    def _mark_wrong(self, cb, q, user):
        """Xodim/admin bot javobini xato deb belgiladi: tuzatish ro'yxatiga; admin chatiga — havola bilan (bir marta)."""
        first = q.review != review.WRONG  # tuzatilgan javob ham qayta xato deb belgilanishi mumkin
        refix = q.review == review.FIXED and bool((q.fixed_text or "").strip())
        shown = q.fixed_text if refix else q.answer_text
        who = user.staff_name() if user.is_staff else f"{user.name or user.username or 'foydalanuvchi'} (agent)"
        # AN55: bot javobi yo'q savolda ⚠️ «qabul qilindi / javob beradi: @X» ostida bosilgan — uzatish / mas'ul noto'g'ri,
        # «xato javob» emas (panel «Xato» ko'rsatkichiga kirmaydi — levels.misroute_q)
        misroute = not refix and not (q.answer_text or "").strip()
        review.mark(q, review.WRONG, who, note="tuzatilgan javob ham xato" if refix else
                    "uzatish / eslatma noto'g'ri (bot javobi yo'q)" if misroute else "")
        if first and self.bot.admin_chat_id:
            from . import adminmsg
            title = ("⚠️ Tuzatilgan javob ham xato" if refix else "⚠️ Uzatish / mas'ul noto'g'ri" if misroute else "⚠️ Xato javob")
            body = adminmsg.card(q, title, extra=[f"🚩 Belgiladi: {engine.html.escape(who)}"], answer=shown or "",
                                 answer_label="💬 Bot javobi")
            url = panel_url(f"/support/review?view=answers&q={q.id}")
            adminmsg.send(self.tg, self.bot.admin_chat_id, q, body,
                          buttons=[[{"text": "✏️ Tuzatish (panel)", "url": url}]] if url else None)
        # guruhda xato javob ko'rsatilmaydi ("yangilanishga yuborildi"); asl javob — belgilagan xodimga shaxsan
        hidden = review.hide(self.tg, q)
        if first and hidden and user.tg_id and user.is_staff:  # asl javob — faqat xodimga shaxsan
            try:
                self.tg.send(user.tg_id, "⚠️ Siz xato deb belgilagan javob guruhda yashirildi (Panel → Tasdiqlash → Bot javoblari):\n"
                             f"❓ {engine.html.escape((q.text or q.problem or '')[:300])}\n💬 {engine.html.escape((shown or '')[:1500])}",
                             timeout=8, retries=0)
            except Exception as e:  # noqa: BLE001 — xodim botga /start yozmagan bo'lishi mumkin
                log.info("wrong-answer DM failed: %s", e)
        if misroute:
            return self.tg.answer_callback(cb["id"], "Belgilandi — uzatish / mas'ul noto'g'ri deb panelga yuborildi. Rahmat!")
        return self.tg.answer_callback(cb["id"], "Belgilandi — javob guruhda yashirildi va tuzatish ro'yxatiga qo'shildi. Rahmat!")

    # ---------------------------------------------------------------- tugmalar
    def on_callback(self, cb):
        data = cb.get("data") or ""
        sender = cb.get("from") or {}
        chat_id = ((cb.get("message") or {}).get("chat") or {}).get("id")
        user = engine.identify(sender["id"], sender.get("username", ""), _full_name(sender))
        kind, _, rest = data.partition(":")
        if kind == "fb":
            mid, _, val = rest.partition(":")
            q = Message.objects.filter(pk=int(mid or 0), bot=self.bot).select_related("entry", "group").first()
            # tuzatilgan javob ostidagi tugma: u ham tekshiriladi (xato bo'lsa — qayta tuzatishga)
            on_fixed = bool(q and q.review == review.FIXED and q.fixed_msg_id
                            and (cb.get("message") or {}).get("message_id") == q.fixed_msg_id)
            if q and (user.is_staff or chat_id == self.bot.admin_chat_id) and q.user_id != user.id:
                # xodim baholadi: 👎 — xato javob (tuzatish ro'yxatiga), 👍 — to'g'ri deb tasdiqlandi
                if val == "1":
                    if not on_fixed:
                        review.mark(q, review.OK, user.staff_name())
                    return self.tg.answer_callback(cb["id"], "To'g'ri deb belgilandi")
                return self._mark_wrong(cb, q, user)
            if not q or (q.user_id and q.user_id != user.id):
                return self.tg.answer_callback(cb["id"], "Baholash faqat savol egasi uchun")
            if on_fixed:  # savol egasi tuzatilgan javobni baholadi
                if val != "1":
                    review.mark(q, review.WRONG, "savol egasi 👎 (tuzatilgan javob)", note="tuzatilgan javob ham xato")
                if q.resolution != Message.YES and not resolution.is_final(q):
                    resolution.mark(q, Message.YES if val == "1" else Message.NO, "savol egasi (👍/👎)")
                return self.tg.answer_callback(cb["id"], "Rahmat!")
            if q.feedback == 0:
                # savol egasining bahosi ham ko'rib chiqiladi: 👎 — xato ro'yxatiga, 👍 — tekshirish uchun
                if val == "1":
                    review.mark(q, review.CHECK, "savol egasi 👍")
                else:
                    review.mark(q, review.WRONG, "savol egasi 👎")
                q.feedback = 1 if val == "1" else -1
                q.save(update_fields=["feedback"])
                if q.entry_id:
                    field = "likes" if q.feedback > 0 else "dislikes"
                    Entry.objects.filter(pk=q.entry_id).update(**{field: getattr(q.entry, field) + 1})
                if q.feedback > 0:
                    from . import selflearn
                    selflearn.on_feedback(q)
                if q.feedback < 0 and self.bot.admin_chat_id:
                    from . import adminmsg
                    adminmsg.send(self.tg, self.bot.admin_chat_id, q,
                                  adminmsg.card(q, "👎 Javob yoqmadi", answer=q.answer_text or "", answer_label="💬 Bot javobi"))
                if q.resolution != Message.YES and not resolution.is_final(q):  # 👍 — hal bo'ldi, 👎 — hal bo'lmadi
                    resolution.mark(q, Message.YES if q.feedback > 0 else Message.NO, "savol egasi (👍/👎)")
            return self.tg.answer_callback(cb["id"], "Rahmat!")
        if kind == "ntc":  # AN76 (b): xodim e'loni — ommaviy holat qoralamasi
            return self._notice_draft(cb, rest, user, chat_id)
        if kind == "apr":  # «Tasdiq bilan» amal kartasi (L2-2): ✅ Bajarish / ✖ Rad — faqat xodim yoki admin chati
            from prbc import approvals
            rid, _, val = rest.partition(":")
            return approvals.on_button(self, cb, int(rid or 0), val, user, chat_id)
        if kind == "clr":  # aniqlovchi savol tugmasi (L1-2): vizit / zakaz / aksiya / nuqta qo'shish / boshqa
            from . import clarify
            mid, _, key = rest.partition(":")
            q = Message.objects.filter(pk=int(mid or 0), bot=self.bot).select_related("user", "group").first()
            return clarify.on_button(self, cb, q, key, user)
        if kind == "bad":  # ⚠️ Xato javob — har kim bosa oladi (agent ham): javob yashiriladi va tuzatishga tushadi
            q = Message.objects.filter(pk=int(rest or 0), bot=self.bot).select_related("group", "user").first()
            if not q:
                return self.tg.answer_callback(cb["id"], "Topilmadi")
            return self._mark_wrong(cb, q, user)
        if kind == "rs":  # "hal bo'ldimi?" tugmalari: savol egasi (✅/❌) va xodim (✅ Javob berildi / ⏳ Jarayonda)
            mid, _, val = rest.partition(":")
            q = Message.objects.filter(pk=int(mid or 0), bot=self.bot).select_related("user", "group").first()
            if not q:
                return self.tg.answer_callback(cb["id"], "Topilmadi")
            text, alert = resolution.press(self.tg, q, user, val, (cb.get("message") or {}).get("message_id"),
                                           self.bot.admin_chat_id)
            return self.tg.answer_callback(cb["id"], text, alert=alert)

        if kind == "st":  # ⭐ baho — faqat savol egasi
            from . import rating
            mid, _, val = rest.partition(":")
            q = Message.objects.filter(pk=int(mid or 0), bot=self.bot).select_related("user", "handler").first()
            if not q or q.user_id != user.id:
                return self.tg.answer_callback(cb["id"], "Baholashni savol egasi qiladi", alert=True)
            r = rating.rate(q, int(val or 5), by_user=user, source="asker")
            if r is not None:
                lang = "ru" if q.lang == "ru" else "uz"
                try:
                    self.tg.edit_text(q.chat_id, (cb.get("message") or {}).get("message_id"),
                                      rating.THANKS[lang].format(stars="⭐" * r.stars, who=engine.html.escape(r.staff_name)))
                except Exception as e:  # noqa: BLE001
                    log.info("rating thanks: %s", e)
            return self.tg.answer_callback(cb["id"], "Rahmat!")

        # quyidagilar faqat admin chatidan va xodimlar uchun
        if chat_id != self.bot.admin_chat_id or not user.is_staff:
            return self.tg.answer_callback(cb["id"], "Ruxsat yo'q", alert=True)
        by = user.staff_name()
        if kind in ("send", "skip"):
            q = Message.objects.filter(pk=int(rest or 0), bot=self.bot).first()
            if not q:
                return self.tg.answer_callback(cb["id"], "Topilmadi")
            if kind == "send" and q.answer_text and q.status != Message.ANSWERED:
                sent = self._send_answer(q, engine.to_html(q.answer_text, Settings.load().signature), q.entry)
                if sent and self.settings.image_autolabel and q.entry_id:  # admin tasdiqladi -> rasm namunasi
                    vision.label(Media.objects.filter(message=q, kind=Media.PHOTO), q.entry, by, auto=True)
                if sent:
                    q.status, q.answered_by, q.answered_at = Message.ANSWERED, f"bot ({by})", timezone.now()
                    q.bot_reply_id = sent.get("message_id")
                    q.save()
            elif kind == "skip":
                q.status = Message.CLOSED
                q.save(update_fields=["status"])
            self.tg.edit_buttons(chat_id, cb["message"]["message_id"])
            return self.tg.answer_callback(cb["id"], "Yuborildi" if kind == "send" else "Yopildi")
        if kind in ("ap", "rj"):
            if user.staff_level() not in APPROVER_LEVELS:
                return self.tg.answer_callback(cb["id"], "Tasdiqlash uchun L2/L3 yoki rahbar darajasi kerak", alert=True)
            e = Entry.objects.filter(pk=int(rest or 0)).first()
            if not e:
                return self.tg.answer_callback(cb["id"], "Topilmadi")
            approve(e, by) if kind == "ap" else reject(e, by)
            self.tg.edit_buttons(chat_id, cb["message"]["message_id"])
            return self.tg.answer_callback(cb["id"], "Tasdiqlandi ✅" if kind == "ap" else "Rad etildi")
        return self.tg.answer_callback(cb["id"])

    # ---------------------------------------------------------------- yordamchilar
    def _media_deadline(self, q, mode):
        """AN59: jonli savolda rasm yuklash muddati. Aniq matnli savol — MEDIA_TEXT_SECONDS (javob matndan ham chiqadi); rasmsiz
        javob bo'lmaydigan (izohsiz / faqat alomat) — MEDIA_PHOTO_SECONDS. Tarix va boshqa rejimlar — muddatsiz (avvalgidek)."""
        if mode != MODE_LIVE or self.history:
            return None
        strong = engine.substantive(q.text) and not engine.symptom_only(q.text)
        return MEDIA_TEXT_SECONDS if strong else MEDIA_PHOTO_SECONDS

    def _last_download(self):
        f = getattr(self.tg, "last_download", None)
        return f() if callable(f) else {}

    def _fetch_media(self, q, deadline=None):
        """Savoldagi faylni serverga saqlaydi (Media). Rasm uchun vizual iz hisoblanadi. deadline — yuklash muddati (AN59)."""
        kw = {"deadline": deadline} if deadline else {}
        # albom bo'laklari (album:<id>) asosiy rasmdan oldin saqlanib qolishi mumkin — ularni asosiy rasm deb olmaymiz
        existing = Media.objects.filter(message=q).exclude(name__startswith="album:").first()
        if existing:
            if (not existing.path or existing.slim) and existing.kind == Media.PHOTO and not self.history:
                # slim rasm (diskka yozilmagan yoki eskizga almashgan) qayta ishlanmoqda — masalan izoh kutilib (defer)
                # qaytilganda: OCR uchun asli Telegram'dan qayta olinadi (aks holda savol «bo'sh» / eskizdan o'qilardi)
                data = self.photo_bytes.get(q.message_id)
                fid = q.photo_file_id or next(iter((existing.tg_file_ids or {}).values()), "")
                if data is None and fid:
                    try:
                        data = self.tg.download(fid, max_bytes=8 * 1024 * 1024, **kw)
                    except TelegramError:
                        data = None
                if data:
                    existing.raw_bytes = data
            return existing
        file_id, kind, name, mime = getattr(self, "media_meta", None) or (q.photo_file_id, "photo", "", "")
        data = self.photo_bytes.get(q.message_id)
        if data is None:
            try:
                data = self.tg.download(file_id, max_bytes=(8 if kind == "photo" else 20) * 1024 * 1024, **kw)
            except TelegramError as e:
                q.error = f"Fayl olinmadi: {e}"[:300]
                return None
        m = vision.store(data, kind=kind, name=name, mime=mime, source="history" if self.history else "question", message=q)
        if not m.path and data:
            # to'yingan ekran turi — fayl diskka yozilmaydi (slim); OCR/jonli PRBC tekshiruvi uchun baytlar shu obyektda
            m.raw_bytes = data
        if file_id and not self.history:
            m.tg_file_ids = {str(self.bot.pk): file_id}
            Media.objects.filter(pk=m.pk).update(tg_file_ids=m.tg_file_ids)
        q.photo_path = m.path
        return m

    def _media_bytes(self, q, media):
        """Rasm baytlari (OCR, qizil yozuv): xotiradagi → diskdagi asl → Telegram'dan asli → eskiz (slim.best_bytes).
        `photo_bytes[q.message_id]` — faqat savolning ASOSIY rasmi: albom bo'lagiga boshqa rasmning matni yozilmasin."""
        main = not (media.name or "").startswith("album:")
        data = getattr(media, "raw_bytes", None) or (self.photo_bytes.get(q.message_id) if main else None)
        if data:
            return data
        return slim.best_bytes(media, self.tg, self.bot.pk, remote=not self.history)

    def _start_ocr(self, q, media):
        """To'liq OCR fonda. Shu rasm uchun ishlayotgani bo'lsa (izoh kutilib qayta ishlanmoqda) — o'sha qaytariladi."""
        now = time.monotonic()
        hit = _OCR_RUNNING.get(media.pk)
        if hit is not None:
            return hit[0]
        data = self._media_bytes(q, media)
        if not data:
            return None

        def run():
            with _OCR_SLOTS:
                return ocr.read_text(data)
        try:
            fut = _OCR_POOL.submit(run)
        except RuntimeError:
            return None
        for k in [k for k, (_f, at) in list(_OCR_RUNNING.items()) if now - at > 300]:
            _OCR_RUNNING.pop(k, None)  # olinmay qolganlari (savol e'tiborsiz qoldi) — 5 daqiqadan keyin unutiladi
        _OCR_RUNNING[media.pk] = (fut, now)
        return fut

    def _bg_ocr(self):
        """To'liq OCR fonda boshlansinmi: worker rejimi (executor bor); testda `bg_ocr` bilan yoqiladi."""
        return getattr(self, "bg_ocr", self.executor is not None)

    def _ocr_wait(self, q, media, seconds):
        """AN10 (2): fondagi to'liq OCR ko'pi bilan `seconds` kutiladi. -> matn olindimi (False — hali o'qilmoqda, keyin olinadi).
        Fonda boshlanmagan bo'lsa (masalan, pool yo'q) — avvalgidek shu yerda o'qiladi."""
        if not media or media.kind != Media.PHOTO:
            return True
        if media.ocr_text:
            q.ocr_text = media.ocr_text
            return True
        fut = getattr(self, "_ocr_future", None) if getattr(self, "_ocr_media", None) == media.pk else None
        if fut is not None and not fut.done():
            try:
                fut.result(timeout=seconds)
            except Exception:  # noqa: BLE001 — ulgurmadi (yoki xato): javob OCR'siz, OCR keyin
                if not fut.done():
                    return False
        self._ocr(q, media)
        return True

    def _ocr(self, q, media):
        if not media or media.kind != Media.PHOTO:
            return
        if media.ocr_text:
            q.ocr_text = media.ocr_text
            return
        fut = getattr(self, "_ocr_future", None)
        if fut is not None and getattr(self, "_ocr_media", media.pk) != media.pk:
            fut = None  # fondagi OCR albomning boshqa rasmi uchun
        if fut is not None:
            self._ocr_future = None
            _OCR_RUNNING.pop(media.pk, None)
            try:
                q.ocr_text = fut.result(timeout=40) or ""
                Media.objects.filter(pk=media.pk).update(ocr_text=q.ocr_text)
                return
            except Exception:  # noqa: BLE001 — fonda o'qilmadi: odatdagidek
                pass
        data = self._media_bytes(q, media)
        with _OCR_SLOTS:  # OCR protsessorni ko'p yeydi — bir vaqtda cheklangan son (qolgan ishlar to'xtamaydi)
            q.ocr_text = ocr.read_text(data or b"")
        Media.objects.filter(pk=media.pk).update(ocr_text=q.ocr_text)

    def _alert(self, q, media):
        """Skrinshotdagi qizil yozuv (xato sababi) — alohida o'qiladi va savolga yoziladi."""
        prev = getattr(media, "prev_alert", None)
        if prev is not None:  # aynan shu rasm avval o'qilgan — qayta OCR qilinmaydi
            q.alert_text = prev
            return
        data = self._media_bytes(q, media)
        if not data:
            return

        def run():
            with _OCR_SLOTS:
                return ocr.red_text(data, timeout=ALERT_SECONDS)
        if self.executor is None:
            q.alert_text = run()
            return
        t0 = time.monotonic()
        try:  # qizil yozuv — qo'shimcha belgi: javobni ALERT_SECONDS dan ortiq kutdirmaydi (28788: 15,5 s, AN10)
            q.alert_text = _OCR_POOL.submit(run).result(timeout=ALERT_SECONDS) or ""
        except Exception:  # noqa: BLE001 — ulgurmadi / pool yopilgan: qizil yozuvsiz davom etiladi
            q.alert_text = ""
        if not q.alert_text and time.monotonic() - t0 >= 0.95 * ALERT_SECONDS:  # tesseract ham shu muddatda to'xtaydi — xatosiz bo'sh qaytadi
            self.timing = {**getattr(self, "timing", {}), "alert_late": 1}

    def _autolabel(self, media, d):
        """Ishonchli moslik (tasdiqlangan shablon/javob, ≥90%) — rasmni shu yozuvning namunasi qilib o'rganadi."""
        if (media and media.kind == Media.PHOTO and not media.label_id and not media.ignored and self.settings.image_autolabel and d.entry
                and d.entry.status == Entry.APPROVED and d.stage in ("template", "faq") and d.confidence >= 90):
            vision.label([media], d.entry, "bot", auto=True)

    @staticmethod
    def _script(q, text):
        """Savol o'zbek kirilida bo'lsa — javob matni ham kirillga o'giriladi."""
        return translit.lat2cyr(text) if text and translit.is_uz_cyrillic(q.text) else text

    def _decorate(self, q, d, body_html):
        """Javob boshida savol beruvchi; supervayzer harakati kerak bo'lsa — uning supervayzeri (kontaktlar bo'yicha)."""
        s = self.settings
        head = engine.mention_html(q.user) + ", " if s.mention_asker and q.user else ""
        if s.mention_responsible:
            body_html = engine.tag_people(body_html)
        tail = ""
        if s.mention_supervisor and q.user and engine.needs_supervisor(d) and not engine.is_leader(q.user):
            line = engine.supervisor_line(q.user, q.lang)
            if line:
                tail = "\n\n" + line
        if s.answer_test_note:
            if s.signature:  # test rejimi yozuvi imzo o'rnini bosadi ("🤖 avto-javob" ikki marta chiqmasin)
                body_html = body_html.replace(f"\n\n<i>{engine.html.escape(s.signature)}</i>", "")
            tail += review.note_html(q.lang)
        return head + body_html + tail

    def _send_answer(self, q, body_html, entry=None, buttons=None):
        """Javob matni + (bo'lsa) yozuvga biriktirilgan rasm/video/fayllar, savolga reply qilib."""
        return self._send_with_media(q, body_html, entry, buttons, self._pg())

    def _send_with_media(self, q, body_html, entry=None, buttons=None, pg=None):
        """Matn va media BITTA xabarda (30.11): file_id tayyor bo'lsa — oraliq xabar darhol mediali javobga aylanadi;
        tayyor bo'lmasa — matn darhol, media fonda yuklanib SHU xabarga qo'shiladi (yangi xabar emas). Matn caption
        chegarasidan uzun yoki ortiqcha fayl bo'lsa — qolgani alohida, bitta guruhda."""
        from . import answer_media
        try:
            items = answer_media.plan(q, entry, Settings.load(), self.bot.id) if entry else []
        except Exception:  # noqa: BLE001 — media javob matnini to'xtatmasin
            log.exception("answer media plan")
            items = []
        head, rest = None, items
        if (items and items[0]["kind"] in getattr(self.tg, "EDIT_KINDS", ())
                and answer_media.visible_len(body_html) <= answer_media.CAPTION_MAX):
            head, rest = items[0], items[1:]
        ready = head if head and head["file_id"] else None
        sent = pg.finish(body_html, buttons, media=ready) if pg is not None else None
        if sent is None and ready:
            sent = self._captioned(q, ready, body_html, buttons)
            if sent is None:
                rest = items
        elif sent is not None and ready and not sent.get("media"):
            rest = items  # mediali tahrir o'tmadi — matn ketdi, fayl alohida
        if sent is None:
            sent = self._safe_send(q.chat_id, body_html, reply_to=q.message_id, buttons=buttons)
        if not sent:
            return sent
        late = head if head is not None and ready is None else None
        if late or rest:
            args = (q, rest, late, sent.get("message_id"), body_html, buttons)
            if self.executor is not None and not self.history:
                threading.Thread(target=self._send_files, args=args, name="support-files", daemon=True).start()
            else:
                self._send_files(*args)
        return sent

    def _captioned(self, q, item, body_html, buttons):
        try:
            r, _fid = self.tg.send_captioned(q.chat_id, item, body_html, reply_to=q.message_id, buttons=buttons)
            return r
        except TelegramError as e:
            log.warning("send_captioned failed: %s", e)
            return None

    @staticmethod
    def _load_file(item):
        """Fayl baytlari: diskdagi; yo'q bo'lsa (slim — asli Telegram'da) boshqa bot orqali."""
        if not item.get("file_id") and not item.get("data"):
            item["data"] = slim.best_bytes(item["media"])
        return bool(item.get("file_id") or item.get("data"))

    def reattach(self, q, entry, message_id, body_html, buttons=None):
        """M11: qayta ko'rsatilgan (matnli) javobga yozuvning fayli qaytariladi — asl javob bitta mediali xabar bo'lgan bo'lsa."""
        from . import answer_media
        items = answer_media.plan(q, entry, Settings.load(), self.bot.id)
        if (items and items[0]["kind"] in getattr(self.tg, "EDIT_KINDS", ())
                and answer_media.visible_len(body_html) <= answer_media.CAPTION_MAX):
            self._send_files(q, [], items[0], message_id, body_html, buttons)
            return True
        return False

    def _send_files(self, q, items, late=None, message_id=None, body_html="", buttons=None):
        """late — yuborilgan javob xabariga qo'shiladigan media; items — alohida yuboriladiganlar."""
        from . import answer_media
        try:
            if late is not None and message_id and self._load_file(late):
                try:
                    _r, fid = self.tg.edit_media(q.chat_id, message_id, late, body_html, buttons)
                    answer_media.remember(late, fid)
                except TelegramError as e:
                    log.warning("edit_media failed: %s", e)
                    items = [late, *items]
            items = [x for x in items if self._load_file(x)]
            if items:
                new_ids = self.tg.send_media(q.chat_id, items, reply_to=q.message_id)
                for x, fid in zip(items, new_ids or []):
                    answer_media.remember(x, fid)
        except TelegramError as e:
            log.warning("send_media failed: %s", e)
        except Exception:  # noqa: BLE001
            log.exception("answer files")
        finally:
            if threading.current_thread().name == "support-files":
                close_old_connections()

    def _send_draft(self, q, d, escalated=False):
        if not self.bot.admin_chat_id:
            return None
        if self.executor is not None and not self.history:
            # admin chatiga kartochka (rasmlar bilan yuklash sekin bo'lishi mumkin) — fonda: guruhdagi javobni kutdirmaydi
            threading.Thread(target=self._draft_bg, args=(q.pk, d, escalated), name="support-admin", daemon=True).start()
            return None
        return self._draft_now(q, d, escalated)

    def _draft_bg(self, qid, d, escalated):
        close_old_connections()
        try:
            q = Message.objects.select_related("user", "group").filter(pk=qid).first()
            if q is not None:
                self._draft_now(q, d, escalated)
        except Exception:  # noqa: BLE001
            log.exception("admin draft failed")
        finally:
            close_old_connections()

    def _draft_now(self, q, d, escalated=False):
        from . import adminmsg
        esc = engine.html.escape
        head = "🚨 Odamga uzatildi" if escalated else "🕶 Soya rejimi"
        parts = []
        label = {"template": "Shablon", "faq": "Bazadan", "rule": "Qoida", "ai": "AI", "prbc": "PRBC holati"}.get(d.stage, "Taklif")
        if not d.text:
            parts.append("❔ Javob topilmadi")
        if d.entry and d.entry.attachments:
            from . import answer_media
            n = len(answer_media.active_ids(d.entry)) if answer_media.mode(d.entry, Settings.load()) != "off" else 0
            off = len(d.entry.attachments) - n
            parts.append(f"📎 {n} ta fayl javob bilan yuboriladi" + (f", {off} tasi chernovik / o'chiq" if off else ""))
        if d.stage == "image":
            parts.append("🖼 Rasm turi o'rgatilgan namunadan tanildi")
        if d.note:
            parts.append(f"<i>{esc(d.note[:300])}</i>")
        line = engine.responsible_line(d.responsible, "uz")
        if line:
            parts.append(esc(line))
        buttons = []
        if d.text and not escalated:
            buttons.append({"text": "✅ Guruhga yuborish", "callback_data": f"send:{q.id}"})
        buttons.append({"text": "✖️ Yopish", "callback_data": f"skip:{q.id}"})
        warn = " · ⚠️ tasdiqlanmagan" if d.unapproved else ""
        body = adminmsg.card(q, head, extra=parts, answer=d.text or "",
                             answer_label=f"💬 <b>{label}</b> ({d.confidence}%){warn}")
        return adminmsg.send(self.tg, self.bot.admin_chat_id, q, body, buttons=[buttons])

    def _send_candidate(self, entry, q, staff_name):
        if not self.bot.admin_chat_id or not entry:
            return None
        from . import adminmsg
        esc = engine.html.escape
        text = adminmsg.card(q, "📚 Yangi javob nomzodi",
                             extra=["⭐ Ustuvor (bot javobi tuzatildi)" if entry.priority else "", f"🧑‍💼 Javob bergan: {esc(staff_name)}"],
                             answer=entry.answer, answer_label="💬 Xodim javobi")
        row = [{"text": "✅ Tasdiqlash", "callback_data": f"ap:{entry.id}"},
               {"text": "❌ Rad etish", "callback_data": f"rj:{entry.id}"}]
        url = panel_url(f"/support/review?entry={entry.id}")
        buttons = [row] + ([[{"text": "✏️ Panelda tahrirlash", "url": url}]] if url else [])
        return adminmsg.send(self.tg, self.bot.admin_chat_id, q, text, buttons=buttons)

    def _dup_note(self, q, prev):
        """Bir xil ekran/savol qayta kelsa — qisqa eslatma (oldingi javobga havola bilan)."""
        link = q.group.message_link(prev.bot_reply_id or prev.message_id) if q.group_id else ""
        txt = "☝️ Bu bo'yicha javob yuqorida berilgan" if q.lang != "ru" else "☝️ Ответ на это уже дан выше"
        html_text = f'<a href="{link}">{engine.html.escape(txt)}</a>' if link else engine.html.escape(txt)
        if not (self._pg().finish(html_text)):
            self._safe_send(q.chat_id, html_text, reply_to=q.message_id)

    @staticmethod
    def _owner_member(d):
        """Javobdagi mas'ul (shaxs; jamoa — Supervayzerlar kabi — emas)."""
        from zona.models import Member
        for r in d.responsible or []:
            if r.get("contact"):
                return engine.owner_of(f"c:{r['contact']}")
            if r.get("id") and not r.get("is_team"):
                return Member.objects.filter(pk=r["id"]).first()
        if d.entry is not None and d.entry.responsible_id and not d.entry.responsible.is_team:
            return d.entry.responsible
        return None

    @staticmethod
    def _addressed(q, member):
        """Agent so'rovni mas'ulning o'ziga yozganmi: @username yoki ismi ("Saidabror", "Саидаброр", "@StargroupSaid")."""
        text = q.text or ""
        tgs = [t.lstrip("@").lower() for t in [member.telegram] if t]
        if any("@" + t in text.lower() for t in tgs):
            return True
        if engine.handoff_to(text) == member:
            return True
        words = engine.re.findall(r"[a-z]+", engine.fold(text))
        names = {w for w in engine.re.findall(r"[a-z]+", engine.fold(member.name or "")) if len(w) >= 5}
        return any(w in names for w in words)

    @staticmethod
    def _handoff_answer(d):
        """Javob — faqat "bu so'rovni X bajaradi" (o'rganilgan uzatish): ko'rsatma emas."""
        t = (d.text or "").strip()
        return (d.entry is not None and d.entry.claude_kind in ("status", "handoff")) or t.startswith(
            ("Bu so'rovni **", "Этот запрос выполняет **"))

    def _respond_parts(self, q, d, settings):
        """Albomda turli ekranlar — har biriga alohida javob (bir xilini shu odam yaqinda olgan bo'lsa — qisqa eslatma)."""
        buttons = review.buttons(q, settings)
        first = None
        for idx, e, conf in d.parts:
            head = f"🖼 Фото {idx + 1}" if q.lang == "ru" else f"🖼 {idx + 1}-rasm"
            prev = self._claim(q, e)
            if prev is not None:
                note = "☝️ ответ выше" if q.lang == "ru" else "☝️ javobi yuqorida"
                self._safe_send(q.chat_id, engine.html.escape(f"{head}: {note}"), reply_to=q.message_id)
                continue
            part = engine.Decision("image", e, conf, engine.render_answer(e, engine.extract_fields(e, q.ocr_text or ""), q.lang),
                                   False, [], {})
            body = f"{head}\n" + self._script(q, engine.vary(part, q.lang, settings))
            html_text = self._decorate(q, part, engine.to_html(body, settings.signature))
            if first is None:
                first = self._send_answer(q, html_text, e, buttons)
                if first:
                    q.reply_html, q.collapsed_at = html_text, None
            else:
                self._send_with_media(q, html_text, e)
        if first is None:
            self._pg().drop()
        q.status, q.answered_by, q.answered_at = Message.ANSWERED, "bot", timezone.now()
        if first:
            q.bot_reply_id = first.get("message_id")
        q.save()
        return q

    def _pg(self):
        """Joriy oraliq xabar (bo'lmasa — hech narsa qilmaydigan bo'sh obyekt)."""
        pg = getattr(self, "progress", None)
        if pg is not None:
            pg.on_done = self._replied
        return pg if pg is not None else Progress(self.tg, Message(chat_id=0, message_id=0), False)

    def _tries(self):
        f = getattr(self.tg, "last_tries", None)
        return f() if callable(f) else 0

    def _replied(self, tries=None):
        if getattr(self, "_t_reply", 0) is None:
            self._t_reply = time.monotonic()  # guruhga birinchi javob ketgan payt (tezlik o'lchovi)
            self._send_tries = self._tries() if tries is None else tries

    # AN40 (3): ikki qisqa urinish (ANSWER_TIMEOUT) tarmoqda uzilsa — javob yo'qolmasin: oxirgi bir urinish uzunroq muddat bilan
    LAST_CHANCE_TIMEOUT = 12

    def _safe_send(self, chat_id, text, reply_to=None, buttons=None, timeout=None, retries=None):
        """Guruhga xabar. Standart: ANSWER_TIMEOUT s × (1 + ANSWER_RETRIES) (AN40 (3), oldin 12 s × 3); ikkalasi tarmoqda uzilsa —
        yana bir urinish LAST_CHANCE_TIMEOUT bilan. timeout berilgan (qisqa uzatish xabari, AN10 (1)) — oxirgi urinishsiz."""
        last_chance = timeout is None
        try:
            try:
                sent = self.tg.send(chat_id, text, reply_to=reply_to, buttons=buttons, timeout=timeout or ANSWER_TIMEOUT,
                                    retries=ANSWER_RETRIES if retries is None else retries)
                tries = self._tries()
            except TelegramError as e:
                if e.code or not last_chance:
                    raise
                done = self._tries()
                log.warning("send: %d qisqa urinish uzildi — oxirgi urinish %d s (chat=%s)", done, self.LAST_CHANCE_TIMEOUT, chat_id)
                sent = self.tg.send(chat_id, text, reply_to=reply_to, buttons=buttons, timeout=self.LAST_CHANCE_TIMEOUT, retries=0)
                tries = done + 1
            if sent:
                self._replied(tries)
            return sent
        except TelegramError as e:
            log.warning("send failed chat=%s: %s", chat_id, e)
            Bot.objects.filter(pk=self.bot.pk).update(last_error=f"sendMessage: {e}"[:500])
            return None


# ====================================================================== bilim bazasi amallari
# AN38 (PM 02.12 17:30): xodim javobi bilim emas — yo'naltirish, savolga savol / ma'lumot so'rash, aniq holatda bajarilgan ish
# (bugun #2475–#2490: «это не ко мне, супервайзер», «Обратитесь к супервайзеру», «Видео запишите…», «Ikkalasini alohida ajratip berdim»)
LEARN_ASK_RX = re.compile(r"(?i)(anydesk|эни\s?деск|видео\s+запиш\w*|запишите\s+видео|video\s+(oling|oberin|yozing|yuboring|tashlang)|"
                          r"непонятно|tushunmadim|tushunarsiz)")
LEARN_CASE_RX = re.compile(r"(?i)(?<!\w)(yuborildi|yubordim|berdim|berildi|qildim|qilindi|qo.?shildi|qo.?shdim|ochildi|ochdim|tuzatildi|"
                           r"tuzatdim|o.?chirildi|o.?chirdim|ajrat\w*|отвяза\w*|привяза\w*|отправил\w*|отправлен\w*|исправил\w*|"
                           r"исправлен\w*|добавил\w*|добавлен\w*|удалил\w*|удален\w*|сделал\w*|сделано|готово|открыл\w*|"
                           # AN38 (g), PM 03.12 16:35: «Sizga qr code jonatdim», «Ей логин и пароль изменили»
                           r"jo.?natdim|jonatdim|жўнатдим|жонатдим|изменил\w*|поменял\w*|сменил\w*)(?!\w)")
# AN38 (j): F.I.Sh. — otasining ismi qo'shimchasi, familiya + ism yoki ketma-ket 3 ta bosh harfli so'z (registrga sezgir)
_UP, _LO = "A-ZА-ЯЁЎҚҒҲ", "a-zа-яёўқғҳ'ʻ’"
PERSON_NAME_RX = re.compile(
    rf"(?<![{_UP}{_LO}])[{_UP}][{_LO}]{{2,}}(?:ovich|evich|ovna|evna|o.?g.?li|ugli|qizi|kizi|ович|евич|овна|евна|угли|ўғли|қизи|кизи)(?![{_LO}])"
    rf"|(?<![{_UP}{_LO}])[{_UP}][{_LO}]{{2,}}(?:ov|ova|ev|eva|ов|ова|ев|ева|ин|ина)\s+[{_UP}][{_LO}]{{2,}}(?![{_LO}])"
    rf"|(?<![{_UP}{_LO}])[{_UP}][{_LO}]{{2,}}\s+[{_UP}][{_LO}]{{2,}}\s+[{_UP}][{_LO}]{{2,}}(?![{_LO}])"
    rf"|(?<![{_UP}{_LO}])[{_UP}]{{3,}}(?:OV|OVA|EV|EVA|ОВ|ОВА|ЕВ|ЕВА)\s+[{_UP}]{{3,}}(?![{_UP}])")
# shu holatga ishora («Это не аптека», «У вас не правильно механика», «Sizga …») — qisqa, ko'rsatmasiz javob nomzod emas
CASE_REF_RX = re.compile(r"(?i)(?<!\w)(это|у\s+вас|ей|ему|sizga|sizda|сизга|сизда)(?!\w)")
CASE_NUMBER_RX = re.compile(r"(?i)\d{1,3}(?:[ .,]\d{3})+|(?<!\d)\d{5,}(?!\d)|[A-Z]{2,5}-\d{4,}|№\s?\d+|UZ-\d{6,}")  # AN38 (k): 0x08 bayti o'rniga
SHOT_NAME_RX = re.compile(r"(?im)^\W*(screenshot|скриншот|снимок\s+экрана|img[_\-]?\d+)\b[^\n]*$")


def staff_knowledge(answer):
    """AN38: xodim javobi bilim bazasi nomzodi bo'la oladimi (umumiy qoida, bir martalik ish emas)."""
    from .tasks import DONE_MARK_RX, REDIRECT_RX, asks_back, mentions_ext, mentions_internal, pleasantry
    a = " ".join((answer or "").split())
    words = len(re.findall(r"\w+", a))
    if re.match(r"^\W*@\w+", a) or mentions_internal(a) or mentions_ext(a):
        return False  # AN38 (a): xodimga yozilgan (xodimlararo) gap — «@anarbekoov Почему сегодня много запросов»
    if asks_back(a) or pleasantry(a):
        return False  # AN38 (c): «?» siz so'roq gap; xushmuomala gap
    if words < 2 or engine.greeting_only(a) or engine.is_clarifying(a) or REDIRECT_RX.search(a) or LEARN_ASK_RX.search(a):
        return False
    if "?" in a and words <= 20:
        return False  # savolga savol bilan javob — aniqlashtirish («В уведомлениях что написано? …»)
    if (DONE_MARK_RX.search(a) or LEARN_CASE_RX.search(a)) and words <= 12:
        return False  # shu holatda bajarilgan ish
    first = re.split(r"[.!?\n]", (answer or "").strip(), maxsplit=1)[0]
    if DONE_MARK_RX.search(first) or LEARN_CASE_RX.search(first):
        return False  # AN38 (i): birinchi gapda bajarildi belgisi / shu holat fe'li («Она добавлена. …», «✅✅ …») — so'z sonidan qat'i nazar
    if PERSON_NAME_RX.search(answer or ""):
        return False  # AN38 (j): javobda F.I.Sh. — bilim bazasiga shaxs ma'lumoti tushmasin (#2514)
    from .tasks import IMPERATIVE_RX
    if not IMPERATIVE_RX.search(a) and (words <= 2 or (words <= 6 and CASE_REF_RX.search(a))):
        return False  # AN38 (g): shu holat bayoni — «Видео нет», «Это не аптека», «У вас не правильно механика»
    return True


def learn_question(text):
    """AN38 (2): bilim nomzodi sarlavhasi — salom, @username, «Screenshot (…)» fayl nomisiz (mazmunsiz bo'lsa — "")."""
    from .tasks import MENTION_RX, strip_greeting
    lines = [strip_greeting(" ".join(MENTION_RX.sub(" ", x).split())) for x in SHOT_NAME_RX.sub("", text or "").splitlines()]
    return "\n".join(x for x in lines if x).strip()


def learn(q, answer, staff_name, priority=False, ask_first="", source="staff", responsible=None, answer_ru=""):
    """Xodim javobidan bilim bazasiga nomzod (status=new). Tasdiqlanmaguncha bot uni ishlatmaydi.

    Qaytaradi: (yozuv, yangimi). Juda o'xshash nomzod bor bo'lsa — yangisi ochilmaydi, savol ko'rinishi unga qo'shiladi;
    tasdiqlangan javob allaqachon bor bo'lsa (va bot javobi tuzatilmagan bo'lsa) — nomzod kerak emas.
    """
    if source != "panel" and q.group_id and q.group.is_test:
        return None, False  # test guruh (egasining sinovi) — bilim bazasiga o'rganilmaydi (T1); paneldan — admin qarori
    text = q.text.strip() if source == "panel" else learn_question(q.text)  # AN38 (2): salom, @, «Screenshot (…)» siz
    if engine.substantive(text) or not q.ocr_text:
        question = text or q.ocr_text.strip()[:300]
    else:
        # rasmli savol: holat qatori emas, skrinshotdagi asosiy (xato) xabar — savol shu bo'yicha o'rganiladi
        main = ocr.main_message(q.ocr_text)
        question = " — ".join(x for x in (text, main) if x) or q.ocr_text.strip()[:300]
    if not question or len(answer.strip()) < 3 or (source != "panel" and engine.not_an_answer(answer)):
        return None, False
    if source != "panel" and not staff_knowledge(answer):
        return None, False  # AN38 (1): yo'naltirish, aniqlashtirish, shu holatdagi bajarilgan ish — bilim emas
    if source != "panel" and not text and len(re.findall(r"[^\W\d_]{2,}", question)) < 3:
        return None, False  # AN38 (2): izohsiz skrin, ekran matni 1–2 so'z («Ваш доступ») — sarlavha mazmunsiz
    if source != "panel" and (not engine.learnable_answer(answer) or not engine.learnable_question(question)):
        # salomlashuv / "Нукус к3" / "тоже самое" yoki "Готово ✅", "Bu so'rovni X bajaradi" — bilim emas. Rasmli savolda ham
        # (AN38 (2)): ekran matni mazmunsiz bo'lsa («Ваш доступ», «Screenshot (…)») — yozuv yo'q
        return None, False
    with engine.group_profile(q.group if q.group_id else None):
        pool = [e for e in Entry.objects.filter(kind=Entry.FAQ, status__in=[Entry.NEW, Entry.REVIEW, Entry.APPROVED]) if engine.visible(e)]
    match, score = engine.match_faq(question, pool)
    if match and score >= 88:
        if match.status == Entry.APPROVED and not priority:
            return match, False
        if match.status in (Entry.NEW, Entry.REVIEW):
            match.questions = list(dict.fromkeys([*(match.questions or []), question[:1000]]))[:50]
            if ask_first and not match.ask_first:
                match.ask_first = ask_first[:1000]
            if responsible is not None and (not match.responsible_id or (match.responsible.level == "EXT" and responsible.level != "EXT")):
                # AN38 (d): nomzod mas'uli — birinchi javob bergan ichki xodim; keyingi tashqi jamoa javobi uni almashtirmaydi
                # (#2496: Saidabror nomzodi 11:48 da Pro-target bo'lib qolgan)
                match.responsible = responsible
            elif not match.responsible_id:
                match.responsible = learn_owner(question)
            match.priority = match.priority or priority
            match.sources = _add_source(match.sources, q)
            match.save(update_fields=["questions", "ask_first", "priority", "sources", "responsible", "updated_at"])
            return match, False
    # AN38 (g): sarlavha — birinchi mazmunli qator (faqat UZ-kod / raqam qatori emas); bunday qator yo'q — yozuv yo'q
    lines = [x for x in question.splitlines() if len(re.findall(r"[^\W\d_]{3,}", re.sub(r"(?i)uz-\d+", " ", x))) >= 1]
    if not lines and source != "panel":
        return None, False
    title = (lines or question.splitlines() or [question])[0][:190]
    return Entry.objects.create(kind=Entry.FAQ, title=title, questions=[question[:1000]], answer=answer.strip(),
                                audience="operators" if q.group_id and q.group.profile == Group.OPERATORS else "",
                                answer_ru=(answer_ru or "").strip(), ask_first=ask_first[:1000], status=Entry.NEW,
                                source=source, author=staff_name, priority=priority, sources=_add_source(None, q),
                                responsible=responsible or learn_owner(question)), True


def learn_owner(text):
    """O'rganilgan savolning mas'uli: toifa mas'uli (masalan, aksiya — operator), bo'lmasa zona qidiruvidagi aniq mas'ul."""
    from zona.models import Member

    from . import systems
    m = engine.category_owner(systems.detect(text or "")["category"])
    if isinstance(m, engine.ContactOwner):
        return m.team  # bilim bazasidagi mas'ul — xodim/jamoa (Member); jamoa a'zosi — o'z jamoasi
    if m is not None:
        return m
    try:
        _task, conf, resp = engine.rule_answer((text or "")[:200], "uz")
    except Exception:  # noqa: BLE001 — qidiruv yiqilsa ham o'rganish to'xtamasin
        return None
    if resp and conf >= Settings.load().route_threshold:
        return Member.objects.filter(pk=resp[0].get("id")).first()
    return None


def _add_source(ids, q):
    """Manba savollar ro'yxati (oxirgi 20 tasi): tasdiqlashda savolning o'zi va fayllari ko'rsatiladi."""
    if not q.pk:
        return ids
    return list(dict.fromkeys([*(ids or []), q.pk]))[-20:]


def snapshot(entry, editor, note=""):
    EntryVersion.objects.create(entry=entry, title=entry.title, questions=entry.questions, triggers=entry.triggers,
                                extract=entry.extract, answer=entry.answer, answer_ru=entry.answer_ru,
                                editor=editor or "", note=note[:200])


@transaction.atomic
def approve(entry, by):
    """Tasdiqlash. Kutayotgan tahrir bo'lsa — eski holat versiyaga yoziladi, tahrir qo'llanadi."""
    if entry.pending:
        snapshot(entry, by, "tahrir tasdiqlandi")
        for f in ("title", "questions", "triggers", "extract", "answer", "answer_ru", "ask_first", "attachments", "media_drafts"):
            if f in entry.pending:
                setattr(entry, f, entry.pending[f])
        entry.pending = None
    entry.status = Entry.APPROVED
    entry.approved_by, entry.approved_at = by or "", timezone.now()
    entry.priority = False
    entry.save()
    if entry.claude_kind == "general":
        # Claude umumlashtirgan standart javob tasdiqlandi — u qamragan takror savollar shunga qo'shiladi (arxivga)
        from .dedupe import absorb
        absorb(entry.pk, list(entry.claude_covers.values_list("pk", flat=True)), by)
    return entry


def reject(entry, by):
    if entry.pending and entry.status == Entry.APPROVED:
        entry.pending = None  # faqat tahrir rad etildi, tasdiqlangan javob qoladi
    else:
        entry.status = Entry.REJECTED
    entry.approved_by = by or ""
    entry.save()
    return entry


# ====================================================================== oqimlar
def _full_name(u):
    return " ".join(x for x in (u.get("first_name"), u.get("last_name")) if x)[:150]


PROGRESS = {
    "uz": {"start": ["Savolingizni ko'ryapman", "Ko'rib chiqyapman", "Hozir yordam beraman"],
           "photo": ["Skrinshotni o'qiyapman", "Ekrandagi xabarni aniqlayapman", "Rasmni tekshiryapman"],
           "think": ["Bilim bazasidan qidiryapman", "O'xshash holatlarni solishtiryapman"],
           "write": ["Javobni yozyapman", "Javobni tekshiryapman", "Deyarli tayyor"],
           "more": "yana biroz…", "done": "Tayyor"},
    "ru": {"start": ["Смотрю ваш вопрос", "Разбираюсь", "Сейчас помогу"],
           "photo": ["Читаю скриншот", "Разбираю сообщение на экране", "Проверяю изображение"],
           "think": ["Ищу в базе знаний", "Сравниваю похожие случаи"],
           "write": ["Пишу ответ", "Проверяю ответ", "Почти готово"],
           "more": "ещё чуть-чуть…", "done": "Готово"},
}
CLOCKS = "🕐🕑🕒🕓🕔🕕🕖🕗🕘🕙🕚🕛"
ICONS = {"start": "🔎", "photo": "🖼", "think": "📚", "write": "✍️"}
_EXPECTED = {"at": 0.0, "v": {"start": 1.0, "photo": 2.5, "think": 1.0, "write": 6.0}}


def expected_seconds():
    """Bosqichlarning kutilgan davomiyligi — oxirgi savollarning haqiqiy o'lchovlaridan (5 daqiqa kesh)."""
    import statistics
    if time.monotonic() - _EXPECTED["at"] < 300:
        return _EXPECTED["v"]
    v = dict(_EXPECTED["v"])
    try:
        rows = list(Message.objects.filter(kind=Message.QUESTION, timing__isnull=False).order_by("-id")
                    .values_list("timing", "stage")[:300])
        def med(key, stage=None):
            xs = [t[key] / 1000 for t, st in rows if isinstance(t, dict) and isinstance(t.get(key), (int, float))
                  and (stage is None or st == stage)]
            return statistics.median(xs) if len(xs) >= 5 else None
        photo = (med("media") or 0) + (med("ocr") or 0)
        v["photo"] = round(max(1.0, min(15.0, photo or v["photo"])), 1)
        v["write"] = round(max(2.0, min(30.0, med("decide", "ai") or v["write"])), 1)
    except Exception:  # noqa: BLE001
        pass
    _EXPECTED.update(at=time.monotonic(), v=v)
    return v


class Progress:
    """Oraliq xabar: har bir savolga darhol reply, keyin har soniyada jonli animatsiya — aylanayotgan soat, to'lib
    borayotgan chiziq va teskari sanoq ("~3 s"), bosqich nomi almashadi (ustida Telegram'ning "yozmoqda…" belgisi).
    Oxirida shu xabar tahrirlanib haqiqiy javobga aylanadi; keraksiz bo'lsa — "o'chirish" kadri bilan yo'qoladi."""

    _live: dict = {}  # xabar id -> faol Progress (kechiktirilgan rasm qayta ishlansa, animatsiya uzilmay davom etadi)

    def __init__(self, tg, q, enabled, existing=None, every=1.0, max_frames=25):
        self.tg, self.q, self.enabled, self.id = tg, q, enabled, existing
        self.key, self.every, self.max_frames = "start", every, max_frames
        self.phase_at = time.monotonic()
        self._stop = threading.Event()
        self._thread = None
        self._i = 0
        # kadr va yakuniy javob bitta navbatda: javobdan keyin hech bir kadr yetib borib uni bosib ketmaydi
        self._edit_lock = threading.Lock()
        self._net_err = False  # kadr tarmoqda "osilib" qolgan bo'lsa — javob keyin yana bir bor tasdiqlanadi

    def _lang(self):
        return "ru" if self.q.lang == "ru" else "uz"

    def _frame(self, i):
        lang = self._lang()
        texts = PROGRESS[lang][self.key]
        label = texts[(i // 3) % len(texts)]
        exp = expected_seconds().get(self.key, 2.0)
        elapsed = time.monotonic() - self.phase_at
        frac = min(0.95, elapsed / max(exp, 0.5))
        cells = round(frac * 10)
        bar = "▰" * cells + "▱" * (10 - cells)
        remain = int(exp - elapsed + 0.999)
        tail = f"~{remain} s" if remain > 0 else PROGRESS[lang]["more"]
        return f"{CLOCKS[i % len(CLOCKS)]} {ICONS[self.key]} {label}…\n<code>{bar}</code> {tail}"

    def begin(self):
        """Darhol reply (yoki oldingi xabarni davom ettirish) va animatsiya."""
        if not self.enabled:
            return
        try:
            if self.id is None:
                # qisqa kutish, qayta urinishsiz: tarmoq sekin bo'lsa oraliq xabarsiz davom etamiz (javob kechikmaydi)
                # AN40 (3): 12 → ANSWER_TIMEOUT s — osilgan oraliq xabar butun javobni kutdirmasin (javob keyin oddiy xabar bo'lib ketadi)
                sent = self.tg.send(self.q.chat_id, self._frame(0), reply_to=self.q.message_id, timeout=ANSWER_TIMEOUT, retries=0)
                self.id = (sent or {}).get("message_id")
        except Exception as e:  # noqa: BLE001 — oraliq xabar javobni to'xtatmasin
            log.warning("progress failed: %s", e)
        if self.id is None:
            return
        if self.q.pk and not (self.q.timing or {}).get("ph"):
            try:  # jarayon uzilsa, qayta ishga tushganda shu xabardan davom ettiriladi
                self.q.timing = {**(self.q.timing or {}), "ph": self.id}
                Message.objects.filter(pk=self.q.pk).update(timing=self.q.timing)
            except Exception:  # noqa: BLE001
                pass
        old = Progress._live.get(self.id)
        if old is not None and old is not self:
            old._stop.set()  # oldingi bosqich animatsiyasi shu yerdan davom etadi
        Progress._live[self.id] = self
        if self._thread is None and hasattr(self.tg, "edit_text"):
            self._thread = threading.Thread(target=self._run, name="support-progress", daemon=True)
            self._thread.start()

    def phase(self, key):
        if key != self.key:
            self.key, self.phase_at = key, time.monotonic()

    def show(self, key):  # eski chaqiruvlar bilan moslik
        self.phase(key)
        self.begin()

    def tick(self, *a, **k):  # eski nom
        self.begin()

    def _run(self):
        last_typing = 0.0
        for i in range(1, self.max_frames + 1):
            if self._stop.wait(self.every):
                return
            try:
                if time.monotonic() - last_typing > 4:
                    self.tg.typing(self.q.chat_id)
                    last_typing = time.monotonic()
                with self._edit_lock:
                    if self._stop.is_set():
                        return
                    self.tg.edit_text(self.q.chat_id, self.id, self._frame(i), quiet=True)
            except Exception as e:  # noqa: BLE001 — limitga tushsa animatsiya to'xtaydi, javob esa ketadi
                if "429" in str(e) or "Too Many" in str(e):
                    return
                if "not modified" not in str(e):
                    self._net_err = True

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(0.6)

    def finish(self, html_text, buttons=None, media=None):
        """Oraliq xabarni javobga aylantirish. Bo'lmasa — None (chaqiruvchi oddiy xabar yuboradi)."""
        self.stop()
        Progress._live.pop(self.id, None)
        if self.id is None or not hasattr(self.tg, "edit_text"):
            return None
        got = self._edit_lock.acquire(timeout=self.LOCK_WAIT)  # yo'ldagi kadr tugashini kutish (tarmoq sekin bo'lsa ham tartib saqlanadi)
        try:
            with_media = False
            if media is not None and hasattr(self.tg, "edit_media"):
                try:
                    self.tg.edit_media(self.q.chat_id, self.id, media, html_text, buttons)
                    with_media = True
                except Exception as e:  # noqa: BLE001 — media o'tmasa ham matn ketadi
                    log.warning("edit_media failed: %s", e)
            if not with_media:
                self.tg.edit_text(self.q.chat_id, self.id, html_text, buttons=buttons)
            cb = getattr(self, "on_done", None)
            if cb:
                cb()
            if self._net_err or not got:
                self._confirm(html_text, buttons)
            return {"message_id": self.id, **({"media": True} if with_media else {})}
        except Exception as e:  # noqa: BLE001
            if "not modified" in str(e):
                return {"message_id": self.id}
            log.warning("progress finish failed: %s", e)
            if "Tarmoq" in str(e) or "timed out" in str(e):
                # tarmoq uzilishi: tahrir yetib borgan bo'lishi mumkin — xabar o'chirilmaydi, fonda qayta yoziladi;
                # baribir bo'lmasa — javob yangi xabar bo'lib ketadi va oraliq xabar o'chiriladi
                self._confirm(html_text, buttons, fallback=True)
                return {"message_id": self.id}
            self.drop()
            return None
        finally:
            if got:
                self._edit_lock.release()

    CONFIRM_AFTER = (3.0, 12.0)
    # AN40 (3): yo'ldagi kadrni ko'pi bilan 2 s kutamiz (oldin 10 s); ulgurmasa — javob baribir yoziladi, keyin _confirm
    # 3 s va 12 s dan so'ng qayta tasdiqlaydi (kech yetgan kadr javobni bosib ketgan bo'lsa)
    LOCK_WAIT = 2.0

    def _confirm(self, html_text, buttons=None, fallback=False):
        """Tarmoq beqaror paytda: kechikib yetgan eski kadr javobni bosib ketgan bo'lsa — javob qayta yoziladi.
        Avval yo'ldagi kadr so'rovi tugashi kutiladi (navbat qulfi), keyin 3 s va 12 s dan so'ng yana yoziladi
        (o'zgarmagan bo'lsa Telegram "not modified" deydi — hech narsa bo'lmaydi)."""
        tg, chat, mid, lock, q = self.tg, self.q.chat_id, self.id, self._edit_lock, self.q

        def again():
            ok = False
            for delay in self.CONFIRM_AFTER:
                time.sleep(delay)
                got = lock.acquire(timeout=30)
                try:
                    tg.edit_text(chat, mid, html_text, buttons=buttons, quiet=True)
                    ok = True
                except Exception as e:  # noqa: BLE001
                    ok = ok or "not modified" in str(e)
                finally:
                    if got:
                        lock.release()
            if fallback and not ok:
                try:
                    tg.send(chat, html_text, reply_to=q.message_id, buttons=buttons)
                    tg.delete(chat, mid)
                except Exception as e:  # noqa: BLE001
                    log.warning("progress fallback failed: %s", e)
        threading.Thread(target=again, name="support-progress-confirm", daemon=True).start()

    def drop(self):
        """Keraksiz oraliq xabar: qisqa "o'chirish" kadri, keyin o'chadi (javobni kutmaydi)."""
        self.stop()
        mid, self.id = self.id, None
        Progress._live.pop(mid, None)
        if mid is None or not hasattr(self.tg, "delete"):
            return
        tg, chat = self.tg, self.q.chat_id

        def bye():
            try:
                tg.edit_text(chat, mid, "🧹 <i>…</i>", quiet=True)
                time.sleep(0.6)
            except Exception:  # noqa: BLE001
                pass
            tg.delete(chat, mid)
        if threading.current_thread() is threading.main_thread():
            bye()
        else:
            threading.Thread(target=bye, name="support-progress-drop", daemon=True).start()


_OCR_SLOTS = threading.BoundedSemaphore(max(2, (os.cpu_count() or 4) - 2))
ALERT_SECONDS = 5  # qizil xato yozuvini o'qish chegarasi (AN10)
OCR_TEXT_WAIT = 3  # AN10 (2): matnli savolda to'liq OCR'ni ko'pi bilan shuncha kutish (fonda rasm yuklangan zahoti boshlanadi)
# AN53 / AN59 (PM 09.12, 10.12): izohsiz rasmda OCR ko'pi bilan 10 s (tanilgan ekran yoki qizil yozuv bo'lsa — usiz javob);
# rasm yuklash (getFile + fayl) jami: aniq matnli savolda 8 s, rasmsiz javob bo'lmaydiganida 20 s (oldin 8 s × 4 + 10 s × 3 gacha)
OCR_PHOTO_WAIT = 10
MEDIA_TEXT_SECONDS = 8
MEDIA_PHOTO_SECONDS = 20
_OCR_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="support-ocr")
_OCR_RUNNING = {}  # Media pk -> (future, boshlangan vaqt): izoh kutilib qayta ishlanganda o'sha OCR davom etadi (AN10 (2))


def _asker(q):
    """Savol beruvchining roli (AI javobni roliga mos yozishi uchun): "Agent · MDLZ" yoki "Supervayzer · ..."."""
    u = q.user
    if not u:
        return ""
    if u.is_staff:
        return f"xodim (IT/support): {u.staff_name()}"
    sp = getattr(u, "staff_person", None)
    if sp is None:
        return ""
    bits = [sp.get_role_display(), sp.project.name if sp.project_id else "", getattr(sp, "territory", "") or ""]
    return " · ".join(b for b in bits if b)


def _album_order(m):
    """Albom tartibi: asosiy rasm birinchi, keyin bo'laklar Telegram xabar raqami bo'yicha (1-rasm, 2-rasm, ...)."""
    if m.name.startswith("album:"):
        try:
            return (1, int(m.name.split(":", 1)[1]))
        except ValueError:
            return (1, m.id)
    return (0, m.id)


def _media_of(msg):
    """Xabardagi fayl: (file_id, tur, nomi, mime) yoki None. Rasm-hujjat ham rasm sifatida (iz va OCR uchun)."""
    if msg.get("photo"):
        sizes = msg["photo"]
        side = lambda x: max(x.get("width", 0), x.get("height", 0))  # noqa: E731
        fit = [x for x in sizes if side(x) <= 1600]
        pick = max(fit, key=side) if fit else min(sizes, key=side)
        return pick["file_id"], "photo", "", "image/jpeg"  # ~1600px: tanish va OCR uchun yetarli, ancha tez
    for kind in ("video", "video_note", "animation"):
        v = msg.get(kind)
        if v:
            return v["file_id"], kind, v.get("file_name", ""), v.get("mime_type", "video/mp4")
    doc = msg.get("document") or {}
    if doc.get("file_id"):
        mime = str(doc.get("mime_type", ""))
        return doc["file_id"], "photo" if mime.startswith("image/") else "document", doc.get("file_name", ""), mime
    return None


def _photo_id(msg):
    m = _media_of(msg)
    return m[0] if m else None


class BotWorker(threading.Thread):
    def __init__(self, bot_id, token):
        super().__init__(name=f"support-bot-{bot_id}", daemon=True)
        self.bot_id, self.token = bot_id, token
        self.stop_event = threading.Event()
        self.last_warm = time.time() - 540  # ishga tushgandan ~1 daqiqada birinchi oldindan yuklash
        self.periodic = None
        self.last_confirm = 0.0

    def _periodic(self, client):
        """PRBC javob bermagan /vazifa xabarlari -> mas'ulga ko'rsatma; daqiqada bir — "hal bo'ldimi?" so'rovlari."""
        close_old_connections()
        try:
            from . import tasks as _tasks
            _tasks.check_unanswered(client)
        except Exception:  # noqa: BLE001
            log.exception("task check failed")
        if time.time() - self.last_confirm > 60:
            self.last_confirm = time.time()
            try:
                resolution.ask_pending(client, bot_id=self.bot_id)
            except Exception:  # noqa: BLE001
                log.exception("resolution ask failed")
            try:  # savol ochiq qolmasin: xodimdan so'rash, qayta so'rash, eslatish
                resolution.followups(client, bot_id=self.bot_id)
            except Exception:  # noqa: BLE001
                log.exception("resolution followups failed")
            try:  # AN50: ichki xodim aniqlashtirgan savol 30 daqiqadan keyin ham ochiq va vazifasiz — unga vazifa
                from . import tasks as _t
                _t.clarified_due(client, bot_id=self.bot_id)
            except Exception:  # noqa: BLE001
                log.exception("clarified tasks failed")
            try:  # AN78: uzatilgan, mas'ulsiz va javobsiz savol 30 daqiqadan keyin — toifa egasiga / navbatchiga
                from . import tasks as _t
                _t.orphans_due(client, bot_id=self.bot_id)
            except Exception:  # noqa: BLE001
                log.exception("orphan questions failed")
            try:  # aniqlovchi savolga 15 daqiqa javob yo'q — xodimga (L1-2)
                from . import clarify
                clarify.timeouts(Handler(Bot.objects.get(pk=self.bot_id), client, executor=getattr(self, "pool", None)))
            except Exception:  # noqa: BLE001
                log.exception("clarify timeouts failed")
            try:  # Pro-target paketi muddatida hal bo'lmadi — bitta eslatma guruhda (N8-1)
                from . import protarget
                protarget.reminders(Handler(Bot.objects.get(pk=self.bot_id), client))
            except Exception:  # noqa: BLE001
                log.exception("protarget reminders failed")
            try:  # «Tasdiq bilan» amal kartasi 24 soatda tasdiqlanmadi — bekor (L2-2); faqat bitta bot
                first = Bot.objects.exclude(admin_chat_id=None).order_by("pk").values_list("pk", flat=True).first()
                if first == self.bot_id:
                    from prbc import approvals
                    approvals.expire_due(Handler(Bot.objects.get(pk=self.bot_id), client))
            except Exception:  # noqa: BLE001
                log.exception("approval expiry failed")
            try:  # ma'lumot xabarlari (moderatsiyaga yuborildi) — vaqt o'tib avtomatik yopiladi
                resolution.auto_close_due(client, bot_id=self.bot_id)
            except Exception:  # noqa: BLE001
                log.exception("auto close failed")
            try:  # guruh uzun javoblar bilan to'lib ketmasin: o'qib bo'lingan javob yig'iladi
                review.collapse_due(client, bot_id=self.bot_id)
            except Exception:  # noqa: BLE001
                log.exception("collapse failed")
            try:  # AI limitlari: balans/limit tugadi, qayta ishladi, kunlik hisobot — admin chatiga
                self._ai_watch(client)
            except Exception:  # noqa: BLE001
                log.exception("ai watch failed")
        close_old_connections()

    def _ai_watch(self, client):
        from . import ai_watch
        bot = Bot.objects.filter(pk=self.bot_id).only("admin_chat_id").first()
        if not bot or not bot.admin_chat_id:
            return
        # bir nechta bot bo'lsa ham xabar bir marta: faqat admin chati bor eng kichik id'li bot yuboradi
        first = Bot.objects.exclude(admin_chat_id=None).order_by("pk").values_list("pk", flat=True).first()
        if first != self.bot_id:
            return
        ai_watch.tick(lambda text: client.send(bot.admin_chat_id, text))
        try:  # ertalabki nazorat hisoboti (T13) — AI hisobotidan keyin, kuniga bir marta
            from . import control_report
            control_report.tick(lambda text: client.send(bot.admin_chat_id, text))
        except Exception:  # noqa: BLE001
            log.exception("control report failed")
        try:  # haftalik standart taklifi (T14) — dushanba 08:00, fon oqimida
            from . import weekly_drafts
            weekly_drafts.tick(lambda text: client.send(bot.admin_chat_id, text))
        except Exception:  # noqa: BLE001
            log.exception("weekly drafts failed")
        try:  # kunlik jonli audit (M7) — 18:00 dan keyin, kuniga bir marta: bot javoblari fayli va xulosa
            from . import daily_audit
            daily_audit.tick(lambda text: client.send(bot.admin_chat_id, text))
        except Exception:  # noqa: BLE001
            log.exception("daily audit failed")

    @staticmethod
    def _warm(bot, client):
        close_old_connections()
        try:
            from . import mediaprep
            n = mediaprep.warm(bot, client)
            if n:
                log.info("warmed %s attachment(s) for bot %s", n, bot.id)
        except Exception:  # noqa: BLE001
            log.exception("warm failed")
        finally:
            close_old_connections()

    RESUME_MINUTES = 30

    def _resume(self, client, pool):
        """Jarayon uzilgan bo'lsa (qayta ishga tushirish, deploy, xato) — javobi chala qolgan so'nggi savollar
        joyidan davom etadi: o'sha oraliq xabar ("o'qiyapman…") tahrirlanib javobga aylanadi, yangi xabar yozilmaydi."""
        close_old_connections()
        try:
            bot = Bot.objects.get(pk=self.bot_id)
            since = timezone.now() - timezone.timedelta(minutes=self.RESUME_MINUTES)
            qs = (Message.objects.filter(bot=bot, kind=Message.QUESTION, status=Message.NEW, stage="", source="live",
                                         created_at__gte=since).select_related("group").order_by("id")[:50])
            h = Handler(bot, client, executor=pool)
            n = 0
            for q in qs:
                if q.group is None or q.group.effective_mode() != MODE_LIVE:
                    continue
                h._submit(q.pk, MODE_LIVE, None, None, {"resumed": 1})
                n += 1
            if n:
                log.info("bot %s: %s chala qolgan savol davom ettirildi", bot.id, n)
        except Exception:  # noqa: BLE001 — tiklash botning ishga tushishini to'xtatmasin
            log.exception("resume failed")

    def run(self):
        client = Client(self.token.split("|", 1)[0])
        backoff = 5
        workers = max(1, min(Settings.load().workers or 10, 24))
        pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix=f"support-q{self.bot_id}")
        self.pool = pool  # davriy ishlar ham (aniqlovchi savol muddati) og'ir qayta ishlashni shu yerga beradi
        self._resume(client, pool)
        while not self.stop_event.is_set():
            close_old_connections()
            try:
                bot = Bot.objects.get(pk=self.bot_id)
                if not bot.username or bot.read_all is None:
                    me = client.get_me()
                    # read_all: privacy o'chiq — admin bo'lmagan guruhlardagi xabarlarni ham ko'radi
                    Bot.objects.filter(pk=bot.pk).update(username=me.get("username", ""), tg_id=me.get("id"),
                                                         read_all=bool(me.get("can_read_all_group_messages")))
                updates = client.get_updates(bot.last_update_id + 1 if bot.last_update_id else None)
                handler = Handler(bot, client, executor=pool)
                for upd in updates or []:
                    if self.stop_event.is_set():
                        break
                    try:
                        handler.handle(upd)
                    except Exception:  # noqa: BLE001 — bitta xabar butun botni to'xtatmasin
                        log.exception("update %s failed", upd.get("update_id"))
                    _bot_update(bot.pk, last_update_id=upd["update_id"])
                    handler.bot.last_update_id = upd["update_id"]
                _bot_update(bot.pk, last_ok_at=timezone.now(), last_error="")
                backoff = 5
                # davriy ishlar alohida oqimda: ularning tarmoq so'rovlari yangi xabarlarni qabul qilishni to'xtatmaydi
                if self.periodic is None or not self.periodic.is_alive():
                    self.periodic = threading.Thread(target=self._periodic, args=(client,), name="support-periodic", daemon=True)
                    self.periodic.start()
                if time.time() - self.last_warm > 600:
                    self.last_warm = time.time()
                    threading.Thread(target=self._warm, args=(bot, client), name="support-warm", daemon=True).start()
            except Bot.DoesNotExist:
                return
            except TelegramError as e:
                msg = str(e)
                if e.code == 409:
                    msg = "Boshqa jarayon shu token bilan ishlayapti (409). Bitta joyda ishlating."
                elif e.code == 401:
                    msg = "Token noto'g'ri (401). Panelda yangilang."
                Bot.objects.filter(pk=self.bot_id).update(last_error=msg[:500])
                log.warning("bot %s: %s", self.bot_id, msg)
                if not e.code and not e.retry_after:
                    # tarmoq uzilishi (javob kelmadi) — darhol qayta ulanamiz: kutsak, guruhdagi savollar kechikadi
                    self.stop_event.wait(0.5)
                    continue
                self.stop_event.wait(e.retry_after or backoff)
                backoff = min(backoff * 2, 120)
            except Exception as e:  # noqa: BLE001
                log.exception("bot %s loop error", self.bot_id)
                _bot_update(self.bot_id, last_error=f"{type(e).__name__}: {e}"[:500])
                self.stop_event.wait(backoff)
                backoff = min(backoff * 2, 120)


def _bot_update(pk, tries=3, wait=2.0, **fields):
    """Bot holati (last_update_id, last_ok_at, last_error) — baza bir lahza band bo'lsa («database is locked», 01.12 20:01: deploydan keyin
    boshqa sessiyaning uzun yozuvi) qayta urinadi; baribir bo'lmasa — ogohlantirish, so'rov sikli to'xtamaydi (AN34)."""
    from django.db import OperationalError
    for i in range(tries):
        try:
            return Bot.objects.filter(pk=pk).update(**fields)
        except OperationalError as e:
            if "locked" not in str(e) or i == tries - 1:
                log.warning("bot %s holati yozilmadi (%s): %s", pk, ", ".join(fields), e)
                return 0
            time.sleep(wait)
    return 0


def _history_thread(job_id):
    from .history import run_job
    close_old_connections()
    try:
        run_job(job_id)
    except (OSError, ConnectionError, TimeoutError) as e:  # tarmoq uzildi — vazifa to'xtamaydi, 10 daqiqadan keyin davom
        log.warning("history job %s network: %s", job_id, e)
        HistoryJob.objects.filter(pk=job_id).update(status=HistoryJob.QUEUED, error=f"Tarmoq: {e}"[:500],
                                                    run_after=timezone.now() + timezone.timedelta(minutes=10))
    except Exception as e:  # noqa: BLE001
        log.exception("history job %s failed", job_id)
        from .history import retry_later
        retry_later(job_id, e)  # kutilmagan xato — joyidan avtomatik davom (3 marta); odam kerak bo'lsa — "Xato"
    finally:
        close_old_connections()


def _ai_thread(job_id):
    from .ai_review import run_job
    from .models import AIJob
    close_old_connections()
    try:
        run_job(job_id)
    except Exception as e:  # noqa: BLE001
        log.exception("ai job %s failed", job_id)
        AIJob.objects.filter(pk=job_id).update(status=AIJob.FAILED, error=f"{type(e).__name__}: {e}"[:500], finished_at=timezone.now())
    finally:
        close_old_connections()


def _task_thread():
    from . import tasks
    close_old_connections()
    try:
        tasks.process_queue()
    except Exception:  # noqa: BLE001
        log.exception("task sender failed")
    finally:
        close_old_connections()


def _nightly_labels(hist):
    """Tunda: hali AI belgilamagan savollar (tizim, toifa, muammo, yechim) — o'qitish ma'lumoti. Tunda bir marta."""
    from .models import AIJob
    s = Settings.load()
    if not s.ai_enabled or not hist.is_night(None, s):
        return None
    if AIJob.objects.filter(status__in=[AIJob.QUEUED, AIJob.RUNNING]).exists():
        return None
    if AIJob.objects.filter(kind=AIJob.LABELS, created_at__gte=timezone.now() - timezone.timedelta(hours=12)).exists():
        return None
    if not Message.objects.filter(kind=Message.QUESTION).exclude(stage="dup").exclude(labeled_by__in=["ai", "staff"]).exists():
        return None
    return AIJob.objects.create(kind=AIJob.LABELS, params={"limit": 1000}, created_by="avto (tun)")


def invite_link(group, tg=None):
    """Guruh havolasi: qo'lda kiritilgan, ochiq guruh nomi yoki (bot admin bo'lsa) Telegram'dan olingan — saqlanadi."""
    if group.invite_link:
        return group.invite_link
    if group.username:
        return f"https://t.me/{group.username}"
    try:
        if tg is None:
            token = decrypt(group.bot.token_enc)
            tg = Client(token) if token else None
        # createChatInviteLink — qo'shimcha havola (exportChatInviteLink asosiy havolani bekor qiladi — tarqatilganlari buziladi)
        res = tg.call("createChatInviteLink", {"chat_id": group.chat_id, "name": "Yo'naltirish (bot)"}, timeout=8, retries=1) if tg else {}
        link = (res or {}).get("invite_link", "") if isinstance(res, dict) else ""
    except Exception:  # noqa: BLE001 — bot admin emas / huquqi yo'q
        link = ""
    if isinstance(link, str) and link.startswith("https://"):
        Group.objects.filter(pk=group.pk).update(invite_link=link)
        return link
    return ""


def redirect_text(user, text, title, link):
    """"Bu guruhda javob berilmaydi — yangi guruhga yozing": yozgan tilida (rus / o'zbek; kirill — kirillda), belgilab."""
    esc = engine.html.escape
    who = engine.mention_html(user) + ", " if user else ""
    name = esc(title or "yangi guruh")
    tag = f'<a href="{esc(link)}">{name}</a>' if link else f"<b>{name}</b>"
    uz = "bu guruhda savollarga javob berish to'xtatildi. Iltimos, savolingizni yangi guruhga yozing 👉 "
    ru = "в этой группе ответы на вопросы больше не даются. Пожалуйста, напишите ваш вопрос в новую группу 👉 "
    if not (text or "").strip():
        return f"{who}{uz}{tag}\n\n{ru}{tag}"  # faqat rasm: ikki tilda
    if engine.detect_lang(text) == "ru":
        return who + ru + tag
    if translit.is_uz_cyrillic(text):
        uz = translit.lat2cyr(uz)
    return who + uz + tag


def _media_thread(nightly=False):
    from . import screens, slim
    close_old_connections()
    try:
        if nightly or not screens.ScreenType.objects.exists():
            log.info("screens rebuild: %s", screens.rebuild())
        screens.assign_new()
        for _ in range(20):  # ko'pi bilan ~6000 ta rasm bir martada (birinchi ishga tushishda eski rasmlar)
            st = slim.run(limit=300)
            if st["thumb"] + st["drop"] < 300:
                break
    except Exception:  # noqa: BLE001
        log.exception("media thread failed")
    finally:
        close_old_connections()


def run_forever(poll=10):
    from . import history as hist
    from .models import AIJob, SupportTask
    workers = {}
    history = None
    history_done = 0.0
    ai_worker = None
    task_worker = None
    AIJob.objects.filter(status=AIJob.RUNNING).update(status=AIJob.QUEUED)
    last_cleanup = 0.0
    last_learn = time.time() - 3000  # ishga tushgandan ~10 daqiqa o'tib birinchi o'qitish
    media_worker, last_media, last_screens = None, time.time() - 420, 0.0
    # jarayon qayta ishga tushsa, chala qolgan vazifa qayta navbatga qo'yiladi
    HistoryJob.objects.filter(status=HistoryJob.RUNNING).update(status=HistoryJob.QUEUED)
    log.info("support runner started; OCR: %s", ocr.languages() or "yo'q")
    from . import semantic
    semantic.warm_async()  # restartdan keyingi birinchi savol modelni kutmasin (28801: d_sem 12,2 s, AN10)
    while True:
        close_old_connections()
        try:
            wanted = {}
            nworkers = Settings.load().workers
            for b in Bot.objects.filter(enabled=True).exclude(token_enc=""):
                token = decrypt(b.token_enc)
                if token and b.mode != MODE_OFF:
                    wanted[b.id] = f"{token}|{nworkers}"  # worker soni o'zgarsa — bot oqimi yangi pool bilan qayta ishga tushadi
            for bid, w in list(workers.items()):
                if wanted.get(bid) != w.token or not w.is_alive():
                    w.stop_event.set()
                    workers.pop(bid)
            for bid, token in wanted.items():
                if bid not in workers:
                    w = BotWorker(bid, token)  # token|workers
                    w.start()
                    workers[bid] = w
            if history is not None and not history.is_alive():
                history, history_done = None, time.time()
            if history is None and time.time() - history_done >= hist.GAP_BETWEEN_JOBS:
                # bir vaqtda bitta guruh, guruhlar orasida tanaffus; rejalashtirilgan / tungi vazifalar o'z vaqtida
                job = hist.next_job()
                if job:
                    history = threading.Thread(target=_history_thread, args=(job.id,), name="support-history", daemon=True)
                    history.start()
            if ai_worker is None or not ai_worker.is_alive():
                aj = AIJob.objects.filter(status=AIJob.QUEUED).order_by("created_at").first()
                if aj:
                    ai_worker = threading.Thread(target=_ai_thread, args=(aj.id,), name="support-ai", daemon=True)
                    ai_worker.start()
            if (task_worker is None or not task_worker.is_alive()) and SupportTask.objects.filter(status=SupportTask.QUEUED).exists():
                task_worker = threading.Thread(target=_task_thread, name="support-tasks", daemon=True)
                task_worker.start()
            if time.time() - last_learn > 3600:  # o'z-o'zini o'qitish: soatlik savol ko'rinishlari, kunlik AI tahlili
                last_learn = time.time()
                try:
                    from . import selflearn
                    n = selflearn.tick()
                    selflearn.daily_review()
                    _nightly_labels(hist)
                    if n:
                        log.info("self-learning: %s new question variants", n)
                except Exception:  # noqa: BLE001
                    log.exception("self-learning tick failed")
            if time.time() - last_cleanup > 86400:
                vision.cleanup(Settings.load().media_days)
                last_cleanup = time.time()
            if (media_worker is None or not media_worker.is_alive()) and time.time() - last_media > 600:
                # rasmlar: ekran turiga biriktirish va joy (eskiz / Telegram havolasi) — fonda, har 10 daqiqada;
                # kechasi bir marta — turlarni qayta guruhlash
                last_media = time.time()
                nightly = time.time() - last_screens > 20 * 3600 and hist.is_night(None, Settings.load())
                if nightly:
                    last_screens = time.time()
                media_worker = threading.Thread(target=_media_thread, args=(nightly,), name="support-media", daemon=True)
                media_worker.start()
        except Exception:  # noqa: BLE001
            log.exception("runner loop error")
        time.sleep(poll)
