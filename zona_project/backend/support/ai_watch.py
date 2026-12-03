"""AI limitlari kuzatuvi — admin chatiga xabar: provayder balansi/limiti tugadi, qayta ishladi, kunlik limit tugayapti,
har kuni ertalab qisqa hisobot (qancha so'rov, token, qancha qoldi).

Provayderlar (Anthropic, OpenAI, Gemini) qolgan balansni API orqali bermaydi — shuning uchun holat ularning xato
javoblaridan («credit balance is too low», «no credits», 429 «exceeded your current quota») va o'zimizning jurnalimizdan
(`zona.AIUsage`: so'rovlar, tokenlar) aniqlanadi. Ichki kunlik limit — `Settings.ai_daily_limit` (support so'rovlari, 24 soat).

Xabarlar takrorlanmaydi: holat o'zgarganda bir marta (holat Redis keshida, kesh ishlamasa — jarayon xotirasida)."""
import html
import logging
import re
from datetime import timedelta

from django.core.cache import cache
from django.db.models import Count, Max, Q, Sum
from django.utils import timezone

log = logging.getLogger("support")
esc = html.escape

CHECK_EVERY = 600        # soniya — _periodic shuncha vaqtda bir tekshiradi
WINDOW_MIN = 30          # provayder «ishlamayapti» deyish uchun oyna
MIN_FAILS = 3            # oynada kamida shuncha xato va bitta ham muvaffaqiyat yo'q
SUMMARY_HOUR = 9         # Toshkent vaqti — kunlik hisobot
LIMIT_STEPS = (50, 80, 95, 100)  # ichki kunlik limit: shu foizlarda ogohlantirish

CREDIT_RX = re.compile(r"credit balance is too low|no credits|insufficient[_ ]quota|purchase credits|billing", re.I)
QUOTA_RX = re.compile(r"\b429\b|exceeded your current quota|resource[_ ]?exhausted|rate.?limit|too many requests", re.I)
MODEL_RX = re.compile(r"no longer available|model .{0,40}not found|model yoki manzil topilmadi|does not exist", re.I)

HELP = {
    "anthropic": "console.anthropic.com → Plans & Billing",
    "openai": "platform.openai.com → Settings → Billing",
    "gemini": "aistudio.google.com → limitlar (bepul tarif kunlik limiti ertasi kuni tiklanadi)",
}

_mem: dict = {}


def _ck(key):
    """Kesh kaliti bo'shliqsiz (PM 03.12 P3: «aiwatch:state:Anthrophic claude» — har tick'da CacheKeyWarning)."""
    import re
    return "aiwatch:" + re.sub(r"[^\w:.-]+", "_", key or "")


def _get(key, default=None):
    try:
        v = cache.get(_ck(key))
    except Exception:  # noqa: BLE001 — kesh ishlamasa ham kuzatuv to'xtamasin
        v = None
    return _mem.get(key, default) if v is None else v


def _set(key, value, ttl=40 * 86400):
    _mem[key] = value
    try:
        cache.set(_ck(key), value, ttl)
    except Exception:  # noqa: BLE001
        pass


def classify(error):
    """Xato matni -> 'credit' | 'quota' | 'model' | 'other' | ''."""
    e = error or ""
    if not e:
        return ""
    if CREDIT_RX.search(e):
        return "credit"
    if QUOTA_RX.search(e):
        return "quota"
    if MODEL_RX.search(e):
        return "model"
    return "other"


def _kinds():
    from zona.models import AIProvider
    return {p.name: p.kind for p in AIProvider.objects.all()}


def _support_providers():
    """Support boti ishlatadigan provayderlar (asosiy + zaxira) nomlari."""
    from zona.models import AITaskConfig
    c = AITaskConfig.objects.filter(task=AITaskConfig.SUPPORT).select_related("provider", "fallback_provider").first()
    if not c or not c.enabled:
        return []
    return [p.name for p in (c.provider, c.fallback_provider) if p is not None]


