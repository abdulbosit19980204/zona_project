"""O'z-o'zini o'qitish: bot chatlardan o'rganib, javoblarini yaxshilab boradi.

1) Savol ko'rinishlari (xavfsiz, avtomatik): bot bilim bazasidagi javob bilan javob bergan, savol beruvchi 👎 bosmagan va
   xodim tuzatmagan bo'lsa — savolning shu yozilishi yozuvga qo'shiladi. Keyingi safar shunday savol AI'siz, darhol topiladi
   (tezlik ham oshadi). 👍 bosilsa — darhol qo'shiladi.
2) Xodim tuzatishi: bot javob bergan savolga xodim boshqa javob yozsa — AI eski javob va xodim tuzatishini birlashtirib
   yaxshilangan javob taklif qiladi. Ishonchli xodim (sozlamadagi daraja) tuzatgan bo'lsa — darhol qo'llanadi, aks holda
   tasdiqlashga tushadi. Eski holat har doim versiyalarda qoladi.
3) Ishonchli xodimning yangi javobi (bot bilmagan savol) — nomzod darhol tasdiqlanadi; boshqalarniki — tasdiqlashga.
4) Kunlik AI tahlili: 👎 olgan, ko'p ishlatiladigan yozuvlar va javobsiz savollar avtomatik ko'rib chiqiladi; faqat
   xavfsiz takliflar (yangi savol ko'rinishlari) o'zi qo'llanadi, qolganlari — "AI takliflari"da.
"""
import logging
import re

from django.utils import timezone

from . import engine
from .models import AIJob, Entry, Message, Settings

log = logging.getLogger("support")
LEVELS = {"off": set(), "lead": {"L3", "LEAD"}, "l2": {"L2", "L3", "LEAD"}, "all": {"L1", "L2", "L3", "LEAD", ""}}


def trusted(user, s=None):
    s = s or Settings.load()
    if not user or not user.is_staff:
        return False
    return (user.staff_level() or "") in LEVELS.get(s.auto_approve_level, set())


MAX_VARIANTS = 60
CORE_VARIANTS = 20  # birinchi 20 ta ko'rinish o'rganish bilan o'chmaydi


_MENTION = re.compile(r"@\w+")
# umumiy iltimos so'zlari («bir ko'rib berasizmi», «можете проверить», «tezroq») — mazmun emas
_GENERIC = ("beras", "berin", "berila", "korib", "kurib", "prover", "mojet", "mozh", "tekshir", "qarab", "qarang", "pomog",
            "posmot", "iltimos", "tezro", "srochn")
# qisqa umumiy so'zlar — faqat aniq mos kelsa (prefiks emas: «bu» ≠ «buyurtma», «shu» ≠ «shunday»)
_GENERIC_WORDS = {"bir", "bu", "shu", "nima", "nma", "boldi", "bo'ldi", "qara"}


def content_words(text):
    """Mazmunli so'zlar: salom, @murojaat, UZ-kod, pozivnoy («Sr 21», «K3»), raqam, hudud nomi va umumiy iltimos
    («ko'rib bering», «можете проверить», «srochno») olib tashlangandan keyin. Qo'shtirnoq ichidagi matn
    («Добавить клиента», xato matni) saqlanadi — u ko'pincha savolning o'zi."""
    from .dedupe import _VARIABLE
    from .tasks import strip_greeting
    t = _MENTION.sub(" ", strip_greeting(" ".join((text or "").split())))
    for pat in _VARIABLE:
        if pat.startswith("[«"):
            continue  # qo'shtirnoqdagi matn — mazmun
        t = re.sub(pat, " ", t)
    polite = set(engine.toks(engine.POLITE_TEXT))
    names = engine._staff_first_names()  # «Eldar ko'rib bering», «Ассаламу алейкум Guzel» — murojaat, savol emas
    return [w for w in engine.toks(t) if w not in polite and not w.startswith(_GENERIC) and w not in _GENERIC_WORDS
            and w not in engine.GREETING and not w.startswith(engine._LEAD_GREET)  # «Ассаламу алейкум» imlolari
            and not w.startswith(engine.REGION_STEMS) and w not in names
            and not any(len(n) >= 5 and w.startswith(n) for n in names)]


def variant_ok(text):
    """Savol ko'rinishi sifatida yaroqlimi (KOORDINATSIYA T7): faqat salomdan iborat («Ассалому алейкум»), 3 so'zdan kam
    («Нукус к3», «Можете проверить»), @belgi bilan boshlanib mazmunsiz («@Guzel_Taipova», «@StargroupSaid bir ko'rib
    berasizmi») yoki faqat umumiy iltimos / hudud / pozivnoy («Можете проверить пожалуйста срочно») — yo'q: bunday ibora
    yozuvga qo'shilsa, bot boshqa holatlarga ham shu javobni beradi."""
    from .tasks import strip_greeting
    t = " ".join((text or "").split())
    rest = " ".join(_MENTION.sub(" ", strip_greeting(t)).split())
    if not rest:
        return False  # faqat salom va/yoki @belgi
    if len(re.findall(r"\w+", rest)) < 3:
        return False
    return bool(content_words(t)) and engine.substantive(rest)


