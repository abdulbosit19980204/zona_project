"""PRBC vazifalari: haqiqiy savollar bo'yicha vazifa ochilishini ta'minlash.

Ikki rejim (Settings.task_mode):
- remind (standart, tavsiya): bot O'ZI mas'ul xodimga eslatadi — shaxsiy xabarda savol tafsiloti, havola va tayyor
  "/vazifa ..." buyrug'i; guruhda esa qisqa "@mas'ul, vazifa oching" eslatma. Vazifani xodim guruhda savolga reply qilib
  "/vazifa Sarlavha" yozib ochadi (PRBC boti guruhda ishlaydi). Hech kimning akkaunti ishlatilmaydi.
- account: ulangan Telegram akkaunt PRBC botiga "/vazifa @ijrochi matn" yuboradi (ban xavfi bor; PRBC boti bu buyruqni
  faqat guruhda qabul qiladi — shuning uchun tavsiya etilmaydi).

Qachon: jonli guruhdagi haqiqiy savol (aniqlashtirish/qo'shimcha ma'lumot/takror emas) va
  - bilim bazasidagi javob turida "vazifa yaratiladi" belgilangan, yoki
  - savol odamga uzatilgan / mas'ulga yo'naltirilgan va mas'ul tanlangan bo'limlarda (IT) yoki tanlangan xodim.
Bitta mavzuga bitta vazifa: shu odam 24 soat ichida shu mavzuda (shu javob turi yoki o'xshash matn) savol bergan va
vazifa yaratilgan bo'lsa — yangi savol mavjud vazifaga bog'lanadi.

Ban xavfini kamaytirish: vazifalar navbat bilan, orasida tanaffus (task_gap) va kunlik limit (task_daily_limit).
"""
import asyncio
import logging
import os
import re
import time

from django.utils import timezone

from zona.crypto import decrypt
from zona.models import Member

from .agent import lines as agent_lines
from .models import Entry, Media, Message, Settings, SupportTask

log = logging.getLogger("support")
DEDUPE_HOURS = 24


# ====================================================================== qaror: vazifa kerakmi
def targets(s):
    deps = set(s.task_departments or [])
    mems = set(s.task_members or [])
    return deps, mems


def _member_matches(m, deps, mems):
    return bool(m) and m.level != "EXT" and (m.id in mems or (m.department_id in deps))


def _tg_of(m, s):
    """Ijrochi: yakka xodim — o'zi; jamoa — sozlamadagi standart ijrochi yoki jamoaning birinchi a'zosi."""
    if not m:
        return s.task_default_assignee.lstrip("@")
    if not m.is_team and m.telegram:
        return m.telegram.lstrip("@")
    if s.task_default_assignee:
        return s.task_default_assignee.lstrip("@")
    c = m.contacts.exclude(telegram="").select_related("operator").order_by("order", "id").first()
    if c is not None and c.operator_id and c.operator.telegram:
        return c.operator.telegram.lstrip("@")  # umumiy akkaunt — uning asosiy operatori
    if c is not None:
        return c.telegram.lstrip("@")
    x = Member.objects.filter(member_of=m).exclude(telegram="").order_by("order", "id").first()
    return x.telegram.lstrip("@") if x else ""


CMD_RE = re.compile(r"^/\w+(@\w+)?\s*(@\w+\s*)*")
CODE_RE = re.compile(r"\bUZ-\d{6,}\b")
ORDER_RE = re.compile(r"(?:№|N[o°]?\s?|zakaz\s*|заказ[:\s]*№?\s*)(\d{5,})", re.I)


def _task_media(q):
    """Vazifaga biriktiriladigan fayllar: serverdagi yoki Telegram'dan olinadigan (fayli diskka yozilmagan tanish
    ekran — file_id bor)."""
    from django.db.models import Q
    return list(Media.objects.filter(message=q).filter(~Q(path="") | ~Q(tg_file_ids={}))
                .values_list("id", flat=True)[:10])


def operator_tg(username):
    """@IT_StarGroup kabi umumiy akkaunt -> asosiy operatorining Telegram'i (Xusniddin); boshqalar — o'zgarmaydi."""
    u = (username or "").lstrip("@")
    if not u:
        return u
    from zona.models import TeamContact
    c = TeamContact.objects.filter(telegram__iexact=u, operator__isnull=False).select_related("operator").first()
    return c.operator.telegram.lstrip("@") if c is not None and c.operator.telegram else u


def is_external(d):
    """Savolning asosiy mas'uli tashqi jamoami (level EXT: Pro-target) — toifa mas'uli yoki tanilgan yozuvning mas'uli."""
    if getattr(d, "owner", False) and d.responsible:
        return d.responsible[0].get("level") == "EXT"
    e = d.entry
    return bool(e is not None and e.responsible_id and e.responsible.level == "EXT")


MENTION_RE = re.compile(r"@([A-Za-z0-9_]{4,32})")


def _mentioned_staff(q):
    """Savol matnida @belgilangan ichki xodim (L1/L2/LEAD; tashqi jamoa — yo'q). Matnda belgidan boshqa mazmun bo'lishi shart."""
    text = q.text or ""
    names = MENTION_RE.findall(text)
    if not names or not (MENTION_RE.sub("", text).strip() or (q.ocr_text or "").strip() or q.photo_file_id):
        return None
    from .models import TgUser
    for n in names:
        u = TgUser.objects.filter(username__iexact=n).select_related("member", "contact__member", "contact__operator").first()
        m = None
        if u is not None:
            m = u.member or (u.contact.operator if u.contact_id and u.contact.operator_id else None)                 or (u.contact.member if u.contact_id else None)
        if m is None:
            m = Member.objects.filter(telegram__iexact=n).first()
        if m is not None and m.level != "EXT" and not m.is_team:
            return m
    return None


def mentions_ext(text):
    """AN36 (1): matnda tashqi jamoa xodimi @ bilan ko'rsatilgan (@anarbekoov, @Guzel_Taipova), ichki xodim esa yo'q — so'rov
    tashqi jamoaga yozilgan: vazifa ochilmaydi va boshqa xodimga «tushirilmaydi» (28941 → TASK-3473 Xusniddinga tushgan edi)."""
    from .engine import _norm_username, _people_index
    from .models import TgUser
    ext = inner = False
    for u in re.findall(r"@(\w+)", text or ""):
        un = _norm_username(u)
        found = False
        for m, _n, users in _people_index():
            if un in users:
                found = True
                if getattr(m, "level", "") == "EXT":
                    ext = True
                else:
                    inner = True
        if not found:  # kontakt kartasida Telegram yozilmagan — bog'langan Telegram foydalanuvchisi bo'yicha (prod: @anarbekoov)
            tu = TgUser.objects.filter(username__iexact=u).select_related("member", "contact__member").first()
            m = (tu.member or (tu.contact.member if tu.contact_id else None)) if tu is not None else None
            if m is not None:
                ext, inner = (True, inner) if m.level == "EXT" else (ext, True)
    return ext and not inner


def decide_task(q, d, s=None):
    """(kerakmi, ijrochi, sabab). d — engine.Decision."""
    s = s or Settings.load()
    if not s.tasks_enabled or q.kind != Message.QUESTION:
        return False, "", ""
    if q.group_id and (not q.group.creates_tasks or q.group.redirect_to_id or not q.group.is_active):
        # guruh sozlamasi: bu guruhdan vazifa ochilmaydi (VAZIFALAR — test guruhi), eski (yangi guruhga yo'naltirilgan)
        # yoki nofaol guruh
        return False, "", ""
    e = d.entry
    if getattr(d, "no_task", False):
        return False, "", "no-task"  # AN58: nuqtani o'chirish so'rovi — standart tasdiqlanguncha uzatish, vazifasiz
    if is_external(d):
        # AN62 (a): 30190 «@StargroupSaid zakaz ura olmaypman» — toifa order (EXT), lekin agent ichki xodimni @ bilan chaqirgan: vazifa
        # o'sha xodimga (AN49 cheklovi @ bilan chaqirilgan holatga tatbiq etilmaydi). Bot o'zi to'liq hal qilgan javob — yo'q
        solved_ = q.status == Message.ANSWERED and d.stage in ("template", "faq", "image", "prbc") and not d.needs_human
        who = None if solved_ or mentions_ext(q.text) else _mentioned_staff(q)
        if who is not None:
            return True, _tg_of(who, s), f"mention:{who.name}"[:200]
        # tashqi jamoa (Pro-target, EXT) mas'ul — PRBC vazifasi umuman ochilmaydi va boshqa xodimga ham tushirilmaydi
        # (egasining qoidasi, 2026-11-27)
        return False, "", "ext"
    if mentions_ext(q.text):
        return False, "", "ext"  # agent so'rovni tashqi jamoa xodimiga yozgan (AN36 (1))
    if d.stage == "prbc" and d.needs_human and getattr(d, "owner", False) and d.responsible:
        # AN54 (a): PRBC jonli tekshiruvi «avtomatik bog'lab bo'lmaydi» — kirish toifasi egasiga darhol vazifa (karta ma'lumoti matnda)
        pm = Member.objects.filter(pk=d.responsible[0].get("id")).prefetch_related("contacts").first()
        if pm is not None and pm.level != "EXT":
            return True, _tg_of(pm, s), f"prbc-check:{pm.name}"[:200]
    if e is not None and e.creates_task:
        m = e.responsible if e.responsible_id else None
        if getattr(d, "owner", False) and d.responsible:  # toifa mas'uli (masalan, aksiya — operator) ustun
            m = Member.objects.filter(pk=d.responsible[0].get("id")).prefetch_related("contacts").first() or m
            return True, _tg_of(m, s), "entry"
        return True, (e.task_assignee.lstrip("@") or _tg_of(m, s)), "entry"
    deps, mems = targets(s)
    every = bool(getattr(s, "task_all_escalated", False))
    if not (deps or mems or every):
        return False, "", ""
    # mas'ulning ISHI: bot "X bajaradi" deb uzatgan (handoff) yoki savol qayta ochilgan (escalated), yoki toifa mas'uli
    # (aksiya/to'lov — Saidabror, kirish/yangi nuqta — Xusniddin) bajaradigan so'rovga bot faqat ko'rsatma bergan.
    # Bot o'zi to'liq hal qilgan standart javob (shablon/FAQ/ekran, PRBC holat kartasi) — vazifa emas (egasi 28.11)
    handoff = q.stage == "handoff" or q.status == Message.ESCALATED
    solved = q.status == Message.ANSWERED and d.stage in ("template", "faq", "image", "prbc")
    owner_work = bool(getattr(d, "owner", False) and d.responsible) and not solved
    who = None if solved else _mentioned_staff(q)
    if who is not None:
        # agent so'rovni to'g'ridan-to'g'ri xodimga yozgan (@StargroupSaid ...) — bu uning ishi (egasi 28.11)
        return True, _tg_of(who, s), f"mention:{who.name}"[:200]
    if not (d.needs_human or d.stage == "rule" or handoff or owner_work):
        return False, "", ""
    from .engine import substantive
    if e is None and not substantive(CMD_RE.sub("", q.text or "")) and not substantive(q.ocr_text or ""):
        return False, "", ""  # aniq savol ham, tanilgan holat ham yo'q (salomlashuv, suhbat) — vazifa ochilmaydi
    ids = [r.get("id") for r in d.responsible or [] if r.get("id")]
    if e is not None and e.responsible_id and not getattr(d, "owner", False):
        ids.insert(0, e.responsible_id)
    found = list(Member.objects.filter(id__in=ids).prefetch_related("contacts"))
    found.sort(key=lambda m: ids.index(m.id))
    for m in found:
        if _member_matches(m, deps, mems):
            return True, _tg_of(m, s), f"responsible:{m.name}"[:200]
    if every and (d.needs_human or handoff or owner_work):
        # odamga uzatilgan har savol — vazifa: mas'ul (IT bo'limida bo'lmasa ham) yoki standart ijrochi
        if found and found[0].level == "EXT":
            return False, "", "ext"  # birinchi mas'ul tashqi jamoa — boshqa xodimga tushirilmaydi
        m = next((x for x in found if x.level != "EXT"), None)
        if m is None:
            return False, "", "no-owner"  # mas'ul topilmadi — ijrochisiz vazifa ochilmaydi, savol odam navbatida
        return True, _tg_of(m, s), f"escalated:{m.name}"[:200]
    return False, "", ""


