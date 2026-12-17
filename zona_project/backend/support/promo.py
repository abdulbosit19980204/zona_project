"""Aksiya / skidka so'rovi: kerakli ma'lumot bormi (KOORDINATSIYA 3c, egasi 28.11).

Qoida: ma'lumot yetmasa — bot bitta xabarda FAQAT yetishmayotganini so'raydi (taxmin qilmaydi); bir marta so'raladi,
javob kelgach qayta ishlanadi. Ma'lumot to'liq (yoki so'ralgandan keyin ham to'liq emas) — bot nima qabul qilganini
aytadi va toifa mas'uliga (aksiya — Saidabror) shu ma'lumot bilan PRBC vazifa ochiladi.

Kerakli ma'lumot: nuqta (UZ-kod / STIR yoki do'kon skrinshoti), qaysi aksiya (nomi, turi yoki foizi: «Strong 13%»),
hudud/pozivnoy («Samarqand SR4» — savol beruvchining kartasida bo'lsa, so'ralmaydi) va «ishlamayapti» so'rovida tovar
(nomi yoki zakaz skrinshoti).

1C tekshiruvi (TT turi, tovar qoldig'i, aksiya shartlari) hozir yo'q: 1C o'qish ulanishi (3e: bot_ro, R1 promotions,
R2 promo-check, R3 outlet-info) tayyor bo'lgach `check()` sabab («TT turi Elit — aksiya faqat Strong'ga», «qoldiq 0»)
yoki «1C'da to'g'ri — ilovani sinxronlang» qaytaradi. Shungacha javob — «mas'ul tekshiradi» + vazifa."""
import re
from dataclasses import dataclass, field

# «sikidka», «skitka» (fold: «сикидка», «скитка») — 17.12, 30883
PROMO_RX = re.compile(r"aktsi|aksi|akci|aktci|s[iy]?kid|s[iy]?kitk|chegirm|prom[oa]|bonus|\d{1,2}\s?%|\d{2,4}\s?\+\s?\d{1,4}")  # «25 % бермитти», «200+43»
ADD_RX = re.compile(r"(yoq|qosh|kosh|kush|qush|och|qoy|koy|kuy|postav|podkly|dobav|vklyuch|otkro|nastro|ulab|ula)\w*|"
                    r"\b(mojno|nujn\w*|kerak|kere|bering\w*|berin\w*|ber|dayte|daite|proshu|prosim)\b")
# ma'lumot so'rovi (aksiya shartlari, ro'yxati, muddati, natijasi, yangi aksiya taklifi) — aniq holat emas, oddiy oqim
INFO_RX = re.compile(r"shart|qanday|qachon|royxat|ro'yxat|spisok|uslovi|kakie|kakaya|kogda|srok|muddat|natij|hisobot|"
                     r"otchet|kpi|\byangi\b|\bnov\w*")
NOT_WORK_RX = re.compile(r"chiqma|chikma|ch[kq]m[aiy]|chiqmi|chikmi|ishlama|ishlamay|iwlama|bermay|bermit|bermat|ochilma|qoshilma|koshilma|kushilma|"
                         r"qushilma|tushma|ne vixod|ne rabota|ne otobraj|ne primen|ne poyav|ne vidn|\bnet\b|\bnetu\b|\byoq\b|"
                         r"otklyuch|propal|ne pokaz|ne prixod")
# AN77 (30598): «−14.95%» — butun foiz («95%» emas)
PERCENT_RX = re.compile(r"(?<![\d.,])\d{1,3}(?:[.,]\d{1,2})?\s?%")
# AN77 (30669, 30681): «200+43», «200 +43» — aksiya nomi (N+M); telefon «+998…» emas
PLUS_RX = re.compile(r"(?<![\d+])(\d{1,4})\s?\+\s?(\d{1,4})(?![\d%])")
# aksiya turi — lotin va kirill (fold: «стронгу» -> «strongu», «элита» -> «elita», «строн» -> «stron») (T9, 28015)
KIND_RX = re.compile(r"\b(strong\w*|stron\b|streng\w*|elit\w*|loyal\w*|vip\b|premium\w*|ma(?:x|ks)\s?f[au]n\w*)")
KIND_NAME = (("stron", "Strong"), ("streng", "Strong"), ("elit", "Elit"), ("loyal", "Loyal"), ("vip", "VIP"),
             ("premium", "Premium"), ("max", "Max Fun"), ("maks", "Max Fun"))
