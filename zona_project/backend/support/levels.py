"""Savol darajasi (KOORDINATSIYA L1-1): L1 — ma'lumot yoki tekshiruv bilan yopiladi (tushuntirish, ko'rsatma, holatni
aytish); L2 — xodim amali kerak (tizimda nimanidir yoqish, qo'shish, o'zgartirish, bog'lash, tasdiqlash).

Daraja: (1) xodim javobi amal bajarilganini aytsa («qo'shdim», «отвязала», «готово») — L2; (2) savol amal so'rasa («skidka
yoqib bering», «отвяжите номер») — L2; (3) tanilgan yozuvda «vazifa yaratiladi» belgisi (odam harakati kerak) — L2;
aks holda — L1. Maqsad: L1 ning ≥90% i xodimsiz (bot o'zi).

Xodimga ketgan L1 — sababi bilan:
  kontekst      — xabar mazmunsiz (izohsiz rasm, «@kimdir ko'rib bering», qisqa) yoki bot so'ragan ma'lumot kelmadi;
  tekshiruv yo'q — aniq obyekt (UZ-kod / STIR / zakaz raqami) bo'yicha holat so'ralgan, jonli tekshiruv natijasi yo'q;
  AI yo'q       — standart topilmadi va AI ishlamadi (xato / o'chirilgan);
  standart yo'q — bilim bazasida mos tasdiqlangan javob yo'q (yoki ishonch past)."""
import re

from .models import Message

BOT_STAGES = ("template", "faq", "rule", "ai", "image", "prbc")
TARGET = 90
REASONS = ("standart yo'q", "tekshiruv yo'q", "kontekst", "AI yo'q")

# xodim amalni bajardi: o'zbek (lotin/kirill) va rus, o'tgan zamon / «tayyor»
DONE_RX = re.compile(
    r"\b(qo'?sh(dim|ildi|ib\s+qo'?ydim)|yoq(dim|ildi|ib\s+qo'?ydim)|o'?zgartir(dim|ildi)|to'?g'?rila(dim|ndi)|och(dim|ildi)|"
    r"o'?chir(dim|ildi)|bog'?la(dim|ndi)|uz(dim|ildi)|tasdiqla(dim|ndi)|ulab\s+qo'?ydim|qilib\s+qo'?ydim|qildim|bajarildi|"
    r"тайёр|қўшдим|ёқдим|ўзгартирдим|"
    r"(от|при|за)вязал[аи]?|добавил[аи]?|включил[аи]?|поставил[аи]?|изменил[аи]?|исправил[аи]?|открыл[аи]?|удалил[аи]?|"
    r"сделал[аи]?|подключил[аи]?|одобрил[аи]?|сбросил[аи]?|перенес(ла|ли)?|готово|сделано|выполнено|tayyor|gotovo)\b|"
    # «Qayta jo'nating endi», «endi ishlaydi», «теперь проверьте» — xodim tuzatdi, agentga qayta urinishni aytyapti
    r"\b(endi|теперь)\s+(qayta|ishla|chiq|bo'?l|tekshir|работ|провер|отправ|выход|попроб)\w*|\bqayta\s+\w+\s+endi\b", re.I)
# savol amal so'raydi
ASK_ACTION_RX = re.compile(
    r"\b(yoqib|qo'?shib|o'?zgartirib|to'?g'?rilab|ochib|o'?chirib|bog'?lab|uzib|ulab|tasdiqlab|qilib|o'?tkazib|"
    r"almashtirib|tiklab|sbros\s+qilib)\s+(ber|qo'?y)\w*|"
    r"\b(отвяж|привяж|добавьт|включит|поставьт|измените|исправьт|откройт|удалит|сбросьт|подключит|одобрит|перенесит|"
    r"верните|разблокир|поменяйт|смените|уберите|снимите|активируйт)\w*|"
    # kirillda (rus klaviaturasida ham: «кушиб беринг») va «w» bilan («quwib bering»)
    r"\b(ёқиб|ёкиб|қўшиб|кушиб|қушиб|ўзгартириб|узгартириб|тўғрилаб|тугрилаб|очиб|улаб|боғлаб|боглаб)\s+бер\w*|"
    r"\b(quwib|qowib|yoqib|qushib)\s+ber\w*", re.I)