STIR_RE = re.compile(r"(?:stir|инн|inn|стир)\s*[:№-]?\s*(\d{9})\b", re.I)
PINFL_RE = re.compile(r"\b(\d{14})\b")


def case_keys(text):
    """Holat (case) obyekti: nuqta/klient kodi (UZ-…), zakaz raqami, STIR, JShShIR. Bitta holat = bitta agent + bitta
    obyekt + bitta muammo turi (egasi, 2026-11-27): 10 ta klientga aksiya — 10 ta vazifa."""
    t = text or ""
    keys = {m.group(0).upper().strip() for m in re.finditer(r"\bUZ-\d{6,}\b", t, re.I)}
    keys |= {"zakaz:" + m.group(1) for m in ORDER_RE.finditer(t)}
    keys |= {"stir:" + m.group(1) for m in STIR_RE.finditer(t)}
    keys |= {"pinfl:" + m.group(1) for m in PINFL_RE.finditer(t)}
    return keys


def case_clients(q):
    """Savol MATNIDAGI alohida mijozlar (UZ-kod, STIR, JShShIR — prbc.outlets.find_ids), takrorsiz; ikkitadan kam bo'lsa —
    []. Bitta xabarda bir nechta mijoz = bir nechta holat (egasi, KOORDINATSIYA T4). Vazifa bitta (bir mas'ul, bir muammo),
    ichida har mijoz alohida band (☐) — ijrochi har birini alohida bajaradi va belgilaydi. Skrinshot matni hisobga
    olinmaydi: ro'yxat ekranlarida (Заявки на точки) bir nechta kod bo'ladi, ular so'rov emas."""
    from prbc.outlets import find_ids
    ids = find_ids(CMD_RE.sub("", (q.text or "") if q is not None else ""))
    return ids if len(ids) >= 2 else []


def clients_line(ids, lang="uz"):
    """Bot javobi uchun: «📋 Xabarda 3 ta mijoz: UZ-…, UZ-…, … — har biri alohida tekshiriladi.»"""
    if not ids:
        return ""
    shown = ", ".join(ids[:10]) + (" …" if len(ids) > 10 else "")
    if lang == "ru":
        return f"📋 В сообщении {len(ids)} клиента(ов): {shown} — каждый проверяется отдельно."
    return f"📋 Xabarda {len(ids)} ta mijoz: {shown} — har biri alohida tekshiriladi."


def _family(m, entry=None):
    """Holat toifasi oilasi (conversation.PHOTO_FAMILY: PRBC yangi nuqta ↔ kirish; klient ↔ vizit ↔ marshrut) — savol toifasi,
    bo'lmasa yozuv sarlavhasidan; noma'lum — ""."""
    from .conversation import photo_family
    cat = getattr(m, "category", "") or ""
    if not cat and entry is not None:
        from . import systems
        cat = systems.detect("", "", entry.title or "")["category"]
    return photo_family(cat)


def _keys_of(m):
    if m is None:
        return set()
    ks = case_keys(f"{m.text or ''} {m.ocr_text or ''}")
    for i in Message.objects.filter(question=m, kind=Message.INFO).values_list("text", "ocr_text")[:10]:
        ks |= case_keys(" ".join(x or "" for x in i))
    return ks


SECOND_SCREEN_MIN = 30


def _second_screen(q):
    """Shu odam shu guruhda SECOND_SCREEN_MIN ichida shu toifada (yoki toifasiz) yozgan, vazifasi bor savol; obyekt kalitlari zid emas."""
    if not q.pk or not q.user_id or q.kind != Message.QUESTION or hasattr(q, "task"):
        return None
    since = (q.created_at or timezone.now()) - timezone.timedelta(minutes=SECOND_SCREEN_MIN)
    mine = _keys_of(q)
    for t in (SupportTask.objects.filter(message__user=q.user, message__chat_id=q.chat_id, message__created_at__gte=since)
              .exclude(status__in=[SupportTask.FAILED, SupportTask.SKIPPED]).select_related("message").order_by("-created_at")[:5]):
        m = t.message
        if m.pk == q.pk or q.pk in (t.duplicates or []) or m.resolution == Message.YES:
            continue
        if q.category and m.category and q.category != m.category:
            continue
        theirs = _keys_of(m)
        if mine and theirs and not mine & theirs:
            continue
        return t
    return None


SAME_ACCOUNT_HOURS = 48


def _same_account_open(q, reason):
    """AN54 (h): 30064 (10.12) va 30091 (11.12) — bir agentning bir xil PRBC akkaunt holati («raqam boshqa akkauntga bog'langan …
    avtomatik bog'lab bo'lmaydi»): ikkinchisiga vazifa ochildi, birinchisi vazifasiz ochiq qoldi. PRBC tekshiruvi vazifasi ochilganda shu
    agentning shu guruhdagi SAME_ACCOUNT_HOURS ichidagi vazifasiz, hal bo'lmagan PRBC tekshiruvi savollari — shu vazifaga takror."""
    if not reason.startswith("prbc-check") or not q.user_id or not q.chat_id:
        return []
    since = (q.created_at or timezone.now()) - timezone.timedelta(hours=SAME_ACCOUNT_HOURS)
    return list(Message.objects.filter(kind=Message.QUESTION, user_id=q.user_id, chat_id=q.chat_id, stage="prbc", task__isnull=True,
                                       created_at__gte=since, created_at__lt=q.created_at or timezone.now())
                .exclude(pk=q.pk).exclude(resolution=Message.YES).exclude(status__in=[Message.IGNORED, Message.CLOSED])
                .order_by("created_at").values_list("pk", flat=True)[:10])


def _mass_task(d):
    """AN57: runner.mass_incident belgilagan ommaviy holat vazifasi (d.mass) yoki None."""
    pk = getattr(d, "mass", 0) if d is not None else 0
    return SupportTask.objects.filter(pk=pk).first() if pk else None


MASS_ERR_MIN = 10


def _mass_error(q):
    """AN62 (c): 30186 / 30190 / 30191 — bir guruhda 4 daqiqada uch agent bir xil «Ошибка 95: обратитесь к вашему администратору» ekrani:
    bitta holat (1C ombor qamrovi). Shu guruhda MASS_ERR_MIN ichida xuddi shu xato kaliti bilan ochilgan vazifa (boshqa agentniki ham) — o'sha."""
    from . import systems
    key = systems.admin_error_key(q.ocr_text or "")
    if not key or not q.chat_id or q.kind != Message.QUESTION:
        return None
    since = (q.created_at or timezone.now()) - timezone.timedelta(minutes=MASS_ERR_MIN)
    for t in (SupportTask.objects.filter(message__chat_id=q.chat_id, message__created_at__gte=since)
              .exclude(status__in=[SupportTask.FAILED, SupportTask.SKIPPED]).exclude(message_id=q.pk)
              .select_related("message").order_by("created_at")[:20]):
        if t.message.resolution != Message.YES and systems.admin_error_key(t.message.ocr_text or "") == key:
            return t
    return None


OUTAGE_MIN = 30


def _outage(q):
    """AN74: 30355 (11:12, HEINZ) va 30367 (11:35, J&J) — bir xil «Не удалось загрузить PRBC — ERR_CONNECTION_RESET», ikki guruh, ikki vazifa
    (TASK-3888, TASK-3894). OUTAGE_MIN ichida xuddi shu uzilish ekrani bilan ochilgan ochiq vazifa (istalgan guruh, boshqa agent ham) —
    bitta hodisa: keyingilari unga takror (PRBC izohi «🔁 … endi N agentda»)."""
    from . import systems
    key = systems.outage_key(q.ocr_text or "", q.text or "")
    if not key or q.kind != Message.QUESTION:
        return None
    since = (q.created_at or timezone.now()) - timezone.timedelta(minutes=OUTAGE_MIN)
    qs = (SupportTask.objects.filter(message__created_at__gte=since, message__bot_id=q.bot_id)
          .exclude(status__in=[SupportTask.FAILED, SupportTask.SKIPPED]).exclude(message_id=q.pk)
          .select_related("message").order_by("created_at"))
    if q.group_id and q.group.is_test:
        return None
    for t in qs[:30]:
        m = t.message
        if m.resolution != Message.YES and not (m.group_id and m.group.is_test) \
                and systems.outage_key(m.ocr_text or "", m.text or "") == key:
            return t
    return None


