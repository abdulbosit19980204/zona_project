"""Savol qaysi tizim haqida: ILOVA (muammo qayerda ko'rindi) va MANBA (xato qaysi tizimdan chiqdi), TOIFA.

Agentlar turli dasturlar bilan ishlaydi: Telegram'dagi PRBC mini-ilovasi, mobil ProTarget, 1C. Bir xil "aksiya
ishlamayapti" ProTarget'da ko'rinishi, lekin sababi 1C'da (aksiya 1C'da sozlanmagan) bo'lishi mumkin — javob ham,
mas'ul ham shunga qarab farq qiladi. Bu yerda — tez qoidalar (skrinshot matni, savol matni, tanilgan yozuv sarlavhasi);
aniqroq belgini AI tahlili qo'yadi (ai_review.label_questions), xodim panelda tuzatishi mumkin.
"""
import re

APPS = ("prbc", "protarget", "1c", "telegram", "other")
ORIGINS = ("1c", "prbc", "protarget", "telegram", "network", "user", "other")
CATEGORIES = ("client", "prbc_outlet", "delivery", "price", "order", "promo", "payment", "product", "stock", "visit", "login", "route",
              "report", "sync", "network", "onec_error", "other")

APP_RX = {
    "prbc": re.compile(r"(?<!\w)(prbc|прбц|рвс\b|мини-приложени|mini.?app|savdo nuqtasi so.ro|so.rovni ochish|"
                       r"awaiting approval|outlet created in 1c|marshrutga qo.shildi|команды продаж|sotuv jamoa)", re.I),
    "protarget": re.compile(r"(pro.?target|протаргет|визиты|корзин|геотег|радиус активной зоны|active visit|"
                            r"inactive user account|торговая точка .{0,80}модерац|новая торговая точка|"
                            r"синхронизир|начать визит|tashrif|vizit|ведутся техническ|технически\w* работ)", re.I),
    "1c": re.compile(r"(1с:предприят|1c:enterprise|конфигураци|проведени[ея] документ|1[сc] (da|de|ga)\b|"
                     r"в 1[сc]\b|1[сc]['’]?da)", re.I),
    "telegram": re.compile(r"(telegram|телеграм)", re.I),
}
ORIGIN_RX = [
    ("1c", re.compile(r"(1[сc] не принял|1[сc]['’]?da allaqachon|allaqachon bor|уже есть в 1[сc]|"
                      r"данные контрагента не получены|контрагент.{0,40}(не найден|не получен)|"
                      r"остат|ostatka|qoldiq|склад|sklad|nonfood|dms\b|1[сc] (xato|ошибк))", re.I)),
    ("network", re.compile(r"(vpn|internet|интернет|связ[ьи] нет|нет связи|сервер (недоступ|vaqtincha)|"
                           r"server vaqtincha|timeout|тайм-аут|aloqa yo.q|uzildi)", re.I)),
    ("user", re.compile(r"(парол|parol|неверн(ый|ые) (логин|данные)|noto.g.ri kirit|не заполнен|"
                        r"to.ldirilmagan|обязательное поле|majburiy maydon)", re.I)),
]
CAT_RX = [
    # 17.12 (30883): «sikidka», «skitka», «сикидка», «скитка» — og'zaki imlo ham skidka (60 kunda 8 tadan 3 tasi «order» bo'lib ketgan)
    ("promo", r"aksiya|акци|s[iy]?kid[kg]|s[iy]?kitk|с[иы]?кид[кг]|с[иы]?китк|bonus|бонус|promo"),
    # «chek» faqat alohida so'z: korxona nomidagi «MAS'ULIYATI CHEKLANGAN JAMIYAT» to'lov emas (28.11 xato)
    ("payment", r"akt ?sver|акт ?свер|сверк|sverk|perechisl|перечисл|причисл|prichisl|рассроч|rassroch|rasroch|"
                r"безнал|нақд|naqd|to.lov|оплат|kassa|касс|(?<!\w)chek(?!\w)|(?<!\w)чек(?!\w)"),
    # yetkazib berish (dostavka marshruti, dostavshik) va akt sverka — Saidabror (KB #2371, #356; 28.11 vazifasiz qolgan)
    ("delivery", r"dostav|достав|yetkazib ber|етказиб бер|delivery\s+routes?|warehouse\s+mapping"),  # AN60: inglizcha 1C xatosi
    # narx o'zgardi / eski narx — 1C tomoni (Saidabror, KB #2436); «sinxron qiling» bo'lsa ham sync (Pro-target) emas (0m c)
    ("price", r"(?<!\w)(narx\w*|нарх\w*|цен(а|ы|у|е|ой|ам|ах|ами)?|прайс\w*|prays\w*)(?!\w)"),
    ("order", r"zakaz|заказ|buyurtma|корзин|savat"),
    ("client", r"klient|клиент|контрагент|торгов\w* точк|savdo nuqta|nuqta|outlet|stir|инн\b|magazin|магазин|do.kon"
               r"|(?<!\w)(тт|tt|т\.т\.?)(?!\w)|точк|tochk"
               r"|подключ|podkl|padkl|patkl|дукон|dukon"),  # ProTarget podklyucheniyesi — Pro-target
    ("product", r"sku|tovar|товар|mahsulot|штрих|shtrix|артикул"),
    ("stock", r"ostatka|остат|qoldiq|склад|sklad"),
    ("visit", r"vizit|визит|tashrif|геотег|lokatsiya|локаци|joylashuv|координат"),
    ("login", r"kirish|login|логин|парол|parol|akkaunt|аккаунт|account|inactive|rol\b|роль"
              r"|доступ|dostup|ruxsat|рухсат|позывн|pozivn|позивн"),
    ("route", r"marshrut|маршрут"),
    ("report", r"hisobot|отчет|отчёт|plan\b|план\b|bajarilish"),
    # AN43 (b): ProTarget «Ведутся технические работы» ekrani — ilova vaqtincha (Pro-target), tarmoq (Jahongir) emas (29027)
    ("sync", r"sinxron|синхрон|almashinuv|обмен|технически\w* работ|ведутся техническ|texnik ish\w*"
             r"|(програм|program|prgram|прилож|ilova|protarget|про ?таргет)\w*\W{0,3}.{0,30}"
             r"(секин|sekin|медлен|долго|груз|ishlamay|не работ|завис|qotib|вылет)"
             # teskari tartib: «не работает приложение», «долго грузит программа» (0m b)
             r"|(не работ|не открыва|завис|вылета|долго груз|ishlamay|sekin|секин|qotib)\w*\W{0,3}.{0,20}"
             r"(програм|program|prgram|прилож|ilova|protarget|про ?таргет)"),  # ilova sekin/ishlamaydi — Pro-target
    ("network", r"vpn|internet|интернет|aloqa|связ"),
]
CAT_RX = [(k, re.compile(v, re.I)) for k, v in CAT_RX]

