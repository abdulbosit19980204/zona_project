"""Ertalabki nazorat hisoboti (KOORDINATSIYA T13) — admin chatiga, AI hisobotidan keyin (09:00 dan keyin, kuniga bir marta).

Egasi xodimlar ishini nazorat qiladi — qisqa, raqamli, havolali:
  • kecha (Toshkent kuni) savollar soni; bot hal qildi — «hammasi» (har savol) va «mustaqil» (davom xabari ildiz savoli bilan
    bitta holat — `evaluate.root_of`, jonli bot qoidalari, AI'siz); odamga uzatildi — mas'ul bo'yicha;
  • 24 soatdan ortiq ochiq savollar (oxirgi OPEN_DAYS kun): guruh, mas'ul, Telegram havolasi;
  • PRBC vazifalari (bizniki): ochiq / muddati o'tgan — ijrochi bo'yicha.
Doira — statistika bilan bir xil (`workload.scoped`): jonli savollar, test guruhlarsiz, takror / «savol emas»siz.
Qo'lda: `python manage.py support_control_report [--send] [--date YYYY-MM-DD]`."""
import html
import logging
from collections import Counter
from datetime import datetime, time as dtime, timedelta

from django.db.models import Q
from django.utils import timezone

from .models import Message, Settings

esc = html.escape
log = logging.getLogger("support")
REPORT_HOUR = 9          # Toshkent vaqti; AI hisoboti bilan bir soatda, undan keyin yuboriladi
BOT_STAGES = ("template", "faq", "rule", "ai", "image", "prbc")  # holat paneli bilan bir xil
OPEN_HOURS = 24
OPEN_DAYS = 14           # «ochiq» ro'yxatiga shu kundan eski savollar kirmaydi (eski qoldiqlar alohida tozalanadi)
OPEN_LIST = 10           # ro'yxatda nechta savol ko'rsatiladi (qolgani — soni)
LEVEL_LIST = 5           # xodimga ketgan L1 — nechtasi havola bilan
TRIES = 3                # AN29: hisobot yasash / yuborish yiqilsa — kuniga shuncha urinish, keyin admin chatga qisqa xato
RETRY_MIN = 5            # urinishlar oralig'i, daqiqa (baza bir lahza band bo'lsa o'tib ketsin)


def _tz():
    from .resolution import TZ
    return TZ


def day_bounds(day):
    """Toshkent kuni (date) -> [boshlanish, tugash) UTC."""
    start = datetime.combine(day, dtime.min, tzinfo=_tz())
    return start, start + timedelta(days=1)


def questions(start, end):
    from .workload import scoped
    return (scoped(Message.objects.filter(kind=Message.QUESTION, created_at__gte=start, created_at__lt=end))
            .exclude(stage="dup").exclude(status=Message.IGNORED))


def open_questions(now):
    """24 soatdan ortiq ochiq: odamga uzatilgan yoki «hal bo'lmadi / jarayonda», hal bo'lmagan, yopilmagan."""
    from .workload import scoped
    return (scoped(Message.objects.filter(kind=Message.QUESTION, created_at__lt=now - timedelta(hours=OPEN_HOURS),
                                          created_at__gte=now - timedelta(days=OPEN_DAYS)))
            .filter(Q(status=Message.ESCALATED) | Q(resolution__in=[Message.NO, Message.WORK]))
            .exclude(resolution=Message.YES).exclude(status__in=[Message.IGNORED, Message.CLOSED]).exclude(stage="dup")
            .select_related("group", "entry__responsible", "handler").order_by("created_at"))


def member_by_tg(tg):
    """Telegram username -> xodim (Member) yoki umumiy akkaunt (TeamContact) operatori; topilmasa None."""
    from zona.models import Member, TeamContact
    tg = (tg or "").strip().lstrip("@")
    if not tg:
        return None
    m = Member.objects.filter(telegram__iexact=tg).first() or Member.objects.filter(telegram__iexact="@" + tg).first()
    if m is not None:
        return m
    c = TeamContact.objects.filter(telegram__iexact=tg).select_related("operator").first()
    return c.operator if c is not None and c.operator_id else None