def _same_topic(q, d):
    """Shu odamning 24 soat ichidagi SHU HOLATI bo'yicha vazifasi (mavjud vazifaga izoh) yoki None (yangi vazifa).

    - Ikkalasida obyekt kaliti (UZ-kod, zakaz, STIR) bor: kesishsa — bitta holat, farq qilsa — ALOHIDA vazifa.
    - Yangi xabar mazmunsiz davom («тоже самое», «nma boldi», «shu») — oxirgi ochiq vazifaga izoh.
    - Kalit yo'q: avvalgidek — shu yozuv (standart holat) yoki matn o'xshashligi ≥60."""
    from .engine import learnable_question, similarity
    since = timezone.now() - timezone.timedelta(hours=DEDUPE_HOURS)
    qs = SupportTask.objects.filter(created_at__gte=since, message__user=q.user, message__chat_id=q.chat_id) \
        .exclude(status=SupportTask.FAILED).select_related("message").order_by("-created_at")
    if q.pk:
        qs = qs.exclude(message_id=q.pk)  # AN52 (b): savolning o'z vazifasi — o'ziga takror emas
    try:  # PRBC'da bekor qilingan vazifaga takror ulanmaydi — yangi vazifa (AN9 a)
        from prbc.models import Task as PrbcTask
        qs = qs.exclude(pk__in=PrbcTask.objects.filter(status_category="cancelled", support_task__isnull=False)
                        .values("support_task_id"))
    except Exception:  # noqa: BLE001
        pass
    mine = _keys_of(q)
    many = len(case_clients(q)) >= 2
    text = CMD_RE.sub("", q.text or "").strip()
    fam = _family(q, d.entry if d is not None else None)
    for t in qs[:20]:
        if t.status == SupportTask.DONE:
            # AN57 (b): ST254 botda «done», PRBC'da TASK-3744 hamon In Progress — takror qo'shilgani hech kimga ko'rinmasdi. PRBC nusxasi ochiq
            # bo'lsa — bot yozuvi «sent» ga qaytadi (takror izohi vazifaga tushadi); PRBC'da ham yopiq — avvalgidek (qayta ochish, AN9 a)
            try:
                from prbc.models import Task as PrbcTask
                if PrbcTask.objects.filter(support_task=t, status_category__in=["new", "in_progress", "review"]).exists():
                    SupportTask.objects.filter(pk=t.pk).update(status=SupportTask.SENT)
            except Exception:  # noqa: BLE001
                pass
        other = _family(t.message, t.entry)
        if fam and other and fam != other:
            continue  # boshqa toifa oilasi (yetkazish marshruti ≠ moderatsiya) — alohida holat (AN36 (3), 28963 → TASK-3473)
        theirs = _keys_of(t.message)
        if mine and theirs:
            # bir nechta mijozli xabar bitta mijozli eski vazifaga «yutilmaydi»: faqat hammasi o'sha vazifada bo'lsa (T4)
            if (mine <= theirs) if many else bool(mine & theirs):
                return t
            continue  # boshqa klient / zakaz — alohida holat
        if not mine and not q.photo_file_id and not learnable_question(text):
            return t  # mazmunsiz davom xabari — oxirgi vazifaga izoh
        if mine and not theirs:
            continue  # yangi xabarda aniq obyekt bor, eskisida yo'q — alohida (AI aniqlashtiradi: 0e)
        if d.entry is not None and t.entry_id == d.entry.pk:
            return t
        if t.message and q.text and t.message.text and similarity(q.text, t.message.text) >= 60:
            return t
    return None


def outlet_sig(q, entry=None):
    """Savoldagi nuqta belgisi: mijoz kodlari yoki skrinshotdan olingan nom (yozuv `extract` qoidasi) — «boshqa nuqtami» solishtiruvi."""
    from .engine import extract_fields
    raw = f"{q.text or ''}\n{q.ocr_text or ''}"
    codes = client_codes(raw)
    if codes:
        return "codes:" + ",".join(sorted(codes))
    entry = entry if entry is not None else (q.entry if q.entry_id else None)
    f = extract_fields(entry, raw) if entry is not None else {}
    name = norm_name(f.get("nom") or f.get("name") or "")
    return f"nom:{name}" if len(name) >= 3 else ""


def norm_name(name):
    """Nuqta nomi: kirill / lotin, katta-kichik harf va tinish belgisisiz («Бизда Гроуп» = «BIZDA GROUP»)."""
    from .engine import fold
    return " ".join(re.findall(r"\w+", fold(re.sub(r"['ʻʼ‘’`\"«»]", "", name or "")).lower()))


def same_outlet(a, b):
    """Ikki nuqta belgisi (outlet_sig) bitta nuqtami: teng, yoki nomlardan biri ikkinchisining ichida (≥ 2 so'z:
    «BIZDA GROUP» ⊂ «Бизда Гроуп Махсудоти»)."""
    if not a or not b or a == b:
        return bool(a) and a == b
    if a.startswith("nom:") and b.startswith("nom:"):
        x, y = set(a[4:].split()), set(b[4:].split())
        return min(len(x), len(y)) >= 2 and (x <= y or y <= x)
    return False


REPEAT_DAYS = 7  # shu mijoz kodi bo'yicha oldingi savol shu muddatda bo'lsa — vazifada «🔁 takroriy» (AN3)
BARE_CODE_RE = re.compile(r"(?<![\d\w+])(000\d{5,6})(?!\d)")  # «00069341» — UZ- siz yozilgan mijoz kodi


def client_codes(text):
    """Matndagi mijoz / nuqta kodlari UZ-00000000 ko'rinishida: «UZ-00062753», «Уз00034771», «00069341»."""
    from prbc.outlets import find_ids
    t = text or ""
    out = [x for x in find_ids(t) if x.startswith("UZ-")]
    for m in BARE_CODE_RE.finditer(t):
        c = "UZ-" + m.group(1).zfill(8)
        if c not in out:
            out.append(c)
    return out


def repeat_of(q, codes=None, days=REPEAT_DAYS):
    """AN3: shu mijoz kodi bo'yicha oxirgi `days` kunda (savoldan oldin) boshqa savol bo'lganmi — [(kod, oldingi savol)].
    Kod savol matni / skrinshoti / keyingi qo'shimchalaridan olinadi; oldingi savol — o'sha kod yozilgan savol yoki
    qo'shimchasining savoli (shu savol va uning takrorlari emas). Har kod uchun eng oxirgisi."""
    from django.db.models import Q
    if codes is None:
        blob = " ".join(x or "" for x in (q.text, q.ocr_text))
        blob += " " + " ".join(" ".join(x or "" for x in r) for r in
                               Message.objects.filter(question=q, kind=Message.INFO).values_list("text", "ocr_text")[:10]) if q.pk else ""
        codes = client_codes(blob)
    if not codes:
        return []
    at = q.created_at or timezone.now()
    skip = {q.pk}
    st = getattr(q, "task", None) if q.pk else None
    skip |= set(getattr(st, "duplicates", None) or [])
    out = []
    for code in codes[:5]:
        num = code[3:].lstrip("0")
        cond = Q(text__contains=num) | Q(ocr_text__contains=num)
        rows = (Message.objects.filter(cond, kind__in=[Message.QUESTION, Message.INFO], created_at__lt=at,
                                       created_at__gte=at - timezone.timedelta(days=days))
                .exclude(pk__in=skip).exclude(question_id__in=skip).order_by("-created_at")[:20])
        for m in rows:
            if code not in client_codes(f"{m.text or ''} {m.ocr_text or ''}"):
                continue
            root = m if m.kind == Message.QUESTION else m.question
            if root is None or root.pk in skip or root.stage == "dup":
                continue
            out.append((code, root))
            break
    return out


def repeat_line(q, codes=None):
    """«🔁 takroriy, oldingisi: UZ-… — 27.11 10:22 «…» (TASK-3255)» yoki ""."""
    bits = []
    for code, r in repeat_of(q, codes):
        task = ""
        prbc_t = None
        try:
            from prbc.models import Task as PrbcTask
            prbc_t = PrbcTask.objects.filter(support_task__message=r).only("code").first()
        except Exception:  # noqa: BLE001 — prbc ilovasi bo'lmasa ham matn tuziladi
            prbc_t = None
        if prbc_t is not None:
            task = f", {prbc_t.code}"
        text = (r.text or r.ocr_text or "").strip().replace("\n", " ")[:80]
        bits.append(f"{code} — {timezone.localtime(r.created_at):%d.%m %H:%M} «{text}»{task}")
    return ("🔁 takroriy, oldingisi: " + "; ".join(bits)) if bits else ""


def build_text(q, title, assignee, prbc_card=""):
    """PRBC botiga yuboriladigan matn: /vazifa @ijrochi sarlavha + tafsilot + havola. prbc_card — agentga ko'rsatilmagan PRBC kartasi (AN31)."""
    who = q.user.name if q.user else ""
    if q.user and q.user.username:
        who += f" (@{q.user.username})"
    lines = [f"/vazifa @{assignee} {title}".strip(), ""]
    body = (q.text or "").strip() or (q.ocr_text or "").strip()[:300]
    if body:
        lines.append(f"Savol: {body[:1500]}")
    rep = repeat_line(q)
    if rep:  # shu mijoz bo'yicha 7 kunda oldin ham murojaat bo'lgan — ijrochi oldingi yechimni ko'rsin (AN3)
        lines.append(rep[:600])
    ids = case_clients(q)
    if ids:  # bitta xabarda bir nechta mijoz — har biri alohida holat: ijrochi har birini bajarib belgilaydi (T4)
        lines += ["", f"Mijozlar ({len(ids)} ta — har biri alohida holat, bajarilganini belgilang):",
                  *(f"☐ {x}" for x in ids[:30])]
    lines.append(f"Kimdan: {who}" + (f" · {q.group.title}" if q.group_id else ""))
    card = agent_lines(q.user)
    if card:  # agent kodi, loyiha, hudud, supervayzer, telefon — ijrochi qayta so'ramasin
        lines += ["", "Agent ma'lumotlari:", *(f"• {x}" for x in card), ""]
    link = q.group.message_link(q.message_id) if q.group_id else ""
    if link:
        lines.append(f"Havola: {link}")
    if q.answer_text and (q.status == Message.ANSWERED or q.stage == "promo"):
        # «promo» — bot agentdan yig'gan aksiya ma'lumoti (nuqta, aksiya, tovar, hudud): ijrochi qayta so'ramasin
        lines.append(f"Bot javobi: {q.answer_text[:1500]}")
    asked = " ".join((getattr(q, "_unanswered", "") or "").split())
    if asked:  # AN21 a: bot so'ragan, muddatda javob kelmagan
        lines.append(f"⏳ Bot so'radi, agent javob bermadi: «{asked[:400]}»")
    if q.stage == "promo" or getattr(q, "_no_data", False) or (asked and q.category == "promo"):
        from . import promo
        miss = promo.missing_line(promo.analyse(q.text or "", q.ocr_text or "", bool(q.photo_file_id), q.user))
        if miss:
            lines.append(miss)
    if q.answer_text and "📋" in q.answer_text:
        from prbc.outlets import staff_notes
        notes = staff_notes(q.answer_text)  # agentga qisqa yozilgan 1C izohi — ijrochiga to'liq (AN18)
        if notes:
            lines += ["1C izohi (to'liq):", *(f"• {x}" for x in notes)]
    if prbc_card:
        lines += ["", "PRBC kartasi (agentga qisqa yozildi):", prbc_card[:1500]]
    return "\n".join(lines)[:3900], link


def mentioned_internal(text):
    """Xodim xabarida @ bilan ko'rsatilgan YAGONA ichki xodim (Member, EXT emas) yoki None («@StargroupSaid ga yozing»)."""
    from .engine import _norm_username, _people_index
    found = set()
    for u in re.findall(r"@(\w+)", text or ""):
        un = _norm_username(u)
        found |= {m for m, _n, users in _people_index() if un in users}
    inner = [m for m in found if getattr(m, "level", "") != "EXT"]
    return inner[0] if len(inner) == 1 and len(found) == 1 else None


def mentioned_person(text):
    """Xodim @ bilan ko'rsatgan odamning O'ZI: jamoa a'zosi bo'lsa — o'sha kontakt (ContactOwner), jamoaning birinchi a'zosi emas
    (28819: «@Alisher_1c_prog» → @stargroupUlugbek → standart ijrochi Xusniddin; AN24)."""
    m = mentioned_internal(text)
    if m is None or not m.is_team:
        return m
    from zona.models import TeamContact

    from .engine import ContactOwner, _norm_username
    names = {_norm_username(u) for u in re.findall(r"@(\w+)", text or "")}
    c = next((c for c in TeamContact.objects.filter(member=m).exclude(telegram="").select_related("member", "operator")
              if _norm_username(c.telegram) in names), None)
    return ContactOwner(c) if c is not None else m


