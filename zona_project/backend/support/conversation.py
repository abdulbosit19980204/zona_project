"""Bitta mavzu — bitta suhbat. Odam savolni bir nechta xabarda yozadi: "do'konning lokatsiyasi noto'g'ri", keyin
lokatsiya, keyin rasmlar, keyin "hali ham shunday". Har bir xabar alohida savol emas — ochiq savolning davomi.

Qoida: shu odamning shu guruhdagi oxirgi ochiq savoli (oxirgi xabaridan `thread_window` daqiqa o'tmagan) bo'lsa,
yangi xabar unga biriktiriladi. Yangi savol faqat aniq belgisi bo'lsa ochiladi: salom bilan boshlangan aniq savol,
"yana bir savol", izohli yangi rasm yoki bazadagi boshqa mavzuga aniq mos kelgan matn.
"""
import re

from django.utils import timezone

from . import engine
from .models import Entry, Message, Settings

MAX_AGE_HOURS = 3  # savol shundan eski bo'lsa — davom emas, yangi suhbat

NEW_TOPIC = re.compile(
    r"(?<!\w)(yana bir savol|yana savol|boshqa savol|ikkinchi savol|yana bir narsa|"
    r"ещ[её] (один |1 )?вопрос|другой вопрос|новый вопрос|ещ[её] одно|"
    r"another question|one more question)(?!\w)", re.IGNORECASE)
GREET_START = re.compile(
    r"^\W*(assalomu?|asalomu?|assalom|salom|ассалому?|ассалом|салом|здравств\w*|добр\w+ (день|утро|вечер)|"
    r"привет|hello|hi)(?!\w)", re.IGNORECASE)

# boshqa obyekt haqida (kalitsiz): «Этой т.т. тоже нужна скидка», «boshqa klientga ham», «ещё одна точка» — yangi holat
OTHER_OBJECT = re.compile(
    r"(эт(ой|а|у|от|ому) (т\.? ?т|тт|точк\w*|клиент\w*|магазин\w*)\W{0,3}.{0,20}тоже|"
    r"ещ[её] (одн\w+ |1 )?(т\.? ?т|тт|точк|клиент|магазин)|друг(ой|ая|ому|ую) (т\.? ?т|тт|точк|клиент|магазин)|"
    r"boshqa (klient|kilent|nuqta|tochka|magazin|do.?kon|dukon|tt)|ikkinchi (klient|nuqta|tochka|magazin|do.?kon)|"
    r"bu (klient|kilent|nuqta|tochka|magazin|do.?kon|dukon|tt)\w* ham)", re.IGNORECASE)
SAME_SIM = 60   # izohli rasm / salom bilan: ochiq savolga shunchalik o'xshash bo'lsa — davom (AI'siz, tez yo'l)
NEAR_SIM = 35   # AI ishlamaganda: shu toifa yoki shunchalik o'xshash — davom

ATTACH, APPEND, ASK, REOPEN, REANSWER = "attach", "append", "ask", "reopen", "reanswer"
REPLY_OPEN_MIN = 30  # bot saqlamagan xabarga reply: muallif noma'lum bo'lsa — shu odamning ochiq savoli shuncha daqiqa ichida (T8)


def _root(m):
    """Takror (dup) savollar asl savolga bog'langan — suhbat ildizi asl savol."""
    seen = 0
    while m is not None and m.kind == Message.QUESTION and m.stage == "dup" and m.question_id and seen < 5:
        m, seen = m.question, seen + 1
    return m


def open_root(bot, chat_id, user, window_min, now=None):
    """Shu odamning ochiq suhbati (savoli) yoki None."""
    if not window_min or user is None:
        return None
    now = now or timezone.now()
    last = (Message.objects.filter(bot=bot, chat_id=chat_id, user=user, kind__in=[Message.QUESTION, Message.INFO],
                                   created_at__gte=now - timezone.timedelta(minutes=window_min), created_at__lte=now)
            .exclude(stage=Message.ANNOUNCE).select_related("question").order_by("-created_at").first())
    if last is None:
        return None
    root = _root(last if last.kind == Message.QUESTION else last.question)
    if root is None or root.kind != Message.QUESTION or root.user_id != user.pk:
        return None
    if root.created_at < now - timezone.timedelta(hours=MAX_AGE_HOURS):
        return None
    if root.status in (Message.IGNORED, Message.CLOSED) or root.resolution == Message.YES:
        return None
    return root


def topic_entry(text):
    """Matn bazadagi qaysi mavzuga aniq mos keladi (shablon yoki savol-javob), yoki None."""
    s = Settings.load()
    entries = [e for e in Entry.objects.filter(status=Entry.APPROVED) if engine.visible(e)]
    templates = [e for e in entries if e.kind == Entry.TEMPLATE]
    e, _fields, _conf = engine.match_template(text, templates)
    if e:
        return e
    faqs = [e for e in entries if e.kind == Entry.FAQ or (e.kind == Entry.TEMPLATE and e.questions)]
    e, score = engine.match_faq(text, faqs)
    return e if e and score >= s.faq_threshold else None


def root_keys(root):
    """Suhbat obyekti: savol, OCR va qo'shimchalaridagi UZ-kod, zakaz, STIR (support.tasks.case_keys)."""
    from .tasks import _keys_of
    return _keys_of(root)