_ID_RX = re.compile(r"(?i)\b(uz|уз)[-\s]?\d{4,9}\b|(?<!\d)\d{9}(?!\d)|(?<!\d)\d{14}(?!\d)|(?<!\d)\d{5,7}(?:/\d{1,2})?(?!\d)")
_UZ_RX = re.compile(r"(?i)\b(uz|уз)[-\s]?\d{4,9}\b")  # skrinshotdan faqat UZ-kod (boshqa raqamlar — summa, telefon, sana)
_MENTION = re.compile(r"@\w+")
CHECK_CATEGORIES = ("order", "stock", "promo", "prbc_outlet", "client", "delivery", "payment", "route")


# --- savol emas (NAVBAT 11, M3): L1 / L2 hisobidan chiqariladi, soni alohida («savol emas: N») ---
# «bo'ldi / болди» — yo'q: «Nma boldi» («nima bo'ldi?») savol
THANKS_RX = re.compile(
    r"(?i)\b(rahmat|raxmat|раҳмат|рахмат|рахмет|спасибо|спс|благодарю|ishladi|ишлади|заработало|получилось|"
    r"tushunarli|тушунарли|понятно|хоп|xop|ok|ок|окей)\b")
# muammo: o'zbekcha inkor fe'l (-ma-: «yopilmayabdi», «qoyomayaman», «chiqmayapti»), ruscha «не …», xato so'zlari
PROBLEM_RX = re.compile(
    r"(?i)(\w(ma(ya|y|di|gan)|ма(я|й|ди|ган))\w*|xato|oshibk|error|ошибк|не\s+\w+|нет\b|xatolik|muammo|проблем)")
# so'rov, mavzu va savol belgilari (PM 30.11 14:15: rahmatdan OLDIN tekshiriladi): «… bering / беринг», «кушип»,
# «tekshir…», «o'tkaz…», «посмотрите», «подскажите», «решить», «можете», aksiya / skidka / marshrut / nuqta, «ёқиб»;
# «nima / нима / nma / что / почему / как / когда»
REQUEST_RX = re.compile(
    r"(?i)(ber(ing|ila|asiz|ib)|бер(инг|ила|асиз|иб)|кушип|кушиб|qo'?sh|қўш|tekshir|текшир|провер|o[ʻ'’`]?tkaz|утказ|"
    r"посмотр|подскаж|реш(ите|ить|ать)\b|решит\b|можете|сделайт|отправьт|пришлит|дайте|откройт|включит|обновит|сбросьт|"
    r"очинг|очиб\s+бер|oching|ochib\s+ber|yangilang|янгиланг|tiklang|тикланг|"
    r"акци|aksiya|скидк|skidka|маршрут|marshrut|точк|tochk|nuqta|ёқ|ёк|yoq(ib|ish)|kerak|нужн|"
    r"\b(nima|nma|нима|нма|что|почему|как|qanday|қандай|qachon|қачон|когда)\b)")
