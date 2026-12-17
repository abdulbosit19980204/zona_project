"""Savolga javob tanlash "zinapoyasi": eng arzon bosqichdan boshlab.

1) shablon (kalit so'z / regex, rasm matni bilan)  2) bilim bazasidan o'xshash savol
3) mavjud savollar bazasi qoidasi (zona.search)    4) AI (ixtiyoriy, kunlik limit bilan)
5) hech biri ishonchli bo'lmasa — mas'ulni topib, odamga uzatish.

Bu modul Telegram'dan mustaqil: kirish — matn, chiqish — Decision. Shu sabab testlash oson.
"""
import html
import re
import threading
import time
from dataclasses import dataclass, field

from django.db.models import Q
from django.utils import timezone

from zona.models import AITaskConfig, AIUsage, Member, StaffPerson, Task, TeamContact
from zona.search import search as run_search
from zona.search.normalize import fold, tokens

from .models import Entry, Message, Settings, TgUser
from .ocr import fix_homoglyphs
from .stopwatch import add as _sw_add, timed

GREETING = {"salom", "assalomu", "alaykum", "rahmat", "raxmat", "spasibo", "privet", "zdravstvuyte", "ok", "okey",
            "xop", "xo'p", "xorosho", "yaxshi", "tushunarli", "ponyatno", "ha", "yoq", "da", "net", "+", "👍"}
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")


@dataclass
class Decision:
    stage: str = ""            # template / faq / rule / ai / "" (topilmadi)
    entry: Entry | None = None
    confidence: int = 0
    text: str = ""             # tayyor javob (oddiy matn)
    needs_human: bool = True
    responsible: list = field(default_factory=list)  # [{"name", "telegram", "level"}]
    fields: dict = field(default_factory=dict)
    unapproved: bool = False   # soya rejimida tasdiqlanmagan shablon ishlatildi
    note: str = ""
    parts: list = field(default_factory=list)  # albomda turli ekranlar: [(rasm_tartibi, yozuv, ishonch)] — alohida javoblar
    owner: bool = False        # mas'ul toifa sozlamasidan (category_owners) — butun tizimda ustun, supervayzer belgilanmaydi
    live: str = ""             # PRBC'dagi jonli holat kartasi (mijoz arizasi) — javob boshida turadi
    claim: bool = False        # AI javobi «bajarildi» dagani uchun yuborilmadi (M12 c) — ertalabki hisobotda soni
    draft: bool = False        # yozuv yuborilmagan AI qoralamasidan (draft_source): egasini aniqlaydi, javob hisoblanmaydi
    task_card: str = ""        # agentga ko'rsatilmagan to'liq PRBC kartasi — faqat vazifa matniga (AN31: aksiya savoli)
    no_task: bool = False      # AN58: uzatiladi, lekin PRBC vazifasi ochilmaydi (masalan, nuqtani o'chirish — standart tasdiqlanguncha)


# ------------------------------------------------------------------ yordamchilar
def detect_lang(text):
    letters = [c for c in text or "" if c.isalpha()]
    if not letters:
        return "uz"
    cyr = sum(1 for c in letters if "Ѐ" <= c <= "ӿ")
    if cyr / len(letters) < 0.5:
        return "uz"
    # o'zbek kirill harflari bo'lsa — o'zbekcha
    if re.search(r"[ўқғҳЎҚҒҲ]", text):
        return "uz"
    # rus klaviaturasida yozilgan o'zbekcha (ў/қ/ғ/ҳ siz): «бошка клиентларга ишлаяпти», «скидка чикмаяпти» — so'z va
    # qo'shimchalar bo'yicha; rus so'zlari ko'proq bo'lsa — ruscha (29.11: o'zbek agentlarga ruscha javob borardi)
    low = text.lower()
    uz = len(UZ_CYR_WORDS.findall(low)) + len(UZ_CYR_ENDINGS.findall(low))
    ru = len(RU_WORDS.findall(low))
    return "uz" if uz and uz >= ru else "ru"


UZ_CYR_WORDS = re.compile(
    r"(?<![а-яё])(шу|бу|нима|нимага|учун|керак|йук|йок|эмас|экан|билан|канака|кандай|качон|манга|менга|бизга|сизга|"
    r"бошка|хам|лекин|агар|ёки|йўк|рахмат|мурожаат|килинг|килиб|беринг|беринглар|берила|берилар|берсин|берсинлар|берин|беринчи|берингчи|берворинг|берволинг|берсангиз|берасизми|бервор|беролмайсизми|кушиб|кушип|кошиб|кошип|йокиб|йокип|ёкиб|ёкип|ёкинг|очиб|очип|куйиб|куйип|койиб|койип|тахлаб|тахлап|ташлаб|улаб|улап|утказиб|узгартириб|тугирлаб|тугрилаб|тогрилаб|текшириб|текширинг|куриб|куринг|кирибман|киритиб|киргизиб|чикариб|олиб|олмаяпман|шуни|шунихам|шунга|шунда|шундан|шуларни|шуниям|буни|бунга|бунда|буларни|мани|мани|менга|менда|манда|бизни|бизда|сизни|кайси|нимани|кани|хаммасини|хаммасига|дукон|дуконга|дуконни|клиентга|клиентни|точкага|точкани|аптекага|магазинга|магазинни|визитга|акцияни|скидкани|ассалому|алайкум|ака|опа|илтимос|ёрдам|бугун|эртага|кеча|"
    r"бор|йўқ|хали|жуда|факат|хаммаси|нега|кимга|каерда|канча|мана|шунака|бундай)(?![а-яё])")
UZ_CYR_ENDINGS = re.compile(
    r"[а-яё]{2,}(япти|ябди|ябти|маяпти|маябди|маяпди|япман|япмиз|ялмаяпти|ялмаябди|олмаяпман|олмаяпмиз|"
    r"беринг|бериш|бердим|бердик|кушдим|кушиб|килиб|килдим|килдик|килинг|килиш|булди|булмаяпти|булмади|"
    r"ингиз|инглар|ганман|ганмиз|ганди|ганми|моқда|мокда|ларга|ларни|ларда|ларим|нинг|ятпти)(?![а-яё])")
RU_WORDS = re.compile(
    r"(?<![а-яё])(и|в|не|на|что|как|это|у|по|с|для|есть|нет|пожалуйста|можно|почему|когда|где|если|уже|ещё|еще|"
    r"или|но|так|только|надо|нужно|помогите|подскажите|здравствуйте|добрый|день|спасибо|коллеги|точка|точку|"
    r"заказ|не\s?выходит|выходит|работает|почему-то|теперь|сейчас|мне|нам|вам|его|её|их)(?![а-яё])")


# ruscha gap belgilari: yordamchi so'z, fe'l / sifat qo'shimchasi. Faqat ot («Скидка», «Точка», «Локация») — o'zbek agentlar ham yozadi
_RU_VERBISH = re.compile(r"(?i)[а-яё]{2,}(?:ть|ться|ется|ются|ает|яет|ует|ют|ите|йте|ьте|ался|алась|ились|ла|ли|ый|ая|ое|ого|ему|ыми|ные)(?![а-яё])")


def ru_sure(text):
    """Matn aniq ruschami (yordamchi so'z yoki fe'l / sifat bor), yoki faqat ikkala tilda yoziladigan ot(lar)mi (AN26)."""
    low = (text or "").lower()
    func = [w for w in RU_WORDS.findall(low) if w not in ("точка", "точку", "заказ")]
    return bool(func or _RU_VERBISH.search(low))


def lang_for(q):
    """Javob tili: savol matni bo'yicha; matn yo'q yoki juda qisqa bo'lsa («К6 фаргона», faqat skrinshot) — savol
    beruvchining oldingi savollari tili (skrinshotdagi ilova ruscha bo'lgani bilan agent o'zbek bo'lishi mumkin),
    bo'lmasa — o'zbekcha."""
    t = (q.text or "").strip()
    if (len(meaningful(t)) >= 3 or len(t) >= 25) and (detect_lang(t) != "ru" or ru_sure(t)):
        return detect_lang(t)
    if t and UZ_CYR_WORDS.search(t.lower()) and detect_lang(t) == "uz":
        return "uz"  # «Ассалому алайкум» — o'zbekcha kirill (PM 30.11 14:15: 28069, 28046 ga so'rov ruscha chiqqan)
    if q.user_id:
        prev = (Message.objects.filter(user_id=q.user_id, kind=Message.QUESTION).exclude(pk=q.pk)
                .exclude(text="").order_by("-pk").values_list("text", flat=True)[:8])
        for p in prev:
            p = (p or "").strip()
            if len(meaningful(p)) >= 3 or len(p) >= 25:
                return detect_lang(p)
    return detect_lang(t) if t else "uz"


REPORT_START = re.compile(r"^\s*(✅|☑️|🌅|📊|📅|📌|📢|🔔|⚡|🟢|🔴|#)")


# M12 (28831): e'lon / ma'lumot xabari. Ikki tur: rasmiy kirish formulasi («довожу до вашего сведения», «сообщаем, что») va kadr
# almashuvi («вместо него … приступает», «ishdan ketdi»). Yo'qotilgan so'rov — e'londan yomon: shubha bo'lsa — savol
FORMULA_RX = re.compile(
    r"(?i)дово(?:жу|дим)\s+до\s+(?:\w+\s+)?сведени\w*|(?<!\w)(?:к|для)\s+(?:вашему\s+|вашей\s+|общей\s+)?(?:сведению|информации)(?!\w)|"
    r"(?<!\w)(?:информиру|сообща|уведомля)(?:ю|ем)(?:\s+(?:вас|вам|всех|всем))?\s*,?\s+(?:что|о|об)(?!\w)|"
    r"(?:ma.?lumot|маълумот)(?:ingiz|lar|ингиз)?\s+(?:uchun|учун)(?!\w)|(?:ma.?lum|маълум)\s+(?:qila|қила|кила)\w+|"
    r"(?:e.?tibor|эътибор)(?:ingiz|ингиз)ga|эътиборингизга")
STAFF_CHANGE_RX = re.compile(
    r"(?i)завершил[аи]?\s+(?:свою\s+)?(?:трудовую\s+)?деятельность|приступа(?:ет|ют|ю)(?!\w)|приступил\w*\s+к|"
    r"(?<!\w)увол(?:ился|илась|илися|ены?|ена)(?!\w)|больше\s+не\s+работа(?:ет|ют)\s+(?:у\s+нас|в\s+(?:нашей\s+)?компании)|"
    r"(?:перевед[её]н\w*|назначен\w*)\s+(?:на\s+(?:\w+\s+)?должность|операт\w+|супервайзер\w*|менеджер\w*)|"
    r"вместо\s+(?:него|не[её]|них|сотрудника|оператора|агента|супервайзера)[\s\S]{0,80}?(?:приступ|назначен|будет|работает)|"
    r"(?:ishdan|ишдан)\s+(?:ket|bosha|кет|бўша|буша|боша)\w*|"
    r"(?:orniga|ўрнига|урнига|орнига)[\s\S]{0,80}?(?:tayinlan|тайинлан|ishga\s+(?:kir|chiq|olin)|ишга\s+(?:кир|чиқ|чик|олин)|"
    r"ish\s+boshla|иш\s+бошла)\w*")
# murojaat formulasi — so'rov emas: «По всем вопросам вы можете обращаться ко мне», «savollar bo'yicha … murojaat qiling»
_CONTACT_LINE = re.compile(r"(?i)[^.!?\n]*(?:по\s+(?:всем|любым|данным)?\s*вопрос\w+|обраща\w+|savol\w*\s+boyicha|савол\w*\s+бўйича|murojaat|мурожаат)[^.!?\n]*")
# so'rov / savol / kod / kirish
_ANNOUNCE_VETO = re.compile(
    r"(?i)\?|@\w|прошу|просьба|просим|пожалуйста|iltimos|илтимос|(?<!\w)(?:kerak|керак|надо|нужн\w+|необходим\w+)|доступ|dostup|парол|parol|логин|login|"
    r"удал|отключ|заблок|подключ|ochir|ўчир|учир|blokla|блокла|"
    r"(?<!\w)(?:kim|кто|ком[уа]|ким)(?:ga|dan|ni|га|дан|ни)?(?!\w)|qayer|каер|қаер|(?<!\w)(?:куда|где|как\w*|сколько|почему|зачем|qaysi|кайси|қайси|nima\w*|нима\w*|nega|нега|qan\w+|қан\w+)(?!\w)|"
    r"(?<!\w)(?:sr|ср|tp|тп|mr|мр|k|к)[-\s.]?\d+|(?<!\w)(?:uz|уз)[-\s]?\d{4,}")
# holat-muammo: «завис», «пустой», «неправильные», «старые», «не применяется», «hali ham turibdi» (PM 16:37)
_ANNOUNCE_STATE = re.compile(
    r"(?i)проблем|muammo|муаммо|жалоб|сбой|buzil|бузил|сломал|ошиб|xato|хато|oshibk|(?:ma|ма)(?:yap|yab|япт|ябд|йди|ydi)|завис|пуст(?:ой|ая|ое|ые|о|а|ы)?(?!\w)|"
    r"неправильн|неверн|некоррект|(?<!\w)стар(?:ый|ые|ая|ое|ую|ых)(?!\w)|устаре|(?<!\w)не(?:т|ту)?\s+(?!позднее|позже|более|менее|только)|задво|дубл|двоит|пропал|исчез|потер|лишн|"
    r"(?:turibdi|turipti|турибди|турипти|турупти)|(?<!\w)(?:hali|xali|haliyam|xaliyam|хали|ҳали|халиям|ҳалиям|emas|эмас|yoq|йўқ|йук|йок)(?!\w)|noto.?gri|нотўғри|нотугри|(?<!\w)(?:eski|эски)(?!\w)|"
    r"всё\s+ещ|все\s+ещ|до\s+сих\s+пор|числит|висит|остал(?:ся|ась|ись)")
# formulali xabarda tizim / hujjat so'zi — ish xabari: «по Самарканду программа закрывается сама», «банк выписка загрузилась дважды»
_ANNOUNCE_DOC = re.compile(r"(?i)(?<!\w)1\s?[сc](?!\w)|программ|dastur|дастур|накладн|nakladn|выписк|банк|(?<!\w)bank|номенклат|документ|dokument|hujjat|хужжат|ҳужжат|экран|ekran|"
                           r"филиал|filial|(?<!\w)касс|(?<!\w)kassa|(?<!\w)чек|(?<!\w)chek|сумма|summa|(?<!\w)штук|сервер|server|интернет|internet|принтер|printer|реестр|наряд")
# «1C dagi dokumentlari Aliga o'tsin» — kadr xabari ichidagi topshiriq
_LET_RX = re.compile(r"(?i)(?<!\w)\w{2,}(?:sin|sinlar|син|синлар)(?!\w)")
_SYSTEM_RX = re.compile(r"(?i)(?<!\w)1\s?[сc](?!\w)|prbc|прбс|пирбиси|pro[-\s]?target|про[-\s]?таргет|пира?таргет")
_ACTIVE_RX = re.compile(r"(?i)aktiv|актив|korin|кўрин|курин|qolgan|колган|қолган|ishlay|ишлай|ишлая|работает|видн|доступн")


def announcement(text):
    """E'lon / ma'lumot xabari (M12): so'rov, savol, obyekt kodi, muammo yo'q; formulali xabarda ish toifasi (zakaz, narx, aksiya…) ham
    yo'q — savol emas, bot javob bermaydi (bazada «e'lon» bo'lib qoladi: runner._announce)."""
    t = re.sub(r"['`´‘’ʻʼ]", "", text or "").strip()
    staff = bool(STAFF_CHANGE_RX.search(t))
    if len(t) < 25 or not (staff or FORMULA_RX.search(t)):
        return False
    from . import levels, systems
    if systems.NEW_AGENT_RX.search(t):
        return False  # «новый агент … номер / доступ» — ruxsat so'rovi (28657)
    rest = _CONTACT_LINE.sub(" ", STAFF_CHANGE_RX.sub(" ", FORMULA_RX.sub(" ", t)))
    if _ANNOUNCE_VETO.search(rest) or _ANNOUNCE_STATE.search(rest) or levels.asks(rest):
        return False
    d = systems.detect(rest)
    doc = bool(_ANNOUNCE_DOC.search(rest))
    if staff and doc and _LET_RX.search(rest):
        return False
    if not staff and doc:
        return False
    if not staff:
        return not (d["category"] or d["app"])  # «Сообщаем, что цены в 1С старые» — ish xabari, kadr emas
    # kadr xabari: tizimda qolib ketgan («Pro targetda aktiv») yoki ish obyekti (klientlari, marshruti) — savol
    return not (_SYSTEM_RX.search(rest) and _ACTIVE_RX.search(rest)) and d["category"] in ("", "network")


def is_question(text, has_photo=False, forwarded=False):
    """Salom/rahmat/stiker emas, mazmunli xabar yoki rasm. Forward qilingan xabarlar, avtomatik hisobot va
    e'lonlar (ko'p qatorli, savol belgisisiz, emoji bilan boshlanadigan; kadr / ma'lumot xabari — announcement) savol hisoblanmaydi."""
    if forwarded:
        return False
    t = (text or "").strip()
    if t.startswith("/"):
        return False  # bot buyruqlari (/vazifa, /start...) — savol emas
    if announcement(t):
        return False
    lines = [x for x in t.splitlines() if x.strip()]
    if t and "?" not in t and (REPORT_START.match(t) and len(lines) >= 2 or len(lines) >= 8):
        return False
    if has_photo:
        return True
    if len(t) < 6:
        return False
    # "iltimos", "yordam bering", "добавьте пжл" kabi faqat umumiy so'zlar — savol emas (rasm bilan kelsa birlashtiriladi)
    m = meaningful(t)
    if not m or (len(m) == 1 and "?" not in t):
        return False
    words = re.findall(r"[\w'ʻʼ’]+", t.lower())
    if not words:
        return False
    if len(words) <= 3 and all(w.replace("ʻ", "'").replace("’", "'") in GREETING for w in words):
        return False
    if greeting_only(t):
        return False  # «Assalam aleykum», «Всем доброе утро», «Добрый день» — salom, savol emas
    if KEYBOARD_RX.match(t):
        return False  # AN43 (a): klaviatura qoldig'i («Tu SwiftKey», «Gboard») — savol emas, AI chaqirilmaydi (29028)
    return True


# klaviatura / tizim qoldig'i: 1–3 so'z, faqat klaviatura nomlari va tasodifiy qisqa lotin so'z
KEYBOARD_RX = re.compile(r"(?i)^\W*(?:[a-z]{1,3}\s+){0,2}(swift\s?key|gboard|g\s?board|samsung\s+keyboard|keyboard|клавиатура|"
                         r"yandex\s+keyboard|microsoft\s+swiftkey)(?:\s+[a-z]{1,3})?\W*$")


_GREET_PREFIX = ("assal", "asal", "aleyk", "alayk", "alek", "salom", "salam", "zdrav", "dobr", "utr", "den", "dnya",
                 "vecher", "privet", "vsem", "hammag", "xayrl", "hayrl", "kun", "tong", "yaxshimi", "qalay", "rahmat",
                 "raxmat", "spasib", "kollegi", "kolleg", "dostlar", "do'stlar")


def greeting_only(text):
    """Xabar faqat salomlashuvdan iborat (kirill/lotin, imlo xatolari bilan): «Assalam aleykum», «Ассаламу алейкум»,
    «Всем доброе утро», «Добрый день, коллеги». @murojaat va tinish belgilari hisobga olinmaydi."""
    t = re.sub(r"@\w+", " ", text or "")
    words = [w for w in toks(t) if not w.isdigit()]
    return bool(words) and len(words) <= 6 and all(w.startswith(_GREET_PREFIX) or w in GREETING for w in words)


GREETING_ANY_RX = re.compile(r"(?i)(?<!\w)(?:salom|assal\w*|asal\w*|ассал\w*|асал\w*|салом\w*|здравствуй\w*|добр\w+\s+(?:день|утро|вечер)|привет|hayrli|xayrli)")
_PLACE_WORDS = ("region", "filial", "shahar", "gorod", "viloyat", "oblast", "tuman", "rayon", "sr", "tp", "mr", "svr", "agent")
_POZIVNOY_RX = re.compile(r"(?i)(?<![\w-])[кkдdсsrртtмm][а-яa-z]{0,2}\s?[-№.]?\s?\d{1,3}(?![\w])")


def greet_region(text):
    """Faqat salom + hudud / pozivnoy («Ассалому алайкум. Самарканд к33.», 28825) — savol emas, keyingi xabarning boshi (AN28)."""
    t = re.sub(r"@\w+", " ", text or "")
    if not t.strip() or "?" in t or len(t) > 80:
        return False
    code = _POZIVNOY_RX.search(t)
    words = [w for w in toks(_POZIVNOY_RX.sub(" ", t)) if not w.isdigit()]
    place = [w for w in words if w.startswith(REGION_STEMS)]
    rest = [w for w in words if not (w.startswith(REGION_STEMS) or w.startswith(_LEAD_GREET) or w in GREETING or w.startswith(_PLACE_WORDS))]
    return bool(code or place) and not rest


CLARIFY_WORDS = re.compile(
    r"\b(yuboring|yuboringchi|yuborib|tashlang|tashlab|tashlavoring|skrin\w*|skrinshot\w*|screen\w*|rasm\w*|foto\w*|"
    r"stir\w*|inn|kod\w*|kodini|raqam\w*|nomer\w*|nomini|qaysi|qanaqa|qanday|qachon|qayer\w*|aniqroq|batafsil|"
    r"ko'rsating|korsating|"
    r"пришлите|отправьте|скиньте|скин\w*|скрин\w*|фото\w*|инн|код\w*|номер\w*|какой|какая|какие|когда|где|уточните|"
    r"покажите)\b", re.IGNORECASE)