# AN77: brend lug'ati (fold qilingan matnda) — tovar nomi «na alpin» emas, «Alpen Gold»; «Юбилейное» — brend (aksiya turi emas, 30598)
BRAND_RX = re.compile(r"\b(alp[ei]n\s?gol\w*|al'?p[ei]n\s?gol\w*|yubiley\w*|milka\w*|oreo\w*|barni\w*|barny\w*|picnic\w*|pikni\w*|tuc\b)")
BRAND_NAME = (("alp", "Alpen Gold"), ("yubiley", "Юбилейное"), ("milka", "Milka"), ("oreo", "Oreo"), ("barn", "Barni"),
              ("picnic", "Picnic"), ("pikni", "Picnic"), ("tuc", "TUC"))
# tovar / loyiha nomi savol matnida («Johnson масла», «шампунь», «Alpengol maxfan?») — aksiya nomi bo'lmasa ham tovar ma'lum
PRODUCT_WORD_RX = re.compile(r"\b(johnson\w*|djonson\w*|dzhonson\w*|jonson\w*|shampun\w*|masl(?:a|o|ali)\w*|losyon\w*|prisypk\w*|krem\w*|gel\w{0,3}|"
                             r"alpen\s?gol\w*|milk[ay]\w*|barn[iy]\w*|oreo\w*|pikni\w*|picnic\w*|shokolad\w*|choko\w*|tuc\b|vitan\w*|heinz\w*|"
                             r"loreal\w*|garnier\w*|garnye\w*|maybel\w*|schwarz\w*|shvarts\w*|evelin\w*|silver\w*|kofe\w*|coffee\w*)")
# aksiya tarkibi savoli («Alpengol maxfan?») — mavzu tugmasidan keyin shu matn qo'shiladi («chiqmayapti» emas)
INFO_EXTRA = {"uz": "Aksiya haqida savol", "ru": "Вопрос по акции"}


def kind_name(raw):
    """«strongu», «elita», «loyalniy» -> «Strong», «Elit», «Loyal» (jonli javob va 1C tekshiruvi uchun bir xil nom)."""
    r = (raw or "").lower()
    return next((name for stem, name in KIND_NAME if r.startswith(stem)), raw)
QUOTED_RX = re.compile(r"[«\"“]([^»\"”\n]{2,60})[»\"”]")
# AN77 (30669): hudud — agent yozganidek to'liq («Янгиюль К2», «Наманган К-2»), pozivnoydan oldingi so'z bilan
TERR_ORIG_RX = re.compile(r"(?<![\w])([A-Za-zА-Яа-яЁёЎўҚқҒғҲҳʻ'’\-]{3,})[\s,]+((?:sr|ps|mr|tp|jn|nf|k|f|ср|пс|мр|тп|к|ф)[\s.\-№]?\d{1,2})(?!\d)",
                          re.IGNORECASE)
TERR_STOP_RX = re.compile(r"^(aksi|akts|akci|акци|скид|skid|chegir|promo|bonus|tochk|точк|nuqta|klient|клиент|магаз|dokon|do'kon|"
                          r"zakaz|заказ|uz$)", re.IGNORECASE)
TERRITORY_RX = re.compile(r"(?<![\w])(sr|ps|mr|tp|k|jn|nf|f)[\s.\-№]?\d{1,2}(?![\d])")
PRODUCT_RX = re.compile(r"(?:\bna|\bdlya|\bpo)\s+(?!tochk|tt\b|magaz|aptek|apteek|market|klient|kilent|eto|etu|etoy|vse|nix|skid|akts|aktsi|promo)\w{3,}|"
                        r"\b(?!klient|kilent|klent|nuqta|tochk|dukon|dokon|magaz|aptek|apteek|dorixon|market|mijoz|filial|skid|aksi|akts|akci|chegir|promo|shu\b|bu\b|"
                        r"men\b|biz\b|agent|sizl|ular)\w{3,}\s?ga\b")