def ext_only_mention(text):
    """AN51: xodim xabari faqat @-belgidan iborat va ko'rsatilganlarning hammasi tashqi jamoa (EXT) — «@Guzel_Taipova» (29403, 29750):
    bu ish emas, ish Pro-target'ga uzatilgan."""
    from .engine import _norm_username, _people_index
    t = text or ""
    names = re.findall(r"@(\w+)", t)
    if not names or re.sub(r"@\w+|[\W_]", "", t):
        return False
    found = set()
    for u in names:
        un = _norm_username(u)
        found |= {m for m, _n, users in _people_index() if un in users}
    return bool(found) and all(getattr(m, "level", "") == "EXT" for m in found)


def ext_closed(q):
    """AN51: savolni tashqi jamoa xodimi yopgan («xodim: Guzel Taipova», 29750) — ishni EXT qilgan."""
    rb = q.resolved_by or ""
    if not rb.startswith("xodim:"):
        return False
    name = rb.split(":", 1)[1].strip()
    from prbc.control import is_external_user
    if q.handler_id and is_external_user(q.handler) and q.handler.staff_name().strip().lower() == name.lower():
        return True
    from zona.models import Member, TeamContact
    return bool(name) and (Member.objects.filter(level="EXT", name__iexact=name).exists()
                           or TeamContact.objects.filter(member__level="EXT", name__iexact=name).exists())


def mentions_internal(text):
    """Matnda kamida bitta ichki xodim @ bilan ko'rsatilganmi (uzatish: «@StargroupSaid Bir korib berasizmi»)."""
    from .engine import _norm_username, _people_index
    for u in re.findall(r"@(\w+)", text or ""):
        un = _norm_username(u)
        if any(un in users and getattr(m, "level", "") != "EXT" for m, _n, users in _people_index()):
            return True
    return False


ANSWERED_REASON = "answered:"  # AN17 b: xodim javob bergan savol — vazifa hisob uchun ochilib, javob izohi bilan Done
WORK_REASON = "staff-work:"    # AN44: xodim «⏳ Jarayonda» bosdi — ishni oldi, ochiq vazifa (yakuni — odatdagi Done)

# AN35 (PM 02.12 17:30): xodimning yakunlovchi belgisi — mazmunsiz ko'rinsa ham ish javobi («☑️» 28974, «Проверьте» 28871)
DONE_MARK_RX = re.compile(r"(?i)(✅|☑|✔|(?<!\w)(tayyor|готово|сделано|проверьте|tekshiring|tekshirib\s+ko.?ring)(?!\w))")


# AN41 (PM 03.12 10:40): yo'naltirish — ish emas (28978 Said «Обратитесь к супервайзеру» Done bo'lib qolardi); uz / ru, lotin / kirill
REDIRECT_RX = re.compile(r"(?i)(не\s+ко\s+мне|не\s+по\s+мне|не\s+по\s+адресу|обрат(итесь|ись)\s|обращайтесь|^\W*пусть\s|"
                         r"murojaat\s+qil\w*|мурожаат\s+қил\w*|мурожаат\s+кил\w*|tegishli\s+emas|тегишли\s+эмас|"
                         r"m[ae]nga\s+emas|м[еа]нга\s+эмас|\w*ga\s+yozing|\w*га\s+ёзинг|к\s+(своему\s+)?супервайзер\w*|"
                         r"\w+ga\s+(berish|o.?tkazish)\s+kerak|\w+га\s+(бериш|ўтказиш)\s+керак|"
                         r"supervayzer\w*ga(?!\w)|супервайзер\w*га(?!\w)|напишите\s+(своему\s+)?супервайзер\w*|"
                         r"(?<!\w)супервайзер\w*\W*$|"
                         # AN38 (b), PM 03.12 12:35: «Не знаю, это вопрос к @IT_StarGroup», «К Саиду тогда»
                         r"вопрос\s+к\s|(?<!\w)это\s+к\s|^\W*к\s+\w+\s+тогда|(?<!\w)не\s+знаю(?!\w)|bilmayman|билмайман|"
                         # AN38 (f), PM 03.12 16:35: «Operatorizdan sorisz», «… dan so'rang», «спросите у …»
                         r"\w+dan\s+so.?r(a|i)\w*|\w+дан\s+с[ўу]ра\w*|спроси(те)?\s+у\s)")
# AN38 (c) / AN41 (PM 03.12 10:45): «?» siz so'roq gap — «Nima muommo», «Почему сегодня много запросов» — aniqlashtirish, ish emas
ASK_WORD_RX = re.compile(r"(?i)^\W*(@\w+\s+)*(почему|зачем|что|чего|как(ой|ая|ое|ие|им)?|где|когда|кто|сколько|какую|nega|nimaga|nima|"
                         r"qanday|qanaqa|qachon|qayer\w*|kim|qaysi|нега|нимага|нима|қандай|қанақа|қачон|қаер\w*|ким|қайси)(?!\w)")
# AN41 (PM 03.12 10:45): xushmuomala gap — «Yaxshi, ishlaringizga omad», «Понятно» — ish emas
PLEASANT_RX = re.compile(r"(?i)(omad|удач\w*|хорошего\s+дня|ishlaringizga|ишларингизга|sog.?\s?bo.?ling|salomat\s+bo.?ling|"
                         r"(?<!\w)понятно(?!\w)|(?<!\w)tushunarli(?!\w))")  # «Yaxshi, endi qayta kiring» — ko'rsatma, ish


# buyruq (ko'rsatma) fe'li: «oching», «kiring», «qo'shing», «нажмите», «выберите» — ko'rsatmali javob (AN38 (g), (h))
IMPERATIVE_RX = re.compile(r"(?i)(?<!\w)(och|ol|kir|qil|qo.?sh|ula|ulan|yoz|yubor|tekshir|bos|tanla|o.?zgartir|o.?chir|yangila|kut|chiq|"
                           r"kirit|belgila|tashla|qaytar|ko.?r|so.?ra|ayt|ber|o.?rnat|sinxronla|tanl|saqla|yukla|scannerla)(i?ng|ingiz|inglar)(?!\w)"
                           r"|(?<!\w)\w+(ите|йте|ьте)(?!\w)")


def asks_back(text):
    """«?» siz so'roq gap (≤ 20 so'z): xodim savolga savol bilan javob berdi — aniqlashtirish (AN38 (c)). So'roq so'zidan keyin
    ko'rsatma kelsa («Nima muammo botni app ni oching …») — so'roq emas (AN38 (h))."""
    t = " ".join((text or "").split())
    return bool(ASK_WORD_RX.match(t)) and len(re.findall(r"\w+", t)) <= 20 and not IMPERATIVE_RX.search(t)


def pleasantry(text):
    """Faqat xushmuomala gap (≤ 6 so'z, ish mazmunisiz): «Yaxshi, ishlaringizga omad», «Понятно» (AN41, PM 03.12 10:45)."""
    t = " ".join((text or "").split())
    return bool(PLEASANT_RX.search(t)) and len(re.findall(r"\w+", t)) <= 6


def unbound_staff(user):
    """AN41 (3): PRBC'da bog'lanmagan xodim — kontakt bor, lekin operatori ham, Member'i ham yo'q va tashqi jamoa emas
    (@stargroupUlugbek, @Alisher_1c_prog: «Dasturchilar jamoasi» a'zolari). Uning javobi uchun vazifa boshqaga tushirilmaydi."""
    if user is None or not user.contact_id or user.member_id or user.contact.operator_id:
        return False
    team = user.contact.member if user.contact.member_id else None
    return team is None or team.level != "EXT"


def staff_doer(user):
    """Ishni qilgan ichki xodim: umumiy akkaunt (@IT_StarGroup) — operatori; xodim — o'zi; EXT / jamoa / agent — None."""
    if user is None:
        return None
    if user.contact_id and user.contact.operator_id:
        return user.contact.operator
    m = user.member if user.member_id else None
    return m if m is not None and m.level != "EXT" and not m.is_team else None


def reply_kind(text, q=None):
    """Xodim javobi turi (AN35): "done" — ish javobi (yakun belgisi yoki mazmunli javob; va'da «Hozir tekshiraman» ham — vazifa
    PRBC'da «Natijasi kutilmoqda» bilan ochiq qoladi, prbc.control); "" — ish emas (salom, «rahmat», «ok», «+», aniqlashtirish
    «Toliq yozing», rad / yo'naltirish)."""
    from prbc.tasks import meaningful, yes_no

    from . import levels
    from .engine import greeting_only, is_clarifying
    t = (text or "").strip()
    if REDIRECT_RX.search(t):
        return ""  # yo'naltirish — ish emas; @ichki xodim bo'lsa — unga staff-mention (runner._mention_task)
    if DONE_MARK_RX.search(t):
        return "done"
    if not t or greeting_only(t) or is_clarifying(t) or not meaningful(t, question=q) or asks_back(t) or pleasantry(t):
        return ""  # «Nima muommo», «Yaxshi, ishlaringizga omad» — ish emas (AN41, PM 03.12 10:45)
    left = re.sub(r"(?i)\w*(?:tushund|тушунд|понял|принят)\w*", " ", levels.THANKS_RX.sub(" ", t))
    if len(re.findall(r"[^\W\d_]", left)) < 4 and not (q is not None and yes_no(t, q)):
        return ""  # «rahmat», «tushundim», «Принято»
    return "done"


def work_doer(q):
    """AN35 (4): vazifasiz savolda ishni qilgan ichki xodim — yakunlovchi / ish javobi yozgan xodim (umumiy akkauntda — operator),
    bo'lmasa agent @ bilan chaqirgan ichki xodim. -> Member yoki None (EXT, faqat salom / aniqlashtirish — None)."""
    staff = list(Message.objects.filter(question=q, kind=Message.STAFF).select_related("user__member", "user__contact__operator")
                 .order_by("-created_at")[:10])
    for a in staff:
        doer = staff_doer(a.user)
        # AN44 (2): yopilgandan keyingi ish javobi («Marshuritga qoshing!» agentning erta «Спасибо» sidan keyin) — ish;
        # xushmuomala gap («Raxmat», «ok», «Yaxshi, ishlaringizga omad») reply_kind'da allaqachon ish emas
        if doer is not None and reply_kind(a.text, q):
            return doer
    if ext_closed(q) or any(ext_only_mention(a.text) for a in staff):
        # AN51: ichki xodim ish javobi yo'q, savolni EXT yopgan (29750) yoki xodim faqat EXT'ni @ bilan ko'rsatgan (29403) — ishni
        # Pro-target qilgan; agentning «@StargroupSaid» / «@IT_StarGroup» chaqiruvi ijrochi emas
        return None
    if (q.resolved_by or "").startswith("xodim:") and q.handler_id:
        doer = staff_doer(q.handler)  # AN44 (1): «✅ Javob berildi» tugmasi bilan yopgan ichki xodim (matnsiz)
        if doer is not None and not unbound_staff(q.handler):
            return doer
    if q.handler_id and q.resolution == Message.YES and (q.resolved_by or "").startswith("savol egasi"):
        # AN66 (c): 30424 — Saidabror savolni qabul qilgan (handler, stage staff), guruhga faqat «Assalomu alekum» yozgan, agent «hal bo'ldi»
        # bosgan → ijrochi topilmay vazifa ham, hisobot qatori ham yo'q edi. Qabul qilgan ichki xodim — ishni qilgan
        doer = staff_doer(q.handler)
        if doer is not None and not unbound_staff(q.handler):
            return doer
    for t in (Message.objects.filter(question=q, kind=Message.INFO).exclude(text="").order_by("created_at")
              .values_list("text", flat=True)[:10]):
        m = mentioned_person(t) if "@" in t else None
        if m is not None and getattr(m, "level", "") != "EXT":
            return m
    return None