# FAQAT so'rov (buyruq fe'li) va holat savoli — «rahmat» bilan birga kelsa ham so'rov (AN2 a, PM 20:02). Ot (parol, доступ, безнал,
# aksiya, точка, маршрут) va o'tgan zamon (открыли, очилди, keldi, qo'shildi, решилось, ochib berdilar) — minnatdorchilik
ASK_RX = re.compile(
    r"(?i)(ber(ing|inglar|ila|asiz)\b|бер(инг|инглар|ила|асиз)\b|qo.?shib\s+ber(ing|inglar|ila)?\b|кушиб\s+бер(инг|инглар|ила)?\b|қўшиб\s+бер(инг|ила)?\b|tekshirib\s+ber(ing|inglar|ila)?\b|"
    r"текшириб\s+бер(инг|инглар|ила)?\b|текширинг|tekshiring|проверьте|провер(ь|ить)\b|посмотрите|подскажите|реш(ите|ить)\b|можете|сделайте|"
    r"отправьте|пришлите|дайте|откройте|включите|обновите|сбросьте|очинг|очиб\s+бер(инг|инглар|ила)?\b|oching|ochib\s+ber(ing|inglar|ila)?\b|yangilang|янгиланг|"
    r"tiklang|тикланг|yoqib\s+ber(ing|inglar|ila)?\b|ёқиб\s+бер(инг|ила)?\b|(надо|нужно|kerak|керак)\s+(?!emas|эмас|не\b)\w+|"
    r"\b(nma|nima|нма|нима)\s+bo.?ldi|что\s+случилось|почему)")
# umumiy buyruq fe'li (PM 30.11 23:00): «добавьте», «скиньте», «yuboring», «tasdiqlang», «қўшиб қўйинг» va «qachon / qanday»
IMPER_RX = re.compile(r"(?i)(?<!\w)(\w{2,}(?:йте|ите|ьте)(?:сь)?|\w{2,}(?:ing|ang|инг|анг)(?:lar|лар)?)(?!\w)")
# iltimos shakli: «yana qo'shib bersangiz», «юборсангиз» (PM 01.12) — «bo'lsangiz» kabi oddiy shart emas
PLEASE_RX = re.compile(r"(?i)(?<!\w)(?:ber|yubor|qoy|qil|och|qosh|tasdiqla|tekshir|ozgartir|yoq|tashla|бер|юбор|қўй|куй|кўй|қил|кил|оч|"
                       r"қўш|куш|кўш|тасдикла|тасдиқла|текшир|ўзгартир|узгартир|ёқ|ёк|ташла)(?:sangiz|sanglar|sangizlar|sez|сангиз|санглар|"
                       r"сангизлар|сез)(?!\w)")
# «поняла как добавить», «получилось как вы сказали» — tushungan / minnatdor, savol emas (PM 01.12)
KNOWS_RX = re.compile(r"(?i)(понял\w*|знаю|разобрал\w*|научил\w*|объяснил\w*|показал\w*|подсказал\w*|узнал\w*|tushundi\w*|тушунди\w*|"
                      r"bilib\s+oldi\w*|билиб\s+олди\w*)\W+(?:\w+\W+)?(как|когда|qanday|қандай|кандай|qachon|қачон|качон)(?!\w)|"
                      r"(?<!\w)как\s+(?:вы|ты|он|она|они|мне|нам)?\s*(?:сказал|говорил|писал|объяснил|показал|просил|посоветовал)\w*")
# buyruq shaklidagi minnatdorchilik / kechirim va boshqa so'zlar («sog' bo'ling», «baraka toping», «ming rahmat», «извините»),
# qaratqich («aksiyaning»), o'tgan zamon («qilding»), shart («bo'lsang»), «на сайте / в визите»
IMPER_SKIP = re.compile(
    r"(?i)^(здравствуйте|извин\w+|простите|будьте|живите|берегите|отдыхайте|давайте|хотите|видите|помните|знаете|"
    r"сайте|визите|лимите|кредите|аудите|не(пережив|волну|беспоко)\w+|"
    r"(bo|бў|бу|бо)(l|л)(ing|инг|mang|манг)(lar|лар)?|topin?g(lar)?|топинг(лар)?|yasha\w+|яша\w+|charcha\w+|чарча\w+|"
    r"qoling(lar)?|[кқ]олинг(лар)?|yuring(lar)?|юринг(лар)?|kechir\w+|кечир\w+|uzr\w*|"
    r"ming|минг|rang|ранг|yang|янг|parking|marketing|meeting|shopping|holding|trening|training|styling|ping|king|ring|"
    r"\w*(ning|нинг|ding|динг|sang|санг)(lar|лар)?)$")