# PRBC orqali YANGI nuqta qo'shish (zayavka, 1C da yaratish, rep-kod, dostup) — IT support (Xusniddin) hal qiladi;
# ProTarget'dagi podklyuchenie / moderatsiya / vizit — Pro-target (client/visit). Guruhlardagi xodim javoblari bo'yicha
# (eval 28.11): "Заявки на точки", "ИНН уже есть в 1С", "magazin dabavit qilolmayapmiz" — IT support javob bergan.
PRBC_OUTLET_RX = re.compile(
    r"заявк\w* на (точк|тт)|zayavk|"
    r"(инн|пинфл|stir|jshshir)\W{0,3}.{0,40}(уже есть|allaqachon|mavjud)|"
    r"(нов\w+|yangi) (тт|tt|точк\w*|tochk\w*|nuqta\w*|магазин\w*|magazin\w*|klient\w*|клиент\w*|outlet)\W{0,3}.{0,30}"
    r"(не (добав|созда|получ|могу|выход)|qo.?sh\w*|kush\w*|qosh\w*|qo.?shilmay|ochilmay|bo.lmay)|"
    r"(тт|tt|точк\w*|tochk\w*|nuqta\w*|магазин\w*|magazin\w*|do.?kon\w*|dukon\w*|klient\w*|клиент\w*)\W{0,3}.{0,25}"
    r"(не добавля|не созда|dabavit qil\w*may|qo.?sha ?olma|qo.?shilma|kushilma|koshaolma|qo.?shib bo.?lma|"
    r"ochib bo.?lma|не могу добав|не получается добав|не могу открыть нов)|"
    r"(dabavit|добавить)\W{0,3}.{0,15}(qilolmay|qila olmay|не могу|не получается)|"
    r"(не могу|не получается) (добавить|создать|открыть) (нов\w+ )?(тт|точк|магазин|клиент)", re.I)