CASE_SCHEMA = {
    "type": "object",
    "properties": {"decision": {"type": "string", "enum": ["continue", "new_case"]},
                   "reason": {"type": "string"}},
    "required": ["decision", "reason"],
    "additionalProperties": False,
}
CASE_SYSTEM = """Sen Telegram support guruhidagi suhbatlarni ajratuvchisan. Bir agentning ochiq savoli (suhbat) va
uning yangi xabari beriladi. Qaror: "continue" — yangi xabar shu holat haqida (qo'shimcha, «hali ham», shu klient/zakaz,
shu muammoning yana bir skrinshoti, salom bilan boshlangan bo'lsa ham shu holat); "new_case" — boshqa klient/nuqta, boshqa
zakaz yoki boshqa muammo. Holat = bitta agent + bitta obyekt (klient/nuqta kodi, zakaz) + bitta muammo turi.
Noaniq bo'lsa — "continue". Qisqa sabab (o'zbekcha)."""


def ai_case(root, text, photo):
    """Noaniq holatda AI qarori: True — yangi holat, False — davom, None — AI ishlamadi (qoida qaror qiladi)."""
    s = Settings.load()
    if not s.ai_enabled or engine.ai_quota_left(s) <= 0 or engine.ai_down():
        return None
    from zona.ai import service as ai
    from zona.ai.providers import AIError, deadline
    from zona.models import AITaskConfig
    msg = (f"OCHIQ SUHBAT:\n{context(root, limit=12)}\n\nYANGI XABAR"
           f"{' (rasm bilan)' if photo else ''}:\n{(text or '')[:800]}")
    try:
        with deadline(8):
            data, _meta = ai.run(AITaskConfig.SUPPORT, None, "suhbat: davommi", CASE_SYSTEM, msg, CASE_SCHEMA)
    except (AIError, Exception):  # noqa: BLE001 — AI xatosi suhbatni to'xtatmasin
        return None
    return str(data.get("decision")) == "new_case"


def new_topic(text, root, photo=False, use_ai=True):
    """Bu xabar yangi holatmi (True) yoki ochiq suhbatning davomi (False).

    Holat = bitta agent + bitta obyekt (UZ-kod, zakaz, STIR) + bitta muammo (egasi, 2026-11-27). Tez qoidalar:
    mazmunsiz -> davom; «yana bir savol» -> yangi; obyekt kalitlari kesishsa -> davom, farq qilsa -> yangi;
    «hali ham / до сих пор» -> davom. Salom bilan boshlangan yoki izohli rasm (avval doim yangi edi) — noaniq: AI
    qaror qiladi, AI ishlamasa — avvalgi qoida."""
    from .resolution import NOT_YET
    from .tasks import case_keys, strip_greeting
    t = (text or "").strip()
    if not engine.substantive(t):
        return False  # lokatsiya, rasm, "hali ham", "нету его" — davom
    if NEW_TOPIC.search(t):
        return True
    mine, theirs = case_keys(t), root_keys(root)
    if mine and theirs:
        return not (mine & theirs)  # shu klient/zakaz — davom; boshqasi — yangi holat
    rest = strip_greeting(t) if GREET_START.match(t) else t
    if NOT_YET.search(rest) and not mine:
        return False  # «Assalomu alaykum, hali ham chiqmayapti» — shu holatning davomi
    if GREET_START.match(t) or photo:
        if OTHER_OBJECT.search(rest):
            return True  # «этой т.т. тоже» — boshqa nuqta, shu muammo: alohida holat
        sim = engine.similarity(rest, root.text or "")
        if sim >= SAME_SIM:
            return False  # o'sha so'rov qayta yuborilgan (yana bir rasm bilan) — AI shart emas
        verdict = ai_case(root, t, photo) if use_ai else None
        if verdict is not None:
            return verdict
        # AI'siz: ochiq savol faqat rasm bo'lsa (izohni keyin yozdi), shu toifa yoki o'xshash matn — davom; aks holda yangi
        return not (not engine.substantive(root.text or "") or sim >= NEAR_SIM or _same_category(rest, root))
    e = topic_entry(t)
    return e is not None and e.pk != root.entry_id and bool(root.entry_id or engine.substantive(root.text))


# keng toifalar («do'kon», «klient», «zakaz» deyarli har savolda) — bir xil toifa bitta muammo degani emas
BROAD_CATEGORIES = ("client", "order", "other", "")


def _same_category(text, root):
    """Ikkala xabar ham bitta aniq muammo toifasida (aksiya, to'lov, lokatsiya/vizit, login, sinxron...)."""
    from . import systems
    mine = systems.detect(text)["category"]
    return mine not in BROAD_CATEGORIES and mine == systems.detect(root.text or "", root.ocr_text or "")["category"]


def message_keys(text):
    """Xabardagi holat identifikatorlari: UZ-kod, STIR, JShShIR, zakaz raqami (tasks.case_keys) va tovar kodi / artikul."""
    from onec.stock import ART_RX, CODE_RX

    from .tasks import case_keys
    t = text or ""
    keys = case_keys(t)
    keys |= {"tovar:" + m.group(1).upper() for m in CODE_RX.finditer(t.upper())}
    keys |= {"tovar:" + m.group(1).upper() for m in ART_RX.finditer(t)}
    return keys