def person_name(o):
    """Mas'ul nomi bitta ko'rinishda (PM 02.12 12:35): xodim — Member nomi («Saidabror»); umumiy akkaunt («STAR GROUP | IT SUPPORT») —
    uning operatori; Telegram foydalanuvchisi — bog'langan xodim nomi (kontakt nomi «Said Abror» emas)."""
    if o is None:
        return ""
    contact = getattr(o, "contact", None)
    if contact is not None and getattr(contact, "operator_id", None):
        return contact.operator.name
    if hasattr(o, "staff_name"):  # TgUser
        if o.member_id and o.member is not None:
            return o.member.name
        if contact is not None and contact.member_id and not contact.member.is_team:
            return contact.member.name
        return o.staff_name() or ""
    return getattr(o, "name", "") or ""


def prbc_names():
    """PRBC'dagi ijrochi F.I.Sh. -> xodim nomi: Telegram'i xodimga moslangan vazifalardan («G'ANIYEV XUSNIDDIN …» -> «Xusniddin»).
    Tanlangan ijrochi PRBC'da bog'lanmagan bo'lib vazifa boshqaga tushgan holat (AN24) ham shu bilan to'g'ri nomlanadi."""
    try:
        from prbc.models import Task
    except Exception:  # noqa: BLE001
        return {}
    out, seen = {}, {}
    for name, tg in (Task.objects.exclude(assignee="").exclude(support_task__assignee="").values_list("assignee", "support_task__assignee")
                     .distinct()[:500]):
        if tg not in seen:
            seen[tg] = person_name(member_by_tg(tg))
        if seen[tg] and name not in out:
            out[name] = seen[tg]
    return out


class _Owners:
    """Savol mas'uli: PRBC vazifa ijrochisi -> qabul qilgan xodim -> toifa mas'uli -> yozuv mas'uli."""

    def __init__(self):
        self.cat = {}
        self.s = Settings.load()

    def category(self, cat, group=None):
        """Toifa mas'uli savol guruhi profili bo'yicha (O1: operatorlar guruhida — operator mas'uli, EXT emas); kesh — (toifa, profil).
        Guruhsiz savol — agentlar profili (oqimda qolgan profil ta'sir qilmaydi)."""
        from .engine import category_owner, group_profile
        key = (cat, getattr(group, "profile", "") or "agents")
        if key not in self.cat:
            with group_profile(group):
                o = category_owner(cat, self.s, group=group) if cat else None
            self.cat[key] = person_name(o)
        return self.cat[key]

    def of(self, q, task_assignee=""):
        if task_assignee:
            return task_assignee
        if q.handler_id and q.handler is not None:
            return person_name(q.handler) or "—"
        resp = person_name(q.entry.responsible) if q.entry_id and q.entry and q.entry.responsible_id else ""
        return self.category(q.category, q.group if q.group_id else None) or resp or "—"


def independent(qs):
    """Mustaqil holatlar: (holatlar soni, bot hal qilgani) — support.cases (panel va bosh sahifa bilan bitta qoida, AN6)."""
    from . import cases
    return cases.count(qs)


def _pct(a, b):
    return f"{round(100 * a / b)}%" if b else "—"


def _prbc_rows(now):
    """PRBC vazifalari (bizniki, test guruhsiz): ijrochi -> (ochiq, muddati o'tgan)."""
    try:
        from prbc.control import OPEN
        from prbc.models import Task
    except Exception:  # noqa: BLE001 — prbc ilovasi yo'q
        return None
    rows = Counter(), Counter()
    qs = (Task.objects.filter(kind=Task.OURS, status_category__in=OPEN)
          .exclude(support_task__message__group__is_test=True).values_list("assignee", "due_at", "support_task__assignee"))
    names, pmap = {}, prbc_names()
    for name, due, tg in qs:
        if tg not in names:
            names[tg] = person_name(member_by_tg(tg))
        key = pmap.get(name) or names[tg] or (name or "—").strip() or "—"  # PRBC'dagi to'liq F.I.Sh. emas — xodim nomi (bitta ko'rinish)
        rows[0][key] += 1
        if due and due < now:
            rows[1][key] += 1
    return rows