IMPER_PHRASE = re.compile(r"(?i)не\s+(переживайте|волнуйтесь|беспокойтесь)|(dam|дам)\s+(oling|олинг)|(salom|салом)\s+(ayting|айтинг)")
WHEN_HOW_RX = re.compile(
    r"(?i)((?<!\w)когда\s+(?!(?:(?:я|мы|он|она|они|вы)\s+)?\w+(?:л|ла|ло|ли|лся|лась|лось|лись)(?!\w))\w|"
    r"(?<!так )(?<!\w)как\s+(?!всегда|обычно|раз(?!\w)|только|надо|нужно|и(?!\w))\w|"
    r"(?<!\w)(qachon|качон|қачон)(?!\w)|(?<!har )(?<!ҳар )(?<!хар )(?<!\w)(qanday|қандай|кандай)(?!\w))")


def asks(text):
    """Xabarda so'rov bormi: buyruq fe'li (ro'yxat va umumiy shakl) yoki «qachon / qanday» savoli — «rahmat» bilan birga kelsa ham."""
    t = KNOWS_RX.sub(" ", text or "")
    if ASK_RX.search(t) or WHEN_HOW_RX.search(t):
        return True
    t = IMPER_PHRASE.sub(" ", re.sub(r"['ʻʼ‘’`]", "", t))
    return bool(PLEASE_RX.search(t)) or any(not IMPER_SKIP.match(m.group(1)) for m in IMPER_RX.finditer(t))


# bir xil standart javobdan keyin norozilik («yana», «nega ko'p», «опять») — M8 (runner) va AN11 (cases)
REPEAT_COMPLAINT_RX = re.compile(
    r"(?i)(?<!\w)(yana|yena|яна|ена|опять|снова|(ещё|еще)\s+раз|hali\s*ham|haliyam|xaliyam|ko.?p|кўп|куп|много|"
    r"постоянно|doim|har\s+safar|каждый\s+раз|nimaga|nega|нимага|нега|почему)(?!\w)")
# xodim / bot so'rovi (reply qilingan xabar): «yuboring», «скиньте», «фото», «видео», «yozing», «?»
STAFF_ASK_RX = re.compile(r"(?i)(\?|yubor|юбор|скин|пришл|отправ|фото|foto|видео|video|rasm|yozing|ёзинг|напиши)")
GREETING_RX = re.compile(r"(?i)\b(salom|assalom\w*|ассалом\w*|салом\w*|здравствуй\w*|добрый|привет)\b")
CASE_RX = re.compile(r"(?i)\b(sr|ср|tp|тп|k)[-\s.]?\d+|\b(uz|уз)[-\s]?\d{4,}|\d{5,}")


def not_question(q):
    """Savol emas -> sabab: «e'lon» (kadr / ma'lumot xabari), «rahmat» (minnatdorchilik / «ishladi»), «xodimga» (@xodimga shaxsiy gap, so'rovsiz),
    «javob» (xodim / bot so'roviga javob: qisqa izohli rasm-reply); aks holda «». Savolda haqiqiy so'rov (muammo so'zi,
    amal so'rovi, nuqta / agent kodi) bo'lsa — CHIQARILMAYDI (soxta o'sish bo'lmasin). Salomdan keyin matn bo'lsa —
    matn bo'yicha («Salom aleykum, magazin dabavit qilolmayapmiz» — savol)."""
    t = (q.text or "").strip()
    from .engine import announcement
    if t and announcement(t):
        return "e'lon"  # M12: kadr almashuvi / ma'lumot xabari (28831)
    from .engine import greet_region
    if t and not getattr(q, "photo_file_id", "") and GREETING_RX.search(t) and greet_region(t):
        return "bo'lak"  # «Ассалому алайкум. Самарканд к33.» — keyingi savolning boshi (28825 → 28826, AN28); yakka «Sr-7» — avvalgidek
    body = _MENTION.sub("", t).strip()
    words = re.findall(r"\w+", body)
    real = PROBLEM_RX.search(body) or ASK_ACTION_RX.search(t) or CASE_RX.search(body) or REQUEST_RX.search(body)
    if real:
        return ""  # muammo / amal / kod / so'rov belgisi — savol («Рахмат, текшириб беринг» ham)
    if t and THANKS_RX.search(t) and len(words) <= 6 and "?" not in t:
        return "rahmat"
    if t.startswith("@") and words and not getattr(q, "photo_file_id", ""):
        return "xodimga"  # «@StargroupSaid в какое время тебе будет удобно?» — xodim bilan kelishuv, muammo yo'q
    if (getattr(q, "reply_to_id", None) and getattr(q, "photo_file_id", "") and 0 < len(words) <= 3 and "?" not in t
            and not GREETING_RX.search(body) and _answers_request(q)):
        return "javob"  # «Фасад магазина» + rasm — xodim / bot so'roviga javob (forum mavzusi ildiziga reply — emas)
    return ""


