"""Qoldiq va tovar 1C'dan (KOORDINATSIYA 1C-1 + 1C-3): umumiy kesh + ikki savol turi.

1C-1 «Заказ не оформлен: на складе «0.1 L'Oreal» недостаточно остатка … №ГО0009829» / «Not enough stock … Артикул: …» —
skrinshotdagi ombor va tovar bo'yicha hozirgi qoldiq (§7.1).
1C-3 «tovar programmada yo'q / chiqmayapti» — tovar (kod, artikul yoki nomi) qaysi omborlarda qancha bor; ombor aniq bo'lsa
— narxi ham (narx 0 bo'lsa tovar ilovada chiqmaydi) (§7.2).

Kesh (Redis, umumiy): qoldiq — barcha omborlar (`stocks`, NONFOOD ~30 s / 2,8 MB), soatiga fonda; katalog (eng ko'p
qoldiqli ombor bo'yicha `products`, ~1–4 s), omborlar va brendlar — sutkada. Savolda faqat ombor narxi jonli (bitta
brend, kichik so'rov). Faqat o'qish."""
import logging
import re
import threading

from django.core.cache import cache

from .client import Client, OneCError
from .orders import bases

log = logging.getLogger("onec")

STOCK_TTL, CAT_TTL, PRICE_TTL = 2 * 3600, 26 * 3600, 6 * 3600
LAT = str.maketrans({"А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T",
                     "Х": "X", "Г": "G", "№": "N", "У": "Y"})
CODE_RX = re.compile(r"(?<![A-Z0-9])((?:N|H)?G[0-9O]{7,9}|F[0-9O]{9}|N[0-9O]{9,10})(?![A-Z0-9])")
ART_RX = re.compile(r"(?:артикул|artikul|арт\.?)\s*[:№]?\s*([A-Za-zА-Яа-я0-9\-]{4,20})", re.I)
WH_RX = re.compile(r"(?:на\s+складе|складе|omborida|ombor)\s*[«\"“]([^»\"”\n]{2,40})[»\"”]", re.I)
SHORT_RX = re.compile(r"недостаточно\s+остат|not\s+enough\s+stock|остатк\w*\s+не\s+хват|qoldiq\w*\s+yetma", re.I)
PRODUCT_RX = re.compile(r"tovar|товар|mahsulot|продукт|артикул|artikul|позици", re.I)
MISSING_RX = re.compile(r"chiqma|chikma|ko.?rinma|korinma|\byo.?q\b|\bнет\b|нету|не\s+(вид|отобр|показ|выход|наход)|отсутств|"
                        r"пропал|tushma", re.I)
# AN65 (PM 12.12 10:00): 30221 «Можете этот заказ удалить что бы товар мне показывалась в остатках» — zakazni o'chirish so'rovi, qoldiq
# savoli emas (bot qoldiqni yozib bergan edi). «Заказ отменен» (holat savoli) — bu emas
ORDER_DELETE_RX = re.compile(
    r"(?i)(заказ|zakaz|заказни|буюртма|buyurtma)\w*[\s\S]{0,40}?(удал(и|ит|я)\w*|отмени(те|ть)|o.?chir(ib|ing|ish|vor)\w*|"
    r"учир(иб|инг|иш|вор)\w*|ўчир(иб|инг|иш)\w*|bekor\s*qil(ing|ib|ish)|бекор\s*[қк]ил(инг|иб|иш))|"
    r"(удали(те|ть)|отмени(те|ть)|o.?chirib|учириб|ўчириб|bekor\s*qiling)[\s\S]{0,25}?(заказ|zakaz|буюртма|buyurtma)")


def order_delete(text):
    """Agent zakazni o'chirish / bekor qilishni so'rayapti (AN65) — qoldiq tekshiruvi ishlamaydi, savol mas'ulga."""
    return bool(ORDER_DELETE_RX.search(text or ""))


_warming = threading.Lock()


def norm(code):
    """1C tovar kodi / artikuli -> solishtirish shakli: kirill o'xshash harflar lotinga, «№»→N, raqamlar orasidagi O→0."""
    s = (code or "").strip().upper().translate(LAT).replace(" ", "")
    return re.sub(r"(?<=\d)O|O(?=\d)", "0", s)


def _key(kind, conn):
    return f"onec:{kind}:{conn.code}"