# «Создана в 1С» — muvaffaqiyat ekrani (nuqta qo'shilgan): bu yangi nuqta muammosi emas, jonli PRBC holati va
# ProTarget (client) yo'li bo'yicha ketadi (28.11: UZ-00069329 Xusniddin'ga noto'g'ri ketgan)
# ProTarget konteksti — podklyuchenie/moderatsiya bo'lsa, bu PRBC emas
PROTARGET_CTX = re.compile(r"подключ|podkl|padkl|patkl|модерац|moderat|vizit|визит|протаргет|pro.?target", re.I)
# PRBC zayavkasi yuborilgan, holati so'ralmoqda (kutilmoqda / qoralama / rad etildi) — bu moderatsiya (Pro-target)
REQUEST_STATUS = re.compile(r"ожидает провер|отклонен|черновик|на модерац|tasdiqlanmadi|tasdiq kutil", re.I)


def prbc_outlet(blob):
    """Matn/skrinshot PRBC orqali yangi nuqta qo'shish haqidami (ProTarget podklyucheniyesi emas)."""
    if not blob or not PRBC_OUTLET_RX.search(blob) or REQUEST_STATUS.search(blob):
        return False
    return bool(APP_RX["prbc"].search(blob)) or not PROTARGET_CTX.search(blob)

APP_LABEL = {"prbc": "PRBC", "protarget": "ProTarget", "1c": "1C", "telegram": "Telegram", "other": "Boshqa"}
ORIGIN_LABEL = {**APP_LABEL, "network": "Tarmoq / server", "user": "Foydalanuvchi xatosi"}


def _from_title(title):
    """Bilim bazasi sarlavhasi: "PRBC → 1C: ..." -> (prbc, 1c); "ProTarget: ..." -> (protarget, protarget)."""
    head = (title or "").split(":", 1)[0] if ":" in (title or "") else ""
    parts = [p.strip().lower() for p in re.split(r"→|->", head)]
    norm = {"prbc": "prbc", "protarget": "protarget", "1c": "1c", "1с": "1c", "telegram": "telegram"}
    sys_ = [norm[p] for p in parts if p in norm]
    if not sys_:
        return "", ""
    return sys_[0], sys_[-1]


# «тадбиркорлиги ўзгарибди», «сменил ЯТТ на МЧЖ», «YaTT'dan MCHJ'ga» — mijozning 1C rekvizitlari o'zgarishi — Saidabror (M9).
# FAQAT o'zgarish so'zi bilan va faqat savol matnidan: yalang'och «ЯТТ / YaTT» — nuqta nomining o'zi (PM 20:02: 25012, 24482, 23886)
YATT_CHANGE_RX = re.compile(
    r"(?i)(тадбиркор\w*\W+(\w+\W+)?(ўзгар|узгар|o.?zgar|смен|помен)|tadbirkor\w*\W+(\w+\W+)?o.?zgar|"
    r"(смен\w*|помен\w*|o.?zgar\w*|ўзгар\w*|узгар\w*)\W+(\w+\W+)?(ЯТТ|YaTT|YATT|ИП)(?!\w)|"
    r"(?<!\w)(ЯТТ|YaTT|YATT|ИП)\W*(дан|dan|с|из|на|ga|га)\W*(МЧЖ|MCHJ|ООО|OOO)|"
    r"(?<!\w)(ЯТТ|YaTT|YATT)\w*\W+(\w+\W+)?(ўзгар|узгар|o.?zgar|смен|помен))")


