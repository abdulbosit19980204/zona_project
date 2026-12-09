"""AN40 (2), PM 04.12 / 09.12: ilova darajasida IPv4 — faqat ko'rsatilgan hostlar (Telegram, PRBC).

O'lchov (09.12 22:26–23:24, har 15 s): server IPv6 ulanishi har 9–13 daqiqada api.telegram.org va prbc.uz ga bir vaqtda uziladi
(20 s timeout), IPv4 — xato 0; bot jurnalidagi har «getUpdates timed out / kech» shu uzilishlardan 10–20 s keyin. api.telegram.org
birinchi IPv6 manziliga chiqadi. Tizim sozlamasi (/etc/gai.conf) server umumiy bo'lgani uchun o'zgartirilmaydi — shu jarayonda
(backend, support-bot, prbc worker) faqat shu hostlar uchun manzil ro'yxatidan IPv4 olinadi (IPv4 bo'lmasa — avvalgidek).
Sozlama: ZONA_IPV4_HOSTS (vergul bilan; bo'sh — o'chiq)."""
import os
import socket

DEFAULT_HOSTS = "api.telegram.org,prbc.uz"
_ORIG = socket.getaddrinfo


def hosts():
    raw = os.environ.get("ZONA_IPV4_HOSTS", DEFAULT_HOSTS)
    return {h.strip().lower() for h in raw.split(",") if h.strip()}


def _getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    res = _ORIG(host, port, family, type, proto, flags)
    if family in (0, socket.AF_UNSPEC) and isinstance(host, str) and host.lower().rstrip(".") in _HOSTS:
        v4 = [r for r in res if r[0] == socket.AF_INET]
        if v4:
            return v4
    return res


_HOSTS = hosts()


def install():
    """Bir marta (AppConfig.ready): socket.getaddrinfo — shu hostlar uchun faqat IPv4."""
    global _HOSTS
    _HOSTS = hosts()
    if _HOSTS and socket.getaddrinfo is not _getaddrinfo:
        socket.getaddrinfo = _getaddrinfo