ANSWER_HINT = re.compile(r"\b(qildim|qilindi|bo'ldi|boldi|tuzatildi|qo'shildi|qoshildi|ochildi|yopildi|o'tkazildi|"
                         r"tayyor|hal qilindi|сделал|сделано|исправил|исправлено|добавил|готово|открыл)\b", re.IGNORECASE)


HANDOFF_WORDS = re.compile(
    r"\b(помогите|поможите|посмотрите|гляньте|глянь|подключитесь|ответьте|к вам|вам|сюда|тут|"
    r"yordam|bering|beringlar|qarang|qarab|qaravoring|ko'ring|koring|javob|bera|olasizmi|aka|opa|brat|help|pls|plz|please)\b",
    re.IGNORECASE)
REWRITE_ASK = re.compile(
    r"(правильно|нормально|подробн\w*|четко|чётко|понятно|точнее)\s+(напиш|опиш)\w*|(напиш|опиш)\w*\s+(правильно|"
    r"нормально|подробн\w*|понятн\w*|точнее)|подробнее|aniq(roq)?\s+yoz\w*|to'g'ri\s+yoz\w*|togri\s+yoz\w*|"
    r"tushunarli\s+yoz\w*|tushuntiring\w*|tushuntirib\s+(bering|yozing)|"
    r"(to.?liq|tuliq|тўлиқ|тулик)(roq)?\s+(yoz|ёз)\w*|полностью\s+напиш\w*|напишите\s+полностью",  # «Toliq yozing» (AN35, 28934)
    re.IGNORECASE)  # «Tushuntiradi» — javob (AN4)


def not_an_answer(text):
    """Xodim xabari bilim bazasi uchun javob emasmi: faqat boshqa xodimni chaqirish ("@operator", "Vali помогите"),
    "savolni to'g'ri yozing" kabi qayta so'rash yoki mazmunsiz qisqa gap ("Tekshiring")."""
    t = (text or "").strip()
    if not t:
        return True
    if REWRITE_ASK.search(t) and len(t) <= 200:
        return True
    # "Готово", "Tekshiring", "Qayta tekwiring, limit qowildi", "Eldar можете помочь" — qayta ishlatib bo'lmaydi
    return is_handoff(t) or len(_handoff_rest(t)) <= 1 or status_reply(t) or handoff_to(t) is not None


# Xodimning holat xabari: ishni O'ZI bajardi va "tekshiring" dedi yoki boshqa xodimni chaqirdi. Bu bilim emas —
# agentga "qayta tekshiring" deyish xato; to'g'ri javob — so'rovni bajaradigan odamni belgilash.
_CHECK = ("prover", "perepro", "posmotr", "glyan", "tekshir", "tekwir", "tekshr", "tekwr", "teksh", "tekw", "korib",
          "korin", "koring", "korvor", "qayta", "snova", "seychas", "sichas",
          "hozir", "xozir", "moment", "minut", "check", "poprob", "urinib", "chiqdimi", "vyshl", "polucil", "poluchil")
_DONE = ("gotov", "sdelal", "sdelan", "ispravil", "ispravlen", "dobavil", "dobavlen", "zakrepil", "otkryl", "otkril",
         "vklyuchil", "qoshild", "qowild", "qoshdim", "qowdim", "yoqild", "yoqdim", "ochild", "ochdim", "tayyor", "boldi",
         "tuzatil", "togrila", "qildim", "qilindi", "okey", "reshen", "reshil", "postavil", "pomenyal", "izmenil")
_HELP = ("mozhet", "mojet", "pomoch", "pomog", "prosh", "pozh", "pojal", "iltimos", "plz", "pls", "kollegi")
_GREET = ("dobr", "utr", "vecher", "zdravst", "assalom", "asalom", "aleykum", "alaykum", "alekum", "salom",
          "privet", "uzur", "izvin", "rahmat", "raxmat", "spasib", "segodn", "bugun")
# o'zi bajaradigan amal (qayta kirish, sinxronlash, bildirishnoma...) — bu haqiqiy ko'rsatma, holat xabari emas
_SELF = ("perezayd", "perezagruz", "vyyd", "vyxod", "zayd", "zaxod", "obnov", "sinxron", "sinhron", "sinxr", "chiqib",
         "kirib", "kiring", "kirvol", "yopib", "yoping", "uvedoml", "bildirish", "oblak", "oblok", "kesh", "udal",
         "ochirib", "ustanov", "ornat", "nastroy", "sozlam", "sbros", "zakroy", "zakrit", "zakryt", "vyklyuch",
         "bosing", "bosib", "bosvor", "nazhm", "najm", "tanlang", "vyber", "otkroy", "oching", "ochib")
_SHORT = {"yana", "eshe", "esho", "eshyo", "raz", "den", "dnya", "aka", "opa", "brat", "uka", "ok", "oke", "okey", "xop"}
_NAMES = {"at": 0.0, "set": set()}


def _staff_first_names():
    """Xodimlar ismlari (Eldar, Гузель, Saidabror...) — "Eldar можете помочь" da ism mazmun emas (10 daqiqa kesh)."""
    import time as _t
    if _t.monotonic() - _NAMES["at"] < 600 and _NAMES["set"]:
        return _NAMES["set"]
    names = set()
    for n in [*Member.objects.values_list("name", flat=True), *TeamContact.objects.values_list("name", flat=True)]:
        names.update(w for w in re.findall(r"[a-z]+", fold(n or "")) if len(w) >= 3)
    _NAMES.update(at=_t.monotonic(), set=names)
    return names


_ENDINGS = ("ning", "ga", "ka", "qa", "ni", "da", "om", "em", "u", "a", "e", "y", "i", "ya", "yu")


def _people_index():
    """[(Member, nom so'zlari, telegram username'lar)] — jamoa kontaktlari o'z jamoasiga (Eldar, Guzel -> Pro-target)."""
    import time as _t
    if _t.monotonic() - _PEOPLE_IDX["at"] < 600 and _PEOPLE_IDX["rows"]:
        return _PEOPLE_IDX["rows"]
    rows = []
    for m in Member.objects.all():
        rows.append((m, {w for w in re.findall(r"[a-z]+", fold(m.name or "")) if len(w) >= 4},
                     {_norm_username(m.telegram)} - {""}))
    for c in TeamContact.objects.select_related("member"):
        if c.member_id:
            rows.append((c.member, {w for w in re.findall(r"[a-z]+", fold(c.name or "")) if len(w) >= 4},
                         {_norm_username(c.telegram)} - {""}))
    _PEOPLE_IDX.update(at=_t.monotonic(), rows=rows)
    return rows


_PEOPLE_IDX = {"at": 0.0, "rows": []}


def _who(word):
    """So'z xodim ismimi ("Саиду" -> Saidabror, "Saidga", "Eldar", "Гузель"): (mos Member'lar, aniq ismmi yoki
    "-ga/-ka" qo'shimchali — o'zi uzatish belgisi)."""
    stems = {word}
    for end in _ENDINGS:
        if word.endswith(end) and len(word) - len(end) >= 4:
            stems.add(word[: -len(end)])
    out, exact = set(), False
    for m, names, _u in _people_index():
        for n in names:
            for st in stems:
                if n == st or (len(st) >= 4 and n.startswith(st)):
                    out.add(m)
                    exact = exact or n == word or (st != word and word.endswith(("ga", "ka", "qa")))
    return out, exact


def handoff_to(text):
    """Xodim savolni boshqa xodimga uzatdi: "К Саиду", "Saidabrorga", "Eldar можете помочь", "@StargroupSaid".
    Qaytaradi: o'sha mas'ul (Member) — aniq bitta bo'lsa; aks holda None. Bu javob emas — savol mas'ulga tegishli."""
    t = (text or "").strip()
    if not t or len(t) > 80:
        return None
    hits, rest = set(), 0
    signal = "@" in t  # "К Саиду", "Saidga", "Eldar можете помочь", @username — "Вы супер" esa maqtov, uzatish emas
    for u in re.findall(r"@(\w+)", t):
        un = _norm_username(u)
        found = {m for m, _n, users in _people_index() if un in users}
        if not found:
            return None  # tanilmagan odam chaqirildi — kimga tegishli ekanini bilmaymiz
        hits |= found
    for w in re.findall(r"[a-z]+", fold(re.sub(r"@\w+", " ", t))):
        if w in ("k", "ko"):
            signal = True
            continue
        if w.startswith(_HELP) or w.startswith(_CHECK):
            signal = True
            continue
        if len(w) < 3 or w in GREETING or w in _SHORT or w.startswith(_GREET):
            continue
        found, exact = _who(w)
        if found:
            hits |= found
            signal = signal or exact
        else:
            rest += 1
    return next(iter(hits)) if len(hits) == 1 and rest == 0 and signal else None


HANDOFF_UZ = ("Bu so'rovni **{n}** bajaradi — so'rov unga yuborildi. Kerak bo'lsa nuqta kodi va nomini yozing; "
              "bajarilgach shu yerda javob beriladi.")
HANDOFF_RU = ("Этот запрос выполняет **{n}** — запрос передан. При необходимости напишите код и название ТТ; "
              "когда будет готово, ответим здесь.")


def status_reply(text):
    """Xodim xabari faqat holatmi: "Проверьте", "Готово, прошу проверить", "Qayta tekwiring, limit qowildi",
    "Можете проверить? На сегодняшний день закрепил", "Eldar можете помочь". "Перезайдите и проверьте",
    "В уведомлениях проверьте" — haqiqiy ko'rsatma (agent o'zi qiladi), holat emas."""
    t = (text or "").strip()
    if not t or len(t) > 140:
        return False
    words = re.findall(r"[a-z]+", fold(re.sub(r"@\w+", " ", t)))
    if any(w.startswith(_SELF) for w in words):
        return False
    names = _staff_first_names()
    signal, rest = False, 0
    for w in words:
        if len(w) < 3 or w in GREETING or w in _SHORT:
            continue
        if w.startswith(_CHECK) or w.startswith(_DONE) or w.startswith(_HELP):
            signal = True
        elif w.startswith(_GREET) or w in names:
            continue
        else:
            rest += 1
    return (signal and rest <= 1) or ("@" in t and rest == 0)


def _handoff_rest(t):
    rest = HANDOFF_WORDS.sub(" ", re.sub(r"@\w+", " ", t))
    return re.findall(r"[^\W\d_][\w'ʻʼ’]*", rest)


def is_handoff(text):
    """Xodim savolni boshqa xodimga yo'naltirdi ("@operator", "Vali помогите") — bu javob emas, savol javob kutadi.
    "Готово", "qildim" kabi bajarildi xabarlari — javob (yo'naltirish emas)."""
    t = (text or "").strip()
    if not t or ANSWER_HINT.search(t):
        return False
    words = _handoff_rest(t)
    if "@" in t and len(words) <= 2:
        return True
    return bool(HANDOFF_WORDS.search(t)) and len(words) <= 1


# xodimning ko'rsatmasi / izohi (AN4): «переподключите», «отвяжите», «нельзя», «должен», «не перепутайте»,
# «…внутри магазина фотографировать», «код у каждого филиала должен быть разный» — «код» / «фото» so'zi bor, lekin
# ma'lumot so'ramaydi; bunday javob o'rganiladi (clarify emas)
INSTRUCT_RX = re.compile(
    r"(?i)(переподключ\w*|отвяж\w*|отвяза\w*|привяж\w*|подключени\w*|нельзя|должн\w*|не\s+перепута\w*|не\s+путай\w*|"
    r"перезайд\w*|перезагруз\w*|обнови\w*|синхрониз\w*|фотографир\w*|у\s+каждого|разн\w+|друг(ой|ая|ое|ие|ого)|"
    r"не\s?подо?ш\w*|отклон\w*|"
    r"mumkin\s+emas|bo.?lishi\s+kerak|kerak\s+emas|qayta\s+(ulang|kiring|ulab)|o.?chirib|sinxron\w*|yangila\w*)")
# ma'lumot so'rovi: «Код тт дайте», «TT kodini bering», «Фото магазина скиньте» — aniqlashtirish bo'lib qoladi
ASK_INFO_RX = re.compile(
    r"(?i)(дайте|скиньте|скинь|пришлите|отправьте|напишите|покажите|уточните|bering|beringchi|yuboring|yuboringchi|"
    r"tashlang|tashlab\s+bering|ko.?rsating|yozing|yozib\s+bering)")


def is_clarifying(text):
    """Xodim javobi aslida aniqlashtiruvchi savolmi ("STIR yuboring", "skrin tashlang?") — bunday matn javob emas.
    «?» siz ko'rsatma / izoh (переподключите, нельзя, должен, не перепутайте…) ma'lumot so'ramasa — javob (AN4)."""
    t = (text or "").strip()
    if not t or len(t) > 260 or ANSWER_HINT.search(t):
        return False
    if "?" not in t and INSTRUCT_RX.search(t) and not ASK_INFO_RX.search(t):
        return False
    return t.endswith("?") or bool(CLARIFY_WORDS.search(t)) or bool(REWRITE_ASK.search(t))


def tokens_text(text):
    """Tahlil uchun: matnning tartiblangan o'zaklari (o'xshash so'rovlarni bitta deb sanash)."""
    return " ".join(sorted(set(tokens(text or ""))))[:200]


# «Avval so'raladigan ma'lumot» so'raydigan narsalar va matnda ular borligini aniqlash (29.11: egasi ism, telefon, hududni
# yozgan bo'lsa ham bot shu ro'yxatni qayta so'ragan — xabar 28616)
_INFO = {
    "phone": (re.compile(r"telefon|телефон", re.I),
              re.compile(r"(?:\+?998[\s\-()]*)?\(?\d{2}\)?[\s\-]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}(?!\d)")),
    "name": (re.compile(r"ism|familiya|f\.?\s?i\.?\s?sh|фио|имя|фамили", re.I),
             re.compile(r"\b[A-ZА-ЯЁЎҚҒҲ][A-Za-zА-Яа-яЁёЎўҚқҒғҲҳʻ'’\-]{2,}\s+[A-ZА-ЯЁЎҚҒҲ][A-Za-zА-Яа-яЁёЎўҚқҒғҲҳʻ'’\-]{2,}")),
    "territory": (re.compile(r"hudud|region|территор|регион|pozivnoy|позывн", re.I),
                  re.compile(r"(?<![\w])(?:k|к|sr|ср|ps|tp|тп|mr|d|jn|nf)[\s.\-№]?\d{1,2}(?!\d)|\b\d\.\d{1,2}\.?\s+[A-Za-zА-Яа-я]{3,}", re.I)),
    "stir": (re.compile(r"stir|инн|jshshir|пинфл|inn\b", re.I), re.compile(r"(?<!\d)(\d{9}|\d{14})(?!\d)")),
    "outlet": (re.compile(r"tt kodi|код тт|uz-|nuqta kodi|код точки", re.I), re.compile(r"(?<![\w])(?:UZ|УЗ)[\s\-]?\d{4,9}", re.I)),
    "order": (re.compile(r"zakaz raqam|номер заказа|zakaz №", re.I), re.compile(r"(?<!\d)\d{5,7}(?:/\d{1,2})?(?!\d)")),
}


def info_given(ask_first, text):
    """So'raladigan ma'lumot matnda bormi: so'ralgan qattiq bandlardan (telefon, ism, hudud, STIR, TT kodi, zakaz raqami)
    kamida 2 tasi (yoki faqat 1 tasi so'ralsa — o'sha) matnda bo'lsa — True: bot qayta so'ramaydi."""
    want = [k for k, (ask_rx, _have) in _INFO.items() if ask_rx.search(ask_first or "")]
    if not want or not (text or "").strip():
        return False
    have = [k for k in want if _INFO[k][1].search(text)]
    return len(have) >= min(2, len(want))


_ASK_HEADING = re.compile(r"^\s*(#{1,6}\s|\*\*[^*]+\*\*:?\s*$|[\U0001F1E6-\U0001F1FF]{2})")


def _ask_heading(line):
    return bool(_ASK_HEADING.match(line or ""))


def ask_missing(ask_first, text):
    """«Avval so'raladigan ma'lumot»dan matnda allaqachon yozilgan bandlarni so'raydigan qatorlar olib tashlanadi (T15):
    agent faqat telefonni yozgan bo'lsa — ism, hudud, lavozim… so'raladi, telefon qayta so'ralmaydi. Bandlar va ularni
    matnda tanish — `_INFO` (telefon, ism, hudud, STIR, TT kodi, zakaz raqami); boshqa qatorlar (lavozim, skrinshot)
    qoladi; bo'sh qolgan til bo'limi sarlavhasi («### 🇺🇿 O'zbekcha») ham chiqadi. -> (qolgan matn, olib tashlangan soni)."""
    from .tasks import strip_greeting
    ask_first = (ask_first or "").strip()
    t = strip_greeting(" ".join((text or "").split()))  # «Assalomu Alaykum» — ism emas
    if not ask_first or not t:
        return ask_first, 0
    out, dropped = [], 0
    for line in ask_first.splitlines():
        kinds = [k for k, (ask_rx, _have) in _INFO.items() if ask_rx.search(line)]
        if kinds and not _ask_heading(line) and all(_INFO[k][1].search(t) for k in kinds):
            dropped += 1
            continue
        out.append(line)
    if not dropped:
        return ask_first, 0
    keep = [line for i, line in enumerate(out)
            if not _ask_heading(line) or not (next((x for x in out[i + 1:] if x.strip()), None) is None
                                              or _ask_heading(next(x for x in out[i + 1:] if x.strip())))]
    if not any(line.strip() and not _ask_heading(line) for line in keep):
        return "", dropped
    return re.sub(r"\n{3,}", "\n\n", "\n".join(keep)).strip(), dropped


def ask_first_text(entry, lang, text="", thanks=True):
    """Bot so'raydigan ma'lumot matni. text berilsa — xabarda allaqachon yozilgan bandlar so'ralmaydi (T15); hammasi
    yozilgan bo'lsa — «». thanks — bir qismi yozilgan bo'lsa «Rahmat! Yana…» sarlavhasi (uzatish xabarida — yo'q)."""
    if not entry or not entry.ask_first.strip():
        return ""
    body, dropped = ask_missing(entry.ask_first, text) if text else (entry.ask_first.strip(), 0)
    if not body:
        return ""
    if dropped and thanks:
        head = "Спасибо! Пришлите, пожалуйста, ещё:" if lang == "ru" else "Rahmat! Yana quyidagilarni yuboring:"
    else:
        head = "Чтобы помочь быстрее, пришлите, пожалуйста:" if lang == "ru" else "Tezroq yordam berishimiz uchun, iltimos, yuboring:"
    return f"{head}\n{body}"


def _norm_username(u):
    return (u or "").strip().lstrip("@").lower()


def identify(tg_id, username="", name=""):
    """Telegram foydalanuvchini topish/yaratish va xodimligini aniqlash (Member yoki jamoa kontakti)."""
    user, _ = TgUser.objects.get_or_create(tg_id=tg_id, defaults={"username": username or "", "name": name or ""})
    changed = False
    if username and user.username != username:
        user.username, changed = username, True
    if name and user.name != name:
        user.name, changed = name, True
    uname = _norm_username(username)
    contact = TeamContact.objects.filter(telegram_id=tg_id).first()
    if not contact and uname:
        contact = next((c for c in TeamContact.objects.exclude(telegram="") if _norm_username(c.telegram) == uname), None)
    member = None
    if not contact and uname:
        member = next((m for m in Member.objects.exclude(telegram="") if _norm_username(m.telegram) == uname), None)
    if contact and contact.telegram_id != tg_id:
        TeamContact.objects.filter(pk=contact.pk).update(telegram_id=tg_id)  # username o'zgarsa ham taniladi
    if (contact.pk if contact else None) != user.contact_id or (member.pk if member else None) != user.member_id:
        user.contact, user.member, changed = contact, member, True
    if user.staff_link not in ("manual", "none") and not (contact or member):
        # aniq belgi — Telegram ID (PRBC / jamoa tuzilmasidan); bo'lmasa — ism va username bo'yicha ehtiyotkor moslik
        from .staffsync import staff_by_tg
        sp = staff_by_tg(tg_id, username)
        if sp and sp.pk != user.staff_person_id:
            user.staff_person, user.staff_link, changed = sp, "prbc", True
        elif not sp and not user.staff_person_id and not user.staff_link:
            sp = match_staff_person(name, username)
            if sp:
                user.staff_person, user.staff_link, changed = sp, "auto", True
    if changed:
        user.save()
    else:
        TgUser.objects.filter(pk=user.pk).update(last_seen=timezone.now())
    return user


def _name_tokens(name):
    # Haydarov = Xaydarov = Хайдаров (h/x yozilishi turlicha)
    return {t.replace("kh", "x").replace("h", "x") for t in re.findall(r"[a-z]+", fold(name or "")) if len(t) >= 3}


