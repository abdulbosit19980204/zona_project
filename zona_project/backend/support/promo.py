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

PROMO_RX = re.compile(r"aktsi|aksi|akci|aktci|skid|chegirm|prom[oa]|bonus|\d{1,2}\s?%")  # «25 % бермитти» ham
ADD_RX = re.compile(r"(yoq|qosh|kosh|kush|qush|och|qoy|koy|kuy|postav|podkly|dobav|vklyuch|otkro|nastro|ulab|ula)\w*|"
                    r"\b(mojno|nujn\w*|kerak|kere|bering\w*|berin\w*|ber|dayte|daite|proshu|prosim)\b")
# ma'lumot so'rovi (aksiya shartlari, ro'yxati, muddati, natijasi, yangi aksiya taklifi) — aniq holat emas, oddiy oqim
INFO_RX = re.compile(r"shart|qanday|qachon|royxat|ro'yxat|spisok|uslovi|kakie|kakaya|kogda|srok|muddat|natij|hisobot|"
                     r"otchet|kpi|\byangi\b|\bnov\w*")
NOT_WORK_RX = re.compile(r"chiqma|chikma|ishlama|ishlamay|bermay|bermit|bermat|ochilma|qoshilma|koshilma|kushilma|"
                         r"qushilma|tushma|ne vixod|ne rabota|ne otobraj|ne primen|ne poyav|ne vidn|\bnet\b|\bnetu\b|\byoq\b|"
                         r"otklyuch|propal|ne pokaz|ne prixod")
PERCENT_RX = re.compile(r"\d{1,2}(?:[.,]\d)?\s?%")
KIND_RX = re.compile(r"\b(strong|elit|elite|loyal\w*|vip|premium|yubiley\w*|max\s?fun|stronga|streng)\b")
QUOTED_RX = re.compile(r"[«\"“]([^»\"”\n]{2,60})[»\"”]")
TERRITORY_RX = re.compile(r"(?<![\w])(sr|ps|mr|tp|k|jn|nf|f)[\s.\-№]?\d{1,2}(?![\d])")
PRODUCT_RX = re.compile(r"(?:\bna|\bdlya|\bpo)\s+(?!tochk|tt\b|magaz|klient|kilent|eto|etu|etoy|vse|nix|skid|akts|aktsi|promo)\w{3,}|"
                        r"\b(?!klient|kilent|klent|nuqta|tochk|dukon|dokon|magaz|skid|aksi|akts|akci|chegir|promo|shu\b|bu\b|"
                        r"men\b|biz\b|agent|sizl|ular)\w{3,}\s?ga\b")


@dataclass
class Info:
    intent: str = ""                       # "add" — aksiyani yoqish/qo'shish; "broken" — chiqmayapti/ishlamayapti
    outlet: str = ""                       # UZ-kod / STIR yoki "skrinshot"
    promo: str = ""                        # «Strong 13%», «Max Fun» ...
    territory: str = ""                    # «Samarqand SR4» yoki kartadagi hudud
    product: str = ""                      # tovar yoki "skrinshot"
    missing: list = field(default_factory=list)


def _region(folded):
    from .engine import REGION_STEMS
    return next((w for w in re.findall(r"[a-z']{4,}", folded) if w.startswith(REGION_STEMS)), "")


def analyse(text, ocr="", has_photo=False, asker=None):
    """Savol (matn + qo'shimcha xabarlar) va skrinshot matnidan aksiya so'rovining ma'lumotlari, yoki None — bu aksiya
    so'rovi emas (aksiya shartlari, ro'yxati, yangi aksiya taklifi va h.k. — oddiy oqim)."""
    from prbc.outlets import find_ids
    from .engine import fold
    t = fold(text or "")
    o = fold(ocr or "")
    if not PROMO_RX.search(t):
        return None
    broken = bool(NOT_WORK_RX.search(t))
    add = bool(ADD_RX.search(t)) and not broken and not INFO_RX.search(t)
    if not (add or broken):
        return None
    info = Info(intent="broken" if broken else "add")
    ids = find_ids(f"{text or ''}\n{ocr or ''}")
    info.outlet = ", ".join(ids) or ("skrinshot" if has_photo else "")
    m = QUOTED_RX.search(text or "")
    bits = [x.group(0) for x in PERCENT_RX.finditer(t)][:2] + [x.group(1) for x in KIND_RX.finditer(t)][:2]
    if not bits:
        bits = [x.group(0) for x in PERCENT_RX.finditer(o)][:1] + [x.group(1) for x in KIND_RX.finditer(o)][:1]
    info.promo = (m.group(1) if m else " ".join(dict.fromkeys(bits))).strip()
    terr = TERRITORY_RX.search(t)
    region = _region(t)
    info.territory = " ".join(x for x in (region.capitalize() if region else "", terr.group(0).upper() if terr else "")
                              if x).strip()
    sp = getattr(asker, "staff_person", None) if asker is not None and getattr(asker, "staff_person_id", None) else None
    if not info.territory and sp is not None and sp.territory and sp.role not in ("SVR", "RSM", "ASM", "ROP"):
        info.territory = sp.territory  # savol beruvchi agentning o'z kartasidagi hudud — so'ralmaydi
    if info.intent == "broken":
        p = PRODUCT_RX.search(t)
        info.product = p.group(0).strip() if p else ("skrinshot" if has_photo else "")
    info.missing = [k for k in ("outlet", "promo", "product", "territory")
                    if not getattr(info, k) and (k != "product" or info.intent == "broken")]
    return info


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
        if k == "product" and info.intent != "broken":
            continue
        v = getattr(info, k)
        v = shot if v == "skrinshot" else v
        rows.append(f"• {LABEL[k][1 if ru else 0]}: {v or ('не указано' if ru else 'ko‘rsatilmagan')}")
    # oxiridagi «Savolingiz qabul qilindi. Javob beradi: @mas'ul» — runner'ning odamga uzatish xabari qo'shadi
    head = "🎁 Запрос по акции — будет проверен в 1С:" if ru else "🎁 Aksiya so‘rovi — 1C'da tekshiriladi:"
    return "\n".join([head, *rows])


def check(info):
    """1C tekshiruvi (3e tayyor bo'lgach): (sabab matni yoki None). Hozircha — None (tekshiruv yo'q)."""
    return None