def reply_root(bot, chat_id, user, author, text, now=None):
    """Bot saqlamagan xabarga reply (KOORDINATSIYA T8, PM qoidasi): qaysi ochiq savolning davomi — yoki None (alohida savol).

    author: "self" — reply qilingan xabar shu odamniki; "other" — boshqa agentniki (alohida savol); "" — noma'lum, bot yoki
    xodim. Ochiq savol: shu odamning shu guruhdagi oxirgi savoli (takror / «savol emas» / yopilgan / «hal bo'ldi» emas) —
    o'z xabariga reply bo'lsa MAX_AGE_HOURS ichida, aks holda REPLY_OPEN_MIN daqiqa ichida. Yangi xabarda ochiq savolda
    yo'q identifikator (boshqa UZ-kod, STIR, zakaz, tovar kodi) bo'lsa — yangi holat."""
    if author == "other" or user is None:
        return None
    now = now or timezone.now()
    span = timezone.timedelta(hours=MAX_AGE_HOURS) if author == "self" else timezone.timedelta(minutes=REPLY_OPEN_MIN)
    roots = []
    for q in (Message.objects.filter(bot=bot, chat_id=chat_id, user=user, kind=Message.QUESTION,
                                     created_at__gte=now - span, created_at__lte=now)
              .exclude(stage="dup").exclude(status=Message.IGNORED).order_by("-created_at")[:5]):
        r = _root(q)
        if r is not None and r.status not in (Message.IGNORED, Message.CLOSED) and r.resolution != Message.YES \
                and all(r.pk != x.pk for x in roots):
            roots.append(r)
    if not roots:
        return None
    mine = message_keys(text)
    if not mine:
        return roots[0]  # identifikatorsiz — oxirgi ochiq savol
    for r in roots:  # identifikator bor — aynan o'sha obyektli ochiq savol (agentda bir nechta ochiq savol bo'lishi mumkin)
        if mine <= (message_keys(f"{r.text or ''} {r.ocr_text or ''}") | root_keys(r)):
            return r
    return None  # yangi identifikator — yangi holat


# supervayzer o'z holatini yozyapti: «У меня тоже…», «Menda ham…» — agentining ishi emas
OWN_CASE = re.compile(r"(?i)(?<!\w)(у\s+меня|у\s+нас|menda|bizda|менда|бизда|menga|менга|menimcha|mening|менинг)(?!\w)")
COLLEAGUE_MIN = 30  # boshqa odam (supervayzer / hamkasb) shu ish haqida — oraliq (AN19)
_NAME_STOP = {"qizi", "ogli", "ugli", "kizi", "agent", "agenti", "toshkent", "tashkent", "navoi", "buxoro", "samarqand", "фарзана"}


def _name_words(user):
    from zona.search.normalize import fold
    sp = user.staff_person if user.staff_person_id else None
    blob = fold(" ".join(x for x in (user.name, user.real_name, sp.name if sp else "") if x)).lower()
    return {w for w in re.findall(r"[^\W\d_]{4,}", re.sub(r"['ʻʼ‘’`]", "", blob))} - _NAME_STOP


def names_person(text, user):
    """Matnda shu odamning ism va familiyasi (≥ 2 so'z, kirill / lotin, imlo farqi bilan) bormi: «Нигора Абдулаева Тошкент мр2»."""
    from zona.search.normalize import fold
    if user is None:
        return False
    names = _name_words(user)
    words = set(re.findall(r"[^\W\d_]{4,}", re.sub(r"['ʻʼ‘’`]", "", fold(text or "").lower()))) - _NAME_STOP

    def same(a, b):
        return a == b or (min(len(a), len(b)) >= 5 and (engine._damerau1(a, b) or a[:6] == b[:6]))
    # 2 ta TURLI ism so'zi («Нигора» + «Абдулаева»); bitta familiyaga o'xshagan ikki so'z («Абдуллаев Абдулла») — yetmaydi
    pairs = [(w, n) for w in words for n in names if same(w, n)]
    return any(w1 != w2 and not same(n1, n2) and not same(w1, w2) and n1[:5] != n2[:5]
               for w1, n1 in pairs for w2, n2 in pairs)


def _same_work(text, q):
    """Supervayzer xabari agentining savoli haqidami: boshqa mavzu / boshqa standart / boshqa obyekt belgisi yo'q."""
    from . import cases, systems
    if NEW_TOPIC.search(text or "") or OTHER_OBJECT.search(text or "") or OWN_CASE.search(text or ""):
        return False
    if not issue_mark(q, text) and "@" not in (text or ""):
        return False  # «Rahmat», «Ok», e'lon — savolga qo'shilmaydi; xodimni chaqirgan «@Guzel_Taipova» (25204) — qo'shiladi, qayta ochmaydi
    mine, theirs = systems.detect(text or "")["category"] or "", cases._cat(q)
    if mine and mine != theirs:
        return False  # o'z mavzusi aniq va boshqa (bir oilada ham: visit ≠ client, 215) — alohida savol yutilmasin
    e = topic_entry(text or "") if engine.learnable_question(text or "") else None
    return e is None or e.pk == q.entry_id