def match_staff_person(tg_name, username=""):
    """Telegram ismi (va username: "Haydarov010") ni kontaktlardagi dala xodimiga ehtiyotkorlik bilan bog'lash: kamida
    2 so'z (familiya va ism) mos kelishi va nomzod YAGONA bo'lishi shart. Shubha bo'lsa — bog'lanmaydi (paneldan qo'lda).
    Masalan: ism «Жасур» + username «Haydarov010» -> «Xaydarov Jasur Lazizovich» (SVR)."""
    tn = _name_tokens(tg_name) | _name_tokens(re.sub(r"[\d_]+", " ", username or ""))
    if len(tn) < 2:
        return None
    hits = []
    for sp in StaffPerson.objects.filter(is_vacancy=False).exclude(name="").only("id", "name"):
        common = tn & _name_tokens(sp.name)
        if len(common) >= 2:
            hits.append((len(common), sp))
    if not hits:
        return None
    hits.sort(key=lambda x: -x[0])
    if len(hits) > 1 and hits[0][0] == hits[1][0]:
        return None  # bir xil ismli bir nechta xodim — taxmin qilmaymiz
    return hits[0][1]


def supervisor_of(user):
    """Savol beruvchining supervayzeri: kontaktlardagi rahbarlar zanjiri bo'yicha birinchi SVR (yoki birinchi rahbar)."""
    sp = user.staff_person if user and user.staff_person_id else None
    seen = set()
    cur = sp.manager if sp else None
    first = cur
    while cur and cur.pk not in seen:
        if cur.role == "SVR":
            return cur
        seen.add(cur.pk)
        cur = cur.manager
    return first


def mention_html(tg_user=None, name="", username=""):
    """Telegram belgisi: username bo'lsa @username, bo'lmasa ID orqali (tg://user) — ikkalasi ham bildirishnoma beradi."""
    username = username or (tg_user.username if tg_user else "")
    if username:
        return "@" + html.escape(username)
    if tg_user:
        return f'<a href="tg://user?id={int(tg_user.tg_id)}">{html.escape(name or tg_user.name or "foydalanuvchi")}</a>'
    return html.escape(name)


SUPERVISOR_HINT = re.compile(r"supervayzer|supervizor|супервайзер", re.IGNORECASE)


def needs_supervisor(d):
    """Javob supervayzer harakatini talab qiladimi (mas'ul — Supervayzerlar yoki javob matnida supervayzer).
    Toifa mas'uli belgilangan savolda (masalan, aksiya — operator) supervayzer belgilanmaydi."""
    if getattr(d, "owner", False):
        return False
    if d.entry and d.entry.responsible_id and SUPERVISOR_HINT.search(d.entry.responsible.name or ""):
        return True
    return bool(SUPERVISOR_HINT.search(d.text or ""))


def tag_people(body_html):
    """Javobda ismi aytilgan mas'ullar Telegram'da belgilanadi: «Saidabror» -> «Saidabror (@StargroupSaid)» —
    bildirishnoma boradi. Supervayzerlar jamoasi bu yerda belgilanmaydi (savol beruvchining o'z supervayzeri alohida)."""
    for m in Member.objects.exclude(level="EXT").prefetch_related("contacts"):
        if m.is_team and SUPERVISOR_HINT.search(m.name or ""):
            continue
        tgs = _person(m)["telegram"][:3]
        if not tgs or len(m.name or "") < 3 or any("@" + t.lower() in body_html.lower() for t in tgs):
            continue
        pat = re.compile(r"(?<![\w@])(" + re.escape(html.escape(m.name)) + r")(?!\w)", re.IGNORECASE)
        body_html = pat.sub(lambda x: x.group(1) + " (" + " ".join("@" + html.escape(t) for t in tgs) + ")", body_html, count=1)
    return body_html


def supervisor_line(user, lang):
    """«Supervayzeringiz: @...» — supervayzer ham guruhda yozgan bo'lsa belgilanadi, aks holda faqat ismi."""
    sv = supervisor_of(user)
    if not sv:
        return ""
    tg = TgUser.objects.filter(staff_person=sv).first()
    who = mention_html(tg, sv.name) if tg else html.escape(sv.name)
    return ("👤 Ваш супервайзер: " if lang == "ru" else "👤 Supervayzeringiz: ") + who


# ------------------------------------------------------------------ 1. shablon
_WORDS = re.compile(r"\w+", re.UNICODE)


def _norm_words(text):
    return " ".join(_WORDS.findall(text or ""))


def _trigger_hit(trigger, folded, raw, folded_norm=None):
    """Shart: "re:..." — regex (asl matnda); oddiy ibora — lotinga o'girilgan matnda (tinish belgilariga chidamli);
    "a && b" — ikkalasi ham bo'lishi kerak."""
    trigger = (trigger or "").strip()
    if not trigger:
        return False
    if trigger.startswith("re:"):
        try:
            return bool(re.search(trigger[3:], raw, re.IGNORECASE | re.MULTILINE))
        except re.error:
            return False
    def hit(part):
        p = TYPO_RE.sub(lambda m: TYPOS[m.group(1).lower()], fold(part)).strip()
        return p in folded or (folded_norm is not None and _norm_words(p) in folded_norm)
    return all(hit(part) for part in trigger.split("&&") if part.strip())


# skrinshotdan olingan qiymat boshidagi OCR axlati va ekran yorlig'i: «| © Торговая точка Optovik Qorasuv» → «Optovik Qorasuv»
# (28673 / 28674, PM 30.11 14:15)
FIELD_JUNK = re.compile(r"^(?:[|©®•·*#>~=_]{1,3}\s*)*(?:(?:новая\s+)?торговая\s+точка|savdo\s+nuqtasi)?\s*[:\-–—]?\s*", re.I)


def clean_field(v):
    v = " ".join((v or "").split())
    cleaned = FIELD_JUNK.sub("", v).strip(" |©®•·")
    return cleaned if len(cleaned) >= 2 else v


def extract_fields(entry, raw):
    out = {}
    for pattern in entry.extract or []:
        try:
            m = re.search(pattern, raw, re.IGNORECASE | re.MULTILINE)
        except re.error:
            continue
        if m:
            out.update({k: clean_field(v) for k, v in m.groupdict().items() if v and v.strip() and k not in out})
    return out


def match_template(raw, entries):
    folded = TYPO_RE.sub(lambda m: TYPOS[m.group(1).lower()], fold(raw))
    folded_norm = _norm_words(folded)
    best, best_hits = None, 0
    for e in entries:
        hits = sum(1 for t in e.triggers or [] if _trigger_hit(t, folded, raw, folded_norm))
        if hits > best_hits:
            best, best_hits = e, hits
    if not best:
        return None, {}, 0
    return best, extract_fields(best, raw), min(100, 85 + 5 * best_hits)


# ------------------------------------------------------------------ 2. o'xshash savol
# agentlar yozishida tez-tez uchraydigan imlo shakllari -> bitta o'zak (fold va stem'dan keyin)
TYPOS = {"kilent": "klient", "kliyent": "klient", "klent": "klient", "kilient": "klient", "kliet": "klient",
         "kilyent": "klient", "magazn": "magazin", "magazen": "magazin", "zakas": "zakaz", "zakazl": "zakaz",
         "prbs": "prbc", "protagret": "protarget", "protaget": "protarget", "protargit": "protarget",
         "marshurt": "marshrut", "marshirut": "marshrut", "aksya": "aksiya", "aktsiya": "aksiya", "skitka": "skidka",
         "xal": "hal", "korinma": "korin", "korinmay": "korin", "chiqma": "chiq", "chiqmay": "chiq",
         # o/u almashishi va sinonimlar: tochka = nuqta, qushish = qoshish
         "qush": "qosh", "kushish": "qoshish", "koshish": "qoshish", "tochka": "nuqta", "tochk": "nuqta",
         "ttochka": "nuqta", "torgoviy": "nuqta", "torgovaya": "nuqta"}
TYPO_RE = re.compile(r"\b(" + "|".join(sorted(map(re.escape, TYPOS), key=len, reverse=True)) + r")", re.IGNORECASE)


def toks(text):
    """So'z o'zaklari + imlo shakllarini birlashtirish (kilent -> klient)."""
    return [TYPOS.get(t, t) for t in tokens(TYPO_RE.sub(lambda m: TYPOS[m.group(1).lower()], fold(text or "")))]


def _damerau1(a, b):
    """Bitta harf qo'shilgan/tushgan/almashgan yoki ikki qo'shni harf o'rni almashgan (kilent~klient)."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diff = [i for i in range(la) if a[i] != b[i]]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    if la > lb:
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


def _tok_eq(a, b):
    """Bir xil o'zak: to'liq teng, biri ikkinchisining boshlanishi (≥4 harf) yoki umumiy boshlanish ≥5 harf
    (o'zbekcha qo'shimchalar: tiklayman / tiklash, parolim / parol)."""
    if a == b:
        return True
    if min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)):
        return True
    if min(len(a), len(b)) >= 5 and _damerau1(a, b):
        return True
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n >= 5


MAX_TOKENS = 60  # uzun rasm matni (OCR) solishtirishni sekinlashtirmasin


def _dice(a, b):
    if not a or not b:
        return 0
    bset = set(b)
    common = 0
    for x in a:
        if x in bset:
            common += 1
        elif any(y[:1] == x[:1] and _tok_eq(x, y) for y in b):  # imlo farqi — faqat bosh harfi bir xil so'zlar orasida
            common += 1
    return round(100 * 2 * common / (len(a) + len(b)))


def similarity(a_text, b_text):
    """0..100: so'z o'zaklari bo'yicha Dice o'xshashligi (prefiks, imlo xatosi va qo'shimchalarga chidamli)."""
    return _dice(list(dict.fromkeys(toks(a_text))), list(dict.fromkeys(toks(b_text))))


_INDEX = {"key": None, "tok": {}}


def _entry_tokens(entries):
    """Har bir yozuvning savol ko'rinishlari tokenlari — yozuvlar o'zgarmaguncha keshda (har savolda qayta hisoblanmaydi)."""
    key = tuple(sorted((e.pk, e.updated_at.timestamp() if e.updated_at else 0) for e in entries))
    if _INDEX["key"] != key:
        _INDEX["tok"] = {e.pk: [list(dict.fromkeys(toks(q))) for q in [e.title, *(e.questions or [])]] for e in entries}
        _INDEX["key"] = key
    return _INDEX["tok"]


# Savol yadrosi (FAQ qidiruvi): muammo haqida hech narsa demaydigan, lekin har savolda boshqacha bo'lgan so'zlar —
# shahar/viloyat/tuman nomi va iltimos so'zlari. «Ассаламу аликум Нукус Sr1 Подключения чикмаяпди» -> «подключения
# чикмаяпди» (0j: shu shovqin tufayli to'g'ri yozuvga 50% o'xshash chiqardi, chegara 72%).
REGION_STEMS = ("toshkent", "tashkent", "samarq", "samark", "buxor", "buxar", "bukhar", "navo", "navoi", "navoiy", "nukus",
                "xorazm", "xorezm", "khorezm", "urganch", "urgench", "fargon", "fergan", "andij", "namangan", "qarshi",
                "karshi", "termiz", "termez", "jizza", "dzhizak", "gulist", "sirdar", "qashqa", "kashka", "surxon",
                "surkhan", "qoraqalp", "karakalp", "chilanzar", "chilonzor", "yunusobod", "yunusabad", "sergeli",
                "olmaliq", "almalyk", "chirchiq", "chirchik", "angren", "qoqon", "kokand", "margilon", "margilan",
                "shahrisabz", "nurafshon", "zarafshon", "beruniy", "denov", "yakkasaroy", "yakkasaray", "mirzo")
POLITE_TEXT = ("korib kurib ko'rib ber bering beringlar berila berilar beringiz iltimos iltimas pojaluysta pozhaluysta "
               "pojalusta пожалуйста помогите pomogite посмотрите posmotrite проверьте proverte tezroq srochno срочно "
               "pls plz aka opa brat uka")
_POLITE: set = set()
_LEAD_GREET = _GREET_PREFIX + ("alik", "alaik", "aleik", "aloyk")  # «Ассаламу аликум», «алаикум»


def query_core(text):
    """Savolning muammo haqidagi so'zlari: boshidagi salom, @murojaat, havola, lokatsiya, UZ-kod, mijoz nomi (BOSH
    HARFLAR), hudud/pozivnoy (Sr4, K3), raqamlar, shahar nomi va iltimos so'zlarisiz (tokenlar)."""
    from .dedupe import _VARIABLE
    from .tasks import strip_greeting
    if not _POLITE:
        _POLITE.update(toks(POLITE_TEXT))
    t = strip_greeting(text or "")
    for p in _VARIABLE:
        t = re.sub(p, " ", t)
    words = toks(t)
    i = 0
    while i < len(words) and (words[i].startswith(_LEAD_GREET) or words[i] in GREETING):
        i += 1  # boshidagi salom (regex tanimagan imlo: «Ассаламу аликум») — faqat boshida, matn ichidagi «kun» qoladi
    return [w for w in dict.fromkeys(words[i:]) if w not in _POLITE and not w.startswith(REGION_STEMS)][:MAX_TOKENS]


@timed("faq")
def match_faq(raw, entries):
    """Eng o'xshash yozuv. Teng ballda — savolga so'zma-so'z mos ko'rinish, keyin umumiy so'zlari ko'pi ustun.
    Ball — to'liq matn va savol yadrosi (query_core: salom, hudud, iltimos so'zlarisiz) o'xshashligining kattasi."""
    raw_t = list(dict.fromkeys(toks(raw)))[:MAX_TOKENS]
    core = query_core(raw)
    core = core if 2 <= len(core) < len(raw_t) else None  # yadro kamida 2 so'z va matndan qisqa bo'lsagina
    target, raw_set = " ".join(raw_t), set(raw_t)
    index = _entry_tokens(entries)
    best, key = None, (0, 0, 0)
    for e in entries:
        for qt in index.get(e.pk) or []:
            s = _dice(raw_t, qt)
            if core is not None:
                s = max(s, _dice(core, qt))
            if not s:
                continue
            k = (s, int(" ".join(qt) == target), len(set(qt) & raw_set))
            if k > key:
                best, key = e, k
    return best, key[0]


# ------------------------------------------------------------------ 3. mavjud qoidalar
@timed("rule")
def rule_answer(raw, lang):
    # faqat agentlarga oid mas'uliyatlar: ofis ichki IT jarayonlari (printer, server) agent savoliga mas'ul bo'lmaydi (0i C)
    res = run_search(raw[:500], 3, lang, audience="agent")
    people = res.get("people") or []
    conf = people[0]["confidence"] if people else 0
    task = None
    if res.get("tasks"):
        task = Task.objects.filter(id=res["tasks"][0]["id"]).select_related("owner", "process__zone").first()
    resp = []
    ids = [p["member"] for p in people[:2]]
    for m in Member.objects.filter(id__in=ids).prefetch_related("contacts"):
        resp.append(_person(m))
    resp.sort(key=lambda r: ids.index(r["id"]) if r.get("id") in ids else 9)
    return task, conf, resp


def team_telegrams(m):
    """Jamoa a'zolarining Telegram'lari: jamoa kontaktlari (Ulug'bek...) va jamoaga qo'shilgan yakka xodimlar
    (Kamoliddin, Timur — «Jamoa a'zosi»)."""
    tgs = [c.telegram.lstrip("@") for c in m.contacts.all() if c.telegram]
    if m.pk:
        tgs += [x.telegram.lstrip("@") for x in Member.objects.filter(member_of=m).exclude(telegram="").order_by("order", "id")]
    return list(dict.fromkeys(tgs))


def _person(m):
    """Mas'ul: jamoa bo'lsa — jamoa nomi va a'zolarining Telegram'lari (ish bo'linmaydi, kim bo'sh bo'lsa oladi).
    Tashqi jamoa a'zosi (Pro-target: Guzel, Eldar) — javobda shaxsiy ismi emas, jamoa nomi (0m c)."""
    tgs = team_telegrams(m) if m.is_team else []
    if m.telegram:
        tgs.insert(0, m.telegram.lstrip("@"))
    name = m.team.name if isinstance(m, ContactOwner) and m.level == "EXT" and m.team is not None else m.name
    return {"id": m.id, "name": name, "role": m.role, "level": m.level, "telegram": tgs[:6], "is_team": m.is_team,
            "contact": getattr(m, "contact_id", None)}


def team_names(text):
    """Bot javobida tashqi jamoa a'zosining shaxsiy ismi («решает **Guzel Taipova**») -> jamoa nomi («Pro-target»).
    Agentga tashqi jamoaning kim ekanligi emas, qaysi jamoa hal qilishi kerak; @username o'zgarmaydi (0m c).
    Faqat AI javobida chaqiriladi — kesh shart emas."""
    if not text:
        return text
    for c in TeamContact.objects.select_related("member").filter(member__level="EXT").exclude(name=""):
        words = c.name.split()
        for n in [c.name.strip()] + ([words[0]] if len(words) > 1 and len(words[0]) >= 4 else []):
            text = re.sub(r"(?<![\w@])" + re.escape(n) + r"(?!\w)", c.member.name, text, flags=re.I)
    return text


# Marshrutga qo'shish: agent o'zi PRBC'da, bo'lmasa supervayzer 1C orqali. AI buni ko'rsatmaga qaramay «supervayzer PRBC
# orqali qo'shadi» deb yozardi (28.11 va 30.11, xabar 28643) — shuning uchun qator kod bilan to'g'rilanadi.
_ROUTE_SUP = re.compile(r"супервайзер|супервизор|supervayzer|supervizor|supervisor", re.I)
_ROUTE_PRBC = re.compile(r"PRBC|ПРБС", re.I)
_ROUTE_1C = re.compile(r"(?<!\w)1\s?[CС](?!\w)", re.I)
_ROUTE_ADD = re.compile(r"добав|привяж|привяз|прикреп|назнач|постав|внес|qo.?sh|biriktir", re.I)
_ROUTE_OBJ = re.compile(r"маршрут|визит|план|точк|клиент|(?<!\w)(её|ее|ТТ)(?!\w)|marshrut|vizit|tashrif|reja|nuqta|do.?kon|klient", re.I)
ROUTE_RU = ("Если точки нет в маршруте — добавьте её сами в PRBC: отметьте точку, выберите день → «Добавить в мой "
            "маршрут». Если не получается — супервайзер добавит её через 1С.")
ROUTE_UZ = ("Nuqta marshrutda bo'lmasa — uni o'zingiz PRBC'da qo'shing: nuqtani belgilang, kunni tanlang → «Добавить в мой "
            "маршрут». Bo'lmasa — supervayzeringiz 1C orqali qo'shadi.")


def route_rule(text, lang):
    """«Supervayzer … PRBC orqali (marshrutga) qo'shadi» qatori -> to'g'ri qoida. 1C aytilgan yoki boshqa mavzudagi
    qatorlarga tegilmaydi; qoida bir marta yoziladi."""
    out, used = [], False
    for line in (text or "").split("\n"):
        if (_ROUTE_SUP.search(line) and _ROUTE_PRBC.search(line) and not _ROUTE_1C.search(line)
                and _ROUTE_ADD.search(line) and _ROUTE_OBJ.search(line)):
            if used:
                continue
            used = True
            out.append(re.match(r"\s*(?:\d+[.)]|[-•*])?\s*", line).group(0) + (ROUTE_RU if lang == "ru" else ROUTE_UZ))
        else:
            out.append(line)
    return "\n".join(out)


# ------------------------------------------------------------------ 4. AI
AI_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "confidence": {"type": "number"},
        "needs_human": {"type": "boolean"},
        "reason": {"type": "string"},
    },
    "required": ["answer", "confidence", "needs_human", "reason"],
    "additionalProperties": False,
}

AI_SYSTEM = """Sen {company} kompaniyasining Telegram support guruhidagi yordamchisisan. Savollar asosan agentlar,
supervayzerlar va operatorlardan: 1C, PRBC, ProTarget mobil ilovasi, klient (savdo nuqtasi) qo'shish, marshrut,
dostup. Faqat quyida berilgan TASDIQLANGAN JAVOBLAR va QOIDALARga tayan. Bilmagan narsangni o'ylab topma.

Qoidalar:
- Javob qisqa, aniq, xushmuomala; 2-6 qator; kerak bo'lsa raqamlangan qadamlar.
- Savol tilida javob ber (o'zbekcha savolga o'zbek lotin, ruscha savolga rus).
- Rasm matni (OCR) xato o'qilgan bo'lishi mumkin — faqat aniq ko'ringan kod/holatlarga tayan.
- Savol o'zbek lotin/kirill, yangi alifbo (ş, ç, ō) yoki ruscha bo'lishi mumkin; imlo xatolarini tushun.
- Eng yaqin tasdiqlangan javob savolga mos kelsa — o'shani asos qilib, savolga moslab tushunarli javob yoz. Uning muhim
  bandlarini (muddat, nima tekshiriladi, nima yuborish kerak, natija qayerda ko'rinadi) TASHLAB KETMA — qisqartirma.
- Ma'lumot yetarli bo'lmasa yoki shaxsiy/moliyaviy qaror kerak bo'lsa: needs_human=true, confidence past.
- Kim hal qilishini aytsang — faqat MAS'ULLAR ro'yxatidagi odam/jamoa nomini ayt. Ro'yxatda yo'q rol yoki bo'limni
  ("operator", "menejer", "buxgalteriya" va h.k.) O'YLAB TOPMA; bilmasang — mas'ulni aytma, needs_human=true.
- SAVOL BERUVCHI rolini hisobga ol: agentga — "supervayzeringizga murojaat qiling" kabi; supervayzer yoki rahbarning
  o'ziga "supervayzeringizga yozing" dema — u bajaradigan amalni ayt.
- Agentga HECH QACHON faqat "qayta tekshiring / проверьте / tekshirib ko'ring" deb javob berma: bu xodim ishni o'zi
  bajarib bo'lgach aytadigan gap. So'rov xodim amalini talab qilsa (aksiya/skidka yoqish, marshrut, perechisleniye,
  limit, dostup) — kim bajarishini (MAS'ULLAR ro'yxatidan) ayt va kerakli ma'lumotni (nuqta kodi, nomi) so'ra.
- NUQTANI MARSHRUTGA QO'SHISH: agent o'zi PRBC'da qo'shadi (nuqtani belgilab, kunni tanlab → «Добавить в мой
  маршрут»). O'zi qo'sha olmasa — supervayzer uni 1C orqali agent marshrutiga qo'shadi. «Supervayzer PRBC orqali
  qo'shadi» DEMA.
- EKRANDAGI QIZIL XATO XABARI berilgan bo'lsa — bu eng muhim belgi: javobni aynan shu xabar sababiga qarab ber
  (ekrandagi boshqa so'zlar — menyu, to'lov turlari, tugmalar — sabab emas).
- Sen hech qanday ishni BAJARMAYSAN va tasdiqlamaysan: «tasdiqlandi», «nazoratga olindi», «o'zgartirildi», «qo'shildi», «qabul
  qilindi», «подтверждено», «изменения внесены», «передано» deb YOZMA (tasdiqlangan javobda aynan shunday bo'lmasa). Xabar savol emas,
  e'lon bo'lsa (kadr almashuvi, «довожу до сведения», «ishdan ketdi») — needs_human=true.
- confidence: 0..1 — javob aynan shu savolga to'g'ri ekaniga ishonching."""


