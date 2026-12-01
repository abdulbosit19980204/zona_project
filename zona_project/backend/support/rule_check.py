"""Bitta qoida ikki joyda farq qilmasin (NAVBAT 11 M10): marshrut, parol va moderatsiya muddati — AI bilim paketi
(`data/bot_skill.md`), kod matnlari (engine.ROUTE_*, engine.AI_SYSTEM, prbc.outlets.PROTARGET) va bilim bazasidagi TASDIQLANGAN
yozuvlar bir xil qoidaga tekshiriladi.

28.11 da marshrut qoidasi bazada tuzatildi, bot_skill.md da 2 qator eski holicha qoldi — AI 30.11 gacha noto'g'ri aytdi.
Test (`tests_rule_check`) repo matnlarini tekshiradi; `manage.py support_rule_check` va smoke — bazani (faqat o'qish).

Qator emas, BAND tekshiriladi: davom qatorlari (2 qatorga bo'lingan gap) bitta band (PM 01.12).

Qoidalar:
- marshrut: nuqtani marshrutga agentning o'zi PRBC'da qo'shadi, bo'lmasa supervayzer 1C orqali («supervayzer PRBC orqali» — zid);
- parol: guruhda / chatda yozilmaydi va so'ralmaydi, faqat shaxsiy xabarda;
- moderatsiya: avtomatik 5–10 daqiqa, qo'lda 1 soatgacha (boshqa muddat — zid; «5–10 daqiqa, 30 daqiqadan keyin ham chiqmasa
  yozing» — zid emas: muddat to'g'ri, 30 daqiqa — qachon yozish)."""
import os
import re

MOD_RX = re.compile(r"(?i)moderats|модерац|модератс")
NUM = r"(?<![\d:])(\d{1,3})\s*(?:[–—-]\s*(\d{1,3}))?\s*"
MIN_RX = re.compile(rf"(?i){NUM}(daqiqa\w*|daq\b|дақиқа\w*|дакика\w*|даққа\w*|минут\w*|min\b|minut\w*|мин\b)")
HOUR_RX = re.compile(rf"(?i){NUM}(soat\w*|соат\w*|час\w*)")
DAY_RX = re.compile(rf"(?i){NUM}(kun(?!da\s+bir)\w*|кун\w*|дн(?:я|ей|ю)\b|день\b|сут(?:ки|ок)\b)")
HALF_RX = re.compile(r"(?i)yarim\s+(?:soat|kun)|ярим\s+(?:соат|кун)|полчаса|пол[-\s]часа|полдня")
# so'z bilan yozilgan muddat: «bir kun», «ikki soat», «два часа», «сутки», «в течение дня» («bir soat / один час» — to'g'ri)
WORD_RX = re.compile(
    r"(?i)(?<!\w)(?:(?:ikki|uch|to.?rt|besh|bir\s*necha|икки|уч|тўрт|беш|бир\s*неча|два|две|три|четыре|пять|пару|несколько)\s+"
    r"(?:soat|соат|час|kun|кун|дн|день|сут)\w*|(?:bir|бир|один|одного|целый)\s+(?:kun|кун|день|дня|сут)\w*|сутки|суток|"
    r"в\s+течени[ие]\s+(?:дня|суток)|(?:kun|кун)\s+(?:davomida|давомида)|за\s+день)(?!\w)")
# moderatsiyadan boshqa mavzudagi gap («Vizit 30 daqiqadan keyin boshlanadi») — muddati tekshirilmaydi
OTHER_RX = re.compile(r"(?i)vizit|визит|tashrif|zakaz|заказ|sinxron|синхрон|aksiya|акци|skidk|скидк|dostav|достав|yetkaz|етказ")
# «… dan keyin ham chiqmasa yozing», «если больше 30 минут — напишите»: muddat emas, qachon yozish — faqat to'g'ri muddat ham bo'lsa
AFTER_RX = re.compile(r"(?i)^\s*(?:dan|дан)?\s*(keyin|so.?ng|o.?tib|o.?tsa|osh\w*|ko.?p|ortiq|кейин|сўнг|ўтса|ошса|кўп)")
BEFORE_RX = re.compile(r"(?i)(больше|более|дольше|через|после|спустя|прошл[оаи]|прошло)\s*$")
COND_RX = re.compile(r"(?i)\w{2,}(sa|са)(?!\w)|агар|agar|если|yozing|ёзинг|напиш|murojaat|обрат")
PASS_RX = re.compile(r"(?i)parol|парол|пароль")
GROUP_RX = re.compile(r"(?i)guruh|гуруҳ|гурух|групп|gruppa|(?:bu|shu|ushbu|шу|бу|ушбу)\s+(?:yer|ер|chat|чат)\w*|"
                      r"(?:эт\w+|наш\w*|общ\w+)\s+чат|в\s+чат|chat(?:ga|da)|чат(?:га|да)|(?<!\w)сюда(?!\w)")