SAME_CASE_HOURS = 2
SAME_CASE_IDLE_MIN = 60
# tushunmadi / yo'l so'radi: oldingi javob haqida (AN27: 28838 → 28843 «Тушунмадим?»)
CONFUSED_RX = re.compile(r"(?i)tushun(?:ma|olma)\w*|тушун(?:ма|олма)\w*|не\s+понял\w*|не\s+понятно")
# «qanday?», «qaerdan» — faqat juda qisqa va yopilgan savoldan keyin («parolni unutdim qanday tiklayman» — yangi savol)
WHERE_HOW_RX = re.compile(r"(?i)^\W*(?:qanday|қандай|кандай|qanaqa|канака|қанақа|qa(?:y|e)?erdan|қаердан|каердан|qayerda|qaerda|қаерда|каерда|откуда|где\s+это|куда\s+наж\w+|как\s+это)"
                          r"(?:\s+\w+)?\W*$")


def same_case_root(bot, chat_id, user, text, photo=False, now=None):
    """Shu odamning shu guruhdagi yaqin (2 soat) savoli, yangi xabar — o'sha holat: (a) yopilgan («hal bo'ldi») savoldan keyin qisqa
    «Тушунмадим?», «qanday?» — yangi obyektsiz; (b) ochiq savolda qisqa, rasmsiz takror («+новая не выходит» → «Новая чихмаяпти», 28812)."""
    t = (text or "").strip()
    if user is None or not t or len(t) > 60:
        return None
    from . import levels
    from .tasks import case_keys
    now = now or timezone.now()
    q = (Message.objects.filter(bot=bot, chat_id=chat_id, user=user, kind=Message.QUESTION, created_at__lt=now,
                                created_at__gte=now - timezone.timedelta(hours=SAME_CASE_HOURS))
         .exclude(stage="dup").exclude(status=Message.IGNORED).order_by("-created_at").first())
    if q is None or q.status in (Message.NEW, Message.CLOSED) or (case_keys(t) - root_keys(q)):
        return None
    if (CONFUSED_RX.search(t) and len(re.findall(r"\w+", t)) <= 6) or (q.resolution == Message.YES and WHERE_HOW_RX.match(t)):
        return q
    if q.resolution == Message.YES or photo or len(re.findall(r"\w+", t)) > 5 or not (levels.PROBLEM_RX.search(t)):
        return None
    rows = list(q.staff_replies.order_by("-created_at").values_list("kind", "user_id", "text", "created_at")[:20])
    last = max([q.created_at, *[r[3] for r in rows]])
    if now - last > timezone.timedelta(minutes=SAME_CASE_IDLE_MIN):
        return None
    mine = {w[:5] for w in engine.toks(t) if len(w) >= 5 and not levels.PROBLEM_RX.search(w)}
    said = " ".join(r[2] or "" for r in rows if r[0] == Message.INFO and r[1] == user.pk)
    theirs = {w[:5] for w in engine.toks(f"{q.text or ''} {said}") if len(w) >= 5}
    return q if mine & theirs else None


# AN67 / AN60 (4) (PM 11.12–15.12): agent ochiq savoli haqida so'raydi — «Мою проблему когда решите?» (30403 ← 30318), «Жавоб берилмади»
# (30129 ← 30098 / 30058). Yangi savol emas («tushunarsiz» so'rovi ham emas): o'sha savolga, mas'ulga eslatma
PENDING_RX = re.compile(r"(?i)когда\s+(?:реш|сдела|будет|ответ|исправ)|(?<!\w)(?:qachon|қачон|качон)\s+(?:hal|ҳал|хал|bo.?ladi|бўлади|qil|қил)|"
                        r"(?:muammo|муаммо|savol|савол)\w*\s+(?:nima|нима)\s+(?:bo|бў|бу|бо)|мо[юя]\s+проблем|"
                        r"что\s+с\s+(?:моим\s+|нашим\s+)?(?:вопрос|проблем|заявк)|"
                        r"javob\s+(?:berilmadi|bermadi|yo.?q)|жавоб\s+(?:берилмади|бермади|йўқ|йук)|"
                        r"ответа\s+нет|не\s+ответил|никто\s+не\s+(?:ответ|отвеч)|до\s+сих\s+пор\s+не")
# 17.12: 30964 «Мани саволим нима булди?» (← 30885), 30915 «Нима килиш керак айтинг лар??» (← 30900) — orphan vazifa bo'lib ketgan.
# «nima qilish kerak / что делать» — faqat butun xabar shu bo'lsa (mazmunli savolning boshi bo'lishi mumkin)
PLEA_RX = re.compile(r"(?i)^\s*(?:(?:нима|nima)\s+(?:қил|кил|qil)\w*\s+(?:керак|kerak|kere)\w*(?:\s+(?:айт|ayt)\w*)?(?:\s*(?:лар|lar))?|"
                     r"(?:и\s+)?что\s+(?:мне\s+|нам\s+)?делать)\s*[?!.]*\s*$")