def _answers_request(q):
    """Reply qilingan xabar haqiqatan so'rovmi: xodim / bot aniqlashtirishi («фото магазина скиньте», «?») yoki shu
    agentning o'z ochiq savoli. Forum guruhida mavzu ildiziga reply (28652: mavzudagi har xabar shunga reply) — emas."""
    rid = getattr(q, "reply_to_id", None)
    if not rid or not getattr(q, "pk", None):
        return False
    tgt = Message.objects.filter(chat_id=q.chat_id, message_id=rid).only("kind", "text", "user_id", "resolution").first()
    if tgt is not None:
        if tgt.kind in (Message.STAFF, Message.CLARIFY):
            return bool(STAFF_ASK_RX.search(tgt.text or ""))
        if tgt.kind == Message.QUESTION:
            return tgt.user_id == q.user_id and tgt.resolution != Message.YES
        return False
    # bot xabari: shu chatdagi savolning bot javobi / aniqlovchi savoli — faqat bot so'ragan bo'lsa (ask)
    return Message.objects.filter(chat_id=q.chat_id, bot_reply_id=rid, stage="ask").exists()


def _staff_text(q, replies=None):
    rows = replies if replies is not None else list(q.staff_replies.filter(kind=Message.STAFF).values_list("text", flat=True)[:5])
    return " ".join(r if isinstance(r, str) else (r.text or "") for r in rows)


def level(q, replies=None):
    """'L1' yoki 'L2'. replies — xodim javoblari (oldindan olingan bo'lsa: matnlar yoki Message'lar).
    Tartib: xodim amalni bajardi -> L2; savol amal so'raydi -> L2; xodim mazmunli tushuntirish berdi -> L1 (yozuv belgisidan
    ustun: «visit kunlarini tekshirib ko'ring»); xodim javobi yo'q va yozuvda «vazifa yaratiladi» -> L2; aks holda L1."""
    staff = _staff_text(q, replies)
    if DONE_RX.search(staff):
        return "L2"
    if ASK_ACTION_RX.search(q.text or ""):
        return "L2"
    if len(_MENTION.sub("", staff).strip()) >= 15:
        return "L1"
    e = q.entry if q.entry_id else None
    if e is not None and e.creates_task:
        return "L2"
    return "L1"


NOT_SENT = (Message.ESCALATED, Message.DRAFTED)


def bot_solved(q):
    """Bot hal qildi: bot javob bergan bosqich, odamga uzatilmagan. AN61: yuborilmagan qoralama (`drafted`, 30081) va «xato» belgilangan
    javob (`review=wrong`, 30098) — bot hal qilmagan (panel, darajalar, holatlar va ertalabki hisobotda alohida qator)."""
    return q.stage in BOT_STAGES and q.status not in NOT_SENT and (getattr(q, "review", "") or "") != "wrong"


def bot_q():
    """bot_solved ning so'rov ko'rinishi (Q)."""
    from django.db.models import Q
    return Q(stage__in=BOT_STAGES) & ~Q(status__in=NOT_SENT) & ~Q(review="wrong")


