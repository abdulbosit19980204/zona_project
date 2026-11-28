"""Agent marshruti 1C'dan (KOORDINATSIYA 1C-4): «agentda 19 nuqta o'rniga 4», «marshrut kunlar bo'yicha emas» — 1C
`plan-visits` (marshrut nomi = pozivnoy: «3.4 Fergana SR1», «1 Ташкент Д-7 VS»; hafta kunlari bo'yicha nuqtalar soni,
davriyligi har hafta / juft / toq) — 1C_API_AVTO_SAVOLLAR §7.4.

Agent: savol matnidagi pozivnoy («Нукус Sr1», «Андижон ср2») yoki savol beruvchi agentning kartasidagi hudud («SR2
Tashkent») — shahar va kod (SR2, Д-7, К-11) bir xil bo'lgan yagona marshrut. Supervayzer agent haqida so'rasa — matndan.
Ro'yxat (~5–7 s, 1–2 MB) 6 soat keshda (fonda isitiladi). Faqat o'qish."""
import logging
import re

from django.core.cache import cache
from django.utils import timezone

from .client import Client, OneCError
from .orders import bases

log = logging.getLogger("onec")

TTL = 6 * 3600
CODE_RX = re.compile(r"(?<![a-z0-9])(sr|ps|mr|tp|d|k|x|kh|h)[\s.\-№]?(\d{1,2})(?![0-9])")
WEEK = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DAY = {"monday": ("Du", "Пн"), "tuesday": ("Se", "Вт"), "wednesday": ("Chor", "Ср"), "thursday": ("Pay", "Чт"),
       "friday": ("Ju", "Пт"), "saturday": ("Sha", "Сб"), "sunday": ("Yak", "Вс")}


def _t(lang, uz, ru):
    return ru if lang == "ru" else uz


# bir shahar — turli yozuv (o'zbekcha / ruscha / inglizcha): bitta kalitga
CANON = {"toshkent": "tashkent", "samarq": "samark", "buxor": "bukhar", "buxar": "bukhar", "fargon": "fergan",
         "navoiy": "navoi", "xorezm": "xorazm", "khorezm": "xorazm", "urgench": "urganch", "karshi": "qarshi",
         "termez": "termiz", "dzhizak": "jizza", "kokand": "qoqon", "margilan": "margilon", "chirchik": "chirchiq",
         "almalyk": "olmaliq", "karakalp": "qoraqalp", "kashka": "qashqa", "surkhan": "surxon", "chilonzor": "chilanzar",
         "yunusabad": "yunusobod", "yakkasaray": "yakkasaroy"}


def key_of(text):
    """Pozivnoy -> (shahar, kod) yoki None: «3.4 Fergana SR1» -> ("fergan", "sr1"), «Нукус Sr1» -> ("nukus", "sr1")."""
    from support.engine import REGION_STEMS, fold
    t = fold(text or "")
    m = CODE_RX.search(t)
    if not m:
        return None
    letter = {"kh": "x", "h": "x"}.get(m.group(1), m.group(1))
    stem = next((s for w in re.findall(r"[a-z']{4,}", t) for s in REGION_STEMS if w.startswith(s)), "")
    stem = CANON.get(stem, stem)
    return (stem, f"{letter}{int(m.group(2))}") if stem else None


def routes(conn):
    """{marshrut nomi: [(hafta kuni, nuqtalar, davriylik), ...]} — 6 soat kesh; None — 1C javob bermadi."""
    k = f"onec:plan-visits:{conn.code}"
    hit = cache.get(k)
    if hit is not None:
        return hit
    return _fetch(conn, background=False)


def _fetch(conn, background):
    try:
        rows = Client(conn, background=background).query("plan-visits")
    except OneCError as e:
        log.warning("1C plan-visits (%s): %s", conn.code, e)
        return None
    data = {(r.get("name") or "").strip(): [(v.get("weekday"), len(v.get("outlet_ids") or []), v.get("periodicity") or "every")
                                           for v in r.get("visits") or []] for r in rows or [] if r.get("name")}
    cache.set(f"onec:plan-visits:{conn.code}", data, TTL)
    return data


def warm():
    return sum(1 for conn in bases() if _fetch(conn, background=True) is not None)


def find(key):
    """[(baza, marshrut nomi, kunlar)] — shu shahar va kod bo'yicha; bir nechta bo'lsa — hammasi (ko'pi bilan 2)."""
    out = []
    for conn in bases():
        data = routes(conn)
        for name, days in (data or {}).items():
            if key_of(name) == key:
                out.append((conn.code, name, days))
    return out[:2]


def card(found, lang="uz", today=None):
    today = today or timezone.localdate()
    wd = WEEK[today.weekday()]
    even = today.isocalendar()[1] % 2 == 0
    lines = []
    for _code, name, days in found:
        parts, today_n = [], 0
        for day, n, per in days:
            label = DAY.get(day, (day, day))[1 if lang == "ru" else 0]
            if per == "even":
                label += _t(lang, " (juft hafta)", " (чётн.)")
            elif per == "odd":
                label += _t(lang, " (toq hafta)", " (нечётн.)")
            parts.append(f"{label} {n}")
            if day == wd and (per == "every" or (per == "even") == even):
                today_n += n
        lines.append(_t(lang, f"🗺 1C'da «{name}» marshruti: {', '.join(parts) or 'kunlar yo‘q'}. "
                              f"Bugun ({DAY[wd][0]}) — {today_n} nuqta.",
                        f"🗺 В 1С маршрут «{name}»: {', '.join(parts) or 'дней нет'}. Сегодня ({DAY[wd][1]}) — {today_n} точек."))
    lines.append(_t(lang, "Ilovada shundan kam ko'rinsa — sinxronlang; 1C'dagi son kam bo'lsa — supervayzer marshrut hujjatini "
                          "to'g'rilaydi.",
                    "Если в приложении меньше — синхронизируйте; если мало в 1С — супервайзер исправит документ маршрута."))
    return "\n".join(lines)


def handle(text, user=None, lang="uz"):
    """Karta matni yoki "" (1C ulanmagan / agent aniqlanmadi / marshrut topilmadi). Faqat marshrut savolida chaqiriladi."""
    if not bases():
        return ""
    key = key_of(text)
    if key is None and user is not None and getattr(user, "staff_person_id", None):
        sp = user.staff_person
        if sp.role not in ("SVR", "RSM", "ASM", "ROP") and sp.territory:
            key = key_of(sp.territory)
    if key is None:
        return ""
    found = find(key)
    return card(found, lang) if found else ""