PENDING_HOURS = 48
NOT_SOLVED_MIN = 30
# AN54 (d): uzatilgan savol egasining keyingi xabari — ma'lumot, chaqiriq: «aloo», ism / telefon, faqat @xodim (30021 → 29857, 29986 → 29831)
INFO_ONLY_RX = re.compile(r"(?i)^\s*(?:a+l+o+|а+л+о+)(?!\w)|(?:\+?998|(?<!\d)9\d)[\s\-]?\d{2}[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}(?!\d)")
MENTION_ONLY_RX = re.compile(r"^\s*(?:@\w{4,32}[\s,]*)+$")
# AN57 (c): 30032 / 30041 «Код: UZ-00069590.» — bot 2371 javobida nuqta kodini so'ragan (30023 / 30037); kod xabari yangi savol va alohida
# vazifa (TASK-3770) bo'lib ketgan. Faqat koddan iborat xabar + oxirgi javobida kod so'ralgan ochiq savol — o'sha savolning davomi
CODE_ONLY_RX = re.compile(r"(?i)^\s*(?:код|kod|code)?\s*(?:тт|tt|точки|nuqta)?\s*[:：\-]?\s*UZ[-‐–\s]?\d{5,9}\s*[.!]?\s*$")
CODE_ASK_RX = re.compile(r"(?i)код\w*\s+(?:торгов\w*\s+)?точк|nuqta\w*\s+kod|kod\w*\s*\(?\s*UZ|код\w*\s*\(?\s*UZ|"
                         r"напишите\s+код|kodini\s+yoz|UZ-(?:…|\.\.\.)")
CODE_ROOT_HOURS = 24


def _topic(text):
    return {w[:5] for w in engine.toks(text or "") if len(w) >= 5}


# AN67 (d) / AN54 (i): bir mavzu oilasi (30601 «Безналичный не могу нажать» → 30701 «…не могу заказ оформить» — o'sha zakaz)
FOLLOW_FAMILY = {"payment": "order", "delivery": "order", "order": "order", "prbc_outlet": "access", "login": "access",
                 "client": "cvr", "visit": "cvr", "route": "cvr"}
FOLLOW_ROOT_HOURS = 48


def topic_match(q, root, family=True):
    """AN67 (d), PM 15.12: yangi xabar o'sha mavzudami — obyekt kaliti (UZ-kod, zakaz, STIR) bo'lsa faqat u bo'yicha (boshqa nuqta —
    boshqa holat); bo'lmasa umumiy so'z (nuqta nomi: «К4 Фаргона Офис») yoki bir toifa oilasi."""
    from . import systems
    from .tasks import _keys_of
    a, b = _keys_of(q), _keys_of(root)
    if a and b:
        return bool(a & b)
    if _topic(q.text) & _topic(root.text):
        return True

    def cat(m):
        return m.category or systems.detect(m.text or "", m.ocr_text or "")["category"] or ""
    ca, cb = cat(q), cat(root)
    if not ca or ca == "other":
        return False
    return FOLLOW_FAMILY.get(ca, ca) == FOLLOW_FAMILY.get(cb, cb) if family else ca == cb


def open_followups(root, until):
    """AN67 (d): vazifa yopilganda — muallifning o'sha guruhda shu mavzuda keyin yozgan, javobsiz qolgan savollari (30464 «Офис точка
    чикмаяпти Кориб берилар» — TASK-3924 Done bo'lganda ham `escalated / asked` qolgan). O'z vazifasi bo'lganlari — emas."""
    if root is None or not root.user_id:
        return []
    rows = (Message.objects.filter(bot_id=root.bot_id, chat_id=root.chat_id, user_id=root.user_id, kind=Message.QUESTION,
                                   created_at__gt=root.created_at, created_at__lte=until,
                                   status__in=[Message.ESCALATED, Message.NEW], task__isnull=True)
            .exclude(resolution=Message.YES).exclude(stage="dup").order_by("created_at")[:10])
    lim = root.created_at + timezone.timedelta(hours=FOLLOW_ROOT_HOURS)
    return [m for m in rows if m.created_at <= lim and topic_match(m, root)]


def pending_root(bot, chat_id, user, text, photo=False, now=None):
    """-> shu odamning ochiq savoli yoki None. (1) «когда решите / javob berilmadi / ответа нет» + 48 soat ichidagi ochiq (escalated,
    «hal bo'lmadi», «xato» belgilangan) savol; (2) AN67 (c): «hal bo'lmadi» bosilganidan 30 daqiqa ichida shu mavzuda qayta yozdi
    (umumiy so'z / toifa) — 30457 → 30464 «Офис точка чикмаяпти Кориб берилар» + rasm."""
    from django.db.models import Q

    from . import systems
    if user is None:
        return None
    now = now or timezone.now()
    t = (text or "").strip()
    base = (Message.objects.filter(bot=bot, chat_id=chat_id, user=user, kind=Message.QUESTION, created_at__lt=now)
            .exclude(stage="dup").exclude(status__in=[Message.IGNORED, Message.CLOSED]))
    if t and (PENDING_RX.search(t) or PLEA_RX.match(t)) and len(re.findall(r"\w+", t)) <= 12:
        q = (base.filter(created_at__gte=now - timezone.timedelta(hours=PENDING_HOURS)).exclude(resolution=Message.YES)
             .filter(Q(status=Message.ESCALATED) | Q(review="wrong") | Q(resolution__in=[Message.NO, Message.WORK]))
             .order_by("-created_at").first())
        if q is not None:
            return q
    if t and not photo and (INFO_ONLY_RX.search(t) or MENTION_ONLY_RX.match(t)) and not engine.learnable_question(t):
        q = (base.filter(status=Message.ESCALATED, created_at__gte=now - timezone.timedelta(hours=PENDING_HOURS))
             .exclude(resolution=Message.YES).order_by("-created_at").first())
        if q is not None:
            return q  # AN54 (d): ma'lumot / chaqiriq — o'sha ochiq savolga
    if t and not photo and CODE_ONLY_RX.match(t):
        q = (base.filter(status__in=[Message.ESCALATED, Message.ANSWERED], created_at__gte=now - timezone.timedelta(hours=CODE_ROOT_HOURS))
             .exclude(resolution=Message.YES).order_by("-created_at").first())
        if q is not None and CODE_ASK_RX.search(q.answer_text or ""):
            return q  # AN57 (c): bot so'ragan nuqta kodi — o'sha savolning davomi
    q = (base.filter(resolution=Message.NO, resolved_at__gte=now - timezone.timedelta(minutes=NOT_SOLVED_MIN))
         .order_by("-created_at").first())
    if q is None or not (t or photo):
        return None
    same_cat = (systems.detect(t)["category"] or "") not in ("", "other") and \
        systems.detect(t)["category"] == (q.category or systems.detect(q.text or "", q.ocr_text or "")["category"])
    return q if (_topic(t) & _topic(q.text) or same_cat) else None


