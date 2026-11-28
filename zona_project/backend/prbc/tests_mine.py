"""Agentning o'z arizalari (KOORDINATSIYA 3d P4): kodsiz «ariza moderatsiyada qachon o'tadi» — savol beruvchining PRBC
arizalari holati. PRBC so'rovi soxta."""
from unittest import mock

from django.test import TestCase

from support.models import Message, TgUser
from support.tests import group_msg
from support.tests_controls import ControlsBase

from . import mine
from .client import PrbcError

ROW = {"id": 7, "status": "pending_review", "outlet_name": "Bobirmirzo market", "inn": "301234567",
       "connection_code": "food", "updated_at": "2026-11-28T09:10:00+05:00"}


class FakeClient:
    def __init__(self, rows=(), fail=False):
        self.rows, self.fail, self.calls = list(rows), fail, []

    def get(self, path, params=None):
        self.calls.append((path, params))
        if self.fail:
            raise PrbcError("timeout", 504)
        return {"results": self.rows}


class MineTests(TestCase):
    def setUp(self):
        mine._cache.clear()
        self.user = TgUser.objects.create(tg_id=5, name="Agent", username="agent5")

    def test_detect(self):
        self.assertTrue(mine.is_question("tochka moderatsiyada qachon o'tadi?"))
        self.assertTrue(mine.is_question("", "Ожидает проверки"))
        self.assertFalse(mine.is_question("ariza UZ-00049130 holati"))          # kod bor — prbc.outlets kartasi
        self.assertFalse(mine.is_question("PRBC hisobim tasdiq kutilmoqda"))    # akkaunt tasdig'i — boshqa holat
        self.assertFalse(mine.is_question("aksiya chiqmayapti"))

    def test_card_for_askers_requests(self):
        c = FakeClient([ROW])
        with mock.patch("prbc.control._prbc_of_tg", return_value=42):
            text = mine.handle("tochkam moderatsiyada qachon o'tadi", "", self.user, "uz", client=c)
        self.assertIn("Sizning so'nggi arizalaringiz", text)
        self.assertIn("Bobirmirzo market", text)
        self.assertIn("Tekshiruv kutilmoqda", text)
        self.assertIn("moderator", text)  # nima qilish kerak: kutib turing
        self.assertEqual(c.calls[0][1]["created_by"], 42)
        with mock.patch("prbc.control._prbc_of_tg", return_value=42):
            ru = mine.handle("когда пройдёт модерация", "", self.user, "ru", client=FakeClient([ROW]))
        self.assertIn("Ваши последние заявки", ru)

    def test_nothing_when_unmapped_empty_or_down(self):
        with mock.patch("prbc.control._prbc_of_tg", return_value=None):
            self.assertEqual(mine.handle("ariza qachon o'tadi", "", self.user, client=FakeClient([ROW])), "")
        with mock.patch("prbc.control._prbc_of_tg", return_value=42):
            self.assertEqual(mine.handle("ariza qachon o'tadi", "", self.user, client=FakeClient([])), "")
        mine._cache.clear()
        with mock.patch("prbc.control._prbc_of_tg", return_value=43):
            self.assertEqual(mine.handle("ariza qachon o'tadi", "", self.user, client=FakeClient(fail=True)), "")


class FlowTests(ControlsBase):
    def test_bot_answers_with_own_requests(self):
        mine._cache.clear()
        with mock.patch("prbc.control._prbc_of_tg", return_value=42), \
                mock.patch("prbc.mine.connection", return_value=mock.Mock()), \
                mock.patch("prbc.client.Client", return_value=FakeClient([ROW])):
            self.handler().handle(group_msg(1, 10, "tochkam moderatsiyada, qachon o'tadi?"))
        out = self.tg.sent[-1]["text"]
        self.assertIn("Sizning so&#x27;nggi arizalaringiz", out.replace("'", "&#x27;"))
        self.assertIn("Bobirmirzo market", out)
        self.assertEqual(Message.objects.get(message_id=1).stage, "prbc")