def owner_task(q, member, reason, tg=None):
    """AN9 (b): vazifasiz savol — ichki xodimga vazifa (xodim uni @ bilan ko'rsatgan yoki agent «hal bo'lmadi» bosgan).
    Tashqi jamoa (EXT) — yo'q; vazifa allaqachon bor — yo'q; guruh vazifa ochmaydi (test / eski) — yo'q."""
    from .engine import Decision
    if member is None or getattr(member, "level", "") == "EXT" or hasattr(q, "task"):
        return None
    prev = dup_of(q)
    if prev is not None:
        # AN58 (c): 30000 «bu yuqoridagi holatning o'zi» (TASK-3764 takrori) — baribir staff-mention bilan TASK-3766 ochilgan edi.
        # Takror savolga alohida vazifa yo'q: mavjud vazifaga izoh (PRBC worker yuboradi)
        dup_note(prev, q, f"👤 {reason.split(':', 1)[0]}: {member.name} (takroriy savol, {timezone.localtime(q.created_at):%d.%m %H:%M})")
        return None
    s = Settings.load()
    if not s.tasks_enabled or q.kind != Message.QUESTION or q.status == Message.IGNORED:
        return None
    if q.group_id and (not q.group.creates_tasks or q.group.redirect_to_id or not q.group.is_active or q.group.is_test):
        return None
    from . import resolution
    if resolution.is_final(q):
        return None  # admin paneldan yopgan — yakuniy qaror
    tg_name = operator_tg(_tg_of(member, s))
    if not tg_name:
        return None
    if q.resolution == Message.YES and not reason.startswith(ANSWERED_REASON):  # hisob vazifasi (AN35) savolni qayta ochmaydi
        # yopilgan savolga xodim ichki xodimni ko'rsatdi (28627 → 28530): savol qayta ochiladi, aks holda vazifa keyingi siklda
        # eski «hal bo'ldi» bilan yopilardi (PM 30.11 21:40)
        Message.objects.filter(pk=q.pk).update(resolution="", resolved_at=None, resolved_by="", status=Message.ESCALATED)
        q.refresh_from_db()
    return maybe_create(q, Decision("", q.entry, 0, "", True, []), tg, force=(True, _tg_of(member, s), reason[:200]))


def dup_of(q, days=14):
    """AN58 (c): savol boshqa vazifaning takrori (SupportTask.duplicates) bo'lsa — o'sha vazifa (oxirgi `days` kun)."""
    if not q.pk:
        return None
    since = timezone.now() - timezone.timedelta(days=days)
    for st in (SupportTask.objects.filter(created_at__gte=since).exclude(message_id=q.pk)
               .only("id", "duplicates", "message_id").order_by("-id")[:500]):
        if q.pk in (st.duplicates or []):
            return st
    return None


def dup_note(st, q, text):
    """Mavjud vazifaga izoh navbati: PRBC vazifasi bor bo'lsa — `sync.notes` ga, worker (prbc.tasks.sync_question) yuboradi."""
    from prbc.models import Task as PrbcTask
    t = PrbcTask.objects.filter(support_task_id=st.pk).order_by("-id").first()
    if t is None:
        return False
    sync = dict(t.sync or {})
    notes = [n for n in (sync.get("notes") or []) if isinstance(n, dict)]
    if any(n.get("q") == q.pk and n.get("text") == text for n in notes):
        return False
    sync["notes"] = [*notes, {"q": q.pk, "text": text[:1000]}][-20:]
    PrbcTask.objects.filter(pk=t.pk).update(sync=sync)
    return True


# AN50 (PM 09.12 10:00): 29639 — Xusniddin aniqlashtirdi, agent javob berdi, savol 2 kun `escalated`, vazifa yo'q edi
CLARIFIED_MIN = 30          # ichki xodim aniqlashtirgandan keyin savol shuncha daqiqa ochiq va vazifasiz — vazifa unga
CLARIFIED_WINDOW_MIN = 180  # daqiqalik tekshiruv oynasi: (hozir − 180, hozir − 30] daqiqa
# orqaga vazifa ochilmaydi (PM): shu vaqtdan oldingi aniqlashtirishlar hisobga olinmaydi (deploy 15.12)
CLARIFIED_SINCE = timezone.datetime(2026, 12, 15, 8, 15, tzinfo=timezone.timezone.utc)  # 13:15 Toshkent


def _clarifies(m):
    """Xodim xabari aniqlashtirishmi: CLARIFY yoki «?» siz so'roq («Nima muammo»); yo'naltirish — yo'q."""
    if m.kind == Message.CLARIFY:
        return not REDIRECT_RX.search(m.text or "")
    return asks_back(m.text) and not REDIRECT_RX.search(m.text or "")


ORPHAN_MIN = 30          # AN78: uzatilgan, mas'ulsiz va javobsiz savol — ish vaqtida shuncha daqiqadan keyin
ORPHAN_WINDOW_H = 26     # tekshiruv oynasi (kechagi kechqurun kelgan savol ertalab ham ko'riladi)
ORPHAN_SINCE = timezone.datetime(2026, 12, 15, 13, 0, tzinfo=timezone.timezone.utc)  # 18:00 Toshkent — orqaga tegilmaydi
ORPHAN_TEXT = {"uz": "⏰ {who} — bu savol {ago} javobsiz ({at}). Iltimos, ko'rib chiqing.",
               "ru": "⏰ {who} — этот вопрос без ответа {ago} ({at}). Пожалуйста, посмотрите."}