def provider_states(now=None):
    """{provayder: {"state": "ok"|"credit"|"quota"|"model"|"idle", "ok": n, "fail": n, "last_ok": dt, "error": str}}
    oxirgi WINDOW_MIN daqiqa bo'yicha (barcha vazifalar — support, tahlil, tarjima)."""
    from zona.models import AIUsage
    now = now or timezone.now()
    since = now - timedelta(minutes=WINDOW_MIN)
    rows = AIUsage.objects.filter(at__gte=since)
    out = {}
    for r in rows.order_by().values("provider").annotate(n_ok=Count("id", filter=Q(ok=True)), n_fail=Count("id", filter=Q(ok=False))):
        name = r["provider"]
        last_err = rows.filter(provider=name, ok=False).order_by("-at").values_list("error", flat=True).first() or ""
        kind = classify(last_err)
        if r["n_ok"] == 0 and r["n_fail"] >= MIN_FAILS and kind in ("credit", "quota", "model"):
            state = kind
        else:
            state = "ok" if r["n_ok"] else "idle"
        out[name] = {"state": state, "ok": r["n_ok"], "fail": r["n_fail"], "error": last_err[:200]}
    for name, last in AIUsage.objects.filter(ok=True).order_by().values_list("provider").annotate(m=Max("at")):
        if name in out:
            out[name]["last_ok"] = last
    return out


def daily_use(now=None):
    """Support so'rovlari oxirgi 24 soatda va ichki limit: (ishlatilgan, limit, foiz)."""
    from zona.models import AIUsage

    from .models import Settings
    now = now or timezone.now()
    used = AIUsage.objects.filter(task="support", at__gte=now - timedelta(days=1), ok=True).count()  # faqat muvaffaqiyatli
    limit = Settings.load().ai_daily_limit or 0
    return used, limit, (round(100 * used / limit) if limit else 0)


def _n(v):
    return f"{v or 0:,}".replace(",", " ")