_AI_DOWN = {"at": 0.0, "down": False}


def ai_down():
    """AI provayderlari hozir ishlamayaptimi (limit tugagan / balans yo'q): oxirgi 15 daqiqadagi support so'rovlarining
    so'nggi 8 tasi hammasi xato. Ikkinchi darajali AI chaqiruvlari (suhbat ajratish) shunda o'tkazib yuboriladi —
    jonli xabar har safar 5 ta modelni sinab kutmasin. 60 s kesh."""
    import time as _t
    now = _t.time()
    if now - _AI_DOWN["at"] < 60:
        return _AI_DOWN["down"]
    since = timezone.now() - timezone.timedelta(minutes=15)
    last = list(AIUsage.objects.filter(task=AITaskConfig.SUPPORT, at__gte=since).order_by("-id")
                .values_list("ok", flat=True)[:8])
    _AI_DOWN.update(at=now, down=len(last) >= 8 and not any(last))
    return _AI_DOWN["down"]


def ai_quota_left(settings):
    since = timezone.now() - timezone.timedelta(days=1)
    # faqat MUVAFFAQIYATLI so'rovlar: muvaffaqiyatsiz urinishlar (429, balans) limitni yemasin — 30.11: 24 soatda 539 urinish,
    # shundan ~110 muvaffaqiyatli edi; limit 250 qo'yilganda AI butunlay to'xtab qolgan (PM darhol qaytardi)
    used = AIUsage.objects.filter(task=AITaskConfig.SUPPORT, at__gte=since, ok=True).count()
    return max(0, settings.ai_daily_limit - used)


_PEOPLE = {"at": 0.0, "text": ""}


def people_text():
    """Mas'ullar ro'yxati (zona): ism, lavozim, bo'lim, qaysi savollar — AI rolni to'g'ri aytishi uchun (10 daqiqa kesh)."""
    import time as _t
    if _t.monotonic() - _PEOPLE["at"] < 600 and _PEOPLE["text"]:
        return _PEOPLE["text"]
    rows = []
    for m in Member.objects.select_related("department").exclude(level="EXT").order_by("name")[:40]:
        bits = [m.role, m.department.name if m.department_id else "", f"savollar: {m.trigger}" if m.trigger else ""]
        rows.append(f"- {m.name}{' (jamoa)' if m.is_team else ''}: " + "; ".join(b for b in bits if b))
    _PEOPLE.update(at=_t.monotonic(), text="\n".join(rows))
    return _PEOPLE["text"]


AI_LIVE_SECONDS = 25  # bitta ai_answer zanjiri (soya / tekshiruv rejimi); jonli savolda runner tashqi muddati qisqaroq (live_ai_seconds)
AI_QUESTION_SECONDS = 30  # bitta savolga barcha AI chaqiruvlari jami (runner, jonli bo'lmagan rejim; AN10)


def live_ai_seconds():
    """AN10 (2), PM 03.12 18:50: jonli savolda butun AI zanjiri jami (standart 8 s; ZONA_AI_LIVE_TOTAL). Ichma-ich muddatlarda
    qisqasi amal qiladi — ai_answer ning 25 s i va zaxira modellar shu ichida; vaqt tugasa AI natijasi kutilmaydi (mas'ulga)."""
    from zona import conf as zconf
    return float(zconf.get("AI_LIVE_TOTAL"))
_SKILL = {"text": None}


def bot_skill():
    """Botning o'zgarmas bilim paketi (support/data/bot_skill.md): kim nima qiladi, tez javoblar, uslub."""
    if _SKILL["text"] is None:
        from pathlib import Path
        try:
            _SKILL["text"] = (Path(__file__).resolve().parent / "data" / "bot_skill.md").read_text(encoding="utf-8").strip()
        except OSError:
            _SKILL["text"] = ""
    return _SKILL["text"]


def ai_system(company):
    """AI system prompt — faqat o'zgarmas qism (har savolda bir xil — provayder keshi ishlaydi)."""
    out = AI_SYSTEM.format(company=company)
    skill = bot_skill()
    if skill:
        out += "\n\n" + skill
    people = people_text()
    if people:
        out += "\n\nMAS'ULLAR (faqat shulardan ayt):\n" + people
    return out


_NO_AI = __import__("threading").local()


class no_ai:
    """AI'siz qaror (sinov va baholash): to'liq yo'l — shablon, FAQ, qoida — lekin AI chaqirilmaydi; AI limiti tugagan
    jonli botdagi holat aynan shunday. `fast=True` dan farqi: FAQ/qoida pastroq ishonch bilan ham topiladi."""

    def __enter__(self):
        _NO_AI.on = True
        return self

    def __exit__(self, *exc):
        _NO_AI.on = False
        return False


@timed("ai")
def ai_answer(raw, lang, context_entries, rule_task, settings, ocr="", image_entries=(), asker="", history="", alert=""):
    """AI javobi o'zimizning ma'lumotlarga tayanadi: bilim bazasidagi eng yaqin javoblar, rasmdan tanilgan ekranlar,
    xodimlarning o'xshash savollarga bergan haqiqiy javoblari (misol sifatida) va qoida."""
    from zona import conf
    from zona.ai import service as ai
    from zona.ai.providers import AIError

    if getattr(_NO_AI, "on", False) or not settings.ai_enabled or ai_quota_left(settings) <= 0:
        return None
    ctx, seen = [], set()
    for e in [*image_entries, *context_entries][:6]:
        if e.pk in seen:
            continue
        seen.add(e.pk)
        ans = e.answer_ru if lang == "ru" and e.answer_ru else e.answer
        tag = " (RASMDAN TANILGAN EKRAN)" if e in image_entries else ""
        ctx.append(f"- SAVOL{tag}: {e.title}\n  JAVOB: {ans[:800]}")
    if rule_task is not None and rule_task.rule:
        ctx.append(f"- QOIDA ({rule_task.title}): {rule_task.rule[:600]}")
    examples = staff_examples(raw)
    # O'ZGARMAS qism — system (AI_SYSTEM + bot_skill + MAS'ULLAR, sana/vaqtsiz, barqaror tartib): provayder keshlaydi
    # (Anthropic cache_control, Gemini implicit). O'ZGARUVCHAN qism — user xabarida (0k, 2026-11-29)
    system = ai_system(conf.get("COMPANY_NAME"))
    tongue = "faqat RUS tilida" if lang == "ru" else "faqat O'ZBEK (lotin) tilida"
    message = "TASDIQLANGAN JAVOBLAR VA QOIDALAR (shu savolga eng yaqinlari):\n" + ("\n".join(ctx) or "(hozircha yo'q)")
    owner = owner_line(raw, ocr)
    if owner:
        message += "\n\n" + owner
    if asker:
        message += f"\n\nSAVOL BERUVCHI: {asker}"
    if operators_now():
        message += ("\n\nGURUH: 1C OPERATORLARI (ofis), savdo agenti emas. Bu guruhda Pro-target (Guzel, Eldar) MAS'UL EMAS — unga yo'naltirma; "
                    "ProTarget ilovasidagi agent qadamlarini yozma. Bilmasang — needs_human=true.")
    if examples:
        message += ("\n\nXODIMLARIMIZNING O'XSHASH SAVOLLARGA BERGAN HAQIQIY JAVOBLARI (uslub va mazmun uchun namuna; "
                    "kompaniya amaliyotini shulardan o'rgan):\n" + "\n".join(f"- SAVOL: {q}\n  XODIM JAVOBI: {a}" for q, a in examples))
    message += f"\n\nJAVOB TILI: {tongue} (savol shu tilda)."
    if history:
        # bitta mavzu bo'yicha butun suhbat: odam bir nechta xabarda yozgan (matn, rasm, lokatsiya, aniqlashtirish)
        message += ("\n\nSUHBAT (shu odam bilan shu mavzu bo'yicha, eskidan yangiga). Butun suhbatni tushunib, "
                    "OXIRGI xabarga javob ber; oldin aytilganni takrorlama:\n" + history[-3000:])
    message += f"\n\nSAVOL:\n{raw[:2000]}"
    if alert:
        message += f"\n\nEKRANDAGI QIZIL XATO XABARI (eng muhim — javob shu sababga):\n{alert[:500]}"
    if ocr:
        message += f"\n\nRASMDAGI MATN (OCR, xato o'qilgan bo'lishi mumkin):\n{ocr[:1500]}"
    from zona import conf as zconf
    from zona.ai.providers import deadline
    t_run = time.monotonic()
    try:
        # guruhdagi odam kutyapti: AI (zaxira modellar bilan birga) ko'pi bilan AI_LIVE_SECONDS — keyin odamga uzatiladi;
        # bitta modelga ko'pi bilan AI_LIVE_PER_CALL (AN10: bitta osilgan model butun muddatni yegan, qolgan 10 tasi sinalmagan)
        with deadline(AI_LIVE_SECONDS, per_call=zconf.get("AI_LIVE_PER_CALL")):
            data, meta = ai.run(AITaskConfig.SUPPORT, None, raw[:200], system, message, AI_SCHEMA)
    except AIError:
        return None
    finally:
        _sw_add("ai_run", (time.monotonic() - t_run) * 1000)  # AN59: muddat faqat shu qismga; d_ai − ai_run — tayyorlov
    conf_pct = round(100 * max(0.0, min(1.0, float(data.get("confidence") or 0))))
    out = {"text": route_rule(team_names(str(data.get("answer") or "").strip()), lang), "confidence": conf_pct,
           "needs_human": bool(data.get("needs_human")), "reason": str(data.get("reason") or "")[:300], "meta": meta}
    claim = claims_done(out["text"], "\n".join((raw, ocr or "", alert or "", history or "")), [*image_entries, *context_entries][:6])
    if claim:  # M12: javob yuborilmaydi — mas'ulga
        out.update(needs_human=True, claim=True, reason=f"bajarilmagan ishni tasdiqladi: «{claim}». {out['reason']}"[:300])
    return out


# M12 (28831): AI e'longa «O'zgarishlar tasdiqlandi va nazoratga olindi» deb javob bergan. Bot hech qachon bajarilmagan ishni tasdiqlamaydi:
# o'zbekcha o'tgan zamon majhul (…ildi / …indi / …andi) va «…dim / …dik» — har qanday fe'l; ruscha — qisqa sifatdosh va «мы …ли».
# Matn apostrofsiz ko'riladi
_RU_EN = (r"включ|повыш|увелич|уменьш|удал|очищ|устран|реш|запущ|перезапущ|восстановл|перенес|назнач|оформл|провер|рассмотр|установл|загруж|сохран|отправл|"
          r"направл|перенаправл|внес|измен|исправл|добавл|обновл|выполн|подтвержд|подключ|отключ|поставл|прикрепл|закрепл|возвращ|оповещ|уведомл|пополн|расшир|сброш|"
          r"отмен|учт|предоставл|настро|одобр|провед|смен|замен|размещ|продл")
_RU_FULL = (r"заблокирован|разблокирован|активирован|деактивирован|зарегистрирован|зафиксирован|создан|закрыт|открыт|выдан|синхронизирован|передан|принят|снят|"
            r"убран|сформирован|привязан|отвязан|согласован|сделан|отозван|перерегистрирован")
_RU_PAST = (r"приняли|внесли|изменили|исправили|добавили|удалили|включили|подключили|отключили|отправили|передали|направили|обновили|привязали|отвязали|сбросили|"
            r"открыли|закрыли|разблокировали|устранили|решили|создали|назначили|перенесли|одобрили")
CLAIM_RX = re.compile(
    r"(?i)(?<!\w)(?:nazoratga\s+(?:olindi|oldi[mk])|(?:ishga|ijroga|hisobga)\s+olindi|назоратга\s+олинди|hal\s+boldi|ҳал\s+бўлди|хал\s+булди|tayyor\s+boldi|"
    r"\w{2,}(?:ildi|indi|andi|undi|uldi)(?:lar)?|(?!xodim|taqdim|qadim|odim|tushun)\w{2,}(?:dim|dik)|\w{2,}(?:илди|инди|анди|унди|улди)(?:лар)?|"
    r"\w{2,}(?:ib|ip)\s+(?:berdi|qoydi|qoyilgan|berilgan)(?:lar)?|\w{2,}(?:иб|ип)\s+(?:берди|[кқ][уўо]йди|[кқ][уўо]йилган|берилган)(?:лар)?|hammasi\s+tayyor|хаммаси\s+тайёр|ҳаммаси\s+тайёр|"
    r"(?:dostup|ruxsat|доступ|рухсат)\w*\s+(?:ochiq|bor|очик|очиқ|бор)|готово|"
    r"(?:доступ|права|лимит|логин|пароль)\w*\s+(?:уже\s+|вам\s+)?(?:дан|поднят|выдан|открыт|продлён|продлен)[оаы]?|(?:лимит|срок)\w*\s+(?:уже\s+)?(?:поднят|продлен|продлён)[оаы]?|"
    r"(?:вопрос|проблема|ошибка)\w*\s+(?:уже\s+)?(?:решил|исправил|устранил)[аои]?с[ья]|(?:я|уже)\s+(?:уже\s+|вам\s+)?\w{3,}(?:ил|ал|ел|ял)[аи]?|"
    r"взят[оаы]?\s+(?:на|под|в)\s+(?:контрол\w*|работу)|мы\s+(?:уже\s+|вам\s+)?\w{3,}(?:или|али|ели|яли|ыли)|" + _RU_PAST +
    r"|(?:" + _RU_EN + r")(?:ен|ён)[оаы]?|(?:" + _RU_FULL + r")[оаы]?)(?!\w)")
# holat tavsifi — bot ishi emas (shu bo'lak ichida): «привязана к другому агенту», «отправлена на модерацию», «boshqa agentga biriktirildi»
_CLAIM_STATE = re.compile(r"(?i)(?<!\w)(?:к|за|в|на|у)\s+друг\w+|другим|другого|но\s+не\s+работа|модерац|moderats|модератс|(?<!\w)(?:boshqa|бошқа|бошка)(?!\w)")
# taxmin, sabab, shart, kelasi zamon, inkor — da'vo emas: «возможно, координаты внесены неверно», «если точка добавлена», «будут обновлены»
_CLAIM_IF = re.compile(r"(?i)(?<!\w)(?:если|когда|после|пока|чтобы|как\s+только|долж\w+|будет|будут|быть|agar|qachon|keyin|bolsa|агар|қачон|кейин|ранее|раньше|"
                       r"qaysi|кто|какой|какая|где|ли|возможно|вероятно|скорее|обычно|может|могли?|значит|означа\w+|потому\s+что|так\s+как|chunki|чунки|"
                       r"ehtimol|balki|odatda|одатда|автоматически|avtomatik)(?!\w)|(?<!\w)(?:провер|убед|смотр)\w*,?\s+что(?!\w)|(?:gach|ganda|гач|ганда)(?!\w)|"
                       r"(?<!\w)не\s+(?:\w+\s+){0,2}$|(?<!\w)вы\s+(?:уже\s+|сами\s+)?$")
# «…di deb chiqsa», «подтверждена ли», «подтверждена или отклонена» (natija turlari — 28137)
_CLAIM_SAID = re.compile(r"(?i)\s+(?:deb|degan|deya|desa|bolsa|деб|деган|деса|yoki|или|ёки)(?!\w)|\s*(?:\?|ли(?!\w))")
_DONE_END = re.compile(r"(?i)(?:ildi|indi|ndi|di[mk]|ilgan|ingan|ngan|илди|инди|нди|ди[мк]|илган|инган|л[аио]?|лен[оаы]?|ен[оаы]?|ён|ан[оаы]?|[яыу]т[оаы]?|готов[оаы]?)$")


def _flat(text):
    return re.sub(r"['`´‘’ʻʼ*_]", "", text or "").lower()


def claims_done(text, said="", entries=()):
    """AI javobi bajarilmagan ishni bajarilgan deydimi -> o'sha so'z yoki "". Mumkin: tasdiqlangan yozuv (javob shundan tuzilgan) yoki
    savol / skrinshot / suhbatning o'zi shu ishni bajarilgan deyapti («добавила на таргет» → «точка добавлена»); qo'shtirnoqdagi ekran matni."""
    t = re.sub(r"«[^»\n]{0,120}»|\"[^\"\n]{0,120}\"|“[^”\n]{0,120}”", " ", text or "")
    t = _flat(t)
    hits = []
    for m in CLAIM_RX.finditer(t):
        head, tail = re.split(r"[.!?;\n]", t[:m.start()])[-1], re.split(r"[.!?;\n]", t[m.end():])[0]
        listed = not re.search(r"[^\W\d_]", head) and re.match(r"\s*(?:[—–-]|,?\s*но\s+не)", tail)  # «Закрыта — точку уберут», «Привязан, но не работает»
        part = re.split(r"[,:—–]", head)[-1] + m.group(0) + re.split(r"[,:—–]", tail)[0]
        if not (listed or _CLAIM_IF.search(head) or _CLAIM_STATE.search(part) or _CLAIM_SAID.match(t[m.end():])):
            hits.append(m)
    if not hits:
        return ""
    words = _answer_words(text)
    near = [x for x in entries if len(words) >= SOURCE_MIN_WORDS and answer_overlap(words, x) >= SOURCE_KEEP]  # javob shu yozuvlardan
    known = _flat(said) + "".join(f"\n{_flat(x.answer)}\n{_flat(x.answer_ru)}" for x in near)
    done = {w for w in re.findall(r"\w+", known) if _DONE_END.search(w)}
    for m in hits:
        word = m.group(0).split()[-1] if not m.group(0).startswith(("nazorat", "назорат", "взят")) else m.group(0).split()[0]
        if not any(w.startswith(word[:5]) for w in done):
            return m.group(0)
    return ""


# ------------------------------------------------------------------ yig'ish
def decide(raw, lang="uz", allow_unapproved=False, image=None, text=None, ocr="", images=None, fast=False,
           asker="", history="", alert="", leader=False, live=False):
    """Savol -> Decision (_decide) + toifa mas'uli: masalan, barcha aksiya savollari — operatorga (category_owners).

    alert — skrinshotdagi QIZIL xato yozuvi (ocr.red_text): ekrandagi boshqa so'zlardan ustun.
    leader — savol beruvchi o'zi supervayzer/rahbar: unga "supervayzeringizga yozing" degan javob berilmaydi
    (AI uning o'zi bajaradigan amalni aytadi; bo'lmasa — xodimga uzatiladi)."""
    d = _decide(raw, lang, allow_unapproved, image, text, ocr, images, fast, asker, history, alert)
    if d is None:
        return live_prbc(None, raw, text, ocr, lang) if live else None
    if leader and not d.needs_human and needs_supervisor(d):
        if fast:
            return None  # AI kerak — sekin yo'lda
        d = _for_leader(d, raw, lang, text, ocr, asker, history, alert)
    if not d.needs_human and status_reply(d.text):
        # "Проверьте", "qayta tekshiring" — agentga javob emas: so'rovni bajaradigan mas'ulga uzatiladi (belgilanadi)
        d.needs_human, d.note = True, ("javob faqat holat xabari — mas'ulga uzatildi. " + d.note)[:300]
    apply_owner(d, text if text is not None else raw, ocr)
    if operators_now():
        _no_ext(d, text if text is not None else raw, ocr)
    return live_prbc(d, raw, text, ocr, lang) if live else d


EXT_NAME_RX = re.compile(r"(?i)pro[-\s]?target|про[-\s]?таргет|протаргет|guzel|гузел|eldar|эльдар|элдар")


def _no_ext(d, text, ocr=""):
    """Operatorlar guruhi: tashqi jamoa (Pro-target) mas'ul bo'lmaydi; AI / qoida javobi unga yo'naltirsa — odamga (ichki mas'ul)."""
    from .systems import detect
    if d.stage in ("ai", "rule") and d.entry is None and EXT_NAME_RX.search(d.text or ""):
        d.needs_human, d.note = True, ("operatorlar guruhi: Pro-target'ga yo'naltirgan javob berilmadi. " + d.note)[:300]
    inner = [r for r in d.responsible if r.get("level") != "EXT"]
    ext_entry = d.entry is not None and d.entry.responsible_id and d.entry.responsible.level == "EXT"
    if len(inner) == len(d.responsible) and not ext_entry:
        return d
    if not inner:
        m = category_owner(detect(text or "", ocr or "")["category"] or "other")
        inner = [_person(m)] if m is not None else []
    d.responsible, d.owner = inner, bool(inner)
    return d


