"""Agentning 1C marshruti (KOORDINATSIYA 3d P3): «agentda 19 nuqta o'rniga 4 chiqyapti», «marshrut tugagan»,
«маршрут не отображается» — bot savol beruvchining 1C'dagi marshrut hujjatlarini PRBC orqali o'qiydi va muddati, nuqtalar
sonini aytadi; muddati tugagan bo'lsa — supervayzer uzaytirishini.

PRBC: ``GET /integrations/connections/{id}/employee-mappings/`` (PRBC foydalanuvchi -> 1C xodim GUID, 1 soat kesh) va
``GET /integrations/route-periods/?connection=&employee=&view=all`` (1C'dan jonli, ~1 s) — faqat o'qish; marshrutni
uzaytirish — faqat «route_extend» amali bilan (N8-2, egasi 29.11 «L2 sozlamalar orqali»): «Tasdiq bilan (supervayzer)»,
standart O'chiq; muddati tugagan va ``extendable`` hujjat — yangi tugash = min(eski tugash + davr uzunligi, ``max_end_date``);
supervayzer ✅ bosgach ``POST /integrations/route-extensions/ {connection, end_date, documents}``. auto/run — hech qachon."""
import logging
import re
import threading
import time
from datetime import date, timedelta

from .client import PrbcError, items_of
from .outlets import TIMEOUT, connection

log = logging.getLogger("prbc")

ROUTE_RX = re.compile(r"marshr|маршр", re.I)
ISSUE_RX = re.compile(r"chiqma|chikma|ko.?rinma|korinma|tushma|kam\b|faqat\s+\d|\byo.?q\b|muddat|tugad|tugag|"
                      r"не\s+(вид|отобр|показ|выход)|только\s+\d|всего\s+\d|вместо|должно\s+быть|пропал|истек|законч|"
                      r"\d+\s*(ta\s+)?(nuqta|tochka|точ)|o.?rniga", re.I)
BASES = ("food", "nonfood")
MAP_TTL = 3600
TTL = 300
SOON = 3

_maps = {"at": 0.0, "rows": {}}
_cache: dict = {}
_lock = threading.Lock()


def _t(lang, uz, ru):
    return ru if lang == "ru" else uz


def is_question(text):
    """Marshrut haqida va muammo bor (kam / ko'rinmayapti / tugagan) — faqat savol matni (skrinshotda «Маршрут» doim bor)."""
    return bool(ROUTE_RX.search(text or "") and ISSUE_RX.search(text or ""))


def employee_of(pid, client):
    """PRBC foydalanuvchi -> [(baza id, kod, 1C xodim GUID)] (employee-mappings, 1 soat kesh)."""
    now = time.time()
    with _lock:
        fresh = _maps["rows"] and now - _maps["at"] < MAP_TTL
        rows = _maps["rows"]
    if not fresh:
        rows = {}
        for c in items_of(client.get("/integrations/connections/", {"page_size": 50})):
            if c.get("code") not in BASES or not c.get("id"):
                continue
            mp = client.get(f"/integrations/connections/{c['id']}/employee-mappings/")
            for r in (mp or {}).get("rows") or []:
                if r.get("employee_user_id") and r.get("external_guid"):
                    rows.setdefault(r["employee_user_id"], []).append((c["id"], c["code"], r["external_guid"]))
        with _lock:
            _maps.update(at=now, rows=rows)
    return rows.get(pid, [])


def periods(conn_id, guid, client):
    key = (conn_id, guid)
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < TTL:
            return hit[1]
    res = client.get("/integrations/route-periods/", {"connection": conn_id, "employee": guid, "view": "all"})
    routes = [{**r, "_max_end": (res or {}).get("max_end_date")} for r in (res or {}).get("routes") or []
              if isinstance(r, dict) and not r.get("period_closed")]
    routes.sort(key=lambda r: r.get("end_date") or "", reverse=True)
    with _lock:
        _cache[key] = (time.time(), routes)
    return routes


def _d(s):
    try:
        return date.fromisoformat((s or "")[:10]).strftime("%d.%m.%Y")
    except ValueError:
        return s or "?"


def new_end(r):
    """Uzaytirilgan tugash sanasi: min(eski tugash + davr uzunligi, max_end_date) yoki None (uzaytirib bo'lmaydi)."""
    try:
        start, end = date.fromisoformat(r["start_date"][:10]), date.fromisoformat(r["end_date"][:10])
    except (KeyError, TypeError, ValueError):
        return None
    target = end + timedelta(days=(end - start).days + 1)
    cap = r.get("_max_end")
    if cap:
        try:
            target = min(target, date.fromisoformat(str(cap)[:10]))
        except ValueError:
            pass
    return target if target > end else None