# «Д4 новый агент +998… ее номер она не может подключать точки» (28657), «yangi agentiman … registratsiya» (24250) — ruxsat ishi
# 1C dastur (konfiguratsiya) xatosi: «Отчет об ошибке», «Ошибка при вызове метода», «{Документ.ВозвратТоваровИУслуг.Форма.ФормаДокумента…(97)}»
# — alohida toifa (egasi Sozlamalarda; standart — IT support), skrinshotdagi «Товары», «Продажи» so'zlaridan toifa olinmaydi (28780)
ONEC_ERR_RX = re.compile(
    r"отч[её]т\s+об\s+ошибке|otchy?ot\s+ob\s+oshibke|ошибка\s+при\s+вызове\s+метода|исключительн\w+\s+ситуаци|"
    r"(?:документ|справочник|обработка|отчет|общиймодуль)[.\s\"«»]+\w{4,}[.\s\"«»]+форма[.\s\"«»]+форма\w*", re.I)
# AN62 (b): ProTarget «Ошибка 95: обратитесь к вашему администратору … Локация ТТ не имеет покрытия ни одного склада» (30186 / 30190 / 30191,
# uch agent, 4 daqiqada) — nuqta lokatsiyasi hech bir omborga bog'lanmagan: 1C tomoni (yetkazish / ombor xaritasi, Saidabror), «zakaz» so'zi
# bo'lsa ham Pro-target (order) emas va 174 «Buyurtma yuborishda texnik xato» emas
ADMIN_ERR_RX = re.compile(r"ошибка\s*\d+\s*[:.]?\s*обратитесь\s+к\s+(?:вашему\s+)?администратор|"
                          r"не\s+имеет\s+покрыти\w*\s+ни\s+одного\s+склад", re.I)
_ERR_CODE_RX = re.compile(r"ошибка\s*(\d+)\s*[:.]?\s*обратитесь", re.I)


# AN74 (PM 14.12 17:00): PRBC mini-ilova ochilmadi — «Не удалось загрузить PRBC … net::ERR_CONNECTION_RESET» (30355 HEINZ, 30367 J&J)
# AN63: 30146 «Ошибка. Не удалось загрузить PRBC. net::ERR_QUIC_PROTOCOL_ERROR» — ham shu (Telegram ichidagi brauzer xatosi)
PRBC_LOAD_RX = re.compile(r"(?i)не\s*удалось\s+загрузить\s+prbc|net::\s*err_[a-z_]+|err_connection_reset")


def outage_key(ocr, text=""):
    """Bir vaqtda ko'p agentda chiqadigan servis uzilishi ekrani kaliti («prbc_load») yoki "" (AN74)."""
    return "prbc_load" if PRBC_LOAD_RX.search(f"{ocr or ''}\n{text or ''}") else ""


# AN69 (PM 14.12 10:00): 30307 — PRBC mini-ilova «Заполните профиль … Выполнено 0 из 2 … Номер телефона … E-mail» — agent profilni
# to'ldirmagan (javob ekranning o'zida); umumiy «qaysi ilovada qo'shyapsiz?» FAQ (2435) va Xusniddinga vazifa — ortiqcha
PROFILE_FILL_RX = re.compile(r"(?i)заполн\w*\s+профил")
PROFILE_DONE_RX = re.compile(r"(?i)выполнено\s*\d+\s*из\s*\d+")