# PRBC ariza holati kartasi faqat mijoz/nuqta/ariza holati savoliga javob. Savol matni boshqa ish haqida bo'lsa
# (lokatsiya, aksiya, zakaz, to'lov, qoldiq, login...) — karta berilmaydi, savol odatdagi yo'ldan ketadi.
# Faqat savol MATNI tekshiriladi: TT kartasi skrinshotida «Активный визит» doim bor.
OTHER_INTENTS = ("visit", "promo", "payment", "delivery", "order", "stock", "product", "login", "report", "network")
CHANGE_RX = re.compile(r"измен|поменя|исправ|o.zgartir|ozgartir|almashtir|to.g.rla|togirla|удал|o.chir|ochir", re.I)


def other_intent(text):
    """Savol matni PRBC ariza holatidan boshqa mavzudami -> mavzu nomi ('' — holat savoli yoki aniqlanmadi)."""
    from . import systems
    t = text or ""
    if not t.strip():
        return ""
    for key, rx in systems.CAT_RX:
        if key in OTHER_INTENTS and rx.search(t):
            return key
    if CHANGE_RX.search(t) and not systems.prbc_outlet(t):
        return "change"  # «nomini/manzilini o'zgartiring» — ma'lumotni o'zgartirish so'rovi, holat savoli emas
    return ""


# «Mijozni qo'shdim, vizitda chiqmayapti»: so'ralayotgani — qo'shilgan nuqtaning holati (vizit xatosi emas)
ADDED_RX = re.compile(r"(добав|созда|подключ|qo.?sh|кўш|куш|қўш|қуш|kush|ula[dn])\w*[\s\S]{0,60}?"
                      r"(не (выход|появ|отобр|видн|показ)|нет в |(chiq|чик|чиқ|ko.?rin|kurin|кўрин|курин)\w*(ma|ма))", re.I)


# Jonli kartada 1C tomonidagi kamchilik («Нет кода в СоответствиеТиповТРТ_Протаргет», «(сторона 1С)», «(1C tomoni)») —
# ish Pro-target'niki emas (Guzel: «вопрос не к нам», 28697); ijrochi — Settings.category_owners["onec_side"], standart —
# «price» toifasi egasi (Saidabror)
# AN49 (PM 04.12): faqat bot kartasidagi 1C izohi — qavs ichidagi belgi «(1C tomoni)» / «(сторона 1С)» (prbc.outlets) va 1C ichki
# matni. Standart javobning shartli jumlasi («…1C tomonini Saidabror tekshiradi», «сторону 1С проверит Saidabror») — emas (29347)
ONEC_SIDE_RX = re.compile(r"СоответствиеТипов|Нет\s+кода\s+в\s+Соответствие|\(\s*(?:сторона\s+1[СC]|1[CС]\s+tomoni)\s*\)", re.I)
# AN49: agent matnida 1C tomoni dalili — zakaz raqami va 1C holati («Заказ №393942 в 1С отменен»)
ORDER_NO_RX = re.compile(r"(?i)(?:заказ|zakaz|buyurtma|order)\w*\s*(?:№|#|no\.?)?\s*:?\s*№?\s*\d{4,}|№\s*\d{5,}")
ONEC_STATE_RX = re.compile(r"(?i)(?<!\w)1\s?[СC](?!\w)|отмен|bekor|qaytar|возврат")
EXT_STANDARD_CATS = ("delivery", "order")  # toifa egasi «1C tomoni» uchun ichki xodim, standart mas'uli esa Pro-target bo'lishi mumkin


def onec_evidence(text, ocr=""):
    """AN49: agent matni / skrini 1C tomonidagi muammoni ko'rsatadimi (zakaz raqami + 1C holati)."""
    blob = (text or "") + " " + (ocr or "")
    return bool(ORDER_NO_RX.search(blob) and ONEC_STATE_RX.search(blob))
PT_DUTY_RX = re.compile(r"(?i)(Проверит|Посмотрит|Подскажет)\s+\**(?:pro[-\s]?target|про[-\s]?таргет)\**"
                        r"|\**(?:pro[-\s]?target|про[-\s]?таргет)\**(\s+(?:jamoasi\s+)?)(tushuntiradi|tekshiradi|ko.?radi|проверит|посмотрит)")


def onec_side_owner(settings=None):
    s = settings or Settings.load()
    return owner_of((s.category_owners or {}).get("onec_side")) or category_owner("price", s)


def _onec_side(dd, text, lang):
    """1C tomoni kamchiligi: mas'ul — 1C tomoni egasi, matndagi «Проверит Pro-target» uning nomiga; agent «chiqmadi» desa —
    odamga (vazifa shu egaga)."""
    m = onec_side_owner()
    if m is None or dd is None:
        return dd
    name = m.name or ""
    dd.text = PT_DUTY_RX.sub(lambda x: (f"{x.group(1)} **{name}**" if x.group(1) else f"**{name}**{x.group(2)}{x.group(3)}"),
                             dd.text or "")
    dd.responsible, dd.owner = [_person(m)], True
    from . import levels
    if levels.PROBLEM_RX.search(text or ""):
        dd.needs_human = True  # «В программе эта точка не появилась?» — ish 1C tomonida, mas'ulga vazifa
    dd.note = ("1C tomoni (ProTarget jadvali / turi) — mas'ul: " + name + ". " + (dd.note or ""))[:300]
    return dd


@timed("prbc")
def live_prbc(d, raw, text, ocr, lang):
    """Savolda/skrinshotda mijozning STIR, JShShIR yoki 1C kodi bo'lsa — arizaning PRBC'dagi haqiqiy holati (prbc.outlets).

    Bazadagi standart javob (shablon, ekran, o'xshash savol) bo'lsa — holat kartasi uning ustiga qo'shiladi; javob
    topilmagan yoki faqat AI/qoida bo'lsa — javob shu karta (aniq ma'lumot taxmindan ustun). PRBC o'chiq, javob bermadi
    yoki ariza topilmadi — avvalgi qaror o'zgarmaydi."""
    import logging
    from prbc.outlets import request_ids
    screen = request_ids(ocr or "")  # PRBC ariza ekrani skrinshoti (#3862 · Создана в 1С) — matn nima bo'lsa ham karta (AN7)
    asked = "" if screen else other_intent(text if text is not None else raw)
    if asked == "visit" and ADDED_RX.search((text if text is not None else raw) or ""):
        asked = ""
    if asked:
        # «Можете этому клиенту изменить локацию?» + TT kartasi skrinshoti: savol lokatsiya haqida, ariza holati emas —
        # PRBC kartasi javob o'rnini egallamaydi (28.11: UZ-00034372 ga faqat «Статус в PRBC» berilgan edi)
        if d is not None:
            d.note = (f"PRBC holat kartasi berilmadi — savol mavzusi: {asked}. " + d.note)[:300]
        return d
    try:
        from prbc import outlets
        card, ids = outlets.status_for(text or "", lang, ocr=ocr or "") if text or ocr else outlets.status_for(raw, lang)
    except Exception:  # noqa: BLE001 — jonli holat qo'shimcha: xatosi javobni to'xtatmasin
        logging.getLogger("support").exception("PRBC jonli holat")
        return d
    if not card:
        return d
    if _promo_question(d, text if text is not None else raw):
        return _promo_card(d, card, ids, text if text is not None else raw, lang)
    note = "PRBC jonli holat: " + ", ".join(ids)
    onec = bool(ONEC_SIDE_RX.search(card))
    if d is not None and not d.needs_human and d.text and d.stage in ("template", "image", "faq") and not d.parts:
        d.text, d.live = f"{card}\n\n{d.text}", card
        d.note = (note + ". " + d.note)[:300]
        return _onec_side(d, text if text is not None else raw, lang) if onec else d
    resp = list(d.responsible) if d is not None else []
    out = Decision("prbc", None, 100, card, False, resp, live=card, note=note)
    return _onec_side(out, text if text is not None else raw, lang) if onec else out


def _promo_question(d, text):
    """Savol aksiya / skidka haqida (savol matni yoki tanilgan yozuv sarlavhasi bo'yicha; skrinshot matni hisobga olinmaydi)."""
    from . import systems
    title = d.entry.title if d is not None and d.entry is not None else ""
    return systems.detect(text or "", "", title)["category"] == "promo"


def _promo_card(d, card, ids, text, lang):
    """AN31 (28860, 👎): aksiya savolida PRBC kartasi (UZ, STIR, savdo vakili, ariza, marshrut, ProTarget) agentga emas — faqat vazifa
    matniga (Decision.task_card). Agentga qisqa: nuqta nomi + kodi, «Saidabror tekshiradi», aksiya nomi yozilmagan bo'lsa — so'raladi."""
    from . import promo
    ru = lang == "ru"
    name = next((ln.strip()[1:].strip().strip("«»").strip() for ln in card.splitlines() if ln.strip().startswith("🏪")), "")
    code = next((i for i in ids if str(i).upper().startswith("UZ-")), "") or (ids[0] if ids else "")
    owner = category_owner("promo")
    resp = [_person(owner)] if owner is not None else (list(d.responsible) if d is not None else [])
    who = getattr(owner, "name", "") or (resp[0].get("name", "") if resp else "")
    lines = [" · ".join(x for x in ((f"🏪 «{name}»" if name else ""), str(code)) if x) or "🏪"]
    lines.append((f"Проверит {who}." if ru else f"{who} tekshiradi.") if who else ("Проверит специалист." if ru else "Mutaxassis tekshiradi."))
    t = fold(text or "")
    if not (promo.PERCENT_RX.search(t) or promo.KIND_RX.search(t) or promo.QUOTED_RX.search(text or "")):
        lines.append("Напишите, какая акция / скидка не выходит (название или %, например «Strong 13%»)." if ru else
                     "Qaysi aksiya / skidka chiqmayapti — nomi yoki foizini yozing (masalan, «Strong 13%»).")
    short = "\n".join(lines)
    return Decision("promo", d.entry if d is not None else None, 100, short, True, resp, owner=bool(resp), live=short, task_card=card,
                    note=("aksiya: PRBC kartasi vazifaga (agentga qisqa). PRBC jonli holat: " + ", ".join(map(str, ids)))[:300])


LEADER_ROLES = ("SVR", "RSM", "ASM", "ROP")


def is_leader(user):
    """Savol beruvchi supervayzer yoki undan yuqori rahbarmi (kontaktlardagi dala xodimi roli bo'yicha)."""
    sp = user.staff_person if user is not None and user.staff_person_id else None
    return bool(sp and sp.role in LEADER_ROLES)


def _for_leader(d, raw, lang, text, ocr, asker, history, alert=""):
    """Supervayzerga supervayzerni ko'rsatuvchi javob o'rniga: AI shu yozuv asosida uning o'zi nima qilishini aytadi.
    AI ham supervayzerga yo'naltirsa yoki ishonmasa — odam javob beradi (savol ochiq qolmaydi, eslatmalar bor)."""
    settings = Settings.load()
    ctx = [d.entry] if d.entry is not None else []
    who = (asker or "supervayzer") + " — U O'ZI SUPERVAYZER/RAHBAR: uni supervayzerga yo'naltirma"
    ai = ai_answer(text if text is not None and substantive(text) else raw, lang, ctx, None, settings, ocr=ocr,
                   asker=who, history=history, alert=alert)
    if (ai and ai["text"] and not ai["needs_human"] and ai["confidence"] >= settings.ai_min_confidence
            and not SUPERVISOR_HINT.search(ai["text"])):
        return Decision("ai", d.entry, ai["confidence"], ai["text"], False, d.responsible,
                        note=("savol beruvchi supervayzer. " + ai["reason"])[:300])
    resp = [r for r in d.responsible if not SUPERVISOR_HINT.search(r.get("name") or "")]
    return Decision("", d.entry, d.confidence, d.text, True, resp,
                    note="savol beruvchi supervayzer — supervayzerga yo'naltiruvchi javob berilmadi, xodimga uzatildi")


class _NoContacts:
    @staticmethod
    def all():
        return []


class ContactOwner:
    """Jamoa a'zosi (TeamContact: Guzel, Eldar...) mas'ul sifatida — Member o'rnida ishlatiladi (ism, Telegram, lavozim)."""

    is_team = False
    contacts = _NoContacts()

    def __init__(self, c):
        self.contact, self.contact_id, self.id, self.pk = c, c.pk, None, None
        self.name = c.name
        self.role = c.role or (c.member.role if c.member_id else "")
        self.level = c.member.level if c.member_id else ""
        self.telegram = c.telegram or ""
        self.team = c.member if c.member_id else None

    def __eq__(self, other):
        return isinstance(other, ContactOwner) and other.contact_id == self.contact_id

    def __hash__(self):
        return hash(("contact", self.contact_id))


# ------------------------------------------------------------------ guruh profili (O1): agentlar / operatorlar
_PROFILE = threading.local()


class group_profile:
    """with group_profile(q.group): — shu oqimda toifa mas'uli, yozuvlar va EXT qoidasi guruh profili bo'yicha."""

    def __init__(self, group):
        self.p = getattr(group, "profile", "") or "agents"

    def __enter__(self):
        self.old = getattr(_PROFILE, "p", "")
        _PROFILE.p = self.p
        return self

    def __exit__(self, *a):
        _PROFILE.p = self.old


def operators_now(group=None):
    return (getattr(group, "profile", "") if group is not None else getattr(_PROFILE, "p", "")) == "operators"


def visible(e):
    """Yozuv shu guruh profilida ishlatiladimi (Entry.audience: '' — hamma)."""
    return e is None or not e.audience or e.audience == ("operators" if operators_now() else "agents")


def _operator_owner(category, s):
    """Operatorlar guruhi: avval operator_owners, keyin umumiy toifa mas'uli; tashqi jamoa (EXT) — hech qachon (birinchi liniya)."""
    if not category:
        return None
    own = s.operator_owners or {}
    m = owner_of(own.get(category)) or (owner_of((s.category_owners or {}).get(category)) if category != "onec_error" else None)
    if m is None or getattr(m, "level", "") == "EXT":
        m = owner_of(own.get("other"))
    return m if m is not None and getattr(m, "level", "") != "EXT" else _first_line()


def owner_of(value):
    """Settings.category_owners qiymati: 12 (xodim) yoki "c:34" (jamoa a'zosi) -> Member / ContactOwner / None."""
    from zona.models import TeamContact
    if isinstance(value, str) and value.startswith("c:") and value[2:].isdigit():
        c = TeamContact.objects.select_related("member").filter(pk=int(value[2:])).first()
        return ContactOwner(c) if c else None
    if value and str(value).isdigit():
        return Member.objects.filter(pk=int(value)).prefetch_related("contacts").first()
    return None


def category_owner(category, settings=None, group=None):
    """Toifa uchun belgilangan mas'ul (Settings.category_owners: {"promo": 12 yoki "c:34"}) yoki None. Operatorlar guruhida (group yoki
    joriy profil) — operator_owners, EXT hech qachon (O1)."""
    s = settings or Settings.load()
    if operators_now(group):
        return _operator_owner(category, s)
    raw = (s.category_owners or {}).get(category or "")
    if category == "onec_error" and not raw:
        return _first_line()  # 1C dastur xatosi: egasi tanlanmaguncha — IT support (AN20); operator (Saidabror) emas
    return owner_of(raw)


def _first_line():
    """Birinchi liniya: umumiy IT support akkauntining operatori (Xusniddin) yoki None."""
    from zona.models import TeamContact
    c = TeamContact.objects.filter(operator__isnull=False).select_related("operator").order_by("id").first()
    return c.operator if c is not None else None


def category_backup(category, settings=None, group=None):
    """Toifaning zaxira mas'uli (Settings.category_backups) — asosiy bilan bir xil bo'lsa None."""
    s = settings or Settings.load()
    if operators_now(group):
        b = owner_of((s.operator_backups or {}).get(category or ""))
        o = _operator_owner(category, s)
        return None if b is None or getattr(b, "level", "") == "EXT" or (o is not None and o == b) else b
    raw = (s.category_backups or {}).get(category or "")
    if not raw or raw == (s.category_owners or {}).get(category or ""):
        return None
    return owner_of(raw)


def owner_tags(resp, lang="uz", limit=3):
    """Javobda belgilanadigan mas'ul(lar): «@asosiy» yoki «@asosiy · zaxira: @zaxira»."""
    if not resp or not resp[0].get("telegram"):
        return ""
    out = " ".join("@" + t for t in resp[0]["telegram"][:limit])
    b = resp[0].get("backup") or {}
    extra = [t for t in (b.get("telegram") or [])[:limit] if t not in resp[0]["telegram"]]
    if extra:
        out += (" · запасной: " if lang == "ru" else " · zaxira: ") + " ".join("@" + t for t in extra)
    return out


def owner_line(text, ocr=""):
    """AI uchun: savol toifasining mas'uli bo'lsa — faqat u; agent zaxiradagi odamlarga yo'naltirilmaydi
    (mas'ul hal qila olmasa, o'zi keyingi navbatdagiga uzatadi)."""
    from .systems import detect
    cat = detect(text or "", ocr or "")["category"]
    m = category_owner(cat)
    if m is None:
        return ""
    tg = f" (@{m.telegram.lstrip('@')})" if m.telegram else ""
    b = category_backup(cat)
    if b is not None:
        tg += f" yoki zaxira — {b.name}" + (f" (@{b.telegram.lstrip('@')})" if b.telegram else "")
    return (f"BU SAVOLNING MAS'ULI — FAQAT {m.name}{tg}. Savol beruvchini boshqa odam yoki jamoaga (dasturchi, "
            f"supervayzer, Pro-target, zaxiradagi mas'ullar) YO'NALTIRMA va \"ular tekshiradi\" kabi bosqichlarni yozma: "
            f"{m.name} o'zi hal qiladi, hal qila olmasa — kerakli odamga o'zi uzatadi.")


def named_staff(text):
    """Javob matnida nomi aytilgan YAGONA ichki xodim («… — Saidabror ko'rib chiqadi») yoki None (hech kim / bir nechta)."""
    words = set(toks(text or ""))
    if not words:
        return None
    hits = {}
    for m in Member.objects.filter(is_team=False).exclude(level="EXT").exclude(name=""):
        first = (toks(m.name) or [""])[0]
        if len(first) >= 4 and first in words:
            hits[m.pk] = m
    return next(iter(hits.values())) if len(hits) == 1 else None


# tashqi jamoa — faqat JAMOA ma'nosida (PM 16:45): «команда / команду Pro-target», «Pro-target jamoasi», «Pro-target ko'radi /
# tekshiradi / проверит», «Pro-target'ga yozing». Ilova nomi («ProTarget ilovasida», «в ProTarget») — jamoa emas
_PT = r"(?:pro[-\s]?target|про[-\s]?таргет|протаргет)"
EXT_TEAM_RX = re.compile(
    rf"(?i)(команд\w*\s+{_PT}|{_PT}\W{{0,3}}(jamoa\w*|команд\w*|xodim\w*|сотрудник\w*|модератор\w*|moderator\w*)|"
    rf"{_PT}\W{{0,3}}(ko.?rad|ko.?rib|tekshir|провер|посмотр|реша|решит|займ|bajar|hal\s*qil)|"
    rf"{_PT}\W{{0,2}}(ga|га|у|ке)?\s+(yoz|напиш|обрат|murojaat))")
ACT_AFTER = r"\W{0,3}(?:\w+\W+){0,2}?(tekshir|bajar|ko.?rib\s*chiq|hal\s*qil|ochib|qo.?sh|провер|посмотр|реш|сдела|выполн|займ)"


def text_owner(text):
    """AN2 (c): AI / standart matnidagi ichki xodim — faqat ish uniki deb aytilgan bo'lsa («Saidabror tekshiradi»,
    «Xusniddin проверит»). Matnda tashqi jamoa (Pro-target yoki uning a'zolari) ham bo'lsa — None: «через Saidabror или
    команду Pro-target» — ish Pro-target'niki bo'lib qoladi, Saidabror'ga vazifa ochilmaydi."""
    t = text or ""
    if not t or EXT_TEAM_RX.search(t):
        return None
    from zona.models import Member, TeamContact
    ext = [m.name for m in Member.objects.filter(level="EXT")] + list(
        TeamContact.objects.filter(member__level="EXT").values_list("name", flat=True))
    for name in ext:
        first = (toks(name) or [""])[0]
        if len(first) >= 4 and first in set(toks(t)):
            return None
    m = named_staff(t)
    if m is None:
        return None
    from .translit import lat2cyr
    name0 = (m.name or "").split()[0] if m.name else ""
    # ism lotin yoki kirill yozilgan bo'lishi mumkin («Напишите … (Хусниддин)»)
    first = f"(?:{re.escape(name0)}|{re.escape(lat2cyr(name0))})" if name0 else ""
    act_before = r"(tekshir|bajar|hal\s*qil|провер|посмотр|реша|решит|займ|выполн)\w*\W{1,4}\**"
    # «Напишите IT-специалисту (Хусниддин) ФИО…» (28657, yangi agent) — yozish kerak bo'lgan odam ham ish egasi (PM 16:45)
    write_to = r"(напиш|yoz(ing|ib)|ёзинг)\w*\W+(?:[\w-]+\W+){0,3}?\(?"  # «обратитесь к X» — yo'q (AI taxmini, 28471)
    if not first or not (re.search(rf"(?i)\b{first}\w*{ACT_AFTER}", t) or re.search(rf"(?i){act_before}{first}", t)
                         or re.search(rf"(?i){write_to}{first}", t)):
        return None  # ism «X tekshiradi», «решает X» yoki «напишите … X» shaklida bo'lishi kerak
    return m