def _fmt_ago(dt, now):
    if not dt:
        return "hali bo'lmagan"
    mins = int((now - dt).total_seconds() // 60)
    if mins < 60:
        return f"{mins} daq oldin"
    if mins < 48 * 60:
        return f"{mins // 60} soat oldin"
    return f"{mins // 1440} kun oldin"


STATE_TEXT = {
    "credit": "🔴 balans tugagan",
    "quota": "🟠 limit tugagan (429)",
    "model": "🟠 model topilmadi (sozlama xato)",
    "ok": "🟢 ishlayapti",
    "idle": "⚪ so'rov yo'q",
}


def _down_text(name, st, kinds, now):
    kind = kinds.get(name, "")
    lines = [f"{STATE_TEXT[st['state']].split(' ', 1)[0]} <b>AI: {esc(name)}</b> — {STATE_TEXT[st['state']].split(' ', 1)[1]}.",
             f"Oxirgi {WINDOW_MIN} daqiqada {st['fail']} ta so'rov xato, muvaffaqiyatli — 0 "
             f"(oxirgi muvaffaqiyatli: {_fmt_ago(st.get('last_ok'), now)}).",
             f"Xato: <code>{esc(st['error'][:160])}</code>"]
    if st["state"] == "credit" and kind in HELP:
        lines.append(f"To'ldirish: {HELP[kind]}")
    elif st["state"] == "quota" and kind in HELP:
        lines.append(HELP[kind])
    elif st["state"] == "model":
        lines.append("Panel → AI sozlamalari: modelni yangisiga almashtiring.")
    return "\n".join(lines)


def check(send, now=None):
    """Holat o'zgarishlarini aniqlab, admin chatiga xabar matnlarini yuboradi. send(text) — yuboruvchi.
    Qaytaradi: yuborilgan xabarlar soni."""
    now = now or timezone.now()
    kinds = _kinds()
    states = provider_states(now)
    sent = 0
    for name, st in states.items():
        prev = _get("state:" + name, "ok")
        cur = st["state"] if st["state"] in ("credit", "quota", "model") else ("ok" if st["state"] == "ok" else prev)
        if cur == prev:
            continue
        _set("state:" + name, cur)
        if cur in ("credit", "quota", "model"):
            send(_down_text(name, st, kinds, now))
            sent += 1
        elif prev in ("credit", "quota", "model"):
            send(f"🟢 <b>AI: {esc(name)}</b> — yana ishlayapti (oxirgi {WINDOW_MIN} daqiqada {st['ok']} ta muvaffaqiyatli so'rov).")
            sent += 1
    support = _support_providers()
    if support:
        down = all(_get("state:" + n, "ok") in ("credit", "quota", "model") for n in support)
        was = _get("support_down", False)
        if down != was:
            _set("support_down", down)
            if down:
                send("⚠️ <b>Support boti hozir AI'siz ishlayapti</b> — asosiy va zaxira provayder ("
                     + ", ".join(esc(n) for n in support) + ") ishlamayapti. Bot faqat bilim bazasidan javob beradi, "
                     "qolgan savollar xodimga uzatiladi.")
            else:
                send("🟢 <b>Support boti AI bilan yana ishlayapti.</b>")
            sent += 1
    used, limit, pct = daily_use(now)
    if limit:
        step = max([s for s in LIMIT_STEPS if pct >= s], default=0)
        prev_step = _get("limit_step", 0)
        if step > prev_step:
            left = max(0, limit - used)
            head = "🔴 tugadi" if step >= 100 else ("🟠 tugayapti" if step >= 80 else "🟡 yarmi ishlatildi")
            send(f"{head} — <b>AI kunlik limiti</b>: oxirgi 24 soatda {used} / {limit} so'rov ({pct}%), qoldi {left}.\n"
                 "Limit — Panel → Support sozlamalari → «AI: kunlik so'rov limiti».")
            sent += 1
        if step != prev_step:
            _set("limit_step", step)
    for r in _budgets(now):  # haqiqiy limitlar: kunlik so'rov/token, oylik $ — 50/80/95/100% da bir marta (davr bo'yicha)
        if not r["pct"]:
            continue
        key, pct_b = max(r["pct"].items(), key=lambda kv: kv[1])
        step = max([x for x in LIMIT_STEPS if pct_b >= x], default=0)
        slot = f"bstep:{r['name']}:{key}:" + (r["reset_at"][:7] if key == "monthly_usd" else r["reset_at"][:10])
        prev_step = _get(slot, 0)
        if step > prev_step:
            head = "🔴 tugadi" if step >= 100 else ("🟠 tugayapti" if step >= 80 else "🟡 yarmi ishlatildi")
            what = {"daily_requests": "kunlik so'rov limiti", "daily_tokens": "kunlik token limiti",
                    "monthly_usd": "oylik byudjet"}[key]
            send(f"{head} — <b>AI: {esc(r['name'])}</b>, {what}: {pct_b}%.\n" + "\n".join(budget_lines(now)))
            sent += 1
            _set(slot, step)
    return sent


def summary(now=None, days=1):
    """Kunlik hisobot matni: har provayder — so'rovlar (muvaffaqiyatli/xato), tokenlar, oy boshidan tokenlar, holati;
    ichki kunlik limit."""
    from zona.models import AIUsage
    from .resolution import TZ
    now = now or timezone.now()
    since = now - timedelta(days=days)
    local = timezone.localtime(now, TZ)
    month_start = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    states = provider_states(now)
    rows = (AIUsage.objects.filter(at__gte=since).order_by().values("provider")
            .annotate(n_ok=Count("id", filter=Q(ok=True)), n_fail=Count("id", filter=Q(ok=False)),
                      i=Sum("input_tokens"), o=Sum("output_tokens")).order_by("-n_ok"))
    month = {r["provider"]: (r["i"] or 0) + (r["o"] or 0) for r in AIUsage.objects.filter(at__gte=month_start)
             .order_by().values("provider").annotate(i=Sum("input_tokens"), o=Sum("output_tokens"))}
    last_ok = dict(AIUsage.objects.filter(ok=True).order_by().values_list("provider").annotate(m=Max("at")))
    lines = [f"📊 <b>AI hisobot</b> — oxirgi {24 * days} soat ({local:%d.%m %H:%M})"]
    for r in rows:
        name = r["provider"]
        total = r["n_ok"] + r["n_fail"]
        st = states.get(name, {}).get("state")
        if st not in STATE_TEXT or st == "idle":
            st = "ok" if r["n_ok"] else (classify(AIUsage.objects.filter(provider=name, ok=False, at__gte=since)
                                                .values_list("error", flat=True).first()) or "idle")
            st = st if st in STATE_TEXT else "idle"
        tok = (r["i"] or 0) + (r["o"] or 0)
        err_pct = f", {round(100 * r['n_fail'] / total)}% xato" if total and r["n_fail"] else ""
        lines.append(f"\n<b>{esc(name)}</b> — {STATE_TEXT[st]}\n"
                     f"• so'rov: {total} (✅ {r['n_ok']}, ❌ {r['n_fail']}{err_pct})\n"
                     f"• token: {_n(tok)} (kirish {_n(r['i'])}, chiqish {_n(r['o'])}); oy boshidan {_n(month.get(name))}\n"
                     f"• oxirgi muvaffaqiyatli: {_fmt_ago(last_ok.get(name), now)}")
    if not rows:
        lines.append("\nSo'rov bo'lmagan.")
    blines = budget_lines(now)
    if blines:
        lines.append("\n<b>Haqiqiy limitlar (o'lchangan / byudjet)</b>")
        lines.extend(blines)
    used, limit, pct = daily_use(now)
    if limit:
        lines.append(f"\n<b>Ichki kunlik limit (support)</b>: {used} / {limit} ({pct}%), qoldi {max(0, limit - used)}.")
    return "\n".join(lines)


def _budgets(now=None):
    from zona.ai import budget
    from zona.models import AIProvider
    # hamma faol provayder (kalit bor) — limit yozilmagan yangi kalit ham ko'rinadi (30.11: yangi «PRO» kalit panelda yo'q edi)
    return [budget.report(p, now) for p in AIProvider.objects.filter(is_active=True).exclude(api_key_enc="").order_by("id")]


def budget_lines(now=None):
    """Har provayder: bugun (provayder kuni bo'yicha) va oy — so'rov, token, $; limitga nisbatan %."""
    out = []
    for r in _budgets(now):
        L, t, m = r["limits"], r["today"], r["month"]
        if r["blocked"]:
            out.append(f"• {esc(r['name'])}: ⛔ {esc(r['blocked'])}")
            continue
        bits = []
        if L.get("daily_requests"):
            bits.append(f"bugun {t['requests']} / {L['daily_requests']} so'rov ({r['pct']['daily_requests']}%)")
        if L.get("daily_tokens"):
            bits.append(f"{_n(t['tokens'])} / {_n(L['daily_tokens'])} token ({r['pct']['daily_tokens']}%)")
        if L.get("monthly_usd"):
            bits.append(f"oy ${m['usd']:.2f} / ${L['monthly_usd']} ({r['pct']['monthly_usd']}%), "
                        f"~{_n(r.get('monthly_token_budget'))} token ≈ {_n(r.get('monthly_request_budget'))} so'rov/oy")
        models = L.get("models") or {}
        per = [f"{esc(k)} {r['per_model'].get(k, 0)}/{v.get('rpd', v.get('rpd_seen'))}"
               + (" (o'lchangan)" if v.get("rpd") is None else "")
               for k, v in models.items() if v.get("rpd") or v.get("rpd_seen")]
        if per:
            bits.append("modellar: " + ", ".join(per))
        if not bits:  # limit yozilmagan (yangi kalit): faqat haqiqiy sarf — limit 429 bo'yicha o'zi o'rganiladi
            bits.append(f"bugun {t['requests']} so'rov, {_n(t['tokens'])} token; oy {_n(m['tokens'])} token — limit hali o'lchanmagan")
        out.append(f"• {esc(r['name'])}: " + "; ".join(bits))
    return out


def tick(send, now=None):
    """_periodic'dan: CHECK_EVERY da bir — check(); har kuni SUMMARY_HOUR da — summary()."""
    import time
    if time.time() - _mem.get("_last_check", 0) < CHECK_EVERY:
        return 0
    _mem["_last_check"] = time.time()
    from .resolution import TZ
    now = now or timezone.now()
    n = check(send, now)
    local = timezone.localtime(now, TZ)
    day = local.strftime("%Y-%m-%d")
    if local.hour >= SUMMARY_HOUR and _get("summary_day") != day:
        _set("summary_day", day)
        send(summary(now))
        n += 1
    return n