def orphans_due(tg=None, now=None, bot_id=None):
    """AN78 (PM 15.12): 30518 «klient programmada yo'q bo'p qolibdi» — `escalated`, toifasiz, handler'siz, xodim javobisiz 5 soat
    turdi, hech kimga xabar bormadi (AN54 (b) faqat hisobotda ko'rsatardi). Ish vaqtida ORPHAN_MIN daqiqadan keyin, bir marta:
    (1) toifa bo'sh — matn / OCR bo'yicha qayta aniqlanadi («klient … yo'q» → client); (2) toifa egasi ichki xodim — unga vazifa;
    (3) egasi tashqi jamoa (Pro-target) — vazifa YO'Q (EXT qoidasi), guruhda o'sha mas'ul @ bilan bir marta eslatiladi va admin
    chatiga «javobsiz» kartasi; (4) toifa ham, egasi ham yo'q — navbatchi (birinchi liniya: IT support operatori) ga vazifa `orphan:`.
    -> [(savol, natija)]."""
    from django.core.cache import cache

    from . import systems
    from .engine import _first_line, category_owner
    from .workload import work_secs
    now = now or timezone.now()
    lo = max(now - timezone.timedelta(hours=ORPHAN_WINDOW_H), ORPHAN_SINCE)
    qs = (Message.objects.filter(kind=Message.QUESTION, status=Message.ESCALATED, handler__isnull=True, task__isnull=True,
                                 created_at__gte=lo, created_at__lte=now - timezone.timedelta(minutes=ORPHAN_MIN))
          .exclude(resolution=Message.YES).exclude(stage__in=["dup", "ask"])
          .select_related("group", "bot", "user").order_by("created_at"))
    if bot_id:
        qs = qs.filter(bot_id=bot_id)
    out = []
    dups = set()
    for ids in (SupportTask.objects.filter(created_at__gte=lo - timezone.timedelta(days=3)).exclude(duplicates=[])
                .values_list("duplicates", flat=True)):
        dups.update(ids or [])
    for q in qs[:30]:
        if (q.group_id and q.group.is_test) or work_secs(q.created_at, now) < ORPHAN_MIN * 60:
            continue
        if Message.objects.filter(question=q, kind__in=[Message.STAFF, Message.CLARIFY]).exists():
            continue
        if q.pk in dups:
            continue  # boshqa vazifaga takror bo'lib qo'shilgan — o'sha vazifada
        if not cache.add(f"support:orphan:{q.pk}", 1, 3 * 86400):
            continue  # bir marta
        cat = q.category
        if not cat:
            cat = systems.detect(q.text or "", q.ocr_text or "")["category"] or ""
            if cat and cat != "other":
                Message.objects.filter(pk=q.pk).update(category=cat)
                q.category = cat
        owner = category_owner(cat, group=q.group) if cat and cat != "other" else None
        try:
            if owner is not None and getattr(owner, "level", "") != "EXT":
                t = owner_task(q, owner, f"orphan-owner:{owner.name}", tg)
                out.append((q, f"vazifa: {owner.name}" if t is not None else "vazifa ochilmadi"))
            elif owner is not None:
                _orphan_remind(q, owner, tg, now)
                out.append((q, f"eslatma: {owner.name} (vazifasiz)"))
            else:
                duty = _first_line()
                t = owner_task(q, duty, f"orphan:{duty.name}", tg) if duty is not None else None
                if t is None:
                    _orphan_remind(q, None, tg, now)
                out.append((q, f"navbatchi: {duty.name}" if t is not None else "navbatchi topilmadi"))
        except Exception:  # noqa: BLE001 — bitta savol xatosi qolganlarini to'xtatmasin
            log.exception("orphan %s", q.pk)
            continue
        log.info("AN78: savol %s mas'ulsiz %s daqiqa — %s", q.pk, int(work_secs(q.created_at, now) // 60), out[-1][1])
    return out


def _orphan_remind(q, owner, tg, now):
    """AN78 (3): tashqi jamoa / navbatchisiz — guruhda bir eslatma (mas'ul @ bilan) va admin chatiga karta; vazifa yo'q."""
    from . import resolution
    if tg is None:
        return
    lang = "ru" if q.lang == "ru" else "uz"
    tag = (getattr(owner, "telegram", "") or "").lstrip("@") if owner is not None else ""
    who = f"@{tag}" if tag else (owner.name if owner is not None else ("Мутахассис" if lang == "ru" else "Mutaxassis"))
    at = timezone.localtime(q.created_at).strftime("%H:%M")
    try:
        tg.send(q.chat_id, ORPHAN_TEXT[lang].format(who=who, ago=resolution.elapsed(q), at=at), reply_to=q.message_id)
    except Exception:  # noqa: BLE001
        log.warning("orphan group remind %s failed", q.pk)
    admin = q.bot.admin_chat_id if q.bot_id else None
    if admin:
        link = q.group.message_link(q.message_id) if q.group_id else ""
        text = (f"⏰ Javobsiz {int(ORPHAN_MIN)}+ daq. (mas'ul: {owner.name if owner is not None else 'yo‘q'}, toifa: "
                f"{q.category or '—'}) — {q.group.title if q.group_id else ''}\n«{(q.text or q.ocr_text or '(rasm)')[:300]}»")
        try:
            tg.send(admin, text, html=False, buttons=[[{"text": "↗ Savolga o'tish", "url": link}]] if link else None)
        except Exception:  # noqa: BLE001
            log.warning("orphan admin card %s failed", q.pk)


def clarified_due(tg=None, now=None, bot_id=None):
    """AN50: ichki xodim (EXT emas, PRBC'da bog'langan) aniqlashtirgan, savol CLARIFIED_MIN daqiqadan keyin ham uzatilgan holatda,
    yopilmagan va vazifasiz — vazifa oxirgi aniqlashtirgan xodimga (sabab `clarified:<ism>`). Vazifasi bor savolga xodim xabari PRBC
    izohi bo'lib o'zi tushadi (prbc.control). EXT aniqlashtirgan, agent «rahmat» / 👍 bilan yopgan, test guruh — vazifa yo'q.
    -> ochilgan vazifalar ro'yxati."""
    now = now or timezone.now()
    lo, hi = max(now - timezone.timedelta(minutes=CLARIFIED_WINDOW_MIN), CLARIFIED_SINCE), now - timezone.timedelta(minutes=CLARIFIED_MIN)
    if lo >= hi:
        return []
    qs = (Message.objects.filter(kind__in=[Message.CLARIFY, Message.STAFF], source="live", created_at__gt=lo, created_at__lte=hi,
                                 question__kind=Message.QUESTION, question__status=Message.ESCALATED, question__task__isnull=True)
          .exclude(question__resolution=Message.YES))
    if bot_id:
        qs = qs.filter(bot_id=bot_id)
    out = []
    for qid in list(qs.order_by().values_list("question_id", flat=True).distinct()[:30]):
        q = Message.objects.select_related("group").get(pk=qid)
        who = None
        for m in (Message.objects.filter(question=q, kind__in=[Message.CLARIFY, Message.STAFF], created_at__lte=hi)
                  .select_related("user__member", "user__contact__operator", "user__contact__member").order_by("-created_at")[:10]):
            if m.user_id and _clarifies(m) and not unbound_staff(m.user) and staff_doer(m.user) is not None:
                who = staff_doer(m.user)
                break
        if who is None:
            continue
        try:
            t = owner_task(q, who, f"clarified:{who.name}", tg)
        except Exception:  # noqa: BLE001 — bitta savol xatosi qolganlarini to'xtatmasin
            log.exception("clarified task failed: %s", q.pk)
            continue
        if t is not None:
            log.info("AN50: savol %s — aniqlashtirgan %s ga vazifa", q.pk, who.name)
            out.append(t)
    return out


def maybe_create(q, d, tg=None, force=None):
    """Javobdan keyin chaqiriladi (jonli rejim). remind — darhol eslatadi (tg — bot klienti); account — navbatga qo'yadi.
    force — (kerak, ijrochi, sabab): qaror allaqachon aniq (owner_task)."""
    try:
        from .engine import learnable_question
        if hasattr(q, "task"):
            # AN52 (b): ST228 — 29769 o'z vazifasiga takror bo'lib yozilgan edi (qayta ochilgan savol: _same_topic o'z vazifasini
            # topardi). Savolning vazifasi bor — o'sha, takror yozilmaydi
            return q.task
        if not force and q.user_id and not q.photo_file_id and not learnable_question(CMD_RE.sub("", q.text or "")):
            # «Тут тоже самое», «nma boldi» — yangi holat emas: shu odamning ochiq vazifasiga izoh bo'ladi
            prev = _same_topic(q, d)
            if prev:
                SupportTask.objects.filter(pk=prev.pk).update(duplicates=list(dict.fromkeys([*(prev.duplicates or []), q.pk]))[-50:])
                return prev
        need, assignee, reason = force or decide_task(q, d)
        if not need:
            prev = _second_screen(q) or _mass_error(q) or _mass_task(d) or _outage(q)
            if prev:
                # vazifa kerak emas (mas'ul topilmadi / EXT), lekin shu odamning shu muammosi bo'yicha vazifa hozirgina ochilgan —
                # ikkinchi skrinshot o'sha vazifaga izoh va fayl (28824 → TASK-3434, AN24)
                SupportTask.objects.filter(pk=prev.pk).update(duplicates=list(dict.fromkeys([*(prev.duplicates or []), q.pk]))[-50:])
            return None
        assignee = operator_tg(assignee)  # umumiy akkaunt (@IT_StarGroup) — ijrochi uning asosiy operatori
        if not assignee:
            # ijrochi (Telegram) topilmadi — API rejimida ham vazifa ochilmaydi: PRBC zaxira ijrochisiga tushib qolmasin
            # (AN5: «Supervayzerlar» → TASK-3293 Xusniddin'ga); savol odam navbatida qoladi (0c, no-owner)
            return None
        if hasattr(q, "task"):
            return q.task
        # AN62 (c) / AN57 / AN74: boshqa agentda xuddi shu holat — bitta vazifa
        prev = _same_topic(q, d) or _mass_error(q) or _mass_task(d) or _outage(q)
        if prev:
            SupportTask.objects.filter(pk=prev.pk).update(duplicates=list(dict.fromkeys([*(prev.duplicates or []), q.pk]))[-50:])
            return prev
        title = (d.entry.title if d.entry is not None else
                 ((q.text or "").strip().splitlines() or [photo_title(q)])[0])[:120]  # xom OCR qatori emas (AN30)
        s = Settings.load()
        if s.task_mode == "api":  # PRBC API orqali: navbatga yoziladi, prbc_worker bir necha soniyada yaratadi
            text, link = build_text(q, title, assignee, getattr(d, "task_card", ""))
            media = _task_media(q)
            return SupportTask.objects.create(message=q, entry=d.entry, assignee=assignee, title=title, text=text,
                                              link=link, media_ids=media, reason=reason, duplicates=_same_account_open(q, reason))
        if s.task_mode == "command":
            return post_command(q, d, title, assignee, reason, tg, s)
        if s.task_mode != "account":
            return remind(q, d, title, assignee, reason, tg, s)
        if not assignee:
            return SupportTask.objects.create(message=q, entry=d.entry, title=title, reason=reason, status=SupportTask.SKIPPED,
                                              error="Ijrochi topilmadi: Sozlamalar → PRBC vazifalari → standart ijrochini kiriting.")
        text, link = build_text(q, title, assignee, getattr(d, "task_card", ""))
        media = _task_media(q)
        return SupportTask.objects.create(message=q, entry=d.entry, assignee=assignee, title=title, text=text, link=link,
                                          media_ids=media, reason=reason, duplicates=_same_account_open(q, reason))
    except Exception:  # noqa: BLE001 — vazifa xatosi javob berishni to'xtatmasin
        log.exception("task create failed for %s", q.pk)
        return None


# ====================================================================== buyruq: bot guruhda /vazifa@prbc_bot yozadi
TASK_OK = re.compile(r"(TASK-\d+|vazifa\w* yaratildi|задача .*создан)", re.I)


# salom variantlari: assalomu / assalamu / asalomu / ассаламу …; alaykum / aleykum / alekum / алейкум / алэйкум (PM 02.12 14:31, TASK 117)
# «hammaga / всем» salom qismi («Asalomu aleykum hammaga, …», «Всем добрый день») — PM 02.12 16:55
GREET_RE = re.compile(
    r"^\W*((?:всем|hammaga|barchaga)\s+)?"
    r"((a?ss?al[oa]m(?:u|y|i)?|а?сс?ал[оа]м(?:у|и)?|salom|салом)\W*([aа]?\s?[lл][aeаеэ][йyi]?[kк][uуy]?[mм])?|"
    r"(va\s*)?alay?kum\s*assalom|добр(ый|ое|ого)\s+(день|утро|вечер|дня)|здравствуй\w*|привет\w*|hayrli\s+(kun|tong)|"
    r"xayrli\s+(kun|tong)|хайрли\s+(кун|тонг))(?!\w)[\s,.!)]*"
    r"(((\w+\s*)?(aka|opa|ака|опа)|hammaga|hammangizga|barchaga|barchangizga|всем|всех)(?!\w)[\s,.!]*)?", re.I)


def strip_greeting(text):
    """"Ассалом алейкум. Акция не работает" -> "Акция не работает" (vazifa sarlavhasida salomlashuv kerak emas)."""
    prev = None
    text = text or ""
    while prev != text:
        prev = text
        text = GREET_RE.sub("", text, count=1).strip()
    return text


MENTION_RX = re.compile(r"(?<![\w@])@\w*")  # sarlavhada @username qolmasin («… korib bering @anarbekoov»)
MAIL_RX = re.compile(r"\S+@\S+\.\w+|https?://\S+|\b(?:\w+\.)+(?:uz|ru|com)/\S*")  # sarlavhaga pochta manzili / havola tushmasin
# hudud kodi (Urganch K3, Samarqand SR4, Toshkent MR2, D19; fold'dan keyin — kirill ham) — bir harfli prefiksda bo'shliq yo'q
TERR_TITLE_RX = re.compile(r"(?<!\w)((?:sr|ps|mr|tp|jn|nf)[\s.\-]?|[kfd][.\-]?)(\d{1,2})(?!\d)")


def _terr_codes(folded):
    return [re.sub(r"[\s.\-]", "", m.group(1)).upper() + m.group(2) for m in TERR_TITLE_RX.finditer(folded)]


def territory_tag(text, body=""):
    """Savoldagi hudud: «urganch k3 korib bering» -> «Urganch K3». Sarlavha qisqa matndan olinmasa ham (keyingi xabar,
    tanilgan holat, rasm) hudud qavsda qoladi; sarlavhada bor bo'lsa — takrorlanmaydi (PM 02.12 16:55, TASK 117)."""
    from .engine import REGION_STEMS, fold
    t = fold(text or "")
    codes = _terr_codes(t)
    if not codes or codes[0] in _terr_codes(fold(body or "")):
        return ""
    region = next((w for w in re.findall(r"[a-z']{4,}", t) if w.startswith(REGION_STEMS)), "")
    region = re.sub(r"(kand|kent)[ae]$", r"\1", region)          # «из самарканда», «в ташкенте»
    if len(region) > 6:
        region = re.sub(r"(dagi|dan|ning|da|ga)$", "", region)  # «andijonda», «toshkentdan» -> o'zagi
    return " ".join(x for x in (region.capitalize(), codes[0]) if x)


# vazifa sarlavhasi uchun toifa nomi (panel bilan bir xil, uz)
CATEGORY_TITLES = {"client": "Klient / nuqta", "prbc_outlet": "PRBC: yangi nuqta", "delivery": "Yetkazib berish", "price": "Narx",
                   "order": "Zakaz", "promo": "Aksiya / skidka", "payment": "To'lov", "product": "Tovar / SKU", "stock": "Qoldiq / sklad",
                   "visit": "Vizit / geolokatsiya", "login": "Kirish / akkaunt", "route": "Marshrut", "report": "Hisobot / plan",
                   "sync": "Sinxronizatsiya", "network": "Aloqa", "onec_error": "1C dastur xatosi"}


# AN79 (PM 15.12): TASK-3947 / 3968 / 3970 sarlavhasi «Skrinshot: <guruh> (…)» edi — ekran nomi OCR'dagi sarlavhadan
SCREEN_TITLES = ((re.compile(r"(?i)выбор\s+акци"), "Aksiya tanlash ekrani"),
                 (re.compile(r"(?i)оформлени\w*\s+заказ"), "Zakazni rasmiylashtirish ekrani"),
                 (re.compile(r"(?im)^\W*итог\b|проверьте\s+товары\s+в\s+корзин"), "Savat (zakaz) ekrani"),
                 (re.compile(r"(?im)^\W*информация\W*$|код\s+учетной\s+системы|UZ-\d{5,9}\s*\|"), "Nuqta ma'lumoti ekrani"),
                 (re.compile(r"(?i)план\s+посещено"), "Vizitlar ekrani"))


def screen_title(ocr):
    """«Информация … UZ-00027408 | …» -> «Nuqta ma'lumoti ekrani» (AN79) yoki ""."""
    return next((name for rx, name in SCREEN_TITLES if rx.search(ocr or "")), "")


def title_ok(title):
    """Vazifa sarlavhasi bo'la oladimi: «Skrinshot: …», «Savol», faqat hudud («Наманган к2») — yo'q; «Нет скидки» — ha (AN79)."""
    from .engine import REGION_STEMS, fold
    t = (title or "").strip()
    if not t or t.startswith("Skrinshot") or t in ("Savol", "Rasmli savol"):
        return False
    rest = [w for w in re.findall(r"[a-z']+", fold(t)) if not w.startswith(REGION_STEMS) and not re.fullmatch(r"(sr|ps|mr|tp|k|f)", w)]
    return len("".join(rest)) >= 4


def photo_title(q):
    """Matnsiz (rasmli) savol sarlavhasi — hech qachon «Rasmli savol» emas (AN30): nomlangan ekran turi -> toifa nomi -> ekrandagi
    qizil xato qatori -> OCR'dagi ekran nomi (AN79) -> «Skrinshot: <guruh>»."""
    from .engine import learnable_question
    from .models import Media
    if q.pk:
        st = (Media.objects.filter(message=q, screen__title_locked=True).exclude(screen__title="")
              .values_list("screen__title", flat=True).first())
        if st:
            return st.strip()
    cat = q.category
    if not cat and (q.ocr_text or "").strip():
        from . import systems
        cat = systems.detect("", q.ocr_text or "")["category"]
    if cat in CATEGORY_TITLES:
        return CATEGORY_TITLES[cat]
    main = " ".join((q.alert_text or "").split())
    if main and learnable_question(main):
        return main[:120]
    return screen_title(q.ocr_text) or "Skrinshot" + (f": {q.group.title[:60]}" if q.group_id and q.group else "")


def problem_text(q, title, entry=None):
    """Vazifa sarlavhasi: aniq yozilgan savol matni; bo'lmasa — tanilgan holat nomi (xom OCR emas). Oxirida — kimdan,
    rasmda topilgan UZ-kod va zakaz raqami (ijrochi tez topishi uchun)."""
    from .engine import learnable_question
    text = strip_greeting(" ".join(MENTION_RX.sub(" ", MAIL_RX.sub(" ", CMD_RE.sub("", (q.text or "").strip()))).split()))
    if not learnable_question(text):
        # «Добрый день», «Кушиб беринг», «Nma boldi» — sarlavha emas: savol egasining keyingi mazmunli xabari yoki
        # skrinshotdagi asosiy xato
        nxt = next((strip_greeting(" ".join(MENTION_RX.sub(" ", i.text or "").split())) for i in
                    Message.objects.filter(question=q, kind=Message.INFO).order_by("id")[:5]
                    if learnable_question(i.text or "")), "") if q.pk else ""
        if nxt:
            text = nxt
        elif entry is not None:
            text = ""  # tanilgan holat nomi (pastda) — xom OCR'dan ishonchli
        else:
            # skrinshotdagi qizil xato qatori (ocr.red_text) — asosiy xato; xom OCR sarlavha bo'lmaydi
            main = " ".join((q.alert_text or "").split())
            text = main if learnable_question(main) else ""
    if text and learnable_question(text):
        body = text
    elif entry is not None:
        body = entry.title
    else:
        # vazifa yaratilganda olingan sarlavha (xom matnning birinchi qatori) — salom, @ va havolasiz (TASK 117)
        if q.photo_file_id:
            # AN79: vazifa nomi («Нет скидки»), bo'lmasa ekran turi / toifa / OCR'dagi ekran nomi + kod (pastda) — «Skrinshot: guruh» emas
            body = text or (title.strip() if title_ok(title) else "") or photo_title(q)
        else:
            body = text or strip_greeting(" ".join(MENTION_RX.sub(" ", MAIL_RX.sub(" ", title or "")).split())) or title
    if len(body) > 160:
        body = body[:160].rsplit(" ", 1)[0] + "…"
    extra = []
    terr = territory_tag(q.text, body)
    if terr:
        extra.append(terr)
    src = f"{q.text or ''} {q.ocr_text or ''}"
    many = case_clients(q)
    code = CODE_RE.search(src)
    if many:
        extra.append(f"{len(many)} ta mijoz")
    elif code:
        extra.append(code.group(0))
    order = ORDER_RE.search(src)
    if order:
        extra.append(f"zakaz №{order.group(1)}")
    if q.user:
        extra.append(q.user.name[:40])
    return body + (f" ({', '.join(extra)})" if extra else "")


def post_command(q, d, title, assignee, reason, tg, s):
    """Savolga reply qilib "/vazifa@prbc_bot @ijrochi muammo" — PRBC vazifani yaratadi va savoldagi fayllarni o'zi oladi.
    PRBC javobi ("TASK-123 yaratildi") botga reply bo'lib keladi va capture_reply() orqali shu yerga yoziladi."""
    if assignee and tg is not None and prbc_silent():
        # PRBC bot buyruqlarimizga javob bermayapti (Bot-to-Bot o'chiq): ochiq guruhga buyruq yozilmaydi —
        # ko'rsatma faqat xodimga (shaxsiy xabar yoki admin chati)
        return remind(q, d, title, assignee, reason, tg, s, group=False)
    bot = (s.task_bot or "prbc_bot").lstrip("@")
    link = q.group.message_link(q.message_id) if q.group_id else ""
    text = f"/vazifa@{bot} @{assignee} {problem_text(q, title, d.entry)}" if assignee else ""
    t = SupportTask.objects.create(message=q, entry=d.entry, assignee=assignee, title=title, link=link, reason=reason,
                                   text=text, status=SupportTask.QUEUED)
    if not assignee or tg is None:
        t.status, t.error = SupportTask.SKIPPED, ("" if assignee else "Ijrochi topilmadi (Sozlamalar → PRBC vazifalari).")
        t.save(update_fields=["status", "error"])
        return t
    try:
        sent = tg.send(q.chat_id, text, reply_to=q.message_id, html=False)
        t.post_id = (sent or {}).get("message_id")
        t.status, t.sent_at, t.reply = SupportTask.SENT, timezone.now(), "PRBC javobi kutilmoqda…"
    except Exception as e:  # noqa: BLE001
        t.status, t.error = SupportTask.FAILED, f"{type(e).__name__}: {e}"[:500]
    t.save()
    return t


def prbc_silent(n=3):
    """Oxirgi n ta buyrug'imizga PRBC boti javob bermagan (va undan keyin birorta vazifa yaratilmagan) bo'lsa — True."""
    last = list(SupportTask.objects.filter(post_id__isnull=False).exclude(reply="PRBC javobi kutilmoqda…")
                .order_by("-id").values_list("reply", "created_at")[:n])
    if len(last) < n or any(TASK_OK.search(r or "") for r, _at in last):
        return False
    # sutkada bir marta baribir sinab ko'riladi (Bot-to-Bot yoqilsa — o'zi tiklanadi)
    return last[0][1] >= timezone.now() - timezone.timedelta(hours=24)


def check_unanswered(tg, wait=120):
    """PRBC bot buyrug'imizga javob bermasa (bot-to-bot o'chiq yoki botdan buyruq qabul qilmaydi) — guruhdagi buyruq
    o'chiriladi (savol beruvchilar uchun tushunarsiz xabar qolmaydi), tayyor buyruqli ko'rsatma esa mas'ulning o'ziga
    boradi: shaxsiy xabar, bo'lmasa admin chati. Ikkalasi ham bo'lmasa — guruhdagi xabar ko'rsatmaga aylanadi."""
    since = timezone.now() - timezone.timedelta(seconds=wait)
    for t in SupportTask.objects.filter(status=SupportTask.SENT, post_id__isnull=False, reply="PRBC javobi kutilmoqda…",
                                        sent_at__lte=since).select_related("message")[:5]:
        q = t.message
        if q is None:
            continue
        cmd = CMD_RE.sub("", t.text or "").strip() or t.title
        where = _notify_staff(tg, q, dm_text(q, cmd, t.assignee, t.link), t.assignee, t.link)
        if where:
            tg.delete(q.chat_id, t.post_id)
            t.reply = f"PRBC bot buyrug'iga javob bermadi — buyruq guruhdan o'chirildi, ko'rsatma: {where}"
        else:
            html_text = (f"🗂 <b>@{_esc(t.assignee)}</b>, bu savol bo'yicha vazifa oching — savolga <i>reply</i> qilib "
                         f"yuboring:\n<code>/vazifa {_esc(cmd)}</code>")
            try:
                tg.edit_text(q.chat_id, t.post_id, html_text)
                t.reply = "PRBC bot buyrug'iga javob bermadi — xabar mas'ulga ko'rsatmaga aylantirildi"
            except Exception as e:  # noqa: BLE001
                t.reply = f"PRBC javob bermadi; xabarni o'zgartirib bo'lmadi: {str(e)[:120]}"
        t.status = SupportTask.REMINDED
        t.error = "PRBC javob bermadi: @BotFather → @savolbopbot → Bot-to-Bot Communication Mode yoqilganini tekshiring"
        t.save(update_fields=["reply", "status", "error"])


def capture_reply(msg):
    """Guruhdagi bot xabari: PRBC botining bizning /vazifa xabarimizga javobi bo'lsa — natijani vazifaga yozamiz."""
    s = Settings.load()
    sender = (msg.get("from") or {}).get("username", "")
    if not sender or sender.lower() != (s.task_bot or "prbc_bot").lstrip("@").lower():
        return None
    parent = (msg.get("reply_to_message") or {}).get("message_id")
    if not parent:
        return None
    t = SupportTask.objects.filter(post_id=parent, message__chat_id=msg["chat"]["id"]).first()
    if not t:
        return None
    reply = (msg.get("text") or msg.get("caption") or "").strip()
    t.reply = reply[:2000]
    ok = bool(TASK_OK.search(reply))
    t.status = SupportTask.SENT if ok else SupportTask.FAILED
    t.error = "" if ok else "PRBC vazifa yaratmadi — javobini ko'ring"
    t.save(update_fields=["reply", "status", "error"])
    return t


# ====================================================================== eslatma (bot o'zi yozadi)
def _esc(x):
    import html
    return html.escape(x or "", quote=False)


def staff_chat_id(username):
    """Xodimning Telegram ID'si (bot unga shaxsiy yoza olishi uchun): guruhda yozgan bo'lsa yoki kontaktda saqlangan."""
    from zona.models import TeamContact

    from .models import TgUser
    u = (username or "").lstrip("@")
    if not u:
        return None
    tg = TgUser.objects.filter(username__iexact=u).values_list("tg_id", flat=True).first()
    if tg:
        return tg
    return TeamContact.objects.filter(telegram__iexact=u).exclude(telegram_id=None).values_list("telegram_id", flat=True).first()


def dm_text(q, title, assignee, link):
    who = _esc(q.user.name if q.user else "")
    if q.user and q.user.username:
        who += f" (@{_esc(q.user.username)})"
    body = _esc(((q.text or "").strip() or (q.ocr_text or "").strip())[:900])
    lines = ["🗂 <b>Vazifa ochish kerak</b>", "", f"<b>Mavzu:</b> {_esc(title)}", f"<b>Kimdan:</b> {who}"]
    if q.group_id:
        lines.append(f"<b>Guruh:</b> {_esc(q.group.title)}")
    card = agent_lines(q.user, _esc)
    if card:
        lines.append("<b>Agent:</b> " + " · ".join(card))
    if body:
        lines += ["", f"<blockquote>{body}</blockquote>"]
    lines += ["", "<b>Qanday ochiladi</b> — guruhdagi savolga <i>reply</i> qilib yozing:",
              f"<code>/vazifa {_esc(title)}</code>", "Bir nechta ijrochi bilan:",
              f"<code>/vazifa @{_esc(assignee)} @boshqa {_esc(title)}</code>"]
    if q.answer_text and q.status == Message.ANSWERED:
        lines += ["", f"<i>Bot javob bergan: {_esc(q.answer_text[:200])}…</i>"]
    return "\n".join(lines)


def group_hint(assignee, lang):
    if lang == "ru":
        return (f"🗂 <b>@{_esc(assignee)}</b>, по этому вопросу создайте задачу: ответьте на вопрос командой "
                f"<code>/vazifa Заголовок</code>")
    return (f"🗂 <b>@{_esc(assignee)}</b>, bu savol bo'yicha vazifa oching: savolga <i>reply</i> qilib "
            f"<code>/vazifa Sarlavha</code> yozing")


def _notify_staff(tg, q, html_text, assignee, link=""):
    """Ko'rsatmani xodimning o'ziga yetkazish: shaxsiy xabar (botni ochgan bo'lsa), bo'lmasa — bot admin chati.
    Qaytaradi: qayerga yuborildi ("shaxsiy xabar" / "admin chati") yoki "" (hech qayerga)."""
    buttons = [[{"text": "↗ Savolga o'tish", "url": link}]] if link else None
    chat = staff_chat_id(assignee)
    if chat:
        try:
            tg.send(chat, html_text, buttons=buttons)
            if q.photo_file_id and hasattr(tg, "copy"):
                tg.copy(chat, q.chat_id, q.message_id)
            return "shaxsiy xabar"
        except Exception:  # noqa: BLE001 — xodim botni ochmagan (403)
            pass
    admin = q.bot.admin_chat_id if q.bot_id else None
    if admin:
        try:
            tg.send(admin, html_text, buttons=buttons)
            return "admin chati"
        except Exception:  # noqa: BLE001
            pass
    return ""


def remind(q, d, title, assignee, reason, tg, s, group=None):
    """Bir mavzuga bir marta: mas'ulga shaxsiy xabar (tafsilot + havola + rasm nusxasi) va guruhda qisqa eslatma."""
    link = q.group.message_link(q.message_id) if q.group_id else ""
    t = SupportTask.objects.create(message=q, entry=d.entry, assignee=assignee, title=title, link=link, reason=reason,
                                   status=SupportTask.REMINDED, text=dm_text(q, title, assignee, link) if assignee else "")
    if not assignee or tg is None:
        t.error = "" if assignee else "Ijrochi topilmadi (Sozlamalar → PRBC vazifalari → jamoa savollari ijrochisi)."
        t.save(update_fields=["error"])
        return t
    notes = []
    if s.task_remind_dm:
        chat = staff_chat_id(assignee)
        try:
            if not chat:
                raise ValueError("xodim Telegram ID'si noma'lum")
            buttons = [[{"text": "↗ Savolga o'tish", "url": link}]] if link else None
            tg.send(chat, t.text, buttons=buttons)
            if q.photo_file_id and hasattr(tg, "copy"):
                tg.copy(chat, q.chat_id, q.message_id)
            notes.append("shaxsiy xabar yuborildi")
        except Exception as e:  # noqa: BLE001 — xodim botni ochmagan bo'lishi mumkin (403)
            notes.append(f"shaxsiy xabar yuborilmadi: {str(e)[:120]}")
    if group is False and not any(n == "shaxsiy xabar yuborildi" for n in notes) and q.bot_id and q.bot.admin_chat_id:
        try:  # guruhga yozilmaydi — shaxsiy xabar bormagan bo'lsa ko'rsatma admin chatiga
            tg.send(q.bot.admin_chat_id, t.text, buttons=[[{"text": "↗ Savolga o'tish", "url": link}]] if link else None)
            notes.append("ko'rsatma admin chatiga yuborildi")
        except Exception as e:  # noqa: BLE001
            notes.append(f"admin chatiga yuborilmadi: {str(e)[:120]}")
    if s.task_remind_group and group is not False:
        try:
            tg.send(q.chat_id, group_hint(assignee, q.lang), reply_to=q.message_id)
            notes.append("guruhda eslatildi")
        except Exception as e:  # noqa: BLE001
            notes.append(f"guruh eslatmasi yuborilmadi: {str(e)[:120]}")
    t.reply = "; ".join(notes)
    t.sent_at = timezone.now()
    t.save(update_fields=["reply", "sent_at"])
    return t


# ====================================================================== yuborish (MTProto, "account" rejimi)
def _paths(ids):
    from .runner import media_dir
    root = media_dir()
    out = []
    for m in Media.objects.filter(id__in=ids).exclude(path=""):
        p = os.path.join(root, m.path)
        if os.path.exists(p):
            out.append(p)
    return out


async def _find_bot(c, username):
    if username:
        return await c.get_entity(username.lstrip("@"))
    async for dlg in c.iter_dialogs(limit=300):
        ent = dlg.entity
        if getattr(ent, "bot", False) and "prbc" in ((getattr(ent, "username", "") or "") + (dlg.name or "")).lower():
            return ent
    raise ValueError("PRBC boti topilmadi: Sozlamalar → PRBC vazifalari'da bot username'ini kiriting.")


async def _send(session, api_id, api_hash, bot_username, text, files):
    from .history import _client
    c = _client(session, api_id, api_hash)
    await c.connect()
    try:
        if not await c.is_user_authorized():
            raise ValueError("Telegram akkaunt ulanmagan (Sozlamalar → Guruh tarixi).")
        bot = await _find_bot(c, bot_username)
        if files:
            cap = text if len(text) <= 1000 else ""
            sent = await c.send_file(bot, files if len(files) > 1 else files[0],
                                     caption=([cap] + [""] * (len(files) - 1)) if len(files) > 1 else cap)
            if isinstance(sent, list):
                sent = sent[-1]
            if len(text) > 1000:  # izoh chegarasi — buyruq alohida xabar bo'lib, fayllarga javob sifatida
                sent = await c.send_message(bot, text, reply_to=sent.id)
        else:
            sent = await c.send_message(bot, text)
        reply = ""
        for _ in range(10):  # PRBC botining javobini kutamiz (vazifa raqami / xato)
            await asyncio.sleep(1.5)
            msgs = await c.get_messages(bot, limit=3, min_id=sent.id)
            got = [m.message for m in msgs if m.message and not m.out]
            if got:
                reply = "\n".join(reversed(got))
                break
        return getattr(bot, "username", "") or "", reply
    finally:
        await c.disconnect()


FAIL_RE = re.compile(r"(xato|topilmadi|noto.g.ri|ruxsat|error|not found|не найден|ошибк|нет доступа|unknown|usage|"
                     r"works in your team|only in|guruhda ishlaydi|группе)", re.I)


def send_one(t):
    from .history import _creds
    s, api_id, api_hash = _creds()
    session = decrypt(s.mtproto_session_enc)
    if not session:
        raise ValueError("Telegram akkaunt ulanmagan (Sozlamalar → Guruh tarixi).")
    files = _paths(t.media_ids) if s.task_attach else []
    username, reply = asyncio.run(_send(session, api_id, api_hash, s.task_bot, t.text, files))
    if username and not s.task_bot:
        Settings.objects.filter(pk=s.pk).update(task_bot=username)  # topilgan botni eslab qolamiz
    return reply


def process_queue():
    """Navbatdagi bitta vazifani yuborish (runner oqimi chaqiradi). Qaytaradi: yuborildi/yo'q."""
    s = Settings.load()
    pending = SupportTask.objects.filter(status=SupportTask.QUEUED, attempts__lt=3)
    if s.task_mode != "account":
        return False  # eslatma rejimida akkaunt orqali hech narsa yuborilmaydi
    if not s.tasks_enabled:
        pending = pending.filter(reason="test")  # o'chiq bo'lsa ham sinov vazifasi yuboriladi
    since = timezone.now() - timezone.timedelta(days=1)
    if SupportTask.objects.filter(status=SupportTask.SENT, sent_at__gte=since).count() >= s.task_daily_limit:
        return False
    last = SupportTask.objects.filter(sent_at__isnull=False).order_by("-sent_at").values_list("sent_at", flat=True).first()
    if last and (timezone.now() - last).total_seconds() < s.task_gap:
        return False
    t = pending.order_by("created_at").first()
    if not t:
        return False
    t.attempts += 1
    try:
        reply = send_one(t)
        t.reply = reply[:2000]
        t.status = SupportTask.FAILED if reply and FAIL_RE.search(reply) else SupportTask.SENT
        t.error = "PRBC boti xato qaytardi — javobini ko'ring" if t.status == SupportTask.FAILED else ""
    except Exception as e:  # noqa: BLE001
        wait = getattr(e, "seconds", None)  # FloodWait — Telegram kutishni so'radi
        t.error = (f"Telegram {wait} soniya kutishni so'radi" if wait else f"{type(e).__name__}: {e}")[:500]
        t.status = SupportTask.QUEUED if t.attempts < 3 else SupportTask.FAILED
        if wait:
            time.sleep(min(int(wait), 300))
    t.sent_at = timezone.now()
    t.save()
    return t.status == SupportTask.SENT


def test_task(by, assignee=""):
    """Sinov vazifasi (o'ziga): format to'g'riligini tekshirish uchun."""
    s = Settings.load()
    who = (assignee or s.task_default_assignee or "").lstrip("@")
    if not who:
        raise ValueError("Sinov uchun ijrochi username'ini kiriting.")
    text = f"/vazifa @{who} Sinov vazifasi (Support bot)\n\nBu sinov: Support bot PRBC'da vazifa yarata olishini tekshirish."
    return SupportTask.objects.create(assignee=who, title="Sinov vazifasi", text=text, reason="test", created_by=by)


def entries_creating_tasks():
    return Entry.objects.filter(creates_task=True).count()