def profile_fill(ocr):
    """PRBC «Заполните профиль» ekrani (bajarilgan qadamlar hisobi bilan) — AN69."""
    return bool(PROFILE_FILL_RX.search(ocr or "") and PROFILE_DONE_RX.search(ocr or ""))


def admin_error_key(ocr):
    """Ekrandagi «Ошибка NN … обратитесь к администратору» xatosi kaliti («err95» / «cover») yoki "" — ommaviy xato (AN62 (c))."""
    if not ADMIN_ERR_RX.search(ocr or ""):
        return ""
    m = _ERR_CODE_RX.search(ocr or "")
    return f"err{m.group(1)}" if m else "cover"


NEW_AGENT_RX = re.compile(r"(?i)(нов\w+|yangi|янги)\s+(агент|agent)\w*(?=[\s\S]{0,120}(номер|\+?998|доступ|dostup|регистр|r[ei]gistr|логин|login|парол|parol))")
# AN45 (3), PM 03.12 17:30: «не могу зайти / войти в программу», «kira olmayapman», «dasturga kirolmayapman» — kirish (login),
# matnda «магазин / do'kon» bo'lsa ham (29196: «… не могу зайти в программу… возле магазина стою»). «В программе не входит ИНН» — emas
CANT_LOGIN_RX = re.compile(r"(?i)(не\s*могу\s+(зайти|войти)|не\s+(получается|удается|удаётся)\s+(зайти|войти)|kira\s*olmayapman|"
                           r"kirolmayapman|kirolmayapmiz|kira\s*olmadim|kirolmadim|dastur\w*\s+kir\w*ma|programma\w*\s+kir\w*ma|"
                           r"кира\s*олмаяпман|киролмаяпман|киролмадим|дастур\w*\s+кир\w*ма|програм\w*\s+кир\w*ма)")
# AN62 (d3): nuqta lokatsiyasi noto'g'ri / o'zgartirish — vizit (Pro-target), «точка» so'zi yoki nuqta kartasi bo'lsa ham
WRONG_LOC_RX = re.compile(r"(?i)(lokats|lakats|lokac|lakac|локац|лакац|лакатс|локатс|joylashuv|геолокац|geolokats)\w*\W{0,3}.{0,30}?"
                          r"(noto.?g.?ri|нот[уў][гғх]ри|xato|хато|неправил|неверн|не\s*та[мк]|o.?zgart|[уў]згарт|[уў]згатир|"
                          r"to.?g.?rila|т[уў][гғх]рила|измени|поменя|исправ)")
# «промо на подарочные милка» (28648) — faqat savol matnidan: skrinshotdagi «Промо» bo'limi aksiya savoli emas
PROMO_TEXT_RX = re.compile(r"(?i)(?<!\w)(?:промо|ma(?:x|ks)\s?f[au]n|макс\s?ф[ау]н)")  # «Alpengol maxfan?» (28848)
# ProTarget'ning yangi nuqta moderatsiyasi ekrani (faqat skrinshot matnidan): «После прохождения модерации вы сможете делать заказы»
MODERATION_SCREEN_RX = re.compile(r"(?i)торгов\w*\s+точк\w*[\s\S]{0,80}на\s+модерац|прохождени\w*\s+модерац")


