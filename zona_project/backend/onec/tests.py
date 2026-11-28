"""1C ulanishi (KOORDINATSIYA 1C-0): faqat o'qish — ruxsat ro'yxatidan tashqari so'rov tarmoqqa chiqmaydi; sozlama API
(faqat admin, parol faqat yoziladi), «Ulanishni tekshirish». 1C'ga test paytida hech qanday so'rov ketmaydi."""
import base64
import io
import json
import urllib.error
from unittest import mock

from zona.crypto import decrypt, encrypt
from zona.tests import Base

from .client import ALLOWED, TIMEOUT_BACKGROUND, TIMEOUT_LIVE, Blocked, Client, OneCError
from .models import Connection


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Opener:
    """urlopen o'rnida: so'rovlarni yozib oladi va berilgan javobni qaytaradi."""

    def __init__(self, body=b'{"is_succes": true, "msq": "Operation succesfull"}', error=None):
        self.body, self.error, self.calls = body, error, []

    def __call__(self, req, timeout=None):
        self.calls.append((req, timeout))
        if self.error:
            raise self.error
        return FakeResp(self.body)


def conn(**kw):
    c = Connection(code="nonfood", name="NONFOOD", base_url="https://dms.stargroup.uz/nonfood", login="bot",
                   password_enc=encrypt("sir-123"), enabled=True)
    for k, v in kw.items():
        setattr(c, k, v)
    return c


class ClientTests(Base):
    def test_writes_and_unknown_queries_never_reach_network(self):
        op = Opener()
        cl = Client(conn(), opener=op)
        for q in ("orders", "order-status", "plan-visits-history", "refund", "contracts", "odata", "", "ORDERS"):
            with self.assertRaises(Blocked, msg=q):
                cl.query(q, items=[{"x": 1}])
        self.assertEqual(op.calls, [])
        self.assertEqual(ALLOWED, {"ping", "brands", "warehouses", "products", "stocks", "outlets",
                                   "updates_inf_outlets", "plan-visits", "routes", "status", "status-orders"})

    def test_read_request_shape_auth_and_timeouts(self):
        op = Opener(body=b'[{"code": "UZ-1"}]')
        rows = Client(conn(), opener=op).query("status-orders", from_date="2026-11-01", to_date="2026-11-02")
        self.assertEqual(rows, [{"code": "UZ-1"}])
        req, timeout = op.calls[0]
        self.assertEqual((req.full_url, req.get_method(), timeout),
                         ("https://dms.stargroup.uz/nonfood/hs/tapi", "POST", TIMEOUT_LIVE))
        self.assertEqual(json.loads(req.data), {"type_query": "status-orders", "from_date": "2026-11-01",
                                                "to_date": "2026-11-02"})
        self.assertEqual(req.get_header("Authorization"), "Basic " + base64.b64encode(b"bot:sir-123").decode())
        Client(conn(), background=True, opener=op).query("stocks")
        self.assertEqual(op.calls[-1][1], TIMEOUT_BACKGROUND)
        self.assertEqual((TIMEOUT_LIVE, TIMEOUT_BACKGROUND), (8, 180))

    def test_errors(self):
        e401 = urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b"<html>"))
        with self.assertRaisesRegex(OneCError, "login yoki paroli"):
            Client(conn(), opener=Opener(error=e401)).query("ping")
        e400 = urllib.error.HTTPError("u", 400, "Bad", {}, io.BytesIO(b"{Error:\xd0\x9f\xd0\xbe\xd0\xbb\xd0\xb5 (warehouse_code)}"))
        with self.assertRaisesRegex(OneCError, "warehouse_code"):  # 1C'ning yaroqsiz JSON xatosi — matn sifatida
            Client(conn(), opener=Opener(error=e400)).query("products")
        with self.assertRaisesRegex(OneCError, "ulanib bo'lmadi"):
            Client(conn(), opener=Opener(error=urllib.error.URLError("timed out"))).query("ping")
        with self.assertRaisesRegex(OneCError, "kiritilmagan"):
            Client(conn(password_enc=""), opener=Opener()).query("ping")
        self.assertIsNone(Client(conn(), opener=Opener(body=b"null")).query("updates_inf_outlets", outlet_id="g"))

    def test_ping(self):
        self.assertEqual(Client(conn(), opener=Opener()).ping()[::2], (True, ""))
        ok, _ms, err = Client(conn(), opener=Opener(body=b'{"is_succes": false}')).ping()
        self.assertFalse(ok)
        self.assertIn("kutilmagan", err)


class ApiTests(Base):
    def test_admin_only(self):
        self.login("editor")
        self.assertEqual(self.call("get", "onec/connections/").status_code, 403)

    def test_defaults_save_password_write_only_and_check(self):
        self.login("admin")
        r = self.call("get", "onec/connections/").json()
        self.assertEqual([(c["code"], c["base_url"], c["enabled"], c["password_set"]) for c in r["connections"]],
                         [("food", "https://dms.stargroup.uz/food", False, False),
                          ("nonfood", "https://dms.stargroup.uz/nonfood", False, False)])
        self.assertIn("orders", r["blocked"])
        r = self.call("patch", "onec/connections/nonfood/", {"login": "Abdulbosit", "password": "p@ss", "enabled": True})
        self.assertEqual(r.status_code, 200, r.content)
        body = r.json()
        self.assertEqual((body["login"], body["password_set"], body["enabled"], body["ready"]), ("Abdulbosit", True, True, True))
        self.assertNotIn("p@ss", r.content.decode())
        self.assertNotIn("password_enc", body)
        c = Connection.objects.get(code="nonfood")
        self.assertEqual(decrypt(c.password_enc), "p@ss")
        self.call("patch", "onec/connections/nonfood/", {"password": "", "login": "Abdulbosit"})  # bo'sh — o'zgarmaydi
        self.assertEqual(decrypt(Connection.objects.get(code="nonfood").password_enc), "p@ss")
        self.assertEqual(self.call("patch", "onec/connections/nonfood/", {"base_url": "ftp://x"}).status_code, 400)
        self.assertEqual(self.call("patch", "onec/connections/zzz/", {"enabled": True}).status_code, 404)
        with mock.patch("onec.views.Client.ping", return_value=(True, 612, "")):
            r = self.call("post", "onec/connections/nonfood/check/").json()
        self.assertEqual((r["ok"], r["ms"], r["check_ok"]), (True, 612, True))
        with mock.patch("onec.views.Client.ping", return_value=(False, 8000, "1C'ga ulanib bo'lmadi: timed out")):
            r = self.call("post", "onec/connections/food/check/").json()
        self.assertEqual((r["ok"], r["check_error"]), (False, "1C'ga ulanib bo'lmadi: timed out"))