def inner_owner(d):
    """Toifa egasi tashqi jamoa (Pro-target) bo'lganda ichki mas'ul: yozuv mas'uli (EXT emas) yoki javob matnida aytilgan
    ichki xodim. KOORDINATSIYA 0q: «client» toifasi -> Pro-target, lekin PRBC «Данные контрагента не получены» yozuvi
    Xusniddinniki — toifa egasi yozuv mas'ulidan ustun bo'lmasin (vazifa ochilmay qolardi)."""
    e = d.entry
    if e is not None and e.responsible_id and e.responsible.level != "EXT":
        return e.responsible
    return text_owner(d.text)


def apply_owner(d, text, ocr=""):
    """Toifa mas'uli belgilangan bo'lsa — javobdagi mas'ul, @belgilash va vazifa ijrochisi faqat u (supervayzer/dasturchi emas).
    Toifa mas'uli tashqi jamoa bo'lsa-yu, yozuv yoki javob ichki xodimniki bo'lsa — o'sha xodim (inner_owner)."""
    s = Settings.load()
    if not s.category_owners:
        return d
    from .systems import detect
    cat = detect(text or "", ocr or "", d.entry.title if d.entry is not None else "")["category"]
    m = category_owner(cat, s)
    e = d.entry
    if (m is not None and getattr(m, "level", "") != "EXT" and cat in EXT_STANDARD_CATS and e is not None and e.responsible_id
            and e.responsible.level == "EXT" and not onec_evidence(text, ocr)):
        # AN49 (29347 → TASK-3565 Said, ishni Eldar qilgan): mos kelgan standartning mas'uli Pro-target, agentda 1C tomoni dalili
        # yo'q — toifa egasi (1C tomoni, ichki xodim) ustun emas: mas'ul Pro-target, vazifa yo'q (bot javobi; «hal bo'lmadi» — avvalgidek)
        d.responsible, d.owner = [_person(e.responsible)], True
        d.note = (f"standart mas'uli {e.responsible.name} (1C tomoni dalili yo'q). " + (d.note or ""))[:300]
        return d
    if m is not None and getattr(m, "level", "") == "EXT":
        inner = inner_owner(d)
        if inner is not None:
            d.responsible, d.owner = [_person(inner)], True
            return d
    if m is not None:
        main = _person(m)
        b = category_backup(cat, s)
        if b is not None:
            main["backup"] = _person(b)  # aralash ishlar (aksiya): zaxira mas'ul ham belgilanadi
        d.responsible, d.owner = [main], True
    return d


SPLASH_QUERY = "программа не грузит"
TOPIC_SURE = 90


ROUTE_ERR_RX = re.compile(r"(?i)delivery\s+routes?\s+(?:were\s+)?(?:only\s+)?(?:found|not\s+found)|warehouse\s+mapping|"
                          r"не\s+найдены\s+активные\s+маршруты\s+доставки")


def _route_error_entry(screen, templates):
    """AN60 (1): ekranda yetkazish marshruti xatosi (ruscha yoki inglizcha) — triggerida «маршруты доставки» bo'lgan tasdiqlangan shablon."""
    if not ROUTE_ERR_RX.search(screen or ""):
        return None
    for e in templates:
        if any("маршрут" in (t or "").lower() and "доставк" in (t or "").lower() for t in (e.triggers or [])):
            return e
    return None


def _admin_error_decision(templates, raw, lang, own):
    """AN62 (b): ProTarget «Ошибка 95: обратитесь к вашему администратору … Локация ТТ не имеет покрытия ни одного склада» — 30186 ga 174
    «Buyurtma yuborishda texnik xato» berilgan (mos emas). Triggerida «покрытия … склада» yoki «ошибка 95» bo'lgan shablon bo'lsa — u;
    yo'q bo'lsa — yetkazish toifasi egasiga (Saidabror, 1C ombor xaritasi) uzatiladi, bot o'zi javob o'ylab topmaydi."""
    for e in templates:
        trig = " ".join(e.triggers or []).lower()
        if ("покрыти" in trig and "склад" in trig) or "ошибка 95" in trig:
            fields = extract_fields(e, raw)
            return Decision("template", e, 95, render_answer(e, fields, lang), False, own(e), fields, e.status != Entry.APPROVED,
                            note="ProTarget «Ошибка NN: обратитесь к администратору» (ekran matni)")
    m = category_owner("delivery")
    resp = [_person(m)] if m is not None and getattr(m, "level", "") != "EXT" else []
    d = Decision("", None, 0, "", True, resp, note="ProTarget «Ошибка NN: обратитесь к администратору» — ombor qamrovi (1C); standart yo'q")
    d.owner = bool(resp)
    return d


def _prbc_load_decision(templates, raw, lang, own):
    """AN63 (30146 → 300 «Server ishlamayapti», TASK-3816 egasiga) / AN74 (1): PRBC mini-ilova yuklanmadi («Не удалось загрузить PRBC»,
    «net::ERR_…») — kirish / PRBC ishi (Xusniddin). Triggerida «не удалось загрузить prbc» yoki «err_connection» bo'lgan standart bo'lsa —
    u (mas'ul tasdiqlagach bazaga qo'shiladi); yo'q bo'lsa — kirish toifasi egasiga uzatiladi, server yozuvi berilmaydi."""
    for e in templates:
        trig = " ".join(e.triggers or []).lower()
        if "не удалось загрузить prbc" in trig or "err_connection" in trig:
            fields = extract_fields(e, raw)
            return Decision("template", e, 95, render_answer(e, fields, lang), False, own(e), fields, e.status != Entry.APPROVED,
                            note="PRBC yuklanmadi (ekran matni)")
    m = category_owner("login")
    resp = [_person(m)] if m is not None and getattr(m, "level", "") != "EXT" else []
    d = Decision("", None, 0, "", True, resp, note="PRBC mini-ilova yuklanmadi (net::ERR) — kirish toifasi egasiga; standart yo'q")
    d.owner = bool(resp)
    return d


def _image_only_topic(e, text, ocr):
    """AN68 (c): yozuv aksiya / to'lov mavzusida, savol matni ham, ekran matni (OCR) ham bu mavzuni aytmaydi — rasm o'xshashligi yetarli emas."""
    from . import systems
    head = " ".join([e.title or "", *(e.triggers or [])])
    blob = f"{text or ''} {ocr or ''}"
    return any(rx.search(head) and not rx.search(blob) for k, rx in systems.CAT_RX if k in ("promo", "payment"))


# AN60 (2): 30098 «Доброе утро. Не могу пробить заказ» + «Delivery routes … warehouse mapping» ekrani → 393 «Заказ остался в Корзине»
# (faq, ishonch 100). Yozuv sarlavhasidagi aniq holat belgisi savol matnida ham, ekranda ham bo'lmasa — u yozuv tanlanmaydi
SIGN_REQUIRED = [(re.compile(r"(?i)корзин"), re.compile(r"(?i)корзин|korzin|savat|синхрон|sinxron|синхр|cart\b"))]


def missing_sign(e, text, ocr):
    if e is None:
        return False
    blob = f"{text or ''} {ocr or ''}"
    return any(t.search(e.title or "") and not need.search(blob) for t, need in SIGN_REQUIRED)


def off_topic(text, e):
    """Savol aksiya/skidka yoki to'lov haqida, yozuvda esa bu mavzu umuman yo'q — o'xshashlik umumiy so'zlardan."""
    from . import systems
    blob = " ".join([e.title or "", *(e.triggers or []), *(e.questions or []), e.answer or "", e.answer_ru or ""])
    return any(rx.search(text or "") and not rx.search(blob) for k, rx in systems.CAT_RX if k in ("promo", "payment"))


def _decide(raw, lang="uz", allow_unapproved=False, image=None, text=None, ocr="", images=None, fast=False,  # noqa: C901
            asker="", history="", alert=""):
    """Savol -> Decision. allow_unapproved: soya rejimida ko'rib chiqilayotgan shablonlar ham.

    image: (yozuv, ishonch) yoki images: [(yozuv, ishonch, rasm_tartibi), ...] — rasm turi o'rgatilgan namunadan tanilgan.
    text/ocr: savol matni va rasm matni alohida. Xodim aniq savol yozgan bo'lsa (substantive) — javob MATN bo'yicha tanlanadi
    (rasm bilan ham, rasmsiz ham bir xil javob), rasm va OCR qo'shimcha kontekst bo'ladi. Matn bo'sh/umumiy bo'lsa
    ("ko'rib bering") — rasm hal qiladi; albomda turli ekranlar bo'lsa — har biriga javob.
    fast=True — AI'gacha bo'lgan bosqichlarda topilmasa None qaytaradi (OCR'siz tez urinish uchun)."""
    settings = Settings.load()
    if text is None:
        text = raw
    if not (ocr or "").strip() and not images and not image and greeting_only(text):
        # faqat salom — bilim bazasidan javob tanlanmaydi (salom savol ko'rinishiga o'xshab qolmasin)
        return Decision("", None, 0, "", True, [], note="faqat salomlashuv — savol emas")
    ocr = fix_homoglyphs(ocr)  # saqlangan eski OCR'da ham: "отправлена Ha модерацию"
    strong_text = substantive(text)
    imgs = list(images or ([(image[0], image[1], 0)] if image and image[0] is not None else []))
    statuses = [Entry.APPROVED, Entry.REVIEW, Entry.NEW] if allow_unapproved else [Entry.APPROVED]
    entries = [e for e in Entry.objects.filter(status__in=statuses) if visible(e)]  # guruh profili bo'yicha (O1)
    templates = [e for e in entries if e.kind == Entry.TEMPLATE]
    # standart holatlar savol ko'rinishlari bo'yicha ham topiladi (shartlari bo'lmasa ham)
    faqs = [e for e in entries if e.kind == Entry.FAQ or (e.kind == Entry.TEMPLATE and e.questions)]

    def own(e):
        return [_person(e.responsible)] if e.responsible_id else []

    def image_decision(e, conf_):
        fields = extract_fields(e, raw)
        return Decision("image", e, conf_, render_answer(e, fields, lang), False, own(e), fields, e.status != Entry.APPROVED)

    distinct = []
    for e, c, idx in sorted(imgs, key=lambda x: -x[1]):
        if e is not None and all(e.pk != d[0].pk for d in distinct):
            distinct.append((e, c, idx))
    from . import systems
    if systems.ADMIN_ERR_RX.search(ocr or "") and not (strong_text and match_template(text, templates)[0]):
        return _admin_error_decision(templates, raw, lang, own)  # AN62 (b): 174 emas — ombor qamrovi, Saidabror
    if systems.outage_key(ocr) == "prbc_load" and not (strong_text and match_template(text, templates)[0]):
        return _prbc_load_decision(templates, raw, lang, own)  # AN63: «server ishlamayapti» (300) emas — Xusniddin
    if systems.profile_fill(ocr) and not (strong_text and match_template(text, templates)[0]):
        pe = next((e for e in templates if "заполните профиль" in " ".join(e.triggers or []).lower()), None)
        if pe is not None:  # AN69: standart (triggerida «Заполните профиль») — vazifasiz; yo'q bo'lsa — avvalgi yo'l
            fields = extract_fields(pe, raw)
            return Decision("template", pe, 95, render_answer(pe, fields, lang), False, own(pe), fields, pe.status != Entry.APPROVED,
                            note="PRBC «Заполните профиль» (ekran matni)")
    if distinct and not strong_text and ocr:
        # ekranlar bir-biriga o'xshash bo'lishi mumkin (ProTarget xato oynalari: bir xil belgi va tugma), lekin ekrandagi
        # matn aniq boshqa holatni aytsa ("Token has been expired" ≠ "Inactive user account") — matn hal qiladi
        te, tfields, tconf = match_template(ocr, templates)
        if te and all(te.pk != x[0].pk for x in distinct):
            return Decision("template", te, tconf, render_answer(te, tfields, lang), False, own(te), tfields,
                            te.status != Entry.APPROVED, note="ekrandagi matn (OCR) rasm o'xshashligidan ustun")
    if distinct:
        # AN68 (c): 30332 / 30440 / 30309 — «Визиты» ro'yxati ekrani (matnsiz) rasm o'xshashligi bo'yicha 121 «Klientga aksiya qo'shish» ga
        # tushib, Saidabrorga 3 ta noto'g'ri vazifa. Aksiya / to'lov yozuvi faqat rasm bilan tanlanmaydi — matn yoki ekranda shu so'z bo'lsin
        distinct = [x for x in distinct if not _image_only_topic(x[0], text, ocr)]
    if distinct and ocr:
        # siyrak ekran (o'rtada bitta belgi va 1-2 qator matn) rasm xeshi bo'yicha boshqa siyrak ekranga o'xshab ketadi:
        # "Tasdiq kutilmoqda" ≠ "Request was throttled". Ekrandagi matn shablonga umuman aloqasi yo'q bo'lsa — rasmga ishonilmaydi
        distinct = [x for x in distinct if not ocr_contradicts(x[0], ocr)]
    # qizil yozuvda bo'lsa — pastdagi qizil yozuv qoidasi hal qiladi; bu yerda faqat ekran matni (inglizcha 1C xatosi qizil emas)
    route = None if ROUTE_ERR_RX.search(alert or "") else _route_error_entry(ocr or "", templates)
    if route is not None and strong_text and match_template(text, templates)[0] not in (None, route):
        route = None  # savol matni aniq boshqa shablonni aytadi («безналичными qo'shib bering») — matn ustun (tests_v28)
    if route is not None:
        # AN60 (1): 30058 / 30098 — «Оформление заказа» ekranida «Delivery routes were found only on warehouses that do not match … Check
        # warehouse mapping» (inglizcha) — bot 174 / 393 ni bergan edi; to'g'risi — yetkazish marshruti yozuvi (2371, Saidabror, vazifa)
        return Decision("template", route, 95, render_answer(route, extract_fields(route, raw), lang), False, own(route), {},
                        route.status != Entry.APPROVED, note="yetkazish marshruti xatosi (ekran matni)")
    if alert and len(meaningful(alert)) >= 2 and not (strong_text and match_template(text, templates)[0]):
        # skrinshotdagi QIZIL xato yozuvi — eng aniq belgi ("Для данной ТТ не найдены активные маршруты доставки"):
        # ekrandagi boshqa so'zlar (to'lov turlari, menyu) emas, shu xabar bo'yicha javob
        te, tfields, tconf = match_template(alert, templates)
        if te:
            tfields = extract_fields(te, raw)
            return Decision("template", te, tconf, render_answer(te, tfields, lang), False, own(te), tfields,
                            te.status != Entry.APPROVED, note="qizil xato yozuvi: " + alert[:120])
        fe, fscore = match_faq(alert, faqs)
        if fe and fscore >= settings.faq_threshold:
            return Decision("faq", fe, fscore, render_answer(fe, {}, lang), False, own(fe), {}, fe.status != Entry.APPROVED,
                            note="qizil xato yozuvi: " + alert[:120])
    if strong_text and (ocr or distinct) and match_template(text, templates)[0] is None:
        info = info_screen(ocr, distinct, templates)
        if info:
            # ma'lumot ekrani ("Торговая точка ... отправлена на модерацию!"): ekranning o'zi javob — imzodagi
            # "Qo'shib bering, Navoiy SRZ" kabi iltimos boshqa savol emas (nuqtani Pro-target tasdiqlaydi, o'zi qo'shiladi).
            # Matn boshqa savolga aniq mos kelsa (bilim bazasidagi savol-javob) — matn ustun.
            ie, iconf, how = info
            fe, fscore = match_faq(text, faqs)
            if not fe or fe.pk == ie.pk or fscore < settings.faq_threshold:
                info = None if _text_other_topic(text, ie) else info  # AN71 (b): «не выходит акция …» + moderatsiya skrini — aksiya
            if info and (not fe or fe.pk == ie.pk or fscore < settings.faq_threshold):
                fields = extract_fields(ie, raw)
                return Decision(how, ie, iconf, render_answer(ie, fields, lang), False, own(ie), fields,
                                ie.status != Entry.APPROVED, note="ma'lumot ekrani: imzodagi iltimos ekran holatini so'raydi")
    if strong_text and ocr and match_template(text, templates)[0] is None:
        # matn — umumiy alomat ("zakaz o'tmayapti"), ekrandagi xabar esa aniq sababni aytadi ("Заказ не оформлен:
        # на складе недостаточно остатка") — aniq holat shabloni ustun (matn shu mavzuda bo'lsa: umumiy so'z bor)
        te, tfields, tconf = match_template(ocr, templates)
        if te and tconf >= 95:
            topic = set(toks(" ".join([te.title, *(te.triggers or []), *(te.questions or [])])))
            if set(toks(text)) & topic or GENERIC_ASK.search(text):
                tfields = extract_fields(te, raw)
                return Decision("template", te, tconf, render_answer(te, tfields, lang), False, own(te), tfields,
                                te.status != Entry.APPROVED, note="ekrandagi aniq xabar (OCR) umumiy matndan ustun")
    if distinct:
        if strong_text:
            # matn hal qiladi: shu matnga eng mos tanilgan ekran yoki (agar matn boshqa narsani so'rasa) matn bo'yicha javob
            rel = sorted(((max(similarity(text, q) for q in [e.title, *(e.questions or [])]), e, c) for e, c, _i in distinct),
                         key=lambda x: -x[0])
            t_e, t_score = match_faq(text, faqs)
            t_score = t_score if t_e else 0
            if rel[0][0] >= 40 and rel[0][0] + 5 >= t_score:
                return image_decision(rel[0][1], rel[0][2])
        elif len(distinct) == 1:
            return image_decision(distinct[0][0], distinct[0][1])
        else:
            parts = []
            for e, c, idx in sorted(distinct, key=lambda x: x[2]):
                head = f"🖼 Фото {idx + 1} — {e.title}" if lang == "ru" else f"🖼 {idx + 1}-rasm — {e.title}"
                parts.append(f"{head}\n{render_answer(e, extract_fields(e, raw), lang)}")
            best = distinct[0]
            return Decision("image", best[0], min(c for _e, c, _i in distinct), "\n\n".join(parts), False, own(best[0]), {},
                            any(e.status != Entry.APPROVED for e, _c, _i in distinct),
                            note="albom: " + ", ".join(f"{i + 1}-rasm→#{e.pk}" for e, _c, i in distinct),
                            parts=[(i, e, c) for e, c, i in sorted(distinct, key=lambda x: x[2])])

    if not strong_text and ocr and not meaningful(text) and not set(meaningful(ocr)) - _ocr_generic():
        # ekranda faqat ilova nomi («PRO TARGET» + aylanayotgan belgi): ilova yuklanmayapti. Avval bu yozuv «pro target kim»
        # iborasiga 100% mos kelib, moderatorlar vazifasi yuborilgan (30.11, xabar 28723)
        if re.search(r"pro.?\s?target", ocr, re.I):
            fe, fscore = match_faq(SPLASH_QUERY, faqs)
            if fe and fscore >= settings.faq_threshold:
                return Decision("faq", fe, fscore, render_answer(fe, {}, lang), False, own(fe), {},
                                fe.status != Entry.APPROVED, note="ekranda faqat ilova nomi — ilova yuklanmayapti")
            return Decision("", None, 0, "", True, [], note="ekranda faqat ilova nomi, savol matni yo'q")

    # aniq matnli savolda shablon va bazadan qidiruv faqat matn bo'yicha (uzun rasm matni javobni chalg'itmasin)
    qtext = text if strong_text else raw
    e, fields, conf = match_template(qtext, templates)
    if e:
        return Decision("template", e, conf, render_answer(e, fields, lang), False, own(e), fields,
                        e.status != Entry.APPROVED)

    e, score = match_faq(qtext, faqs)
    if e and score < TOPIC_SURE and off_topic(qtext, e):
        e, score = None, 0  # «скидку дайте пожалуйста» ≠ «подключите пожалуйста» (30.11, xabar 28719)
    if e and missing_sign(e, text, ocr):
        e, score = None, 0  # AN60 (2): «Заказ остался в Корзине» savat / sinxron belgisisiz emas (30098)
    faq_ok = bool(e) and score >= settings.faq_threshold
    ai_first = settings.ai_enabled and settings.ai_primary and not (faq_ok and score >= settings.ai_primary_below)
    if faq_ok and not ai_first:
        return Decision("faq", e, score, render_answer(e, {}, lang), False, own(e), {}, e.status != Entry.APPROVED)
    if not faq_ok:
        sd = semantic_decision(qtext, lang, entries, settings, own)
        if sd is not None and not off_topic(qtext, sd.entry) and not missing_sign(sd.entry, text, ocr):
            return sd
    if fast:
        return None

    # qidiruvga faqat savolning boshi (uzun rasm matni qidiruvni sekinlashtiradi, mas'ulni aniqlashga qo'shmaydi)
    query = qtext.strip()[:200]
    task, rule_conf, resp = rule_answer(query, lang) if query else (None, 0, [])
    if rule_conf < settings.route_threshold:
        # qoida ishonchsiz mos keldi — uning mas'uli (boshqa bo'lim xodimi) savolga biriktirilmaydi va belgilanmaydi
        resp = []
    raw_t = list(dict.fromkeys(toks(alert + " " + qtext if alert else qtext)))[:MAX_TOKENS]
    index = _entry_tokens(faqs)
    ranked = sorted(faqs, key=lambda x: -max((_dice(raw_t, qt) for qt in index.get(x.pk) or []), default=0))
    approved_ctx = [x for x in ranked if x.status == Entry.APPROVED]

    ai = None
    seen_by_ai = [*[x[0] for x in distinct], *approved_ctx][:6]  # ai_answer'ga berilgan yozuvlar (shu tartibda)
    if ai_first:
        # AI asosiy: javobni bilim bazasidagi eng yaqin javoblar va qoidaga tayanib tuzadi (Claude; zaxira — Gemini)
        ai = ai_answer(qtext, lang, approved_ctx, task, settings, ocr=ocr if strong_text else "",
                       image_entries=[d[0] for d in distinct], asker=asker, history=history, alert=alert)
        if ai and ai["text"] and not ai["needs_human"] and ai["confidence"] >= settings.ai_min_confidence:
            # yorliq — AI javobi tuzilgan yozuv (FAQ topgani javobga mos kelmasa — u emas): 0q, 28558
            top = ai_source(ai["text"], [*([e] if faq_ok else []), *seen_by_ai], keep=e if faq_ok else None)
            if top is None and ungrounded_owner(ai["text"], qtext, ocr):
                return Decision("", None, 0, "", True, resp or unknown_owner(settings), note=UNGROUNDED_NOTE)
            body = ai["text"] if top else drop_names(ai["text"], lang, qtext, ocr, seen_by_ai, resp)
            return Decision("ai", top, ai["confidence"], body, False, own(top) if top else resp, note=ai["reason"])
    if faq_ok:
        return Decision("faq", e, score, render_answer(e, {}, lang), False, own(e), {}, e.status != Entry.APPROVED)
    if task is not None and task.rule and rule_conf >= settings.route_threshold:
        return Decision("rule", None, rule_conf, rule_text(task, lang), False, resp, note=f"task:{task.id}")
    if ai is None:
        ai = ai_answer(qtext, lang, approved_ctx, task, settings, ocr=ocr if strong_text else "",
                       image_entries=[d[0] for d in distinct], asker=asker, history=history, alert=alert)
        if ai and ai["text"] and not ai["needs_human"] and ai["confidence"] >= settings.ai_min_confidence:
            src = ai_source(ai["text"], seen_by_ai)
            if src is None and ungrounded_owner(ai["text"], qtext, ocr):
                return Decision("", None, 0, "", True, resp or unknown_owner(settings), note=UNGROUNDED_NOTE)
            body = ai["text"] if src else drop_names(ai["text"], lang, qtext, ocr, seen_by_ai, resp)
            return Decision("ai", src, ai["confidence"], body, False, own(src) if src else resp, note=ai["reason"])
    d = Decision("", None, max(score, rule_conf), "", True, resp)
    if ai:
        d.note = f"AI ishonchi past ({ai['confidence']}%): {ai['reason']}"
        d.text = ai["text"]  # admin uchun qoralama sifatida ko'rsatiladi
        src = draft_source(ai, seen_by_ai, qtext, ocr)
        if src is not None:
            d.entry, d.responsible, d.draft = src, own(src) or resp, True
        elif ai.get("claim") and not d.responsible:
            d.responsible = unknown_owner(settings)  # M12: bajarilmagan ishni tasdiqlagan javob o'rniga — mas'ulga
        d.claim = bool(ai.get("claim"))
    return d