@dataclass
class Info:
    intent: str = ""                       # "add" — aksiyani yoqish/qo'shish; "broken" — chiqmayapti/ishlamayapti; "info" — aksiya bormi
    outlet: str = ""                       # UZ-kod / STIR yoki "skrinshot"
    promo: str = ""                        # «Strong 13%», «Max Fun» ...
    territory: str = ""                    # «Samarqand SR4» yoki kartadagi hudud
    product: str = ""                      # tovar yoki "skrinshot"
    missing: list = field(default_factory=list)


def brand(folded):
    """«alpin gold», «alpen gold», «yubileynoe» -> «Alpen Gold», «Юбилейное» (AN77) yoki ""."""
    m = BRAND_RX.search(folded or "")
    if not m:
        return ""
    raw = m.group(1)
    return next((name for stem, name in BRAND_NAME if raw.startswith(stem)), raw)


def _pct(x):
    return re.sub(r"\s", "", x).replace(".", ",")


def promo_name(folded, ocr=False):
    """Aksiya nomi naqshlari: «200+43», «14,95%», aksiya turi (Strong / Elit …). Matnda — ikkitagacha, skrinshotda — bittadan."""
    k = 1 if ocr else 2
    bits = ([f"{m.group(1)}+{m.group(2)}" for m in PLUS_RX.finditer(folded or "")][:1]
            + [_pct(m.group(0)) for m in PERCENT_RX.finditer(folded or "")][:k]
            + [kind_name(m.group(1)) for m in KIND_RX.finditer(folded or "")][:k])
    return " ".join(dict.fromkeys(bits)).strip()


def territory_of(text):
    """«… не выходит 200+43\nЯнгиюль К2» -> «Янгиюль К2» (AN77): pozivnoy va undan oldingi so'z (bosh harf bilan yoki viloyat nomi)."""
    from .engine import fold
    for m in TERR_ORIG_RX.finditer(text or ""):
        word, code = m.group(1).strip("-'’ʻ"), m.group(2)
        if len(word) < 3 or TERR_STOP_RX.match(word):
            continue
        if word[:1].isupper() or fold(word).startswith(_region_stems()):
            return f"{word} {code.upper()}"
    return ""


def _region_stems():
    from .engine import REGION_STEMS
    return REGION_STEMS


def promo_key(text, ocr=""):
    """AN76 (a): bitta aksiya — (naqsh, brend): «200+43» / «14,95%» va «Alpen Gold» (matn birinchi, keyin skrinshot). Naqsh yo'q — None."""
    from .engine import fold
    t, o = fold(text or ""), fold(ocr or "")
    pat = ""
    for src in (t, o):
        m = PLUS_RX.search(src)
        if m:
            pat = f"{m.group(1)}+{m.group(2)}"
            break
        m = PERCENT_RX.search(src)
        if m:
            pat = _pct(m.group(0))
            break
    if not pat:
        return None
    return pat, brand(t) or brand(o)


def same_promo(a, b):
    """Ikki kalit bitta aksiyami: naqsh bir xil; brend ikkalasida bo'lsa — bir xil."""
    if not a or not b or a[0] != b[0]:
        return False
    return not (a[1] and b[1] and a[1] != b[1])


def card_line(info):
    """«200+43 · Alpen Gold · Янгиюль К2» — aksiya, tovar, hudud (AN77 qabul mezoni)."""
    if info is None:
        return ""
    prod = "" if info.product == "skrinshot" else info.product
    return " · ".join(x for x in (info.promo, prod, info.territory) if x)


def _region(folded):
    from .engine import REGION_STEMS
    return next((w for w in re.findall(r"[a-z']{4,}", folded) if w.startswith(REGION_STEMS)), "")


def info_question(text):
    """«Alpengol maxfan?» — aksiya bormi / tarkibi degan savol (yoqish yoki «chiqmayapti» emas)."""
    from .engine import fold
    t = fold(text or "")
    return bool("?" in (text or "") and KIND_RX.search(t) and not NOT_WORK_RX.search(t) and not ADD_RX.search(t) and not INFO_RX.search(t))


