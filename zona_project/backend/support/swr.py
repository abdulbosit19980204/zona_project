"""Kesh: eskirgan qiymat darhol qaytadi, yangisi fonda hisoblanadi (stale-while-revalidate; AN14 — bosh sahifa / panel
so'rovi og'ir hisobni kutmaydi). Birinchi marta (kesh bo'sh) — darhol hisoblanadi. Test tranzaksiyasida — darhol."""
import logging
import threading
import time

from django.core.cache import cache

log = logging.getLogger("support")
KEEP = 24 * 3600  # eskirgan qiymat ham shuncha turadi (kechqurungi — ertalab ham darhol ko'rinadi, yoniga «yangilanmoqda»)


def put(key, val, keep=KEEP):
    """Tayyor qiymatni keshga yozish (fonda isitish)."""
    try:
        cache.set(key, {"at": time.time(), "val": val}, keep)
    except Exception:  # noqa: BLE001
        pass


def get(key, fn, fresh=60, keep=KEEP, info=None):
    """info (dict) berilsa — {"at": hisoblangan vaqt (epoch), "refreshing": eski qiymat, fonda yangilanmoqda}."""
    info = info if info is not None else {}
    try:
        hit = cache.get(key)
    except Exception:  # noqa: BLE001
        hit = None
    now = time.time()
    if isinstance(hit, dict) and "at" in hit and now - hit["at"] < fresh:
        info.update(at=hit["at"], refreshing=False)
        return hit["val"]
    from django.db import close_old_connections, connection
    if isinstance(hit, dict) and "at" in hit and not connection.in_atomic_block:
        info.update(at=hit["at"], refreshing=True)
        if cache.add(key + ":lock", 1, 300):
            def run():
                close_old_connections()
                try:
                    put(key, fn(), keep)
                except Exception:  # noqa: BLE001 — fon xatosi eski qiymatni buzmasin
                    log.exception("swr refresh %s", key)
                finally:
                    cache.delete(key + ":lock")
                    close_old_connections()
            threading.Thread(target=run, daemon=True, name="swr").start()
        return hit["val"]
    val = fn()
    put(key, val, keep)
    info.update(at=time.time(), refreshing=False)
    return val