def draft_source(ai, candidates, text, ocr=""):
    """AN17 (d), 28812 «Новая чихмаяпти»: AI ishonchi past — javob YUBORILMAGAN, lekin qoralama tasdiqlangan yozuvdan (#2435, 96%)
    tuzilgan edi; yozuv yo'qolib, savol toifasiz va egasiz uzatilgan. -> shu yozuv (egasi ichki xodim) yoki None.
    Toifasi matndan ma'lum savolda (egasi — toifa mas'uli) va mazmunsiz xabarda (clarify so'raydi) — yo'q."""
    from . import clarify, systems
    if not ai or not ai.get("text") or clarify.contentless(text, bool(ocr)):
        return None
    src = ai_source(ai["text"], candidates)
    if src is None or src.status != Entry.APPROVED or not src.responsible_id or src.responsible.level == "EXT":
        return None
    if systems.detect(text or "", ocr or "")["category"]:
        return None
    return src


# AN15 (PM 17:25): bazada yo'q xato (28727 «Введённые данные некорректны») — AI «odatda 1C … Saidabror tomonidan hal
# qilinadi» deb ijrochi to'qigan (xodim: «INN ni tekshirib qayta kiriting»). Manbasiz AI javobi toifasiz savolda xodim ismi
# yoki «tizim / jamoa hal qiladi» desa — javob yuborilmaydi: aniqlovchi savol (clarify) va mas'ulga
OWNER_CLAIM_RX = re.compile(r"(?i)(tomonidan\s+hal|hal\s+qil|решает|решается|реша\w+\s+через|провер(ит|ят|яет|яют)|tekshiradi|"
                            r"ko.?rib\s+chiqadi|обратитесь\s+(к|в)|murojaat\s+qiling|занимается)")
_SYS = r"(?:(?<!\w)1\s?[СC](?!\w)|PRBC|pro[-\s]?target|протаргет|про[-\s]?таргет)"
SYS_NAME_RX = re.compile(rf"(?i){_SYS}")
# «1C tizimidagi ma'lumotlar bilan bog'liq», «связано с 1С» — sabab-tizim ham to'qilgan (PM 30.11 23:00)
SYS_CAUSE_RX = re.compile(rf"(?i){_SYS}[^.!?\n]{{0,60}}(bog.?li[qk]|боғлиқ|боглик|связан)|(связан\w*|bog.?li[qk])[^.!?\n]{{0,40}}{_SYS}")
UNGROUNDED_NOTE = "AI javobi bazada yo'q — xodim / tizim nomini to'qimasin (AN15): aniqlovchi savol va mas'ulga"


def ungrounded_owner(ai_text, qtext, ocr=""):
    """AI javobi yozuvga tayanmagan, savol toifasi noma'lum va javob kim / qaysi tizim hal qilishini aytadi."""
    from . import systems
    if systems.detect(qtext or "", ocr or "")["category"]:
        return False
    t = ai_text or ""
    return _names_person(t) or bool(OWNER_CLAIM_RX.search(t) and SYS_NAME_RX.search(t)) or bool(SYS_CAUSE_RX.search(t))


def _names_person(text):
    """Matnda @belgi yoki odam ismi (ichki xodim ham, tashqi jamoa a'zosi ham: «Guzel Taipova», «Гузель») bormi."""
    from zona.models import TeamContact
    if re.search(r"@\w{4,}", text or ""):
        return True
    words = {w.replace("x", "h") for w in toks(text or "")}
    if not words:
        return False
    names = list(Member.objects.filter(is_team=False).exclude(name="").values_list("name", flat=True))
    names += list(TeamContact.objects.filter(operator__isnull=True).exclude(name="").values_list("name", flat=True))  # umumiy akkaunt — odam emas
    for n in names:
        first = (toks(n) or [""])[0].replace("x", "h")
        if len(first) >= 4 and first in words:
            return True
    return False


NEUTRAL = {"uz": "mas'ul xodim", "ru": "ответственный сотрудник"}
_RU_DAT, _RU_GEN, _RU_INS = "ответственному сотруднику", "ответственного сотрудника", "ответственным сотрудником"
_RU_CASE = (("у", _RU_DAT), ("ю", _RU_DAT), ("ом", _RU_INS), ("а", _RU_GEN), ("я", _RU_GEN))
# dativ talab qiladigan fe'l / ot («передадим информацию X», «напишите X») — predlogsiz lotin ism oldida
_RU_DAT_RX = re.compile(r"(переда\w+|сообщ\w+|напиш\w+|скаж\w+|позвон\w+|информаци\w+|запрос\w*|вопрос\w*)[\s*«(]*$", re.I)
# yonida shu so'zlar bo'lsa — bu odam emas, nuqta nomi («Saidabror market», «ЯТТ Xusniddin Savdo»; PM 01.12 11:52)
_OUTLET_NEAR = re.compile(r"(?i)^(ятт|yatt|ип|мчж|mchj|ооо|ooo|хк|xk|market|маркет|savdo|савдо|do.?kon|дўкон|дукон|магазин|magazin|shop|"
                          r"supermarket|супермаркет|servis|trade|оптовик|optovik|аптека|apteka|bozor)$")
# xodimga murojaat: «Saidabror aka …», «Саидаброр, …» — nuqta nomi emas
_ADDRESS_RX = r"(?i)(?:^|[\s@,.!]){name}\w*\s*(?:,|:|aka|opa|ака|опа|брат|brat|домла|domla)"
_RU_PREP = {"к": _RU_DAT, "ко": _RU_DAT, "с": _RU_INS, "со": _RU_INS, "через": _RU_GEN, "у": _RU_GEN, "от": _RU_GEN, "для": _RU_GEN}


def _first_key(word):
    return ((toks(word) or [""])[0]).replace("x", "h")


def drop_names(text, lang, qtext, ocr="", seen=(), resp=()):
    """AN15 (PM 01.12): yozuvga tayanmagan AI javobi toifa egasidan boshqa odamni («…Saidabror hal qiladi» — client, Pro-target)
    aytsa — ism «mas'ul xodim» ga almashadi. Qoladi: toifa egasi (jamoa bo'lsa a'zolari), qoida mas'uli (resp) va AI ko'rgan,
    javobga kamida SOURCE_KEEP mos yozuvda shu ism / mas'ul bo'lsa (28657 «новый агент» — Хусниддин)."""
    from zona.models import TeamContact

    from . import systems
    t = text or ""
    words = {w.replace("x", "h") for w in toks(t)}
    if not words:
        return t
    cat = systems.detect(qtext or "", ocr or "")["category"]
    # faqat skrinshot so'zidan olingan toifa egasi nomi bilan «X tuzatadi» yozilmaydi (28780: OCR'dagi «Товары» → product; AN20)
    owner = category_owner(cat) if cat and systems.detect(qtext or "")["category"] == cat else None
    people = [(m.name, m.pk, None, m.member_of_id, (m.telegram or "").lstrip("@").lower()) for m in Member.objects.filter(is_team=False).exclude(name="")]
    people += [(c.name, None, c.pk, c.member_id, (c.telegram or "").lstrip("@").lower())
               for c in TeamContact.objects.filter(operator__isnull=True).exclude(name="")]
    resp_ids = {r.get("id") for r in resp or [] if r.get("id")}
    aw = _answer_words(t)
    near = [x for x in seen if x is not None and answer_overlap(aw, x) >= SOURCE_KEEP]
    bad, tags, fine = {}, {}, set()
    for name, mid, cid, team, tg in people:
        key = _first_key(name)
        if len(key) < 4 or not (key in words or (tg and "@" + tg in t.lower())):
            continue
        if owner is not None and (
                (mid and mid == owner.pk) or (cid and cid == getattr(owner, "contact_id", None)) or (team and team == owner.pk)
                or (cid and getattr(owner, "team", None) is not None and team == owner.team.pk)):
            fine.add(key)
        elif mid and mid in resp_ids:
            fine.add(key)
        elif any((mid and x.responsible_id == mid)
               or key in {w.replace("x", "h") for w in toks(f"{x.answer or ''} {x.answer_ru or ''}")} for x in near):
            fine.add(key)
        else:
            bad[key] = [_first_key(w) for w in name.split()[1:]]
            if tg:
                tags[tg] = key
    # ism savol matni / skrinshotda ham bor (murojaat va @belgi emas) — nuqta nomi, tegilmaydi
    src = re.sub(r"@\w+", " ", f"{qtext or ''}\n{ocr or ''}")
    asked = set()
    for w in re.findall(r"[\w'ʻʼ‘’`]+", src):
        if _first_key(w) in bad and not re.search(_ADDRESS_RX.format(name=re.escape(w)), src):
            asked.add(_first_key(w))
    bad = {k: v for k, v in bad.items() if k not in fine and k not in asked}
    tags = {t_ for t_, k in tags.items() if k in bad}
    if not bad:
        return t
    # savol tili emas, javob matni tili (28160: lang = ru, javob o'zbekcha lotin); lotin ismlar ruscha gapni «uz» qilib qo'ymasin
    only_cyr = bool(re.search("[а-яё]{4,}", t, re.I)) and not re.search("[a-z]{4,}", t, re.I)
    uz_cyr = only_cyr and detect_lang(t) == "uz"  # «Саидаброрга мурожаат килинг»: ruscha savolga o'zbekcha kirill javob ham
    ru = not uz_cyr and ((lang == "ru" and bool(re.search("[а-яё]{4,}", t, re.I))) or only_cyr)
    base = NEUTRAL["ru" if ru else "uz"]
    if uz_cyr:
        from . import translit
        base = translit.lat2cyr(base)

    def put(word, before):
        low = word.lower()
        if ru:
            got = next((v for e, v in _RU_CASE if re.search("[а-яё]", low) and low.endswith(e)), None)
            prep = re.search(r"(\w+)[\s*«(]*$", before.lower())  # lotincha ism o'zgarmaydi: kelishik predlogdan («к Saidabror»)
            return got or (_RU_PREP.get(prep.group(1)) if prep else None) or (_RU_DAT if _RU_DAT_RX.search(before) else base)
        m = re.search(r"(ga|dan|ni|ning|da|га|дан|ни|нинг|да)$", low)
        return base + (m.group(1) if m and len(low) - len(m.group(1)) >= 4 else "")

    out, pos = [], 0
    for m in re.finditer(r"@?[\w'ʻʼ‘’`]+", t):
        if m.start() < pos:
            continue
        w = m.group(0)
        if w.startswith("@"):
            hit = w[1:].lower() in tags
        else:
            hit = _first_key(w) in bad
        if not hit:
            continue
        end = m.end()
        prv, aft = re.search(r"([\w'ʻʼ‘’`]+)[\s«\"“]*$", t[:m.start()]), re.match(r"[\s»\"”]*([\w'ʻʼ‘’`]+)", t[end:])
        if not w.startswith("@") and (any(x and _OUTLET_NEAR.match(x.group(1)) for x in (prv, aft))
                                      or (t[m.start() - 1:m.start()] in "«\"“" and m.start())):
            continue  # nuqta nomi: «Saidabror market», «ЯТТ Xusniddin Savdo», «"Eldar"»
        if not w.startswith("@"):
            nxt = re.match(r"\s+([\w'ʻʼ‘’`]+)", t[end:])  # familiyasi bilan: «Guzel Taipova»
            if nxt and _first_key(nxt.group(1)) in bad[_first_key(w)]:
                end += nxt.end()
        out.append(t[pos:m.start()])
        out.append(put(w if not w.startswith("@") else "", t[max(0, m.start() - 20):m.start()]))
        pos = end
    out.append(t[pos:])
    res = "".join(out)
    esc = re.escape(base)
    res = re.sub(rf"({esc}\**)\s+(ga|dan|ni|ning|da)(?!\w)", r"\1\2", res)  # «@StargroupSaid ga» -> «mas'ul xodimga»
    res = re.sub(rf"(?i)(ответственн\w+|mas'ul)\s*:\s*\**{esc}\**\.?", "", res).rstrip()  # «Ответственный: X» — butun ibora
    res = re.sub(rf"\s*\(\**{esc}\w*\**\)", "", res)  # «IT-специалисту (Хусниддин)» -> «IT-специалисту»
    any_ = rf"{esc}\w*" if not ru else r"ответственн\w+\s+сотрудник\w*"
    res = re.sub(rf"({any_}\**)(\s*(?:,|yoki|va|или|и)\s*\**{any_}\**)+", r"\1", res)  # ikki ism — bir marta
    res = re.sub(rf"({any_}\**)\s+(?:aka|opa|ака|опа)(?!\w)", r"\1", res)  # «mas'ul xodim aka»
    return res


def unknown_owner(settings=None):
    """AN15 (3): toifasi ham, yozuvi ham yo'q xato — birinchi liniya: «Boshqa» toifasi mas'uli (sozlangan bo'lsa), bo'lmasa
    umumiy IT support akkauntining operatori. -> mas'ullar ro'yxati (bo'sh bo'lishi mumkin)."""
    m = category_owner("other", settings) or _first_line()
    return [_person(m)] if m is not None and getattr(m, "level", "") != "EXT" else []


SOURCE_MIN = 70        # AI javobi mazmunli so'zlarining shuncha foizi yozuv javobida bo'lsa — javob shu yozuvdan
#                        (prod, 28.11: aniq mosliklar 73–100%; «Этот вопрос решает X — опишите вопрос» kabi umumiy
#                        uzatish iborasi boshqa yozuvlarga ~62% mos keladi — yorliq bo'lmasligi kerak)
SOURCE_KEEP = 40       # FAQ topgan yozuv AI javobiga kamida shuncha mos bo'lsa — yorliq u (eng mosidan SOURCE_TIE dan past emas)
SOURCE_TIE = 10        # eng mosga shuncha yaqin yozuvlardan — AI'ga birinchi berilgani (savolga eng o'xshashi)
SOURCE_MIN_WORDS = 6   # «Yaxshi, sog' bo'ling!» kabi qisqa javobni yozuvga bog'lab bo'lmaydi


def _answer_words(text):
    return {w for w in meaningful(text or "") if len(w) >= 3}


def answer_overlap(words, e):
    """0..100: AI javobi so'zlarining qanchasi yozuv javobida (o'zbekcha yoki ruscha) bor."""
    if not words or e is None:
        return 0
    best = max((len(words & _answer_words(a)) for a in (e.answer, e.answer_ru) if a), default=0)
    return round(100 * best / len(words))


def ai_source(text, candidates, keep=None):
    """AI javobi qaysi yozuvdan tuzilgan (Message.entry yorlig'i): keep (FAQ topgan yozuv) javobga mos bo'lsa — u;
    bo'lmasa AI ko'rgan yozuvlardan javob matniga eng mosi (≥ SOURCE_MIN); hech biri mos emas — None (yorliqsiz AI
    javobi). Avval FAQ topgan yozuv tekshirilmay yorliq bo'lardi: 28558 da AI aksiya standartini berdi, yorliq esa
    PRBC «Данные контрагента не получены» (#389) — toifa, mas'ul va vazifa shu yorliqdan noto'g'ri chiqdi."""
    words = _answer_words(text)
    if len(words) < SOURCE_MIN_WORDS:
        return None
    scored, seen = [], set()
    for x in candidates:
        if x is not None and x.pk not in seen:
            seen.add(x.pk)
            scored.append((answer_overlap(words, x), x))
    top = max((s for s, _x in scored), default=0)
    if keep is not None:
        k = next((s for s, x in scored if x.pk == keep.pk), None)
        k = answer_overlap(words, keep) if k is None else k
        if k >= SOURCE_KEEP and k + SOURCE_TIE >= top:
            return keep
    if top < SOURCE_MIN:
        return None
    return next(x for s, x in scored if s >= top - SOURCE_TIE)


@timed("sem")
def semantic_decision(qtext, lang, entries, settings, own):
    """AI'siz semantik qidiruv (support.semantic): FAQ o'xshashligi topmagan savolga eng yaqin tasdiqlangan yozuv,
    o'xshashlik chegaradan (Settings.semantic_threshold, %) yuqori va 2-o'rindagi yozuvdan aniq ajralib turgan
    (semantic.MARGIN) bo'lsa. Mazmunsiz savolga ishlatilmaydi."""
    from . import semantic
    forced = semantic.forced_threshold()
    if (not forced and not getattr(settings, "semantic_enabled", False)) or not learnable_question(qtext or ""):
        return None
    if not semantic.available():
        return None
    threshold = forced or settings.semantic_threshold
    try:  # baholashda (forced) savolning o'z matni indeksda bo'lsa — hisobga olinmaydi (holdout)
        top = semantic.search(qtext, k=8, block=bool(forced), exclude=[semantic.clean(qtext)] if forced else None)
        shown = {x.pk for x in entries}
        top = [x for x in top if x[0] in shown][:2]  # boshqa profil yozuvlari (audience) hisobga olinmaydi
    except Exception:  # noqa: BLE001 — model xatosi javobni to'xtatmasin
        import logging
        logging.getLogger("support").exception("semantic search")
        return None
    hit = semantic.decide_top(top, threshold / 100, semantic.forced_margin())
    if hit is None:
        return None
    eid, sim, gap = hit
    e = next((x for x in entries if x.pk == eid and x.status == Entry.APPROVED), None)
    if e is None:
        return None
    return Decision("faq", e, round(sim * 100), render_answer(e, {}, lang), False, own(e), {}, False,
                    note=f"semantik o'xshashlik {sim:.2f} (farq {gap:.2f})")