def analyse(text, ocr="", has_photo=False, asker=None):
    """Savol (matn + qo'shimcha xabarlar) va skrinshot matnidan aksiya so'rovining ma'lumotlari, yoki None — bu aksiya
    so'rovi emas (aksiya shartlari, ro'yxati, yangi aksiya taklifi va h.k. — oddiy oqim)."""
    from prbc.outlets import find_ids
    from .engine import fold
    t = fold(text or "")
    o = fold(ocr or "")
    ask_info = info_question(text)
    if not PROMO_RX.search(t) and not ask_info:
        return None
    broken = bool(NOT_WORK_RX.search(t))
    add = bool(ADD_RX.search(t)) and not broken and not INFO_RX.search(t)
    if not (add or broken or ask_info):
        return None
    info = Info(intent="broken" if broken else "add" if add else "info")
    ids = find_ids(text or "", ocr or "")
    info.outlet = ", ".join(ids) or ("skrinshot" if has_photo else "")
    m = QUOTED_RX.search(text or "")
    info.promo = (m.group(1).strip() if m else (promo_name(t) or promo_name(o, ocr=True)))  # matn birinchi, keyin skrinshot (AN77)
    terr = TERRITORY_RX.search(t)
    region = _region(t)
    info.territory = territory_of(text) or " ".join(
        x for x in (region.capitalize() if region else "", terr.group(0).upper() if terr else "") if x).strip()
    sp = getattr(asker, "staff_person", None) if asker is not None and getattr(asker, "staff_person_id", None) else None
    if not info.territory and sp is not None and sp.territory and sp.role not in ("SVR", "RSM", "ASM", "ROP"):
        info.territory = sp.territory  # savol beruvchi agentning o'z kartasidagi hudud — so'ralmaydi
    named = PRODUCT_WORD_RX.search(t)
    br = brand(t)  # AN77: brend lug'ati birinchi — «на альпин гольд» -> «Alpen Gold» («na alpin» emas)
    if info.intent in ("broken", "info"):
        p = None if br else (named or PRODUCT_RX.search(t))
        raw = re.sub(r"^(?:na|dlya|po)\s+", "", p.group(0).strip()) if p else ""  # «на / na» predlogisiz
        info.product = br or raw or brand(o) or ("skrinshot" if has_photo else "")
    elif br or named:
        info.product = br or named.group(0).strip()  # yoqish so'rovida ham: «аптекага скидка йокиб беринг, Johnson масла» (28851)
    info.missing = [k for k in ("outlet", "promo", "product", "territory")
                    if not getattr(info, k) and (k != "product" or info.intent in ("broken", "info"))]
    if info.intent == "add" and info.outlet and info.product and "promo" in info.missing and _short_add():
        info.missing.remove("promo")  # AN21 (c): nuqta + tovar yetadi (sozlama, standart — o'chiq)
    return info


def _short_add():
    from .models import Settings
    return bool(Settings.load().promo_add_short)


def missing_line(info):
    """Vazifa matniga: nima yetishmadi (o'zbekcha)."""
    if info is None:
        return ""
    if not (info.outlet or info.promo or info.product):
        return "⚠️ Ma'lumot berilmadi: nuqta, aksiya va tovar yozilmagan — agentdan so'rang."
    return "Yetishmadi: " + ", ".join(LABEL[k][0].lower() for k in info.missing) if info.missing else ""


ASK = {
    "outlet": ("Nuqta kodi (UZ-…) yoki do'kon skrinshoti", "Код точки (UZ-…) или скриншот магазина"),
    "promo": ("Qaysi aksiya yoki skidka — nomi yoki foizi (masalan, «Strong 13%»)",
              "Какая акция или скидка — название или процент (например, «Strong 13%»)"),
    "product": ("Qaysi tovarda chiqmayapti (nomi) yoki zakaz skrinshoti",
                "На какой товар не выходит (название) или скриншот заказа"),
    "territory": ("Hududingiz va pozivnoy (masalan, «Samarqand SR4»)",
                  "Ваша территория и позывной (например, «Самарканд SR4»)"),
}
LABEL = {"outlet": ("Nuqta", "Точка"), "promo": ("Aksiya", "Акция"), "product": ("Tovar", "Товар"),
         "territory": ("Hudud", "Территория")}