def build(now=None, day=None):
    """Hisobot matni (Telegram HTML). day — Toshkent kuni (standart: kecha)."""
    now = now or timezone.now()
    local = timezone.localtime(now, _tz())
    day = day or (local.date() - timedelta(days=1))
    start, end = day_bounds(day)
    qs = questions(start, end)
    total = qs.count()
    from . import levels
    bot = qs.filter(levels.bot_q()).count()  # bot javob bergan, odamga uzatilmagan, yuborilgan va «xato» emas (AN61)
    drafted, wrong = levels.not_counted(qs)
    cases, solved = independent(qs) if total else (0, 0)
    owners = _Owners()
    esc_rows = list(qs.filter(status=Message.ESCALATED).select_related("group", "entry__responsible", "handler"))
    tasks = _task_assignees([q.pk for q in esc_rows])
    by_owner = Counter(owners.of(q, tasks.get(q.pk, "")) for q in esc_rows)

    lines = [f"🧭 <b>Nazorat hisoboti</b> — {day:%d.%m.%Y} (test guruhlarsiz)",
             f"\n<b>Savollar:</b> {total}",
             f"• bot hal qildi: hammasi {bot}/{total} ({_pct(bot, total)}) · mustaqil {solved}/{cases} ({_pct(solved, cases)})",
             f"• odamga uzatildi: {len(esc_rows)}"]
    if drafted or wrong:  # AN61: ulushga kirmaydi
        lines.insert(-1, f"• ulushga kirmagan: tayyorlangan, yuborilmagan {drafted} · «xato» belgilangan {wrong}")
    for name, n in by_owner.most_common(8):
        lines.append(f"   – {esc(name)}: {n}")
    if total:
        lines += _levels_lines(qs)

    opened = list(open_questions(now))
    otasks = _task_assignees([q.pk for q in opened])
    lines.append(f"\n<b>24 soatdan ortiq ochiq:</b> {len(opened)}")
    for q in opened[:OPEN_LIST]:
        hours = int((now - q.created_at).total_seconds() // 3600)
        link = q.group.message_link(q.message_id) if q.group_id and q.group else ""
        title = esc((q.group.title if q.group_id and q.group else "—")[:40])
        raw = ((q.entry.title if q.entry_id and q.entry else "") or q.problem or q.text or q.ocr_text or "").strip()
        what = esc(raw.splitlines()[0][:60]) if raw else ""
        ref = f'<a href="{esc(link)}">{hours} soat</a>' if link else f"{hours} soat"
        lines.append(f"• {ref} · {title} · {esc(owners.of(q, otasks.get(q.pk, '')))}" + (f" — {what}" if what else ""))
    if len(opened) > OPEN_LIST:
        lines.append(f"• … yana {len(opened) - OPEN_LIST} ta (/support → Savollar → «Odamga uzatilgan»)")

    lines += _protarget_lines(start, end)
    lines += _closed_reply_lines(start, end)
    lines += _taskless_lines(start, end)  # AN9 (d)
    lines += _announce_lines(start, end)  # M12 (b)
    lines += _claim_lines(qs)  # M12 (c)
    lines += _unbound_lines(start, end)  # AN24 (2)
    lines += _group_task_lines()  # AN39

    pr = _prbc_rows(now)
    if pr is not None:
        open_n, late_n = pr
        lines.append(f"\n<b>PRBC vazifalari:</b> ochiq {sum(open_n.values())}, muddati o'tgan {sum(late_n.values())}")
        for name, n in open_n.most_common(8):
            lines.append(f"   – {esc(name)}: ochiq {n}, muddati o'tgan {late_n.get(name, 0)}")
    return "\n".join(lines)


def auto_closed_mention(start, end):
    """AN17 (c): avto-yopilgan («avto: …») savol, ichida xodim ichki xodimni @ bilan ko'rsatgan va shundan keyin hech bir xodim
    mazmunli javob yozmagan, vazifa yo'q (28738: IT SUPPORT «@StargroupSaid») — ro'yxatdan tushib qolmasin."""
    from prbc.tasks import meaningful

    from .tasks import mentioned_internal
    for q in (questions(start, end).filter(resolution=Message.YES, resolved_by__startswith="avto", task__isnull=True)
              .select_related("group", "handler__member", "user").order_by("created_at")[:200]):
        rows = list(Message.objects.filter(question=q, kind__in=[Message.STAFF, Message.CLARIFY]).order_by("created_at")
                    .values_list("text", flat=True)[:20])
        last = max((i for i, t in enumerate(rows) if mentioned_internal(t)), default=None)
        if last is not None and not any(meaningful(t, refusal_ok=True, question=q) for t in rows[last + 1:]):
            yield q


ORPHAN = "mas'ulsiz"


def taskless_inner(start, end):
    """AN9 (d): vazifasiz ichki ish — odamga uzatilgan / «hal bo'lmadi», PRBC vazifasi yo'q, mas'uli ichki xodim (toifa
    egasi, handler yoki xodim @ bilan ko'rsatgan), tashqi jamoa (EXT) emas. -> [(savol, mas'ul nomi)]."""
    from .engine import ONEC_SIDE_RX, category_owner, onec_side_owner
    from .tasks import ext_only_mention, mentioned_internal
    out = []
    old = timezone.now() - timedelta(minutes=30)
    stuck = Q(stage="ask", status=Message.NEW, created_at__lte=old)  # bot so'rab, kutib qolgan (AN21 b)
    drafted = Q(status=Message.DRAFTED, created_at__lte=old)  # AN54 (c): Операторы guruhi qoralamasi 30 daqiqada ham javobsiz (29922)
    qs = (questions(start, end).filter(Q(status=Message.ESCALATED) | Q(resolution=Message.NO) | stuck | drafted)
          .exclude(resolution=Message.YES).filter(task__isnull=True)
          .select_related("group", "handler__member", "handler__contact__operator", "user", "entry__responsible"))
    auto = list(auto_closed_mention(start, end))
    # PM 03.12 16:35 (29161): boshqa vazifaga takror bo'lib qo'shilgan savol — vazifasi bor (o'sha vazifada), ro'yxatga kirmaydi
    from .models import SupportTask
    seen = set()
    for dups in (SupportTask.objects.filter(created_at__gte=start - timedelta(days=3)).exclude(duplicates=[])
                 .values_list("duplicates", flat=True)):
        seen.update(dups or [])
    for q in sorted([*qs.order_by("created_at")[:200], *auto], key=lambda x: x.created_at):
        if q.pk in seen:
            continue
        m = None
        replies = list(Message.objects.filter(question=q, kind__in=[Message.STAFF, Message.CLARIFY]).values_list("text", flat=True)[:10])
        for t in replies:
            m = mentioned_internal(t) or m
        if m is None and any(ext_only_mention(t) for t in replies):
            continue  # AN51: xodim faqat tashqi jamoani @ bilan ko'rsatgan («@Guzel_Taipova») — ish Pro-target'da, ichki ish emas
        if m is None and q.handler_id:  # umumiy akkaunt (@IT_StarGroup) — operatori (AN35 (3)); xodim — o'zi
            h = q.handler
            m = (h.contact.operator if h.contact_id and h.contact.operator_id else None) or (h.member if h.member_id else None)
        if (m is None or getattr(m, "level", "") == "EXT") and ONEC_SIDE_RX.search(q.answer_text or ""):
            m = onec_side_owner()  # kartada 1C tomoni kamchiligi (28697) — toifadan oldin (AN16), ichki ish
        if m is None and q.category:
            m = category_owner(q.category, group=q.group)
        if q.stage == "ask" and (m is None or getattr(m, "level", "") == "EXT") and q.entry_id and q.entry.responsible_id:
            m = q.entry.responsible
        if m is not None and getattr(m, "level", "") != "EXT":
            out.append((q, m.name))
            seen.add(q.pk)
        elif m is None and not q.category and not replies and q.created_at <= old and q.status in (Message.ESCALATED, Message.DRAFTED):
            out.append((q, ORPHAN))  # AN54 (b): 29857 — uzatilgan, toifasiz, mas'ulsiz va javobsiz savol tashlab ketilardi
            seen.add(q.pk)
        # mas'ul topilmagan / tashqi jamoa, lekin ichki xodim ish javobini yozgan — pastdagi qism (work_doer) ko'radi
        # (AN54 (e): 29857 → Xusniddin «tekshirib koring»; EXT xodimi javobi — work_doer'da hisobga olinmaydi)
    # AN35 (4): xodim javob berib yopgan (yoki agent @ bilan chaqirgan), lekin vazifasi yo'q savollar — ijrochi ishni qilgan xodim
    from .tasks import work_doer
    done = (questions(start, end).filter(task__isnull=True).filter(Q(staff_replies__isnull=False) | Q(resolved_by__startswith="xodim:"))
            .exclude(pk__in=seen).distinct()
            .select_related("group", "user").order_by("created_at")[:200])
    for q in done:
        m = work_doer(q)
        if m is not None:
            out.append((q, m.name))
    out.sort(key=lambda r: r[0].created_at)
    return out


def _taskless_lines(start, end, limit=5):
    rows = taskless_inner(start, end)
    if not rows:
        return []
    lines = [f"\n<b>Vazifasiz ichki ish:</b> {len(rows)}"]
    for q, who in rows[:limit]:
        link = q.group.message_link(q.message_id) if q.group_id and q.group else ""
        title = esc((q.text or q.ocr_text or "(rasm)").strip().replace("\n", " ")[:60])
        lines.append(f'• <a href="{esc(link)}">#{q.pk}</a> {esc(who)} — {title}' if link else f"• #{q.pk} {esc(who)} — {title}")
    return lines


def announcements(start, end):
    """Kun davomida e'lon deb olingan (bot javob bermagan) xabarlar — test guruhlarsiz."""
    return (Message.objects.filter(kind=Message.INFO, stage=Message.ANNOUNCE, created_at__gte=start, created_at__lt=end)
            .exclude(group__is_test=True).select_related("group").order_by("created_at"))


def _announce_lines(start, end, limit=5):
    rows = list(announcements(start, end))
    if not rows:
        return []
    out = [f"\n<b>E'lon deb olindi (bot jim):</b> {len(rows)} — so'rov bo'lsa, xodim javob bersin"]
    for m in rows[:limit]:
        link = m.group.message_link(m.message_id) if m.group_id and m.group else ""
        what = esc(" ".join((m.text or "(rasm)").split())[:70])
        out.append(f'• <a href="{esc(link)}">{what}</a>' if link else f"• {what}")
    return out


def _unbound_lines(start, end):
    """AN24: support tanlagan, lekin PRBC'da bog'lanmagan ijrochilar (vazifa boshqa odamga tushgan) — egasi moslashga qo'shsin."""
    try:
        from prbc.models import Task
    except Exception:  # noqa: BLE001
        return []
    rows = Counter()
    for sync in Task.objects.filter(support_task__created_at__gte=start, support_task__created_at__lt=end).values_list("sync", flat=True):
        if (sync or {}).get("unbound"):
            rows[sync["unbound"]] += 1
    # AN41 (3): bog'lanmagan xodim (@stargroupUlugbek) o'zi javob bergan, vazifasiz savollar — vazifa boshqaga tushirilmaydi
    from .tasks import reply_kind, unbound_staff
    asked = Counter()
    for a in (Message.objects.filter(kind=Message.STAFF, created_at__gte=start, created_at__lt=end, question__task__isnull=True,
                                     user__contact__isnull=False, user__member__isnull=True)
              .exclude(question__group__is_test=True).select_related("user__contact__member", "question")[:300]):
        if unbound_staff(a.user) and reply_kind(a.text, a.question):
            asked[a.user.username or a.user.staff_name()] += 1
    if not rows and not asked:
        return []
    parts = [f"@{esc(u)} — {n} vazifa" for u, n in rows.most_common(5)]
    parts += [f"@{esc(u)} — {n} savolga javob (vazifasiz)" for u, n in asked.most_common(5)]
    return ["\n<b>PRBC'da bog'lanmagan ijrochi:</b> " + ", ".join(parts)]


def _group_task_lines(limit=8):
    """AN39: agentlar guruhdan PRBC'ning o'z /vazifa'si bilan ochgan, ijrochisiz ochiq vazifalar — ijrochini PRBC'da egasi qo'yadi."""
    try:
        from prbc.group_tasks import for_ext, unassigned
        rows = list(unassigned()[:50])
        ext = [t for t in rows if for_ext(t)]  # AN39 (g): lokatsiya / vizit — Pro-target ishi, ijrochi qo'yilmaydi
    except Exception:  # noqa: BLE001
        return []
    rest = [t for t in rows if t not in ext]

    def codes(xs):
        return ", ".join(esc(t.code or str(t.prbc_id)) for t in xs[:limit]) + (" …" if len(xs) > limit else "")
    out = [f"\n<b>Ijrochisiz PRBC vazifalari (guruhdan):</b> {len(rest)} — {codes(rest)}"] if rest else []
    if ext:
        out.append(f"\n<b>Pro-target uchun (guruh vazifalari, ijrochi qo'yilmaydi):</b> {len(ext)} — {codes(ext)}")
    return out


def _claim_lines(qs, limit=5):
    """M12 (c): AI javobi bajarilmagan ishni tasdiqlagani uchun yuborilmagan (odamga uzatilgan) savollar — ortiqcha to'silsa ko'rinsin."""
    rows = list(qs.filter(timing__has_key="claim").select_related("group").order_by("created_at"))
    if not rows:
        return []
    out = [f"\n<b>Da'vo sabab uzatildi (AI «bajarildi» degan, javob yuborilmadi):</b> {len(rows)}"]
    for q in rows[:limit]:
        link = q.group.message_link(q.message_id) if q.group_id and q.group else ""
        what = esc(" ".join((q.text or q.ocr_text or "(rasm)").split())[:60])
        out.append(f'• <a href="{esc(link)}">{what}</a>' if link else f"• {what}")
    return out


def _closed_reply_lines(start, end, limit=5):
    """AN1: yopilgan («hal bo'ldi») savolga keyin qo'shilgan va xodim javob bermagan xabarlar (agent yangi muammoni eski
    javobga reply qilib yozgan bo'lishi mumkin) — soni va havolalar."""
    from .workload import scoped
    rows = []
    infos = (Message.objects.filter(kind=Message.INFO, created_at__gte=start, created_at__lt=end,
                                    question__resolution=Message.YES, question__resolved_at__isnull=False)
             .select_related("question", "group").order_by("created_at"))
    for m in infos:
        q = m.question
        if not scoped(Message.objects.filter(pk=q.pk)).exists() or (q.resolved_at and m.created_at < q.resolved_at):
            continue
        if Message.objects.filter(kind=Message.STAFF, question=q, created_at__gt=m.created_at).exists():
            continue
        rows.append(m)
    if not rows:
        return []
    out = [f"\n<b>Yopiq savolga qo'shilgan, javobsiz xabarlar:</b> {len(rows)}"]
    for m in rows[:limit]:
        link = m.group.message_link(m.message_id) if m.group_id and m.group else ""
        what = esc(((m.text or "(rasm)").strip().splitlines() or ["(rasm)"])[0][:60])
        out.append(f'• <a href="{esc(link)}">{what}</a>' if link else f"• {what}")
    return out


def _protarget_lines(start, end):
    """Pro-target paketlari (N8-1): kecha yuborilgan paketlar va muddatida hal bo'lmagani (eslatma) — havola bilan."""
    try:
        from prbc.models import AccessLog
    except Exception:  # noqa: BLE001
        return []
    rows = list(AccessLog.objects.filter(at__gte=start, at__lt=end, ok=True,
                                         action__in=["pt_geotag", "pt_moder", "pt_geotag_remind", "pt_moder_remind"]))
    if not rows:
        return []
    from collections import Counter
    c = Counter(r.action for r in rows)
    late = [r.question for r in rows if r.action.endswith("_remind") and r.question]
    out = [f"\n<b>Pro-target</b>: paket {c['pt_geotag'] + c['pt_moder']} (geoteg {c['pt_geotag']}, moderatsiya "
           f"{c['pt_moder']}) · muddatida hal bo'lmadi (eslatma) {len(late)}"]
    for q in Message.objects.filter(pk__in=late[:LEVEL_LIST]).select_related("group"):
        link = q.group.message_link(q.message_id) if q.group_id and q.group else ""
        title = esc((q.group.title if q.group_id and q.group else "—")[:40])
        out.append("   – " + (f'<a href="{esc(link)}">#{q.pk}</a>' if link else f"#{q.pk}") + f" · {title}")
    return out


def _levels_lines(qs):
    """L1 (ma'lumot / tekshiruv bilan yopiladi): bot o'zi yopgan ulush va xodimga ketgan L1 — sababi, havola bilan."""
    from . import levels
    lv = levels.summary(qs, limit=LEVEL_LIST, link=lambda q: q.group.message_link(q.message_id) if q.group_id and q.group else "")
    if not lv["l1"]:
        return []
    why = ", ".join(f"{r} {n}" for r, n in lv["reasons"].items() if n)
    out = [f"\n<b>L1</b> (ma'lumot / tekshiruv bilan yopiladi): bot o'zi {lv['l1_bot']}/{lv['l1']} ({lv['l1_bot_pct']}%), "
           f"maqsad {lv['target']}% · L2 (xodim amali): {lv['l2']}",
           f"• xodimga ketgan L1: {lv['l1_staff']}" + (f" — {why}" if why else "")]
    for it in lv["items"]:
        ref = f'<a href="{esc(it["link"])}">#{it["id"]}</a>' if it["link"] else f"#{it['id']}"
        out.append(f"   – {ref} [{esc(it['reason'])}] {esc(it['text'][:70])}")
    return out


def _task_assignees(qids):
    """Savol id -> PRBC vazifa ijrochisi (vazifa ochilgan bo'lsa)."""
    if not qids:
        return {}
    try:
        from prbc.models import Task
    except Exception:  # noqa: BLE001
        return {}
    out, names, pmap = {}, {}, prbc_names()
    for mid, name, tg in (Task.objects.filter(support_task__message_id__in=qids).exclude(assignee="")
                          .values_list("support_task__message_id", "assignee", "support_task__assignee")):
        if tg not in names:
            names[tg] = person_name(member_by_tg(tg))
        out[mid] = pmap.get(name) or names[tg] or name  # PRBC'dagi haqiqiy ijrochi ustun (vazifa boshqaga tushgan bo'lsa)
    return out


def tick(send, now=None, get=None, put=None):
    """_periodic'dan (AI hisobotidan keyin): har kuni REPORT_HOUR dan keyin bir marta. -> yuborildimi.
    Kun faqat muvaffaqiyatli yuborilgandan keyin belgilanadi (AN29): yiqilsa RETRY_MIN daqiqadan keyin qayta, TRIES urinishdan
    keyin admin chatga qisqa xato va o'sha kun boshqa urinilmaydi."""
    from . import ai_watch
    get, put = get or ai_watch._get, put or ai_watch._set
    now = now or timezone.now()
    local = timezone.localtime(now, _tz())
    day = local.strftime("%Y-%m-%d")
    if local.hour < REPORT_HOUR or get("control_day") == day:
        return False
    if get("summary_day") != day and local.hour < REPORT_HOUR + 1:
        return False  # AI hisoboti hali yuborilmagan — undan keyin (kechiksa ham, bir soatdan keyin baribir yuboriladi)
    fail = get("control_fail") or {}
    if fail.get("day") != day:
        fail = {}
    if fail and fail.get("at", 0) > now.timestamp() - RETRY_MIN * 60:
        return False
    try:
        send(build(now))
    except Exception as e:  # noqa: BLE001
        n = fail.get("n", 0) + 1
        log.exception("control report failed (%s/%s)", n, TRIES)
        put("control_fail", {"day": day, "n": n, "at": now.timestamp()})
        if n >= TRIES:
            put("control_day", day)
            try:
                send(f"⚠️ Nazorat hisoboti bugun yuborilmadi ({TRIES} urinish): {esc(type(e).__name__)}: {esc(str(e)[:200])}\n"
                     "Qo'lda: <code>manage.py support_control_report --send</code>")
            except Exception:  # noqa: BLE001
                log.exception("control report error notice failed")
        return False
    put("control_day", day)
    return True