def extend(found, client, lang="uz"):
    """Muddati tugagan, uzaytiriladigan hujjatlar: «route_extend» avtomatik / tasdiqlangan — uzaytiradi; «Tasdiq bilan»
    (hali tasdiqlanmagan) — kerakligini yozadi. -> {document_guid: qator}."""
    from .actions import _CTX, allowed, mode, APPROVE
    from .models import AccessLog
    conn = connection()
    out = {}
    for _code, cid, routes in found:
        for r in routes[:2]:
            if not (r.get("expired") and r.get("extendable") and r.get("document_guid")):
                continue
            end = new_end(r)
            if end is None:
                continue
            span = f"{_d(r.get('end_date'))} → {end.strftime('%d.%m.%Y')} (№{r.get('document_number') or '—'})"
            if allowed(conn, "route_extend"):
                ctx = _CTX.get() or {}
                try:
                    client.post("/integrations/route-extensions/", {"connection": cid, "end_date": end.isoformat(),
                                                                    "documents": [r["document_guid"]]})
                    AccessLog.objects.create(source=AccessLog.BOT, action="route_extend", ok=True, question=ctx.get("question"),
                                             text=f"marshrut muddati uzaytirildi: {span}",
                                             before={"end_date": r.get("end_date"), "document": r.get("document_guid")},
                                             after={"end_date": end.isoformat()})
                    out[r["document_guid"]] = _t(lang, f"✅ Muddat uzaytirildi: {span} — 1C'da bir necha daqiqada yangilanadi, "
                                                       "keyin ilovada sinxronizatsiya qiling.",
                                                 f"✅ Срок продлён: {span} — в 1С обновится через несколько минут, затем "
                                                 "сделайте синхронизацию в приложении.")
                except Exception as e:  # noqa: BLE001 — PRBC rad etdi (moderator doirasi) — odatdagi yo'l
                    log.info("route extend %s: %s", r.get("document_guid"), e)
                    AccessLog.objects.create(source=AccessLog.BOT, action="route_extend", ok=False,
                                             question=ctx.get("question"), text=f"uzaytirilmadi: {span}: {e}"[:500])
            elif mode(conn, "route_extend") == APPROVE:
                out[r["document_guid"]] = _t(lang, f"🕐 Supervayzer tasdiqlasa bot uzaytiradi: {span}",
                                             f"🕐 Бот продлит после подтверждения супервайзера: {span}")
    return out


def card(found, lang="uz", ext=None):
    """[(baza kodi, baza id, [hujjatlar])] -> matn. ext — {document_guid: uzaytirish qatori}."""
    ext = ext or {}
    lines, todo = [_t(lang, "🗓 Marshrutingiz (1C, jonli tekshiruv):", "🗓 Ваш маршрут (1С, проверено сейчас):")], []
    for code, _cid, routes in found:
        if not routes:
            lines.append(_t(lang, f"• {code}: marshrut hujjati topilmadi", f"• {code}: документ маршрута не найден"))
            todo.append(_t(lang, "Marshrut hujjati yo'q — supervayzeringizga ayting, u 1C'da marshrut tuzadi.",
                           "Документа маршрута нет — скажите супервайзеру, он составит маршрут в 1С."))
            continue
        for r in routes[:2]:
            head = f"• {code}: №{r.get('document_number') or '—'} · {_d(r.get('start_date'))}–{_d(r.get('end_date'))}"
            if r.get("rows") is not None:
                head += _t(lang, f" · nuqtalar: {r['rows']}", f" · точек: {r['rows']}")
            if r.get("expired"):
                ago = r.get("days_expired")
                state = (_t(lang, f"❗ muddati {ago} kun oldin tugagan", f"❗ срок истёк {ago} дн. назад") if ago
                         else _t(lang, "❗ muddati tugagan", "❗ срок истёк"))
                if r.get("document_guid") in ext:
                    todo.append(ext[r["document_guid"]])
                else:
                    todo.append(_t(lang, "Marshrut muddati tugagan — supervayzer PRBC → «Marshrut muddatlari» da uzaytiradi; "
                                         "keyin ilovada sinxronizatsiya qiling.",
                                   "Срок маршрута истёк — супервайзер продлит его в PRBC → «Сроки маршрутов»; затем "
                                   "сделайте синхронизацию в приложении."))
            elif (r.get("days_left") or 0) <= SOON:
                state = _t(lang, f"⚠️ {r.get('days_left')} kunda tugaydi", f"⚠️ закончится через {r.get('days_left')} дн.")
                todo.append(_t(lang, "Marshrut tez orada tugaydi — supervayzerga uzaytirishni ayting.",
                               "Маршрут скоро закончится — попросите супервайзера продлить."))
            else:
                state = _t(lang, f"🟢 amalda ({r.get('days_left')} kun qoldi)", f"🟢 действует (осталось {r.get('days_left')} дн.)")
            lines.append(f"{head} · {state}")
    if not todo:
        todo.append(_t(lang, "1C'da marshrut amalda. Ilovada kam nuqta ko'rinsa — sinxronizatsiya qiling va «Podklyucheniya»"
                             " dagi nuqtalarni faollashtiring; tashrif kunini supervayzer tekshiradi.",
                       "В 1С маршрут действует. Если в приложении видно мало точек — сделайте синхронизацию и активируйте"
                       " точки в «Подключениях»; день визита проверит супервайзер."))
    return "\n".join(lines) + "\n\n👉 " + _t(lang, "Nima qilish kerak:", "Что делать:") + "\n" + "\n".join(f"• {x}" for x in todo)


def handle(text, user=None, lang="uz", client=None):
    """Karta matni yoki "" (bu savol emas / bog'lanmagan / PRBC javob bermadi)."""
    if user is None or not is_question(text):
        return ""
    conn = connection()
    if conn is None and client is None:
        return ""
    from .control import _prbc_of_tg
    pid = _prbc_of_tg(user, conn)
    if not pid:
        return ""
    if client is None:
        from .client import Client
        client = Client(conn)
        client.timeout = TIMEOUT
    try:
        mine = employee_of(pid, client)
        if not mine:
            return ""
        found = [(code, cid, periods(cid, guid, client)) for cid, code, guid in mine]
    except PrbcError as e:
        log.warning("PRBC marshrut (%s): %s", pid, e)
        return ""
    return card(found, lang, extend(found, client, lang))