def wrong_q():
    """AN55: «xato javob» — ⚠️ / 👎 belgisi bot javobi bor savolda (`answer_text` bo'sh emas). Bot javob bermagan savoldagi
    belgi («qabul qilindi / javob beradi: @X» ostidagi ⚠️ — 29906, 29932, 30006) — `misroute_q`, «Xato» foiziga kirmaydi."""
    from django.db.models import Q
    return Q(review="wrong") & ~Q(answer_text="")


def misroute_q():
    """AN55: bot javobi yo'q savoldagi ⚠️ — uzatish / mas'ul yoki eslatma noto'g'ri (alohida ko'rsatkich)."""
    from django.db.models import Q
    return Q(review="wrong", answer_text="")


def not_counted(qs):
    """AN61: bot javob bosqichida, lekin ulushga kirmagan — (yuborilmagan qoralama, «xato» belgilangan)."""
    drafted = qs.filter(stage__in=BOT_STAGES, status=Message.DRAFTED).count()
    wrong = qs.filter(stage__in=BOT_STAGES, review="wrong").exclude(status__in=NOT_SENT).count()
    return drafted, wrong


def reason(q):
    """Xodimga ketgan L1 sababi (REASONS dan biri)."""
    from . import engine
    text = (q.text or "").strip()
    from .selflearn import content_words
    if q.stage == "ask" or not engine.learnable_question(text) or len(content_words(text)) < 2:
        # bot so'ragan ma'lumot kelmadi; salom, «Sr-7», «@kimdir», izohsiz rasm (ekran tanilmagan) — mazmun yo'q
        return "kontekst"
    if (q.category in CHECK_CATEGORIES or q.stage == "prbc") and (_ID_RX.search(text) or _UZ_RX.search(q.ocr_text or "")):
        return "tekshiruv yo'q"
    if not q.entry_id and re.search(r"(?i)\bai\b|provayder|gemini|claude|anthropic|openai", q.error or ""):
        return "AI yo'q"
    return "standart yo'q"


def summary(qs, limit=20, link=None):
    """L1/L2 o'lchovi: {"l1", "l2", "l1_bot", "l1_bot_pct", "target", "l1_staff", "reasons": {sabab: n}, "not_q" (savol emas),
    "items": [{"id", "text", "reason", "group", "link"}]} (xodimga ketgan L1, yangisi tepada)."""
    from collections import Counter

    from django.db.models import Prefetch
    rows = list(qs.select_related("entry", "group").prefetch_related(
        Prefetch("staff_replies", queryset=Message.objects.filter(kind=Message.STAFF).only("id", "text", "question_id"),
                 to_attr="_staff")))
    nq = Counter()
    keep = []
    for q in rows:
        why_not = not_question(q)
        if why_not:
            nq[why_not] += 1
        else:
            keep.append(q)
    rows = keep  # M3: savol emaslar L1 / L2 ga kirmaydi — soni alohida
    l1 = [q for q in rows if level(q, q._staff) == "L1"]
    staff = [q for q in l1 if not bot_solved(q)]
    reasons = Counter()
    items = []
    for q in sorted(staff, key=lambda x: x.created_at, reverse=True):
        why = reason(q)
        reasons[why] += 1
        if len(items) < limit:
            raw = (q.text or q.ocr_text or "").strip()
            items.append({"id": q.pk, "text": raw.splitlines()[0][:120] if raw else "(rasm)", "reason": why,
                          "group": q.group.title[:40] if q.group_id and q.group else "",
                          "link": (link(q) if link else "")})
    bot = len(l1) - len(staff)
    return {"l1": len(l1), "l2": len(rows) - len(l1), "l1_bot": bot,
            "l1_bot_pct": round(100 * bot / len(l1)) if l1 else None, "target": TARGET, "l1_staff": len(staff),
            "reasons": {r: reasons.get(r, 0) for r in REASONS}, "items": items,
            "not_q": sum(nq.values()), "not_q_by": dict(nq)}
