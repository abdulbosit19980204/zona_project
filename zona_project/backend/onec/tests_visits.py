"""Agent marshruti 1C'dan (KOORDINATSIYA 1C-4) — plan-visits soxta, prod javobi shaklida (29.11: «3.4 Fergana SR1»,
hafta kunlari bo'yicha nuqtalar, davriylik every/even)."""
from datetime import date
from types import SimpleNamespace
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from support.models import Message
from support.tests import group_msg
from support.tests_controls import ControlsBase
from zona.crypto import encrypt

from . import visits
from .models import Connection

PLAN = [{"name": "3.4 Fergana SR1", "pinfl": "N000001", "is_kam": False,
         "visits": [{"weekday": "monday", "outlet_ids": ["a"] * 22, "periodicity": "every"},
                    {"weekday": "thursday", "outlet_ids": ["b"] * 4, "periodicity": "every"},
                    {"weekday": "thursday", "outlet_ids": ["c"] * 3, "periodicity": "even"}]},
        {"name": "1 Ташкент Д-7 VS", "pinfl": "F000007", "is_kam": False,
         "visits": [{"weekday": "monday", "outlet_ids": ["d"] * 30, "periodicity": "every"}]}]


def ready():
    Connection.ensure()
    Connection.objects.filter(code="nonfood").update(enabled=True, login="bot", password_enc=encrypt("x"))


class VisitsTests(TestCase):
    def setUp(self):
        cache.clear()
        ready()

    def test_card_for_pozivnoy_in_text(self):
        with mock.patch("onec.visits.Client") as C:
            C.return_value.query.return_value = PLAN
            text = visits.handle("Фаргона ср1 agentda nuqtalar kam chiqyapti marshrutda", None, "uz")
            visits.handle("Fergana SR1 marshrut", None, "uz")
        self.assertEqual(C.return_value.query.call_count, 1)  # kesh
        self.assertIn("«3.4 Fergana SR1» marshruti: Du 22, Pay 4, Pay (juft hafta) 3", text)
        self.assertIn("supervayzer marshrut hujjatini", text)

    def test_today_counts_even_week(self):
        found = [("nonfood", "3.4 Fergana SR1", [("thursday", 4, "every"), ("thursday", 3, "even")])]
        thu_even = date(2026, 12, 3)   # payshanba, ISO hafta 49 (toq)
        self.assertIn("Bugun (Pay) — 4 nuqta", visits.card(found, "uz", today=thu_even))
        self.assertIn("Сегодня (Чт) — 7 точек", visits.card(found, "ru", today=date(2026, 12, 10)))  # 50-hafta (juft)

    def test_agent_card_territory_not_supervisor(self):
        with mock.patch("onec.visits.Client") as C:
            C.return_value.query.return_value = PLAN
            agent = SimpleNamespace(staff_person_id=1, staff_person=SimpleNamespace(territory="Toshkent D7", role="TP"))
            self.assertIn("«1 Ташкент Д-7 VS»", visits.handle("marshrutda nuqtalar kam", agent, "uz"))
            sv = SimpleNamespace(staff_person_id=1, staff_person=SimpleNamespace(territory="Toshkent D7", role="SVR"))
            self.assertEqual(visits.handle("marshrutda nuqtalar kam", sv, "uz"), "")

    def test_nothing_without_connection_or_match(self):
        Connection.objects.update(enabled=False)
        self.assertEqual(visits.handle("Fergana SR1 marshrut kam"), "")
        ready()
        with mock.patch("onec.visits.Client") as C:
            C.return_value.query.return_value = PLAN
            self.assertEqual(visits.handle("Buxoro SR9 marshrut kam"), "")


class FlowTests(ControlsBase):
    def test_route_question_gets_1c_days(self):
        cache.clear()
        ready()
        with mock.patch("onec.visits.Client") as C, mock.patch("prbc.routes.handle", return_value=""):
            C.return_value.query.return_value = PLAN
            self.handler().handle(group_msg(1, 10, "Фаргона ср1 agentda 19 ta nuqta o'rniga 4 ta chiqyapti marshrutda"))
        self.assertIn("3.4 Fergana SR1", self.tg.sent[-1]["text"])
        self.assertEqual(Message.objects.get(message_id=1).stage, "prbc")