PASS_HERE_RX = re.compile(r"(?i)(?:здесь|тут|shu\s+yerda|bu\s+yerda|шу\s+ерда|бу\s+ерда)")
PASS_WRITE_RX = re.compile(r"(?i)напиш|пиши|отправ|скин|пришл|остав|yozing|yozib|yubor|tashla|ёзинг|ёзиб|юбор|ташла")
PASS_OK_RX = re.compile(r"(?i)yozma|yozilma|so.?rama|so.?ralma|berilma|bermang|yubormang|ёзманг|ёзилма|сўрама|сурама|берманг|юборманг|"
                        r"не\s+(?:пиш|прос|отправл|давай|скид|публик)|нельзя|shaxsiy|шахсий|личн|личк|(?<!\w)лс(?!\w)")
NEG_RX = re.compile(r"(?i)(?<!\w)(dema|demang|demasin|дема|не\s+говори\w*|не\s+пиши\w*|zid|xato|noto.g.ri)(?!\w)")
LABEL = {"marshrut": "marshrut: «supervayzer PRBC orqali»", "parol": "parol guruhda", "moderatsiya": "moderatsiya muddati"}
BULLET_RX = re.compile(r"^\s*(?:[-•*–—#]|\d+[.)]|[☐✅❌⏱🔎📍📋📦🟢🟡🔴ℹ️⚠️])")


def items(text):
    """Bandlar: davom qatori (chekinish bilan boshlangan yoki oldingi qator «—», «,», «(», «:» bilan tugagan) oldingisiga qo'shiladi."""
    out = []
    for line in (text or "").split("\n"):
        s = line.strip()
        if not s:
            out.append("")
            continue
        prev = out[-1] if out else ""
        cont = bool(prev) and not BULLET_RX.match(line) and (line[:1] in " \t" or prev[-1:] in "—–-,(")
        if cont:
            out[-1] = f"{prev} {s}"
        else:
            out.append(s)
    return out


SV_RX = re.compile(r"(?<!\w)(?:СВ|SV)(?!\w)")
# «Supervayzerga ayting — PRBC'da», «СВ … через PRBC»: PRBC supervayzerdan keyin, vosita sifatida (fe'lsiz ham)
VIA_RX = re.compile(r"(?i)через\s+PRBC|PRBC\W{0,2}\s*(?:orqali|орқали|da\b|да\b)|в\s+PRBC")


def _route_bad(item, lang):
    from . import engine
    if engine.route_rule(item, lang) != item:
        return not NEG_RX.search(item)
    sup = lambda s: engine._ROUTE_SUP.search(s) or SV_RX.search(s)  # noqa: E731
    if not (sup(item) and engine._ROUTE_PRBC.search(item) and engine._ROUTE_OBJ.search(item)):
        return False
    for sent in re.split(r"[.;!?](?:\s|$)", item):  # bandda 1C bor bo'lsa ham — gap bo'yicha
        m = sup(sent)
        if not m or engine._ROUTE_1C.search(sent) or NEG_RX.search(sent):
            continue
        if engine._ROUTE_PRBC.search(sent) and (engine._ROUTE_ADD.search(sent) or VIA_RX.search(sent[m.end():m.end() + 60])):
            return True
    return False


def _time_bad(item):
    """Bandda moderatsiya muddati zidmi — gap bo'yicha (boshqa mavzudagi gap o'tkazib yuboriladi)."""
    parts = [s for s in re.split(r"(?<=[.!?;])\s+", item) if s.strip()]
    keep = [s for s in parts if MOD_RX.search(s) or not OTHER_RX.search(s)]
    return _bad_span(" ".join(keep))


