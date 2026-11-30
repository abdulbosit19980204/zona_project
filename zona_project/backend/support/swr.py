"""Kesh: eskirgan qiymat darhol qaytadi, yangisi fonda hisoblanadi (stale-while-revalidate; AN14 — bosh sahifa / panel
so'rovi og'ir hisobni kutmaydi). Birinchi marta (kesh bo'sh) — darhol hisoblanadi. Test tranzaksiyasida — darhol."""
import logging
import threading
import time

from django.core.cache import cache

log = logging.getLogger("support")


def get(key, fn, fresh=60, keep=1800):
    try:
        hit = cache.get(key)
    except Exception:  # noqa: BLE001
        hit = None
    now = time.time()
    if isinstance(hit, dict) and "at" in hit and now - hit["at"] < fresh:
        return hit["val"]
    from django.db import close_old_connections, connection
    if isinstance(hit, dict) and "at" in hit and not connection.in_atomic_block:
        if cache.add(key + ":lock", 1, 300):
            def run():
                close_old_connections()
                try:
                    cache.set(key, {"at": time.time(), "val": fn()}, keep)
                except Exception:  # noqa: BLE001 — fon xatosi eski qiymatni buzmasin
                    log.exception("swr refresh %s", key)
                finally:
                    cache.delete(key + ":lock")
                    close_old_connections()
            threading.Thread(target=run, daemon=True, name="swr").start()
        return hit["val"]
    val = fn()
    try:
        cache.set(key, {"at": time.time(), "val": val}, keep)
    except Exception:  # noqa: BLE001
        pass
    return val
