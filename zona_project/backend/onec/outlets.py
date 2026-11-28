"""Savdo nuqtasi (TT) 1C'dan: yopilganmi va turi (KOORDINATSIYA 3c b, 1C_API_AVTO_SAVOLLAR §4.2).

- `outlets` (FOOD 49k, NONFOOD 39k TT; 8–9 s, 17–20 MB) — sutkada fonda; keshda faqat {UZ raqami: [GUID, nom]}.
  Nomida «Закрыто» — TT 1C'da yopilgan.
- `updates_inf_outlets` (GUID) — TT turi («C», «Традиционная база»…). FOOD'da ishlaydi, NONFOOD'da `null` (28.11) —
  savolda jonli (~1–2 s), 6 soat kesh. Faqat o'qish."""
import logging
import re

from django.core.cache import cache

from .client import Client, OneCError
from .orders import bases

log = logging.getLogger("onec")

TTL, TYPE_TTL = 26 * 3600, 6 * 3600
UZ_RX = re.compile(r"(?<![\w])(?:UZ|УЗ)[ \-]?0*(\d{1,9})(?![\d])", re.I)


def nums(text):
    """«UZ-00002064», «UZ-000010703», «uz 2064» -> ["2064", "10703"] (bazalarda nol soni har xil)."""
    return list(dict.fromkeys(m.group(1) for m in UZ_RX.finditer(text or "")))[:3]


def warm():
    n = 0
    for conn in bases():
        try:
            rows = Client(conn, background=True).query("outlets")
        except OneCError as e:
            log.warning("1C outlets (%s): %s", conn.code, e)
            continue
        data = {}
        for r in rows or []:
            m = UZ_RX.search((r.get("outlet_code") or "").strip())
            if m and r.get("outlet_id"):
                data[m.group(1)] = [r["outlet_id"], " ".join((r.get("name") or "").split())]
        cache.set(f"onec:outlets:{conn.code}", data, TTL)
        n += 1
    return n


def closed(name):
    return bool(re.search(r"закрыт|yopilgan", name or "", re.I))


def find(num, base=None):
    """[(baza, GUID, nom)] — shu UZ raqami bo'yicha (kesh isitilmagan bo'lsa — []). Bir raqam FOOD va NONFOOD'da turli TT
    bo'lishi mumkin: base (guruh brendidan) berilsa va u bazada bor bo'lsa — faqat o'sha."""
    out = []
    for conn in bases():
        data = cache.get(f"onec:outlets:{conn.code}") or {}
        if num in data:
            out.append((conn, data[num][0], data[num][1]))
    if base and any(c.code == base for c, _g, _n in out):
        out = [x for x in out if x[0].code == base]
    return out


_GROUP_STOP = {"rop", "region", "target", "protarget", "pro", "filial", "filiallar", "filialy", "tashkent", "toshkent",
               "dobavleniya", "dobavlenie", "tochek", "tochki", "zapusk", "novoy", "bazy", "star", "group", "food", "nonfood",
               "podderjka", "merchendayzeri"}


def _words(s):
    from support.engine import fold
    return {w for w in re.findall(r"[a-z0-9]+", re.sub(r"['’`]", "", fold(s or ""))) if len(w) >= 3}


def base_hint(group_title):
    """Guruh nomidagi brend -> 1C bazasi («LOREAL ROP» -> nonfood: brend «L'Oreal Paris»; «MDLZ ROP» -> food: «MDLZ
    оборудование»; «COSMOPROF-EVELIN ROP» -> nonfood: «Eveline») yoki None (aniqlanmadi / ikkala bazada)."""
    words = _words(group_title) - _GROUP_STOP
    if not words:
        return None
    hits = []
    for conn in bases():
        brand_words = set().union(*[_words(n) for n in (cache.get(f"onec:brands:{conn.code}") or {})] or [set()])
        if any(g == b or (len(g) >= 4 and len(b) >= 4 and (b.startswith(g) or g.startswith(b)))
               for g in words for b in brand_words):
            hits.append(conn.code)
    return hits[0] if len(hits) == 1 else None


def types(conn, guid):
    """TT turlari nomlari (FOOD) yoki [] (NONFOOD / 1C javob bermadi)."""
    key = f"onec:outlet-type:{conn.code}:{guid}"
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        r = Client(conn).query("updates_inf_outlets", outlet_id=guid)
    except OneCError as e:
        log.info("1C updates_inf_outlets (%s): %s", conn.code, e)
        return []
    block = (r or {}).get("outlet_types") if isinstance(r, dict) else None
    items = (block or {}).get("outlet_types") if isinstance(block, dict) else block
    names = [x.get("outlet_type_name") for x in items or [] if isinstance(x, dict) and x.get("outlet_type_name")]
    cache.set(key, names, TYPE_TTL)
    return names