def _bad_span(item):
    found = [(m, m.group(1), m.group(2)) for m in MIN_RX.finditer(item)]
    ok = [m for m, a, b in found if (a, b) in (("5", "10"), ("60", None))]
    rest = [m for m, a, b in found if m not in ok]
    hours = list(HOUR_RX.finditer(item))
    ok += [m for m in hours if (m.group(1), m.group(2)) == ("1", None)]
    rest += [m for m in hours if (m.group(1), m.group(2)) != ("1", None)]
    rest += list(DAY_RX.finditer(item)) + list(HALF_RX.finditer(item)) + list(WORD_RX.finditer(item))
    for m in rest:
        tail, head = item[m.end():], item[:m.start()]
        later = AFTER_RX.match(tail) or BEFORE_RX.search(head) or re.search(r"(?i)(dan|дан)$", m.group(0)) and AFTER_RX.match(tail)
        if not (ok and later and COND_RX.search(item)):
            return True
    return False


def conflicts(text, lang="uz"):
    """[(qoida, band)] — qoidaga zid bandlar."""
    out, head = [], ""
    for s in items(text):
        if not s:
            head = ""
            continue
        if _route_bad(s, lang):
            out.append(("marshrut", s))
        here = GROUP_RX.search(s) or (PASS_HERE_RX.search(s) and PASS_WRITE_RX.search(s))
        if PASS_RX.search(s) and here and not PASS_OK_RX.search(s):
            out.append(("parol", s))
        if (MOD_RX.search(s) or MOD_RX.search(head)) and _time_bad(s):
            out.append(("moderatsiya", s))
        if s.endswith(":") or s.endswith(":**"):
            head = s  # sarlavha: «Moderatsiya muddati:» — ostidagi bandlar shu mavzuda
    return out


def repo_sources():
    """Repo'dagi qoida matnlari: {manba: [(til, matn)]}."""
    from prbc import outlets

    from . import engine
    skill = os.path.join(os.path.dirname(__file__), "data", "bot_skill.md")
    with open(skill, encoding="utf-8") as f:
        text = f.read()
    cards = [(lang, v[i]) for v in outlets.PROTARGET.values() for lang, i in (("uz", 3), ("ru", 4))]
    return {"bot_skill.md": [("uz", text)], "engine.ROUTE_*": [("uz", engine.ROUTE_UZ), ("ru", engine.ROUTE_RU)],
            "engine.AI_SYSTEM": [("uz", engine.AI_SYSTEM)], "prbc.outlets.PROTARGET": cards}


def check_repo():
    return [(src, rule, line) for src, parts in repo_sources().items() for lang, t in parts for rule, line in conflicts(t, lang)]


def check_db():
    """Tasdiqlangan yozuvlar: [(yozuv id, til, qoida, qator)]. Faqat o'qiydi."""
    from .models import Entry
    out = []
    for e in Entry.objects.filter(status=Entry.APPROVED).only("id", "answer", "answer_ru").order_by("pk"):
        for lang, t in (("uz", e.answer), ("ru", e.answer_ru)):
            out += [(e.pk, lang, rule, line) for rule, line in conflicts(t, lang)]
    return out


def db_text(diff):
    """Admin chatiga ogohlantirish matni (baza farqi)."""
    import html
    lines = [f"⚠️ <b>Qoida farqi (M10):</b> bilim bazasida {len(diff)} ta tasdiqlangan band qoidaga zid — yozuvni tekshiring."]
    lines += [f"• #{pk} {lang} · {LABEL[rule]}: {html.escape(line[:160])}" for pk, lang, rule, line in diff[:8]]
    if len(diff) > 8:
        lines.append(f"• … yana {len(diff) - 8} ta (manage.py support_rule_check)")
    return "\n".join(lines)


def warn_admin(diff):
    """Baza farqi — admin chatiga (bir xil ro'yxat 24 soatda bir marta). -> yuborilgan xabarlar soni."""
    import hashlib

    from django.core.cache import cache

    from zona.crypto import decrypt

    from .models import Bot
    from .telegram import Client
    if not diff:
        return 0
    key = "support:rulediff:" + hashlib.md5(repr(sorted(diff)).encode()).hexdigest()[:16]
    if not cache.add(key, 1, 24 * 3600):
        return 0
    bot = Bot.objects.filter(enabled=True).exclude(admin_chat_id=None).order_by("pk").first()  # kunlik audit bilan bitta chat
    if bot is None or not bot.token_enc:
        return 0
    try:
        Client(decrypt(bot.token_enc)).send(bot.admin_chat_id, db_text(diff))
    except Exception:  # noqa: BLE001 — ogohlantirish sinovni to'xtatmasin
        cache.delete(key)
        return 0
    return 1
