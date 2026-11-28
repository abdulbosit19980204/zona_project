"""Agentning 1C marshruti (KOORDINATSIYA 3d P3): «agentda 19 nuqta o'rniga 4», «marshrut tugagan». PRBC soxta —
prod javobi shaklida (28.11: №QRSMDL000000046, 22.05–31.12, 124 nuqta, 33 kun qoldi)."""
from unittest import mock

from django.test import TestCase

from support.models import Message, TgUser
from support.tests import group_msg
from support.tests_controls import ControlsBase

from . import routes
from .client import PrbcError

ACTIVE = {"document_number": "QRSMDL000000046", "start_date": "2026-05-22", "end_date": "2026-12-31", "expired": False,
          "days_left": 33, "rows": 124, "period_closed": False}
EXPIRED = {"document_number": "FIL-NK-VS000001", "start_date": "2026-01-01", "end_date": "2026-11-20", "expired": True,
           "days_expired": 8, "rows": 19, "period_closed": False}


class FakeClient:
    def __init__(self, periods=None, fail=False):
        self.periods, self.fail, self.calls = periods or {}, fail, []

    def get(self, path, params=None):
        self.calls.append((path, params))
        if self.fail:
            raise PrbcError("1C javob bermadi", 502)
        if path == "/integrations/connections/":
            return {"results": [{"id": 1, "code": "food"}, {"id": 2, "code": "nonfood"}, {"id": 3, "code": "food_copy"}]}
        if path.endswith("/employee-mappings/"):
            cid = int(path.split("/")[3])
            return {"rows": [{"employee_user_id": 42, "external_guid": f"g{cid}"}] if cid == 1 else []}
        return {"routes": self.periods.get(params["employee"], [])}


class RoutesTests(TestCase):
    def setUp(self):
        routes._cache.clear()
        routes._maps.update(at=0.0, rows={})
        self.user = TgUser.objects.create(tg_id=5, name="Agent", username="agent5")

    def test_detect(self):
        self.assertTrue(routes.is_question("agentda 19 ta nuqta o'rniga 4 ta chiqyapti marshrutda"))
        self.assertTrue(routes.is_question("маршрут не отображается"))
        self.assertTrue(routes.is_question("marshrut muddati tugadimi"))
        self.assertFalse(routes.is_question("marshrutga nuqta qo'shib bering"))
        self.assertFalse(routes.is_question("aksiya chiqmayapti"))

    def test_active_route(self):
        c = FakeClient({"g1": [ACTIVE]})
        with mock.patch("prbc.control._prbc_of_tg", return_value=42):
            text = routes.handle("marshrutda nuqtalar kam chiqyapti", self.user, "uz", client=c)
        self.assertIn("№QRSMDL000000046 · 22.05.2026–31.12.2026 · nuqtalar: 124", text)
        self.assertIn("amalda (33 kun qoldi)", text)
        self.assertIn("sinxronizatsiya", text)
        self.assertEqual([p for p, _ in c.calls].count("/integrations/route-periods/"), 1)  # faqat bog'langan baza

    def test_expired_route_tells_supervisor(self):
        with mock.patch("prbc.control._prbc_of_tg", return_value=42):
            text = routes.handle("маршрут пропал, только 4 точки", self.user, "ru", client=FakeClient({"g1": [EXPIRED]}))
        self.assertIn("срок истёк 8 дн. назад", text)
        self.assertIn("супервайзер продлит", text)

    def test_nothing_when_unmapped_or_down(self):
        with mock.patch("prbc.control._prbc_of_tg", return_value=None):
            self.assertEqual(routes.handle("marshrut chiqmayapti", self.user, client=FakeClient()), "")
        with mock.patch("prbc.control._prbc_of_tg", return_value=99):  # PRBC'da 1C xodimiga bog'lanmagan
            self.assertEqual(routes.handle("marshrut chiqmayapti", self.user, client=FakeClient()), "")
        routes._maps.update(at=0.0, rows={})
        with mock.patch("prbc.control._prbc_of_tg", return_value=42):
            self.assertEqual(routes.handle("marshrut chiqmayapti", self.user, client=FakeClient(fail=True)), "")


class FlowTests(ControlsBase):
    def test_bot_answers_with_route_card(self):
        routes._cache.clear()
        routes._maps.update(at=0.0, rows={})
        with mock.patch("prbc.control._prbc_of_tg", return_value=42), \
                mock.patch("prbc.routes.connection", return_value=mock.Mock()), \
                mock.patch("prbc.client.Client", return_value=FakeClient({"g1": [EXPIRED]})):
            self.handler().handle(group_msg(1, 10, "agentda 19 ta nuqta o'rniga 4 ta chiqyapti marshrutda"))
        out = self.tg.sent[-1]["text"]
        self.assertIn("8 kun oldin tugagan", out)
        self.assertEqual(Message.objects.get(message_id=1).stage, "prbc")