def detect(text="", ocr="", entry_title=""):
    """-> {"app", "origin", "category", "conf"} (bo'sh — aniqlanmadi)."""
    blob = " ".join(x for x in (text, ocr) if x)
    app, origin = _from_title(entry_title)
    conf = 85 if app else 0
    if not app:
        hits = [k for k, rx in APP_RX.items() if rx.search(blob)]
        if hits:
            # skrinshot ilovasi matndan ustun: ProTarget menyusi ko'rinsa — ilova ProTarget
            app = next((k for k in ("protarget", "prbc", "1c", "telegram") if k in hits), hits[0])
            conf = 70 if len(hits) == 1 else 55
    for k, rx in ORIGIN_RX:
        if rx.search(blob):
            origin = k
            break
    if not origin and app:
        origin = app
    if ONEC_ERR_RX.search(blob):
        return {"app": "1c", "origin": "1c", "category": "onec_error", "conf": 85}
    if ADMIN_ERR_RX.search(ocr or ""):
        return {"app": "protarget", "origin": "1c", "category": "delivery", "conf": 85}  # AN62 (b): ombor qamrovi — Saidabror
    cat = "prbc_outlet" if prbc_outlet(" ".join(x for x in (entry_title, text, ocr) if x)) else ""
    if not cat and YATT_CHANGE_RX.search(text or ""):
        cat = "payment"  # mijoz rekvizitlari (tadbirkorlik) o'zgardi — 1C, Saidabror (M9)
    if not cat and NEW_AGENT_RX.search(text or ""):
        cat = "login"  # yangi agentga ruxsat / ro'yxat (28657) — IT support
    if not cat and CANT_LOGIN_RX.search(text or ""):
        cat = "login"  # dasturga kira olmayapman (AN45 (3), 29196) — «магазин» so'zi bo'lsa ham
    if not cat and WRONG_LOC_RX.search(text or ""):
        cat = "visit"  # AN62 (d3): «лакатса нотухри узгатирип беринг» + nuqta kartasi (30226) — lokatsiya Pro-target'da, mijoz emas
    if not cat and PROMO_TEXT_RX.search(text or ""):
        cat = "promo"
    if not cat and MODERATION_SCREEN_RX.search(ocr or "") and not any(rx.search(text or "") for _, rx in CAT_RX):
        cat = "client"  # 16.12 (30707): ProTarget «Новая торговая точка … отправлена на модерацию» — yangi nuqta, «делать заказы» zakaz emas
    if not cat:
        src = " ".join(x for x in (entry_title, text) if x)
        # skrinshotdagi «Цена» (savatcha, tovar kartasi) narx savoli emas — narx toifasi faqat savol matnidan
        cat = next((k for k, rx in CAT_RX if (src or k not in ("price", "payment")) and rx.search(src or blob)), "")
    if not cat:
        # skrinshot matnidan: narx va to'lov emas — zakaz oynasidagi «Цена», «Способ оплаты» savolning mavzusi emas (AN46 (2), 29298)
        cat = next((k for k, rx in CAT_RX if k not in ("price", "payment") and rx.search(blob)), "")
    return {"app": app, "origin": origin, "category": cat, "conf": conf}


def final_category(q, ai_cat, settings=None, rule=None):
    """AN16 (30.11): tungi AI belgisi mas'ulni almashtirmaydi — qoida toifasi bor va AI toifasining mas'uli boshqa bo'lsa
    qoida toifasi qoladi (28705: ProTarget moderatsiyasi prbc_outlet bo'lib, Pro-target o'rniga Xusniddin'ga o'tgan)."""
    if rule is None:
        rule = detect(q.text or "", q.ocr_text or "", q.entry.title if q.entry_id else "")["category"]
    if not rule or rule == ai_cat:
        return ai_cat
    if settings is None:
        from .models import Settings
        settings = Settings.load()
    owners = settings.category_owners or {}
    return ai_cat if ai_cat and str(owners.get(ai_cat) or "") == str(owners.get(rule) or "") else rule


def apply(q, entry=None, save=False):
    """Qoidalar bo'yicha belgi — faqat AI yoki xodim belgilamagan bo'lsa (ularniki aniqroq)."""
    if q.labeled_by in ("ai", "staff"):
        return q
    r = detect(q.text or "", q.ocr_text or "", entry.title if entry is not None else "")
    q.app, q.origin, q.category = r["app"], r["origin"], r["category"]
    q.label_conf, q.labeled_by = r["conf"], "rule" if (r["app"] or r["category"]) else ""
    if save:
        from .models import Message
        Message.objects.filter(pk=q.pk).update(app=q.app, origin=q.origin, category=q.category, label_conf=q.label_conf,
                                               labeled_by=q.labeled_by)
    return q
