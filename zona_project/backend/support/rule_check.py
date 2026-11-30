"""Bitta qoida ikki joyda farq qilmasin (NAVBAT 11 M10): marshrut, parol va moderatsiya muddati — AI bilim paketi
(`data/bot_skill.md`), kod matnlari (engine.ROUTE_*) va bilim bazasidagi TASDIQLANGAN yozuvlar bir xil qoidaga tekshiriladi.

28.11 da marshrut qoidasi bazada tuzatildi, bot_skill.md da 2 qator eski holicha qoldi — AI 30.11 gacha noto'g'ri aytdi.
Test (`tests_rule_check`) repo matnlarini tekshiradi; `manage.py support_rule_check` va smoke — bazani (faqat o'qish).

Qoidalar:
- marshrut: nuqtani marshrutga agentning o'zi PRBC'da qo'shadi, bo'lmasa supervayzer 1C orqali («supervayzer PRBC orqali» — zid);
- parol: guruhda yozilmaydi / so'ralmaydi, faqat shaxsiy xabarda;
- moderatsiya: avtomatik 5–10 daqiqa, qo'lda 1 soatgacha (boshqa muddat — zid)."""
import os
import re

MOD_RX = re.compile(r"(?i)moderats|модерац")
MIN_RX = re.compile(r"(?i)(?<![\d:])(\d{1,3})\s*(?:[–—-]\s*(\d{1,3}))?\s*(daqiqa|минут)")
HOUR_RX = re.compile(r"(?i)(?<![\d:])(\d{1,2})\s*(?:[–—-]\s*(\d{1,2}))?\s*(soat|час)")
PASS_RX = re.compile(r"(?i)parol|парол")
GROUP_RX = re.compile(r"(?i)guruh|групп")
PASS_OK_RX = re.compile(r"(?i)yozma|yozilma|so.?rama|berilma|не\s+(пиш|прос|отправл|давай)|shaxsiy|личн")
LABEL = {"marshrut": "marshrut: «supervayzer PRBC orqali»", "parol": "parol guruhda", "moderatsiya": "moderatsiya muddati"}


def conflicts(text, lang="uz"):
    """[(qoida, qator)] — qoidaga zid qatorlar."""
    from .engine import route_rule
    out = []
    for line in (text or "").split("\n"):
        s = line.strip()
        if not s:
            continue
        if route_rule(line, lang) != line:
            out.append(("marshrut", s))
        if PASS_RX.search(s) and GROUP_RX.search(s) and not PASS_OK_RX.search(s):
            out.append(("parol", s))
        if MOD_RX.search(s):
            bad = any((m.group(1), m.group(2)) != ("5", "10") for m in MIN_RX.finditer(s))
            bad = bad or any((m.group(1), m.group(2)) != ("1", None) for m in HOUR_RX.finditer(s))
            if bad:
                out.append(("moderatsiya", s))
    return out


def repo_sources():
    """Repo'dagi qoida matnlari: {manba: [(til, matn)]}."""
    from . import engine
    skill = os.path.join(os.path.dirname(__file__), "data", "bot_skill.md")
    with open(skill, encoding="utf-8") as f:
        text = f.read()
    return {"bot_skill.md": [("uz", text)], "engine.ROUTE_*": [("uz", engine.ROUTE_UZ), ("ru", engine.ROUTE_RU)]}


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
