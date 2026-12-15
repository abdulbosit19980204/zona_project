"""PRBC worker — alohida jarayon (systemd: foydali-prbc). Boshqa servislarga bog'liq emas.

    python manage.py prbc_worker          # doimiy: xodimlar har N daqiqada, vazifalar har 2 daqiqada
    python manage.py prbc_worker --once   # bitta to'liq sinxronlash (qo'lda yoki cron)
"""
import logging
import signal
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.db.models import Q
from django.utils import timezone

from prbc import access, control, people, tasks
from prbc.client import Client, PrbcError
from prbc.models import Connection

log = logging.getLogger("prbc")
TICK, TASK_EVERY, PUSH_EVERY = 10, 120, 30
ONEC_EVERY = 1200  # 1C zakazlar ro'yxati keshini isitish (onec.orders: kesh 30 daqiqa) — PRBC'dan mustaqil
STOCK_EVERY = 3600  # 1C qoldiq (onec.stock, NONFOOD ~30 s) — soatiga; katalog/omborlar — sutkada (keshda yo'q bo'lsa)
CATALOG_EVERY = 24 * 3600


def warm_onec():
    try:
        from onec import orders
        orders.warm()
    except Exception:  # noqa: BLE001 — 1C xatosi PRBC ishini to'xtatmasin
        log.exception("1C zakazlar keshi")


def warm_stock(force_catalog):
    """Alohida oqimda: qoldiq 30 s gacha — PRBC navbatini (vazifalar) to'xtatib turmasin."""
    import threading

    def run():
        close_old_connections()
        try:
            from onec import outlets, stock, visits
            stock.warm(force_catalog=force_catalog)
            visits.warm()  # 1C-4: agent marshrutlari (plan-visits, ~5–7 s) — soatiga
            if force_catalog:
                outlets.warm()  # 3c b: TT ro'yxati (yopilganmi, GUID; 8–9 s, 17–20 MB) — sutkada
        except Exception:  # noqa: BLE001
            log.exception("1C qoldiq / marshrut keshi")
        finally:
            close_old_connections()
    threading.Thread(target=run, name="onec-stock", daemon=True).start()


_HOME = {"at": 0.0}


def warm_home():
    """Bosh sahifa keshi («bugun», «7 kun») — ish vaqtida fonda, alohida oqimda (AN14)."""
    import threading

    from support import home
    if time.time() - _HOME["at"] < home.WARM_EVERY or not home.warm_due():
        return None
    if any(t.name == "home-warm" for t in threading.enumerate()):
        return None
    _HOME["at"] = time.time()

    def run():
        close_old_connections()
        try:
            home.warm()
        except Exception:  # noqa: BLE001 — panel keshi PRBC ishini to'xtatmasin
            log.exception("bosh sahifa keshi")
        finally:
            close_old_connections()
    t = threading.Thread(target=run, name="home-warm", daemon=True)
    t.start()
    return t


def scan_access():
    """Ruxsatlar nazorati; xato bo'lsa ham vaqt yoziladi (har 10 soniyada qayta urinmasin), sababi hisobotda."""
    try:
        from prbc import binding
        binding.scan()  # «raqam band»: A/B juftliklari — faqat hisobot
    except Exception:  # noqa: BLE001
        log.exception("PRBC bog'lash nazorati")
    try:
        access.scan()
    except Exception as e:  # noqa: BLE001
        log.exception("PRBC ruxsatlar nazorati")
        rep = dict(Connection.get().access_report or {})
        rep.update(error=str(e)[:500], error_at=timezone.now().isoformat())
        Connection.objects.filter(pk=1).update(access_scan_at=timezone.now(), access_scan_requested=False, access_report=rep)


class Command(BaseCommand):
    help = "PRBC: xodimlarni sinxronlash, bo'shaganlarni belgilash, vazifalarni yaratish va kuzatish"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="bitta sinxronlash va chiqish")

    def handle(self, *args, **opts):
        if opts["once"]:
            r = people.run()
            self.stdout.write(f"{'OK' if r.ok else 'XATO'}: {r.stats} {r.error}")
            return
        stop = {"flag": False}
        signal.signal(signal.SIGTERM, lambda *_: stop.update(flag=True))
        last_task = last_push = last_onec = last_stock = last_catalog = 0.0
        self.stdout.write("PRBC worker ishga tushdi")
        while not stop["flag"]:
            close_old_connections()
            if time.time() - last_onec >= ONEC_EVERY:
                last_onec = time.time()
                warm_onec()  # «zakaz №… отменен» savoliga 1C'ni kutmasdan javob (keshdan)
            if time.time() - last_stock >= STOCK_EVERY:
                last_stock = time.time()
                full = time.time() - last_catalog >= CATALOG_EVERY
                if full:
                    last_catalog = time.time()
                warm_stock(full)  # «недостаточно остатка», «tovar yo'q» — qoldiq soatiga, katalog sutkada
            try:
                warm_home()
                conn = Connection.get()
                Connection.objects.filter(pk=1).update(worker_beat=timezone.now())
                if conn.enabled and conn.phone and conn.password_enc:
                    due = (conn.last_sync_at is None
                           or (timezone.now() - conn.last_sync_at).total_seconds() >= max(5, conn.sync_minutes) * 60)
                    if conn.sync_requested or due:
                        people.run(conn)
                    from support.models import SupportTask
                    if SupportTask.objects.filter(status=SupportTask.QUEUED, attempts__lt=3).exists():
                        tasks.process_support_queue(client=Client(Connection.get()))  # bot navbati — ~10 soniyada
                    if time.time() - last_push >= PUSH_EVERY:
                        last_push = time.time()
                        client = Client(Connection.get())
                        control.push_status(client=client)  # savol hal bo'ldi -> Done, xodim javob yozdi -> In Progress
                        control.watch_overdue(client=client)  # muddati o'tgan -> izoh + shoshilinch
                    if access.scan_due(conn):
                        scan_access()  # «yangi tochka» ruxsatlari: barcha savdo vakillari (doimiy nazorat)
                    if time.time() - last_task >= TASK_EVERY or conn.sync_requested:
                        last_task = time.time()
                        tasks.poll(client=Client(Connection.get()))  # holat va "bajarildi" hisoboti
                        tasks.await_agent()  # Done, dalilsiz — savol egasidan «hal bo'ldimi?» / muddat (AN3)
                        try:  # AN39: guruhdan PRBC'ning o'z /vazifa'si bilan ochilgan vazifalar — faqat o'qish, savolga bog'lash
                            from prbc import group_tasks
                            group_tasks.scan(Client(Connection.get()))
                            group_tasks.route(Client(Connection.get()))  # AN39 (d)–(g): yangi ijrochisiz guruh vazifalari
                        except Exception:  # noqa: BLE001
                            log.exception("guruh vazifalari")
                elif conn.sync_requested:  # ulanish yoqilmagan — so'rov bajarilmaydi, aniq sababi yoziladi
                    from prbc.views import not_ready
                    Connection.objects.filter(pk=1).update(sync_requested=False, last_error=not_ready(conn))
            except PrbcError as e:
                Connection.objects.filter(pk=1).update(last_error=str(e)[:2000])
            except Exception:  # noqa: BLE001 — worker hech qachon yiqilmasin
                log.exception("prbc worker tick failed")
            for _ in range(TICK):
                if stop["flag"] or Connection.objects.filter(Q(sync_requested=True) | Q(access_scan_requested=True), pk=1).exists():
                    break
                time.sleep(1)