def on_topic(entry, text):
    """Ibora yozuv mavzusiga tegishlimi: kamida bitta mazmunli so'z o'zagi yozuvda (sarlavha, shart, asosiy ko'rinishlar,
    javob) bor. «Yana shuqa bolib qolyaptiku» moderatsiya yozuviga qo'shilgach, har qanday ekranga shu javob ketardi
    (30.11, 28687)."""
    topic = {w[:4] for w in engine.toks(" ".join([
        entry.title or "", *(entry.triggers or []), *(entry.questions or [])[:CORE_VARIANTS],
        entry.answer or "", entry.answer_ru or ""])) if len(w) >= 4}
    if any(len(w) >= 4 and w[:4] in topic for w in content_words(text)):
        return True
    from . import systems
    return any(rx.search(text) for _k, rx in systems.CAT_RX)  # «chegirma», «do'kon» — soha so'zi bor, imlosi boshqacha


def add_variant(entry, text):
    """Savolning yangi yozilishini yozuvga qo'shish (juda o'xshashi yoki yaroqsizi — qo'shilmaydi, variant_ok)."""
    t = " ".join((text or "").split())
    if not entry or len(t) < 8 or len(t) > 300 or not variant_ok(t) or not on_topic(entry, t):
        return False
    variants = [entry.title, *(entry.questions or [])]
    if any(engine.similarity(t, v) >= 90 for v in variants):
        return False
    qs = [*(entry.questions or []), t]
    if len(qs) > MAX_VARIANTS:
        # boshidagi asosiy (qo'lda yozilgan / eng eski qisqa) ko'rinishlar saqlanadi — eng eski O'RGANILGANI chiqadi.
        # Avval [-60:] edi: «skidka chiqmayapti», «скидка не выходит» kabi asosiy iboralar o'chib ketgan (29.11, #2372)
        qs = qs[:CORE_VARIANTS] + qs[-(MAX_VARIANTS - CORE_VARIANTS):]
    entry.questions = qs
    Entry.objects.filter(pk=entry.pk).update(questions=entry.questions, updated_at=timezone.now())
    return True


def on_feedback(q):
    """👍 — savol shu javobga mos: yozilishini darhol o'rganamiz."""
    s = Settings.load()
    if s.self_learning and q.feedback > 0 and q.entry_id and not q.learned and not (q.group_id and q.group.is_test):
        add_variant(q.entry, q.text)
        Message.objects.filter(pk=q.pk).update(learned=True)


def tick(limit=300):
    """Soatlik: bir soatdan oshgan, e'tirozsiz bot javoblaridan savol ko'rinishlarini o'rganish."""
    s = Settings.load()
    if not s.self_learning:
        return 0
    now = timezone.now()
    qs = (Message.objects.filter(kind=Message.QUESTION, answered_by="bot", status=Message.ANSWERED, entry__isnull=False,
                                 learned=False, feedback__gte=0, created_at__lte=now - timezone.timedelta(hours=1),
                                 created_at__gte=now - timezone.timedelta(days=14), entry__status=Entry.APPROVED)
          .exclude(group__is_test=True).select_related("entry").order_by("id")[:limit])
    added, seen = 0, []
    for q in qs:
        seen.append(q.pk)
        if q.staff_replies.filter(kind=Message.STAFF).exists():
            continue  # xodim aralashgan — javob to'liq to'g'ri bo'lmagan bo'lishi mumkin
        added += add_variant(q.entry, q.text)
    Message.objects.filter(pk__in=seen).update(learned=True)
    return added


def on_correction(q, staff_user, staff_text):
    """Bot javobini xodim tuzatdi — yozuvni yaxshilash uchun AI tahlili (ishonchli xodim bo'lsa — avto qo'llash)."""
    from zona.ai import service as ai
    s = Settings.load()
    if not (s.self_learning and q.entry_id and ai.status().get("support")):
        return None
    return AIJob.objects.create(kind=AIJob.REVIEW_ENTRIES, created_by=f"avto: {staff_user.staff_name()} tuzatishi",
                                params={"ids": [q.entry_id], "auto": trusted(staff_user, s), "correction": {
                                    "question": (q.text or q.ocr_text or "")[:800], "bot": (q.answer_text or "")[:800],
                                    "staff": staff_text[:1500], "by": staff_user.staff_name()}})


def daily_review():
    """Kuniga bir marta: bilim bazasi va javobsiz savollar AI tahlili (agar AI sozlangan bo'lsa)."""
    from zona.ai import service as ai
    s = Settings.load()
    if not s.self_learning or not ai.status().get("support"):
        return False
    since = timezone.now() - timezone.timedelta(hours=24)
    if AIJob.objects.filter(created_by__startswith="avto: kunlik", created_at__gte=since).exists():
        return False
    if AIJob.objects.filter(status__in=[AIJob.QUEUED, AIJob.RUNNING]).exists():
        return False
    AIJob.objects.create(kind=AIJob.REVIEW_ENTRIES, created_by="avto: kunlik tahlil",
                         params={"scope": "priority", "limit": 24, "auto_safe": True})
    AIJob.objects.create(kind=AIJob.REVIEW_UNANSWERED, created_by="avto: kunlik tahlil", params={"days": 2})
    if s.answer_variety and Entry.objects.filter(status=Entry.APPROVED, variants__isnull=True).exclude(kind=Entry.TEMPLATE).exists():
        AIJob.objects.create(kind=AIJob.VARIANTS, created_by="avto: kunlik tahlil", params={"limit": 25})
    return True