# AN54 (i), PM 15.12: 30688 «311730201\nFast muno» (u381) — 16:16 dagi xodim aniqlashtirishidan («Можете дать инн…», 30678) 5 daqiqa keyin
# yuborilgan INN + nuqta nomi yangi savol bo'lib ketdi; aslida agentning ochiq holati (30570 / TASK-3955) uchun ma'lumot
CLARIFY_INFO_MIN = 15
CLARIFY_INFO_RX = re.compile(r"(?<!\d)\d{5,14}(?!\d)|UZ[-‐–\s]?\d{5,9}", re.IGNORECASE)


def clarify_info_root(bot, chat_id, user, text, photo=False, now=None):
    """AN54 (i): guruhda xodim aniqlashtirib so'raganidan (CLARIFY) keyin CLARIFY_INFO_MIN daqiqa ichida kelgan qisqa ma'lumot (INN / kod /
    telefon + nom, ≤ 6 so'z, savol emas) -> muallifning 48 soat ichidagi ochiq (uzatilgan) savoli, bo'lmasa aniqlashtirilgan savol; yoki None."""
    t = (text or "").strip()
    if user is None or not t or photo or "?" in t or len(re.findall(r"\w+", t)) > 6 or not CLARIFY_INFO_RX.search(t):
        return None
    now = now or timezone.now()
    clar = (Message.objects.filter(bot=bot, chat_id=chat_id, kind=Message.CLARIFY, question__isnull=False,
                                   created_at__gte=now - timezone.timedelta(minutes=CLARIFY_INFO_MIN), created_at__lt=now)
            .select_related("question").order_by("-created_at").first())
    if clar is None or (clar.user_id and clar.user_id == user.pk):
        return None
    own = (Message.objects.filter(bot=bot, chat_id=chat_id, user=user, kind=Message.QUESTION, status=Message.ESCALATED,
                                  created_at__gte=now - timezone.timedelta(hours=PENDING_HOURS), created_at__lt=now)
           .exclude(resolution=Message.YES).exclude(stage="dup").order_by("-created_at").first())
    if own is not None:
        return own
    q = clar.question
    return q if q.kind == Message.QUESTION and q.status not in (Message.IGNORED, Message.CLOSED) else None


# AN30: bot javobida rasm so'ralgan (28858: «…напишите код территории, ФИО, позывной и скриншот»)
SHOT_ASK_RX = re.compile(r"(?i)скрин|skrin|screen|(?<!\w)(?:rasm|расм|фото|foto|surat|сурат)\w*")
ASKED_PHOTO_MIN = 30
# rasm toifasi ildiz bilan bir oila: PRBC yangi nuqta ↔ kirish / dostup (28858 → 28859), klient / vizit / marshrut (cases.FAMILY)
# AN46 (PM 03.12 17:30): yetkazish marshruti va zakaz oynasi — bitta oila (TASK-3551 ≈ TASK-3522, o'sha zakaz)
PHOTO_FAMILY = {"prbc_outlet": "access", "login": "access", "client": "cvr", "visit": "cvr", "route": "cvr",
                "delivery": "order", "order": "order"}


def photo_family(cat):
    return PHOTO_FAMILY.get(cat or "", cat or "")


def asked_photo_root(bot, chat_id, user, text, reply_to=None, now=None):
    """AN30: savol egasi 30 daqiqa ichida, o'sha guruh / mavzuda izohsiz yoki qisqa izohli rasm yubordi va uning ochiq savoliga bot
    javob bergan -> (savol, «asked» | «family»): «asked» — bot javobida skrinshot / rasm so'ralgan; «family» — so'ralmagan, rasm
    matni (OCR) o'qilgach toifa oilasi tekshiriladi. Aks holda None. Boshqa obyekt (UZ-kod, zakaz) — OCR'dan keyin yangi savol."""
    t = (text or "").strip()
    if user is None or len(re.findall(r"\w+", t)) > 6 or "?" in t:
        return None
    from .tasks import case_keys
    now = now or timezone.now()
    q = (Message.objects.filter(bot=bot, chat_id=chat_id, user=user, kind=Message.QUESTION, created_at__lt=now,
                                created_at__gte=now - timezone.timedelta(minutes=ASKED_PHOTO_MIN))
         .exclude(stage="dup").exclude(status=Message.IGNORED).order_by("-created_at").first())
    if q is None or q.status == Message.CLOSED or q.resolution == Message.YES:
        return None
    if q.status == Message.NEW and q.stage != "ask":
        return None  # savol hali ishlanmoqda — o'z yo'li (APPEND)
    if reply_to not in (None, q.reply_to_id, q.bot_reply_id, q.message_id):
        return None  # boshqa mavzu (forum topic) yoki boshqa odamning xabariga reply
    by_bot = q.stage == "ask" or (q.answered_by or "").startswith("bot") or (q.status == Message.ESCALATED and not q.handler_id)
    if not by_bot or (case_keys(t) - root_keys(q) and root_keys(q)):
        return None
    return q, ("asked" if SHOT_ASK_RX.search(q.answer_text or "") else "family")