def ask_text(info, lang="uz", owner=""):
    ru = lang == "ru"
    head = "Чтобы проверить акцию, напишите одним сообщением:" if ru else "Aksiyani tekshirish uchun bitta xabarda yozing:"
    lines = [f"{i}. {ASK[k][1 if ru else 0]}" for i, k in enumerate(info.missing, 1)]
    tail = (f"Получив данные, {owner} проверит." if ru else f"Ma'lumot kelgach, {owner} tekshiradi.") if owner else ""
    return "\n".join([head, *lines, *(["", tail] if tail else [])])


def summary_text(info, lang="uz", owner=""):
    ru = lang == "ru"
    shot = "скриншот" if ru else "skrinshot"
    rows = []
    for k in ("outlet", "promo", "product", "territory"):
        if k == "product" and info.intent == "add" and not info.product:
            continue
        v = getattr(info, k)
        v = shot if v == "skrinshot" else v
        rows.append(f"• {LABEL[k][1 if ru else 0]}: {v or ('не указано' if ru else 'ko‘rsatilmagan')}")
    # oxiridagi «Savolingiz qabul qilindi. Javob beradi: @mas'ul» — runner'ning odamga uzatish xabari qo'shadi
    head = "🎁 Запрос по акции — будет проверен в 1С:" if ru else "🎁 Aksiya so‘rovi — 1C'da tekshiriladi:"
    return "\n".join([head, *rows])


def _t(lang, uz, ru):
    return ru if lang == "ru" else uz


def check(info, text="", ocr="", lang="uz", group=""):
    """1C tekshiruvi (KOORDINATSIYA 3c b, 1C_API_AVTO_SAVOLLAR §4.2) — faqat aniq faktlar: TT 1C'da yopilganmi, TT turi
    (FOOD; aksiya turi Strong/Elit bilan mos kelmasa — shu aytiladi), aksiya tovari hech qaysi omborda yo'qmi. «1C'da
    to'g'ri, skrinshot eski» xulosasi 1C dasturchisining `promo-check` (R2) so'rovisiz aytilmaydi. Matn yoki None."""
    from onec import outlets as tt, stock
    from onec.orders import bases
    from .engine import fold
    full = f"{text or ''}\n{ocr or ''}"
    lines = []
    want = (KIND_RX.search(fold(info.promo or "")) or KIND_RX.search(fold(text or "")))
    want = kind_name(want.group(1)) if want else ""  # «strongu» -> «Strong»
    base = tt.base_hint(group)  # bir UZ raqami FOOD va NONFOOD'da turli TT — guruh brendidan baza
    for num in tt.nums(full)[:2]:
        found = tt.find(num, base)
        for conn, guid, name in found:
            where = f" ({conn.code})" if len(found) > 1 else ""
            if tt.closed(name):
                lines.append(_t(lang, f"❗ TT «{name}» 1C'da ({conn.code}) yopilgan — aksiya ishlamaydi.",
                                f"❗ ТТ «{name}» в 1С ({conn.code}) закрыта — акция не работает."))
                continue
            kinds = tt.types(conn, guid)
            if kinds:
                line = _t(lang, f"• TT «{name}»{where} turi 1C'da: {', '.join(kinds)}",
                          f"• Тип ТТ «{name}»{where} в 1С: {', '.join(kinds)}")
                if want and not any(want[:4].lower() in fold(k) for k in kinds):
                    line += _t(lang, f" — «{want}» emas (aksiya turi bilan mos kelmasa, chegirma chiqmaydi)",
                               f" — не «{want}» (если тип не подходит под акцию, скидка не выходит)")
                lines.append(line)
    for conn in bases():
        data = stock._data(conn)
        if data is None:
            continue
        cat, stocks, _whs = data
        for c in stock.products_in(full, cat)[:2]:
            code, name, _brand, _art = cat["items"][c]
            if not stocks.get(c):
                lines.append(_t(lang, f"📦 {name} ({code}) 1C'da hech qaysi omborda yo'q (0) — aksiya tovari qoldig'i yo'q.",
                                f"📦 {name} ({code}) в 1С нет ни на одном складе (0) — остатка акционного товара нет."))
    if not lines:
        return None
    return _t(lang, "1C tekshiruvi:", "Проверка в 1С:") + "\n" + "\n".join(lines)