# ------------------------------------------------------------------ kesh (fonda isitiladi)
def warm(force_catalog=False):
    """Fon (prbc_worker): qoldiq har chaqiruvda, katalog/omborlar/brendlar — keshda yo'q bo'lsa. Bir vaqtda bitta."""
    if not _warming.acquire(blocking=False):
        return 0
    try:
        n = 0
        for conn in bases():
            cl = Client(conn, background=True)
            try:
                rows = cl.query("stocks")
                stock = {}
                for r in rows or []:
                    q = r.get("quantity") or 0
                    if q > 0:
                        stock.setdefault(norm(r.get("product_id")), {})[r.get("warehouse_id")] = q
                cache.set(_key("stock", conn), stock, STOCK_TTL)
                if force_catalog or cache.get(_key("cat", conn)) is None:
                    whs = {w["warehouse_id"]: w["name"] for w in cl.query("warehouses") or [] if w.get("warehouse_id")}
                    brands = {b["name"]: b["brand_id"] for b in cl.query("brands") or [] if b.get("brand_id")}
                    top = max(((wh, sum(1 for v in stock.values() if wh in v)) for wh in whs), key=lambda x: x[1],
                              default=(None, 0))[0]
                    cat, arts = {}, {}
                    if top and brands:
                        for p in cl.query("products", warehouse_code=top, brands=list(brands.values())) or []:
                            c = norm(p.get("code"))
                            if c:
                                cat[c] = [p.get("code"), p.get("name") or "", p.get("brand") or "", p.get("article") or ""]
                                if p.get("article"):
                                    arts[norm(p["article"])] = c
                    cache.set(_key("wh", conn), whs, CAT_TTL)
                    cache.set(_key("brands", conn), brands, CAT_TTL)
                    cache.set(_key("cat", conn), {"items": cat, "arts": arts}, CAT_TTL)
                n += 1
            except OneCError as e:
                log.warning("1C qoldiq/katalog (%s): %s", conn.code, e)
        return n
    finally:
        _warming.release()


def _data(conn):
    cat = cache.get(_key("cat", conn))
    stock = cache.get(_key("stock", conn))
    whs = cache.get(_key("wh", conn))
    if cat is None or stock is None or whs is None:
        return None  # kesh hali isitilmagan — savolda 30 s kutib bo'lmaydi
    return cat, stock, whs


def price(conn, wh, brand_name, code):
    """Shu ombordagi narx (so'm) yoki None (topilmadi / 1C javob bermadi). Jonli: bitta brend — kichik so'rov, 6 soat kesh."""
    brands = cache.get(_key("brands", conn)) or {}
    guid = brands.get(brand_name)
    if not guid:
        return None
    key = f"onec:price:{conn.code}:{wh}:{guid}"
    table = cache.get(key)
    if table is None:
        try:
            rows = Client(conn).query("products", warehouse_code=wh, brands=[guid])
        except OneCError as e:
            log.info("1C narx (%s %s): %s", conn.code, wh, e)
            return None
        table = {norm(p.get("code")): p.get("base_price") or 0 for p in rows or []}
        cache.set(key, table, PRICE_TTL)
    return table.get(norm(code))


# ------------------------------------------------------------------ savoldan
def products_in(text, cat):
    """Matndan tovar(lar): kod, artikul, bo'lmasa nomi (barcha mazmunli so'zlari tovar nomida). Qaytaradi: [norm kod]."""
    t = re.sub(r"№\s*(?=[NН])", "", (text or "").upper()).translate(LAT)  # «№NГ…» — № ortiqcha; «№ГО…» — № = N
    found = [norm(m.group(1)) for m in CODE_RX.finditer(t)]
    found = [c for c in dict.fromkeys(found) if c in cat["items"]]
    for m in ART_RX.finditer(text or ""):
        c = cat["arts"].get(norm(m.group(1)))
        if c and c not in found:
            found.append(c)
    if found:
        return found[:3]
    from support.engine import meaningful, toks
    words = [w for w in meaningful(text or "") if len(w) >= 3 and not w.isdigit()]
    words = [w for w in words if not re.match(r"tovar|chiq|chik|korin|ko.?rin|programm|prilojen|ilova|net|yoq|sklad|ombor", w)]
    if len(words) < 2:
        return []
    hits = [c for c, (_code, name, brand, _a) in cat["items"].items()
            if all(w in set(toks(f"{name} {brand}")) for w in words)]
    return hits[:1] if len(hits) == 1 else []  # bir nechta mos — noaniq: kod so'raladi


def warehouse_in(text, whs):
    """Matn/skrinshotdagi ombor nomi («на складе «0.1 L'Oreal»») -> ombor kodi yoki None."""
    def same(s):  # OCR qatorni uzadi («0.1⏎L'Oreal») va apostrofni boshqacha o'qiydi (’ ‘ `)
        return " ".join(re.sub(r"[’‘`´]", "'", s or "").split()).lower()
    text = same(text)
    m = WH_RX.search(text)
    names = [m.group(1).strip()] if m else []
    for wid, name in whs.items():
        n = same(name)
        if n and (n in names or (len(n) >= 6 and n in text)):
            return wid
    return None


def _t(lang, uz, ru):
    return ru if lang == "ru" else uz


def is_shortage(text, ocr=""):
    return bool(SHORT_RX.search(f"{text or ''}\n{ocr or ''}"))


def is_missing_product(text):
    return bool(PRODUCT_RX.search(text or "") and MISSING_RX.search(text or ""))