def colleague_root(bot, chat_id, user, text, now=None, open_only=True):
    """AN19 (a): yozgan odam shu guruhdagi ochiq savol egasining supervayzeri (o'sha ish haqida) yoki matnda savol egasining ismi-
    familiyasi bor (28763 → 28750) — o'sha savol; aks holda None."""
    if user is None or not (text or "").strip():
        return None
    now = now or timezone.now()
    keys = message_keys(text)
    qs = (Message.objects.filter(bot=bot, chat_id=chat_id, kind=Message.QUESTION, created_at__lt=now,
                                 created_at__gte=now - timezone.timedelta(minutes=COLLEAGUE_MIN))
          .exclude(user=user).exclude(user=None).exclude(stage="dup").exclude(status=Message.IGNORED))
    if open_only:
        qs = qs.exclude(status=Message.CLOSED).exclude(resolution=Message.YES)
    for q in qs.select_related("user__staff_person").order_by("-created_at")[:20]:
        theirs = root_keys(q)
        if keys and theirs and not keys & theirs:
            continue  # boshqa klient / zakaz
        sp = q.user.staff_person if q.user.staff_person_id else None
        boss = bool(sp and user.staff_person_id and sp.manager_id == user.staff_person_id)
        named = names_person(text, q.user) and (engine.is_question(text) or issue_mark(q, text))
        if named or (boss and not keys - theirs and _same_work(text, q)):
            return q
    return None


# AN32: Done vazifa bo'yicha «hali tuzatilmagan» (28856: «тт не исправлены», 28763 → TASK-3403)
NOT_FIXED_RX = re.compile(r"(?i)(?<!\w)(?:не\s+исправ\w*|не\s+решен\w*|не\s+реш(ился|илась|ились|илось|ён|ено|ена)|так\s+и\s+не|tuzatilma\w*|тузатилма\w*|to.g.rilanma\w*|тўғриланма\w*|тугриланма\w*|"
                          r"hal\s+bo.?lma\w*|ҳал\s+бўлма\w*|хал\s+бу?л?ма\w*|вс[её]\s+ещ[её]|до\s+сих\s+пор|hali\s+ham|haliyam|"
                          r"ҳали\s+ҳам|хали\s+хам|халиям|xali\s*yam|xaliyam|hali\s*yam|вс[её]\s+ещ[её]\s+не|так\s+не\s+реш\w*)(?!\w)")
DONE_DAYS = 3


def done_task_root(bot, chat_id, user, text, now=None):
    """AN32: shu guruhda 3 kun ichida Done bo'lgan PRBC vazifasining savoli; yozgan — savol egasi, uning supervayzeri yoki matnda savol
    egasining ismi-familiyasi (≥ 2 so'z), matnda «не исправлен / tuzatilmagan / hal bo'lmadi / всё ещё» -> o'sha savol, aks holda None.
    Boshqa UZ-kod / zakaz — boshqa ish."""
    t = (text or "").strip()
    if user is None or not t or not NOT_FIXED_RX.search(t):
        return None
    from prbc.models import Task

    from .tasks import case_keys
    now = now or timezone.now()
    keys = case_keys(t)
    rows = (Task.objects.filter(status_category="done", completed_at__gte=now - timezone.timedelta(days=DONE_DAYS),
                                completed_at__lte=now,  # shikoyatdan OLDIN yopilgan vazifa (keyin yopilgani — boshqa holat)
                                support_task__message__bot=bot, support_task__message__chat_id=chat_id,
                                support_task__message__created_at__lt=now)
            .exclude(support_task__message__group__is_test=True)
            .select_related("support_task__message__user__staff_person").order_by("-completed_at")[:30])
    for task in rows:
        q = task.support_task.message
        if q is None or q.user_id is None:
            continue
        theirs = root_keys(q)
        if keys and theirs and not keys & theirs:
            continue
        sp = q.user.staff_person if q.user.staff_person_id else None
        boss = bool(sp and user.staff_person_id and sp.manager_id == user.staff_person_id)
        if q.user_id == user.pk or boss or names_person(t, q.user):
            return q
    return None


def bot_thread_root(q):
    """AN19 (b), hisob uchun: boshqa odam botning saqlanmagan xabariga (uzatish, «hal bo'ldimi?», 👎 dan keyingi) reply qilgan, matnda
    muammo / so'rov / kod yo'q — eng yaqin oldingi savol (bot javobi shu xabardan oldin; 28761 → 28749) yoki None."""
    if not q.reply_to_id or not (q.text or "").strip() or q.photo_file_id or not q.user_id:
        return None
    if Message.objects.filter(bot_id=q.bot_id, chat_id=q.chat_id, message_id=q.reply_to_id).exists():
        return None
    cand = (Message.objects.filter(bot_id=q.bot_id, chat_id=q.chat_id, kind=Message.QUESTION, bot_reply_id__isnull=False,
                                   bot_reply_id__lte=q.reply_to_id, created_at__lt=q.created_at,
                                   created_at__gte=q.created_at - timezone.timedelta(minutes=60))
            .exclude(user_id=q.user_id).exclude(stage="dup").order_by("-bot_reply_id").first())
    return cand if cand is not None and not issue_mark(cand, q.text) else None


