"""1C `tapi` klienti — FAQAT O'QISH, ruxsat ro'yxati bilan (KOORDINATSIYA 1C-0).

So'rov: ``POST {base_url}/hs/tapi`` (Basic avtorizatsiya), tana ``{"type_query": …, …parametrlar}``. Ruxsat etilganlar —
o'qish so'rovlari (`ALLOWED`). 1C'da yozadiganlar (`orders` — zakaz yaratish/o'zgartirish, `order-status`,
`plan-visits-history` — vizit yaratish, `refund` — vozvrat) va ro'yxatda yo'q har qanday nom tarmoqqa chiqmasdan
`Blocked` bilan to'xtatiladi. Kutish: savolga javob paytida 8 s, fon ishida 180 s (`routes` FOOD — 66 s).

1C javoblari: muvaffaqiyat — yalang'och JSON (massiv; `ping`, `updates_inf_outlets` — obyekt yoki `null`); 4xx tanasi
ko'pincha yaroqsiz JSON — matn sifatida olinadi; 401 — HTML (login/parol)."""
import base64
import json
import socket
import time
import urllib.error
import urllib.request

from zona.crypto import decrypt

ALLOWED = frozenset({"ping", "brands", "warehouses", "products", "stocks", "outlets", "updates_inf_outlets",
                     "plan-visits", "routes", "status", "status-orders"})
WRITES = frozenset({"orders", "order-status", "plan-visits-history", "refund"})  # 1C'da hujjat yaratadi — HECH QACHON
TIMEOUT_LIVE = 8
TIMEOUT_BACKGROUND = 180


class OneCError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class Blocked(OneCError):
    """Ruxsat ro'yxatida yo'q so'rov — tarmoqqa chiqmaydi."""


class Client:
    def __init__(self, conn, background=False, opener=None):
        self.conn = conn
        self.timeout = TIMEOUT_BACKGROUND if background else TIMEOUT_LIVE
        self._open = opener or urllib.request.urlopen

    def _auth(self):
        password = decrypt(self.conn.password_enc) if self.conn.password_enc else ""
        if not self.conn.login or not password:
            raise OneCError("1C login va paroli kiritilmagan (Support bot → 1C ulanishi).")
        raw = f"{self.conn.login}:{password}".encode()
        return "Basic " + base64.b64encode(raw).decode()

    def query(self, type_query, **params):
        """1C'dan o'qish. Ruxsat ro'yxatidan tashqari so'rov — Blocked (tarmoqqa chiqmaydi)."""
        if type_query in WRITES or type_query not in ALLOWED:
            raise Blocked(f"1C so'rovi taqiqlangan (faqat o'qish): {type_query}")
        base = (self.conn.base_url or "").rstrip("/")
        if not base.startswith(("https://", "http://")):
            raise OneCError("1C manzili noto'g'ri (https://… bo'lishi kerak).")
        body = json.dumps({"type_query": type_query, **params}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(f"{base}/hs/tapi", data=body, method="POST", headers={
            "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "zona-onec/1",
            "Authorization": self._auth()})
        try:
            with self._open(req, timeout=self.timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            text = e.read()[:400].decode("utf-8", "replace") if e.fp else ""
            if e.code == 401:
                raise OneCError("1C login yoki paroli noto'g'ri (401).", 401) from None
            raise OneCError(f"1C xatosi {e.code}: {' '.join(text.split())[:200]}", e.code) from None
        except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as e:
            reason = getattr(e, "reason", e)
            raise OneCError(f"1C'ga ulanib bo'lmadi: {reason}") from None
        try:
            return json.loads(raw.decode("utf-8-sig") or "null")
        except ValueError:
            raise OneCError(f"1C javobi JSON emas: {raw[:120].decode('utf-8', 'replace')}") from None

    def ping(self):
        """(ok, ms, xato matni) — «Ulanishni tekshirish» tugmasi."""
        t0 = time.monotonic()
        try:
            r = self.query("ping")
        except OneCError as e:
            return False, round((time.monotonic() - t0) * 1000), str(e)[:300]
        ms = round((time.monotonic() - t0) * 1000)
        ok = isinstance(r, dict) and bool(r.get("is_succes") or r.get("is_success"))  # 1C'da imlo shunday: is_succes
        return ok, ms, "" if ok else f"1C ping javobi kutilmagan: {str(r)[:200]}"