def handle(text, ocr="", lang="uz", asked=False):
    """(matn, escalate) / ("ask", matn) / None. 1C ulanmagan yoki kesh isitilmagan — None (oddiy oqim)."""
    if order_delete(text):
        return None  # AN65: zakazni o'chirish so'rovi — qoldiq javobi emas
    shortage = is_shortage(text, ocr)
    if not shortage and not is_missing_product(text):
        return None
    full = f"{text or ''}\n{ocr or ''}"
    for conn in bases():
        data = _data(conn)
        if data is None:
            continue
        cat, stock, whs = data
        codes = products_in(full, cat)
        if not codes:
            continue
        wh = warehouse_in(full, whs)
        lines, escalate = [], False
        for c in codes:
            code, name, brand, _art = cat["items"][c]
            qty_by_wh = stock.get(c, {})
            if wh:
                qty = qty_by_wh.get(wh, 0)
                wname = whs.get(wh, wh)
                if shortage:
                    lines.append(_t(lang, f"📦 «{wname}» omborida {code} «{name}» hozir {qty} dona." + (
                        " Buyurtmadagi miqdorni shungacha kamaytiring (sovg'a ham hisoblanadi) yoki shu tovarsiz yuboring; "
                        "yetsa — ilovani sinxronlang va «Повторить отправку»." if qty else
                        " Boshqa sana yoki boshqa tovar tanlang; prixod bo'yicha — Saidabror."),
                        f"📦 На складе «{wname}» {code} «{name}» сейчас {qty} шт." + (
                        " Уменьшите количество до этого (подарки тоже считаются) или отправьте без этой позиции; если "
                        "хватает — синхронизируйте приложение и нажмите «Повторить отправку»." if qty else
                        " Выберите другую дату или товар; по приходу — Saidabror.")))
                    continue
                p = price(conn, wh, brand, code)
                if qty and p:
                    ps = f"{p:,}".replace(",", " ")
                    lines.append(_t(lang, f"✅ 1C'da to'g'ri: {name} ({code}) «{wname}» omborida {qty} dona, narxi {ps} so'm. "
                                          "Ilovada ko'rinmasa — ProTarget'ni sinxronlang; baribir chiqmasa — Pro-target.",
                                    f"✅ В 1С всё верно: {name} ({code}) на складе «{wname}» {qty} шт, цена {ps} сум. "
                                    "Если в приложении не видно — синхронизируйте ProTarget; не помогло — Pro-target."))
                elif qty and p == 0:
                    escalate = True
                    lines.append(_t(lang, f"⚠️ {name} ({code}) omborda bor ({qty}), lekin «{wname}» uchun 1C'da narx qo'yilmagan — "
                                          "narxsiz tovar ilovada chiqmaydi. Saidabror'ga uzatildi.",
                                    f"⚠️ {name} ({code}) на складе есть ({qty}), но для «{wname}» в 1С не задана цена — "
                                    "без цены товар в приложении не показывается. Передано Saidabror."))
                elif not qty:
                    escalate = True
                    lines.append(_t(lang, f"📦 {name} ({code}) «{wname}» omborida hozir 0 — prixod 1C'da hali o'tkazilmagan. "
                                          "Saidabror tekshiradi.",
                                    f"📦 {name} ({code}) на складе «{wname}» сейчас 0 — приход в 1С ещё не проведён. "
                                    "Проверит Saidabror."))
                else:
                    lines.append(_t(lang, f"📦 {name} ({code}) «{wname}» omborida {qty} dona.", f"📦 {name} ({code}) на складе «{wname}» {qty} шт."))
                continue
            top = sorted(qty_by_wh.items(), key=lambda x: -x[1])[:3]
            if top:
                where = ", ".join(f"«{whs.get(w, w)}» — {q}" for w, q in top)
                more = len(qty_by_wh) - len(top)
                lines.append(_t(lang, f"📦 {name} ({code}) qoldig'i 1C'da: {where}" + (f" va yana {more} ombor" if more > 0 else "")
                                + ". Filialingizni yozsangiz, narxini ham tekshiraman.",
                                f"📦 Остаток {name} ({code}) в 1С: {where}" + (f" и ещё {more} скл." if more > 0 else "")
                                + ". Напишите ваш филиал — проверю и цену."))
            else:
                escalate = True
                lines.append(_t(lang, f"📦 {name} ({code}) 1C'da hech qaysi omborda yo'q (0) — prixod o'tkazilmagan. Saidabror tekshiradi.",
                                f"📦 {name} ({code}) в 1С нет ни на одном складе (0) — приход не проведён. Проверит Saidabror."))
        if lines:
            from django.utils import timezone
            stamp = timezone.localtime().strftime("%H:%M")
            return "\n".join(lines) + "\n\n" + _t(lang, f"1C'da tekshirildi ({stamp}, qoldiq soatlik)",
                                                  f"Проверено в 1С ({stamp}, остатки ежечасно)"), escalate
    if asked or shortage:
        return None
    return "ask", _t(lang, "Tekshirishim uchun bitta xabarda yozing: tovar kodi (N…) yoki artikuli (yoki to'liq nomi) va filialingiz.",
                     "Чтобы проверить, напишите одним сообщением: код товара (N…) или артикул (или полное название) и ваш филиал.")