_SELF_RX = re.compile(r"(?i)(провер|посмотр)(ю|им)\b|tekshiraman|текшираман|ko.?raman|кўраман|qilaman|қиламан")


def issue_mark(root, text):
    """Xabarda muammo / so'rov / savol belgisi yoki ildizda yo'q identifikator bormi (AN2 b, AN19 b)."""
    from . import levels, resolution
    from .tasks import case_keys
    t = _SELF_RX.sub(" ", text or "")
    if ("?" in t or resolution.NOT_YET.search(t) or levels.PROBLEM_RX.search(t) or levels.REQUEST_RX.search(t) or levels.asks(t)):
        return True
    return bool(case_keys(t) - case_keys(f"{root.text or ''} {root.ocr_text or ''}"))


def action(root, text, photo, use_ai=True, force=False):
    """Davom xabari bilan nima qilinadi: "" — davom emas (oddiy savol sifatida), yoki ATTACH/APPEND/ASK/REOPEN/REANSWER.
    force — davomligi allaqachon aniqlangan (reply_root): yangi mavzu tekshiruvi o'tkazilmaydi."""
    if not (text or "").strip() and not photo:
        return ""
    if not force and new_topic(text, root, bool(photo), use_ai=use_ai):
        return ""
    if root.status == Message.NEW:
        return ASK if root.stage == "ask" else APPEND
    if root.status in (Message.ESCALATED, Message.DRAFTED):
        return ATTACH  # mutaxassis kutilmoqda — xabar suhbatga qo'shiladi, bot qayta "qabul qilindi" yozmaydi
    if root.status == Message.ANSWERED:
        from .levels import PROBLEM_RX
        from .resolution import NOT_YET
        # «Чикмаяпти», «Точка коринмади», «не выходит», «не поменялось» — qisqa bo'lsa ham norozilik (PM 16:45, AN2 b)
        unhappy = engine.substantive(text) or bool(NOT_YET.search(text or "") or PROBLEM_RX.search(text or ""))
        if root.answered_by == "bot":
            if photo:
                return ""  # bot javobidan keyin yangi ekran — o'z mantig'i (boshqa ekran — alohida javob)
            return REANSWER if unhappy else ATTACH
        return REOPEN if unhappy else ATTACH
    return ""


def context(root, limit=20):
    """Suhbat matni (AI va panel uchun): savol, bot javobi, odamning qo'shimchalari, xodim javoblari — vaqt tartibida."""
    items = [(root.created_at, "Mijoz", root.text or ("(rasm)" if root.photo_file_id else ""))]
    if root.answered_by == "bot" and root.answer_text:
        items.append((root.answered_at or root.created_at, "Bot", root.answer_text[:700]))
    for m in root.staff_replies.order_by("created_at")[:limit]:
        if m.kind in (Message.INFO, Message.FEEDBACK, Message.QUESTION):
            who = "Mijoz"
        elif m.kind == Message.CLARIFY:
            who = "Xodim (aniqlashtirdi)"
        else:
            who = "Xodim"
        body = m.text or ("(rasm)" if m.photo_file_id else "")
        if body:
            items.append((m.created_at, who, body[:500]))
    items.sort(key=lambda x: x[0])
    return "\n".join(f"{who}: {body}" for _t, who, body in items)[-3500:]


def location_text(msg):
    """Telegram lokatsiya/joy xabari -> matn (suhbatda va AI uchun)."""
    venue = msg.get("venue") or {}
    loc = venue.get("location") or msg.get("location") or {}
    if not loc.get("latitude"):
        return ""
    lat, lon = loc["latitude"], loc["longitude"]
    bits = [x for x in (venue.get("title"), venue.get("address")) if x]
    bits.append(f"https://maps.google.com/?q={lat:.6f},{lon:.6f}")
    return "📍 Lokatsiya: " + ", ".join(bits)


def staff_target(bot, chat_id, staff_text, window_min, now=None):
    """Xodim reply qilmasdan yozdi: guruhda javob kutayotgan YAGONA savol bo'lsa (yoki savol egasi @username bilan
    tilga olingan bo'lsa) — o'sha savolga bog'lanadi. Aks holda None (taxmin qilinmaydi)."""
    if not window_min:
        return None
    now = now or timezone.now()
    waiting = list(Message.objects.filter(bot=bot, chat_id=chat_id, kind=Message.QUESTION, source="live",
                                          status__in=[Message.ESCALATED, Message.DRAFTED],
                                          created_at__gte=now - timezone.timedelta(minutes=window_min))
                   .exclude(stage="dup").select_related("user").order_by("-created_at")[:10])
    low = (staff_text or "").lower()
    named = [q for q in waiting if q.user_id and q.user.username and "@" + q.user.username.lower() in low]
    if len(named) == 1:
        return named[0]
    users = {q.user_id for q in waiting}
    if len(users) == 1 and waiting and not named:
        return waiting[0]  # bitta odam kutyapti — uning oxirgi savoli
    return None