def followup(raw, lang, history, asker="", previous="", ocr="", entry=None):
    """Bitta mavzu bo'yicha davom xabari (bot javob bergan, odam yana yozdi): shablon/baza o'sha javobni takrorlaydi —
    shuning uchun to'g'ridan-to'g'ri AI, butun suhbat bilan. AI ishonmasa — odamga (needs_human)."""
    settings = Settings.load()
    faqs = [e for e in Entry.objects.filter(status=Entry.APPROVED)
            if visible(e) and (e.kind == Entry.FAQ or (e.kind == Entry.TEMPLATE and e.questions))]
    raw_t = list(dict.fromkeys(toks(raw)))[:MAX_TOKENS]
    index = _entry_tokens(faqs)
    ranked = sorted(faqs, key=lambda x: -max((_dice(raw_t, qt) for qt in index.get(x.pk) or []), default=0))
    if entry is not None and entry.status == Entry.APPROVED:  # birinchi javob shu yozuvdan — davom javobi ham uni ko'rsin (AN27: ikki xil yo'l)
        ranked = [entry, *[x for x in ranked if x.pk != entry.pk]]
    task, _rc, resp = rule_answer(raw.strip()[:200], lang) if raw.strip() else (None, 0, [])
    if _rc < settings.route_threshold:
        resp = []
    ai = ai_answer(raw, lang, ranked, task, settings, asker=asker, history=history)
    resp = apply_owner(Decision("", None, 0, "", True, resp), raw).responsible
    if (ai and ai["text"] and not ai["needs_human"] and ai["confidence"] >= settings.ai_min_confidence
            and " ".join(ai["text"].split()) != " ".join((previous or "").split())):
        src = ai_source(ai["text"], ranked[:6])
        if src is None and ungrounded_owner(ai["text"], raw, ocr):
            return Decision("", None, 0, "", True, resp or unknown_owner(settings), note=UNGROUNDED_NOTE)  # 28731
        body = ai["text"] if src else drop_names(ai["text"], lang, raw, ocr, ranked[:6], resp)
        return Decision("ai", src, ai["confidence"], body, False, resp, note=ai["reason"])
    d = Decision("", None, 0, "", True, resp)
    if ai:
        d.note = f"AI ishonchi past ({ai['confidence']}%): {ai['reason']}"
        d.text = ai["text"]
        if ai.get("claim") and not d.responsible:
            d.responsible = unknown_owner(settings)
        d.claim = bool(ai.get("claim"))
    return d


FILLER_TEXT = ("korib bering ko'rib ber iltimos yordam bering qiling qilib shu bu mana nima qilay qilish kerak qanday "
               "savol rasm skrin screenshot qarab qara bering beringlar aka opa uka brat pomogite posmotrite pojaluysta "
               "eto vot chto delat kak help please tekshirib tekshiring muammo problema oshibka xato xatolik "
               "dobavte dobavit pjl pls plz pozhaluysta pojalusta srochno tezroq tez iltimos qarang qarab bering "
               "sdelayte sdelat proverte reshite hal qiling qilvoring qilib bering qivoring")
_FILLER: set = set()


def meaningful(text):
    """Mazmunli so'zlar (umumiy/iltimos so'zlari, salomlashuv va raqamlarsiz)."""
    if not _FILLER:
        _FILLER.update(toks(FILLER_TEXT))
        _FILLER.update(toks(" ".join(GREETING)))
    text = re.sub(r"@\w+", " ", text or "")  # "@StargroupSaid нима бовоти" — murojaat (kimga), savol mazmuni emas
    return [w for w in dict.fromkeys(toks(text)) if w not in _FILLER and len(w) >= 2 and not w.isdigit()]


OCR_GENERIC = {"prbc", "protarget", "x", "orqaga", "назад"}  # ilova sarlavhasi — holat haqida hech narsa demaydi


def _ocr_generic():
    """Ilova nomi so'zlari o'zak ko'rinishida («target» -> «targ»)."""
    return OCR_GENERIC | set(toks("pro target " + " ".join(OCR_GENERIC)))


REJECT_RX = re.compile(r"отклон[её]н|отклонил|rad etil|rad qilin|отказан|rejected", re.I)


# «Bu nima degani», «что делать», «qilolmayapman» — umumiy so'roq: ekrandagi aniq xabar (shablon) javobni hal qiladi
GENERIC_ASK = re.compile(r"нима\s*(деган|килай|қилай|кил|бу)|nima\s*(degan|qilay|qil)|что\s*(это|делать|значит|такое)|"
                         r"как\s*(быть|сделать|выбрать)|не\s*(могу|получается|понимаю)|tushunmad|тушунмад|"
                         r"qilolmay|килолмай|қилолмай|qila\s*olmay|кила\s*олмай|ishlamay|ишламай|yordam|ёрдам|помогите", re.I)


# AN62 (b): «Zakaz yuborilmayapti» / «zakaz ura olmaypman» + skrinshot — matn faqat alomat, sababi ekranda («Ошибка 95 … не имеет покрытия
# ни одного склада»): 30186 ga OCR'siz tez yo'lda matn bo'yicha 174 berilgan. Bunday matnda ekran matni o'qiladi (ko'pi bilan OCR_TEXT_WAIT)
ORDER_SYMPTOM_RX = re.compile(
    r"(zakaz|заказ|buyurtma|буюртма)\w*\W{0,3}.{0,20}?(yuborilmay|yuborolmay|jo.natolmay|o.?tmay|utmay|ura\s*olmay|urolmay|uro?lmadim|"
    r"ketmay|не\s*(отправ|проход|пробива|уход|оформ))|"
    r"(yuborolmay|urolmay|ura\s*olmay|не\s*могу\s*(отправить|пробить|оформить))\w*\W{0,3}.{0,15}?(zakaz|заказ|buyurtma)", re.I)


# AN69: 30307 «Не могу добавить новую точку» + PRBC «Заполните профиль» — sababi ekranda (matn umumiy FAQ 2435 ga olib borardi)
POINT_SYMPTOM_RX = re.compile(
    r"(не\s*(могу|получается|удается|удаётся)\s*добав\w*|не\s*добавля\w*|qo.?sh\w*\s*olmay|qo.?sholmay|qo.?shilmay|қўш\w*\s*олмая|"
    r"dabavit\w*\s*(qil|kil)\w*ma|добавит\w*\s*(қил|кил)\w*ма)\W{0,3}.{0,25}?(точк|tochk|nuqta|нукта|нуқта|магазин|magazin|klient|клиент)|"
    r"(нов\w*\s+точк|yangi\s+nuqta|янги\s+нуқта|точк\w*)\W{0,3}.{0,15}?(не\s*добавля|qo.?shilmay|qo.?sholmay)", re.I)


# AN63: 30146 «Bot ishlamayabdi» + PRBC xato ekrani — matn umumiy («server ishlamayapti» FAQ'iga olib borardi), sababi ekranda
BROKEN_SYMPTOM_RX = re.compile(r"(?i)ishlamay|ишламай|не\s*работа|ochilmay|очилмай|не\s*открыва|не\s*загружа|yuklanmay|юкланмай")


def symptom_only(text):
    """Savol matni faqat alomat («zakaz o'tmayapti», «yangi nuqta qo'sha olmayapman») — sababni ekran aytadi: rasm bilan kelsa OCR'siz tez
    javob berilmaydi (AN62 (b), AN69)."""
    t = text or ""
    return bool(ORDER_SYMPTOM_RX.search(t) or POINT_SYMPTOM_RX.search(t) or BROKEN_SYMPTOM_RX.search(t)) and len(meaningful(t)) <= 6


def ocr_contradicts(e, ocr):
    """Rasm o'xshashligi bo'yicha tanilgan SHABLON ekrandagi matnga zid: ekran siyrak (2-15 mazmunli so'z — o'qish oson,
    xesh esa ishonchsiz), shablon shartlaridan birortasi ham yo'q va matnda shablon mavzusidan bitta so'z ham yo'q.
    Tarixdagi ~750 ta rasm javobida faqat xato deb belgilanganlarini rad etadi.

    Rad etish: ekranda «отклонен(а)» / «rad etildi» bor, tanilgan yozuv esa rad etish haqida emas (sarlavha, shart,
    savol ko'rinishlarida yo'q) — masalan «Уведомления» ro'yxatida «Заявка на регистрацию ТТ отклонена» turibdi, rasm esa
    «moderatsiyaga yuborilgan» ekraniga o'xshaydi (29.11, xabar 28595). Bunday rasm javobiga ishonilmaydi."""
    if REJECT_RX.search(ocr or ""):
        head = " ".join([e.title or "", *(e.triggers or []), *(e.questions or [])])
        if not REJECT_RX.search(head):
            return True
    if e.kind != Entry.TEMPLATE or not e.triggers:
        return False
    words = [w for w in meaningful(ocr) if w not in OCR_GENERIC]
    if e.auto_close and len(words) > 15 and match_template(ocr, [e])[0] is None:
        # 17.12 (30919 «Итог … Со скидкой», 30924 «Заказы»): ma'lumot ekrani («moderatsiyaga yuborildi») yozuvi rasm xeshi bo'yicha
        # tanilgan, ekran esa to'la o'qilgan (>15 so'z) va unda yozuv sharti yo'q — boshqa ekran. 60 kunda 6 ta, hammasi noto'g'ri javob
        return True
    if not (2 <= len(words) <= 15):
        return False
    if match_template(ocr, [e])[0] is not None:
        return False
    topic = set(toks(" ".join([e.title, *(e.triggers or []), *(e.questions or []), e.answer or "", e.answer_ru or ""])))
    return not (set(toks(" ".join(words))) & topic)


def _text_other_topic(text, entry):
    """AN71 (b): savol matni aniq boshqa toifani aytadi (aksiya, to'lov, zakaz …) — ma'lumot ekrani (moderatsiya) uni yopmasin."""
    from . import conversation, systems
    if not substantive(text):
        return False
    tcat = systems.detect(text or "", "")["category"]
    icat = systems.detect("", "", entry.title)["category"]
    return bool(tcat and tcat != "other" and tcat != icat and conversation.photo_family(tcat) != conversation.photo_family(icat))


def info_screen(ocr, distinct, templates):
    """Rasm — ma'lumot ekrani (yozuvda auto_close > 0: "nuqta moderatsiyaga yuborildi"): (yozuv, ishonch, bosqich) yoki None.
    Avval ekrandagi matn (OCR) bo'yicha, bo'lmasa rasm o'xshashligi bo'yicha."""
    if ocr:
        te, _f, tconf = match_template(ocr, templates)  # ekrandagi eng mos holat ma'lumot xabari bo'lsagina
        if te and te.auto_close:
            return te, tconf, "template"
    for e, c, _i in distinct or []:
        if e.auto_close:
            return e, c, "image"
    return None


def substantive(text):
    """Xodim aniq savol yozganmi (kamida 2 ta mazmunli so'z), yoki faqat "ko'rib bering" kabi umumiy so'zlarmi."""
    return len(meaningful(text)) >= 2


# ------------------------------------------------------------------ o'rganish filtri (bilim bazasiga nomzod)
# Salomlashuv, "тоже самое", "почему так", "vot shu" — savol mazmuni emas: bular nomzod bo'lsa, bot salomga ham
# birovning holatiga yozilgan javobni qaytaradi. Faqat o'rganishda ishlatiladi (javob berish oqimiga ta'sir qilmaydi).
LEARN_STOP_TEXT = ("assalom assalomu asalom aleykum alaykum alekum aleykim yaxshimisiz yaxshimisizlar qalaysiz "
                   "salomatmisiz xayrli hayrli kun tong kech dobriy dobroe dobrogo den dnya utro vecher zdravstvuyte "
                   "privet tut toje samoe samoye tak pochemu vot shu mana bu ham xuddi bunda bunaqa takoy takaya "
                   "здравствуйте добрый доброе день утро вечер привет тут тоже самое так почему вот это такой такая "
                   "ассалом ассалому алейкум алайкум яхшимисиз шу мана бу хам худди")
_LEARN_STOP: set = set()
_DONE_RX = re.compile(r"готов|сделал|исправил|подключ|отвязал|привязал|переподключ|добавил|включил|"
                      r"tuzatil|to.g.rila|qo.sh(dim|ildi)|ulan(di|dim)|uladim|yoq(dim|ildi)|bo.ldi|tayyor|✅", re.I)
_BOT_HANDOFF_RX = re.compile(r"bu so.rovni .{1,80} bajaradi|этот запрос выполняет|so.rovingiz .{1,80} yetkazildi|"
                             r"запрос передан|so.rov unga yuborildi", re.I)


# shaxsiy ma'lumot yozuvi (xodim so'ragan F.I.Sh. / telefon): «Lapasova Oygul Xayrullo qizi Д4 агент +998501075740» —
# savol emas, bilim ham emas (28661 → #2448 qoralama sarlavhasi agent ismi bo'lib qolgan, PM 30.11 14:15)
PERSONAL_RX = re.compile(r"(?i)(\+?998[\s\-]?\(?\d{2}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}|(?<!\w)(qizi|o.?g.?li|ugli|"
                         r"кизи|қизи|угли|ўғли)(?!\w))")


def personal_note(text):
    """Matn shaxsiy ma'lumot yozuvimi (ism-familiya / telefon) va unda muammo / so'rov belgisi yo'qmi."""
    t = text or ""
    if not PERSONAL_RX.search(t):
        return False
    from . import levels
    return not (levels.PROBLEM_RX.search(t) or levels.REQUEST_RX.search(t) or "?" in t)


def learnable_question(text):
    """Savoldan o'rganish mumkinmi: mijoz nomi, kod, hudud ("Нукус к3"), @murojaat va havola olib tashlangach
    salomlashuv/«тоже самое»/«почему так» dan tashqari kamida 2 ta mazmunli so'z qolishi kerak; ism / telefon yozuvi — yo'q."""
    from .dedupe import generic_phrase
    if personal_note(text):
        return False
    g = generic_phrase(text or "")
    if not g or greeting_only(g):
        return False
    if not _LEARN_STOP:
        _LEARN_STOP.update(toks(LEARN_STOP_TEXT))
    return len([w for w in meaningful(g) if w not in _LEARN_STOP]) >= 2


def _no_secret(text):
    from .secrets_mask import has_secret
    return not has_secret(text)


def learnable_answer(text):
    """Javob bilim bo'ladimi: aniq holatga yozilgan qisqa «bajarildi» ("Готово", "отвязала, переподключите",
    "Tuzatildi ✅") va botning o'z uzatish matni ("Bu so'rovni … bajaradi") — nomzod emas."""
    if not _no_secret(text):
        return False  # parol niqoblangan javob — bilim emas (O5)
    t = (text or "").strip()
    if not t or _BOT_HANDOFF_RX.search(t):
        return False
    return not (len(t) <= 60 and _DONE_RX.search(t))


_STAFF = {"key": None, "rows": []}
STAFF_FULL_SEC = 1800  # namunalar keshini to'liq qayta qurish oralig'i (yangi javoblar oraliqda qo'shib boriladi)
EVAL_HOLDOUT: set = set()  # support_eval: shu savollarning xodim javoblari namuna sifatida berilmaydi


@timed("ai_ex")  # AN59: d_ai ichida — xodim javoblari namunalari (kesh yangilanishi ~0,8 s)
def staff_examples(query, k=3, min_score=35):
    """Xodimlarning o'xshash savollarga bergan haqiqiy javoblari (oxirgi 1500 ta) — AI'ga namuna sifatida.
    Kesh: yangi xodim javobi kelmaguncha qayta o'qilmaydi."""
    from django.db.models import Count, Max

    from .models import Message
    agg = Message.objects.filter(kind=Message.STAFF, question__isnull=False).aggregate(n=Count("id"), m=Max("id"))
    key = (agg["n"], agg["m"])
    if _STAFF["key"] != key:
        # PM 15.12 (30634: d_ai_ex 2,7 s): har yangi xodim javobida 1 500 qator qayta qurilardi — endi faqat yangilari qo'shiladi;
        # to'liq qayta qurish (tahrir / o'chirilganlar) STAFF_FULL_SEC da bir marta
        last = _STAFF.get("max") or 0
        full = _STAFF["key"] is None or not last or not _STAFF.get("rows") or time.monotonic() - (_STAFF.get("built") or 0) > STAFF_FULL_SEC \
            or (agg["m"] or 0) < last
        qs = (Message.objects.filter(kind=Message.STAFF, question__isnull=False, question__kind=Message.QUESTION)
              .select_related("question").order_by("-id"))
        rows = []
        for m in (qs[:1500] if full else qs.filter(id__gt=last)[:1500]):
            qt = (m.question.text or m.question.ocr_text[:300]).strip()
            if len(m.text.strip()) < 12 or not qt or not_an_answer(m.text):
                continue  # "Проверьте", "Готово", "Eldar можете помочь" — namuna emas (AI agentga shuni takrorlamasin)
            rows.append((list(dict.fromkeys(toks(qt)))[:MAX_TOKENS], qt[:300], m.text.strip()[:500], m.question_id))
        if full:
            _STAFF["built"] = time.monotonic()
        else:
            rows = (rows + _STAFF["rows"])[:1500]
        _STAFF["rows"], _STAFF["key"], _STAFF["max"] = rows, key, agg["m"] or 0
    qt = list(dict.fromkeys(toks(query or "")))[:MAX_TOKENS]
    if not qt:
        return []
    # baholash (support_eval): baholanayotgan savolning o'z javobi AI'ga namuna bo'lmasin
    scored = sorted(((_dice(qt, t), q, a) for t, q, a, qid in _STAFF["rows"] if qid not in EVAL_HOLDOUT),
                    key=lambda x: -x[0])
    out, seen = [], set()
    for s, q, a in scored:
        if s < min_score or len(out) >= k:
            break
        if a not in seen:
            seen.add(a)
            out.append((q, a))
    return out


def allowed(d, settings):
    """Bot bu javobni chatga yozadimi (aks holda — o'rganish rejimi: "qabul qilindi", xodim javob beradi).
    Yozuvdagi answer_mode umumiy sozlamadan ustun: on — har doim, off — hech qachon."""
    e = d.entry
    if e is not None and e.answer_mode == "on":
        return True
    if e is not None and e.answer_mode == "off":
        return False
    policy = getattr(settings, "answer_policy", "all")
    if policy == "all":
        return True
    if d.stage == "prbc":
        return True  # PRBC'dan o'qilgan aniq holat — taxmin emas
    known = e is not None and d.stage in ("image", "template", "faq")
    if policy == "kb":
        return known
    return known and e.kind == Entry.TEMPLATE  # standard


def render_answer(entry, fields, lang):
    return render_text(entry.answer_ru if lang == "ru" and entry.answer_ru else entry.answer, fields)


OPENERS = {
    "uz": {"image": ["", "", "Ko'rdim 👀", "Tushunarli 👍", "Mana yechimi 👇", "Skrinshot bo'yicha:"],
           "other": ["", "", "Tushunarli 👍", "Mana javob 👇", "Bu tez hal bo'ladi."]},
    "ru": {"image": ["", "", "Вижу скриншот 👀", "Понятно 👍", "Вот решение 👇"],
           "other": ["", "", "Понятно 👍", "Вот ответ 👇", "Это быстро решается."]},
}


def vary(d, lang, settings, rnd=None):
    """Standart javobni har safar biroz boshqacha: AI oldindan yozgan variantlardan biri (mazmuni bir xil) va qisqa
    insoniy kirish so'zi. Bir zumda — javob paytida AI chaqirilmaydi. PRBC holat kartasi (d.live) doim saqlanadi."""
    text = _vary(d, lang, settings, rnd)
    if d.live and d.live not in text:
        text = f"{d.live}\n\n{text}"
    return text


def _vary(d, lang, settings, rnd=None):
    import random
    rnd = rnd or random
    if not getattr(settings, "answer_variety", False) or d.stage not in ("image", "template", "faq") or d.entry is None:
        return d.text
    if getattr(d, "repeat", 0):
        return d.text  # takroriy savolga qisqa holat (runner.repeat_complaint, M8) — variant bilan almashtirilmaydi
    if d.entry.kind == Entry.TEMPLATE:
        return d.text  # standart holat — bazadagi javob aynan o'zi: AI qayta yozmaydi, kirish so'zi qo'shilmaydi
    text = d.text
    key = "ru" if lang == "ru" else "uz"
    pool = [v.get(key) for v in (d.entry.variants or []) if isinstance(v, dict) and v.get(key)]
    if pool and not (d.note or "").startswith("albom"):  # albomdagi bir nechta ekran bo'yicha qo'shma javob almashtirilmaydi
        pick = rnd.choice([None, *pool])
        if pick:
            text = render_text(pick, d.fields or {})
    opener = rnd.choice(OPENERS[key]["image" if d.stage == "image" else "other"])
    if opener and not text.startswith(opener):
        text = f"{opener}\n{text}"
    return text


def render_text(text, fields):
    lines = []
    for line in text.splitlines():
        keys = PLACEHOLDER.findall(line)
        if keys and not all(fields.get(k) for k in keys):
            continue  # qiymati topilmagan qatorni tashlab ketamiz
        lines.append(PLACEHOLDER.sub(lambda m: fields.get(m.group(1), m.group(0)), line))
    return "\n".join(lines).strip()


def rule_text(task, lang):
    from zona import translation
    title = translation.current(task, "title", lang)
    rule = translation.current(task, "rule", lang)
    return f"{title}\n\n{rule}".strip()


def responsible_line(resp, lang):
    if not resp:
        return ""
    r = resp[0]
    who = r["name"] + (" (" + ", ".join("@" + t for t in r["telegram"]) + ")" if r.get("telegram") else "")
    b = r.get("backup")
    if b:
        who += ("; запасной: " if lang == "ru" else "; zaxira: ") + b["name"] + (
            " (" + ", ".join("@" + t for t in b["telegram"]) + ")" if b.get("telegram") else "")
    return ("Ответственный: " if lang == "ru" else "Mas'ul: ") + who


def to_html(text, signature=""):
    """Oddiy matn -> Telegram HTML: maxsus belgilar ekranlanadi, **qalin** va `kod` qo'llab-quvvatlanadi."""
    out = html.escape(text or "")
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", out)
    if signature:
        out += f"\n\n<i>{html.escape(signature)}</i>"
    return out


def staff_q():
    """Xodimlar ro'yxati (Telegram'i bor) — panel va testlar uchun."""
    return Q(member__isnull=False) | Q(contact__isnull=False)
