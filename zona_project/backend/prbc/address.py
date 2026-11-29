"""«Tuman / viloyat tanlab bo'lmayapti», «район не выбирается», «manzil aniqlanmayapti» — agent yuborgan lokatsiya
bo'yicha PRBC manzil aniqlagichi viloyat va tumanni aytadi (KOORDINATSIYA 3d P6 / T5).

PRBC: ``POST /integrations/addressing/resolve/ {lat, lon, locale}`` — faqat aniqlaydi, hech narsa yozmaydi (koordinata
O'zbekiston chegaralari bo'yicha viloyat/tumanga). Lokatsiya yo'q bo'lsa — bot bir marta so'raydi («📎 → Joylashuv»,
do'kon ichida). Natija aniq bo'lmasa (unmatched / error) — javob berilmaydi, oddiy oqim."""
import logging
import re
import threading
import time
from dataclasses import dataclass

from .client import PrbcError
from .existing import _client

log = logging.getLogger("prbc")

ADDR_RX = re.compile(
    r"(tuman|viloyat|район|област|manzil|адрес)\w*\W{0,3}.{0,25}"
    r"(tanlab\s+bo.?lma|tanlanma|tanlay\s+olma|topilma|aniqlanma|не\s+выбира|не\s+могу\s+выбрать|"
    r"не\s+определя|не\s+находит|нет\s+в\s+списке|ro.?yxatda\s+yo.?q)|"
    r"(tanlab\s+bo.?lma\w*|не\s+могу\s+выбрать|не\s+выбирается)\W{0,3}.{0,20}(tuman|viloyat|район|област)", re.I)
COORD_RX = re.compile(r"maps\.google\.com/\?q=(-?\d{1,2}\.\d{3,}),\s*(-?\d{1,3}\.\d{3,})|"
                      r"(?<![\d.])(3[7-9]|4[0-6])\.(\d{4,})\s*,\s*(5[5-9]|6\d|7[0-3])\.(\d{4,})(?![\d.])")
TTL = 600

_cache: dict = {}
_lock = threading.Lock()


@dataclass
class Result:
    kind: str     # "ask" | "card"
    text: str
    note: str = ""


def _t(lang, uz, ru):
    return ru if lang == "ru" else uz


def is_question(text, ocr=""):
    return bool(ADDR_RX.search(text or ""))  # faqat savol matni: PRBC forma skrinshotida «Район» doim yoziladi


def coords(text):
    """Matndagi birinchi koordinata (Telegram lokatsiyasi — «📍 Lokatsiya: … maps.google.com/?q=lat,lon» yoki
    «41.311, 69.240») -> (lat, lon) yoki None. Faqat O'zbekiston atrofi (37–46, 55–73)."""
    m = COORD_RX.search(text or "")
    if not m:
        return None
    if m.group(1):
        lat, lon = float(m.group(1)), float(m.group(2))
    else:
        lat, lon = float(f"{m.group(3)}.{m.group(4)}"), float(f"{m.group(5)}.{m.group(6)}")
    if not (37 <= lat <= 46 and 55 <= lon <= 74):
        return None
    return round(lat, 6), round(lon, 6)


def resolve(lat, lon, lang="uz", client=None):
    """PRBC javobi (dict) yoki None."""
    key = (lat, lon, lang)
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < TTL:
            return hit[1]
    client = client or _client()
    if client is None:
        return None
    try:
        r = client.post("/integrations/addressing/resolve/",
                        {"lat": f"{lat:.6f}", "lon": f"{lon:.6f}", "locale": "ru" if lang == "ru" else "uz"})
    except PrbcError as e:
        log.info("addressing/resolve: %s", e)
        return None
    if not isinstance(r, dict):
        return None
    with _lock:
        _cache[key] = (time.time(), r)
    return r


def card(r, lang="uz"):
    """Viloyat / tuman aniq bo'lsa — matn; aks holda ''."""
    if not r or r.get("status") not in ("matched", "partial", "review", "conflict"):
        return ""
    c = r.get("classification") or {}
    comp = r.get("components") or {}
    region = c.get("region_name") or comp.get("region") or ""
    district = c.get("district_name") or comp.get("district") or ""
    if not region and not district:
        return ""
    lines = [_t(lang, "📍 Yuborgan lokatsiyangiz bo'yicha (PRBC manzil aniqlagichi):",
                "📍 По вашей геолокации (определитель адресов PRBC):")]
    if region:
        lines.append(_t(lang, f"• Viloyat: {region}", f"• Область: {region}"))
    if district:
        lines.append(_t(lang, f"• Tuman: {district}", f"• Район: {district}"))
    street = c.get("street") or comp.get("street") or ""
    if street:
        lines.append(_t(lang, f"• Ko'cha: {street}", f"• Улица: {street}"))
    if r.get("status") == "conflict" or (c.get("conflict") or {}):
        lines.append(_t(lang, "⚠️ Nuqta ikki hudud chegarasida — ro'yxatdan eng yaqinini tanlang.",
                        "⚠️ Точка на границе двух районов — выберите ближайший из списка."))
    lines.append(_t(lang, "👉 Arizada shu viloyat va tumanni tanlang. Ro'yxatda bo'lmasa — do'kon ichida turib 📍 tugmasi bilan "
                          "joylashuvni yangilang, manzil o'zi to'ladi.",
                    "👉 Выберите в заявке эту область и район. Если их нет в списке — обновите геолокацию кнопкой 📍, "
                    "стоя внутри магазина, адрес заполнится сам."))
    return "\n".join(lines)


def ask_text(lang="uz"):
    return _t(lang, "Tumanni aniqlab beraman — do'kon ichida turib lokatsiyangizni yuboring (📎 → Joylashuv).",
              "Определю район — отправьте геолокацию, стоя внутри магазина (📎 → Геопозиция).")


def handle(text, ocr="", lang="uz", asked=False, client=None):
    """Result yoki None (bu holat emas / PRBC aniqlay olmadi — oddiy oqim). text — savol va uning davomi (lokatsiya)."""
    if not is_question(text, ocr):
        return None
    pt = coords(text)
    if pt is None:
        return None if asked else Result("ask", ask_text(lang), "tuman: lokatsiya so'raldi")
    txt = card(resolve(*pt, lang=lang, client=client), lang)
    if not txt:
        return None
    return Result("card", txt, f"PRBC manzil: {pt[0]:.3f},{pt[1]:.3f}")
