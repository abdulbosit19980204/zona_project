"""Agentning 1C marshruti (KOORDINATSIYA 3d P3): «agentda 19 nuqta o'rniga 4 chiqyapti», «marshrut tugagan»,
«маршрут не отображается» — bot savol beruvchining 1C'dagi marshrut hujjatlarini PRBC orqali o'qiydi va muddati, nuqtalar
sonini aytadi; muddati tugagan bo'lsa — supervayzer uzaytirishini.

PRBC: ``GET /integrations/connections/{id}/employee-mappings/`` (PRBC foydalanuvchi -> 1C xodim GUID, 1 soat kesh) va
``GET /integrations/route-periods/?connection=&employee=&view=all`` (1C'dan jonli, ~1 s) — faqat o'qish; marshrutni
uzaytirish (route-extensions, auto/run) bot HECH QACHON qilmaydi."""
import logging
import re
import threading
import time
from datetime import date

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
    routes = [r for r in (res or {}).get("routes") or [] if isinstance(r, dict) and not r.get("period_closed")]
    routes.sort(key=lambda r: r.get("end_date") or "", reverse=True)
    with _lock:
        _cache[key] = (time.time(), routes)
    return routes


def _d(s):
    try:
        return date.fromisoformat((s or "")[:10]).strftime("%d.%m.%Y")
    except ValueError:
        return s or "?"


def card(found, lang="uz"):
    """[(baza kodi, [hujjatlar])] -> matn."""
    lines, todo = [_t(lang, "🗓 Marshrutingiz (1C, jonli tekshiruv):", "🗓 Ваш маршрут (1С, проверено сейчас):")], []
    for code, routes in found:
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
        found = [(code, periods(cid, guid, client)) for cid, code, guid in mine]
    except PrbcError as e:
        log.warning("PRBC marshrut (%s): %s", pid, e)
        return ""
    return card(found, lang)
