"""Marshrut muddatini uzaytirish (KOORDINATSIYA N8-2 / L2-3 B2, PM qarori 30.11): faqat «Tasdiq bilan (supervayzer)»,
standart O'chiq; yangi tugash = min(eski tugash + davr uzunligi, max_end_date); extendable bo'lmasa — taklif yo'q; kartani
agentning supervayzeri oladi (bo'lmasa admin chati), ✅ — bot uzaytiradi."""
from unittest import mock

from django.test import TestCase

from support.models import Message, Settings, TgUser
from support.tests import group_msg
from support.tests_v6 import FlowBase
from zona.models import StaffPerson, StaffProject

from . import routes
from .models import AccessLog, ActionRequest, Connection
from .tests_routes import FakeClient

EXPIRED = {"document_guid": "doc-1", "document_number": "FIL-NK-VS000001", "start_date": "2026-11-01",
           "end_date": "2026-11-15", "expired": True, "days_expired": 3, "rows": 19, "period_closed": False,
           "extendable": True}
SV_TG = 777


class Client(FakeClient):
    def __init__(self, periods=None, max_end="2026-11-25"):
        super().__init__(periods)
        self.max_end, self.posts = max_end, []

    def get(self, path, params=None):
        res = super().get(path, params)
        if path == "/integrations/route-periods/":
            res["max_end_date"] = self.max_end
        return res

    def post(self, path, body=None):
        self.posts.append((path, body))
        return {"id": 1, "status": "running"}


class NewEndTests(TestCase):
    def test_new_end_rule(self):
        self.assertEqual(str(routes.new_end({**EXPIRED, "_max_end": "2026-11-25"})), "2026-11-25")  # cheklov
        self.assertEqual(str(routes.new_end({**EXPIRED, "_max_end": None})), "2026-11-30")  # +15 kun (davr uzunligi)
        self.assertIsNone(routes.new_end({**EXPIRED, "_max_end": "2026-11-10"}))  # cheklov eski muddatdan oldin


class ExtendFlowTests(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.objects.update(ai_enabled=False, ai_primary=False)
        self.bot.admin_chat_id = 555
        self.bot.save(update_fields=["admin_chat_id"])
        Connection.objects.update_or_create(pk=1, defaults={"enabled": True,
                                                            "action_rules": {"route_extend": {"mode": "approve"}}})
        proj = StaffProject.objects.create(name="Test")
        sv = StaffPerson.objects.create(project=proj, name="Supervayzer", role="SVR", telegram_id=SV_TG)
        agent = StaffPerson.objects.create(project=proj, name="Agent", role="TP", manager=sv)
        TgUser.objects.create(tg_id=10, name="Agent", staff_person=agent)
        routes._cache.clear()
        routes._maps.update(at=0.0, rows={})
        self.c = Client({"g1": [EXPIRED]})
        p = mock.patch("prbc.control._prbc_of_tg", return_value=42)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch("prbc.client.Client", return_value=self.c)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch("prbc.routes.connection", side_effect=lambda: Connection.get())
        p.start()
        self.addCleanup(p.stop)

    def ask(self):
        self.h().handle(group_msg(1, 10, "agentda 19 ta nuqta o'rniga 4 ta chiqyapti marshrutda"))
        return Message.objects.get(kind=Message.QUESTION)

    def test_approve_by_supervisor_extends(self):
        q = self.ask()
        self.assertIn("Supervayzer tasdiqlasa bot uzaytiradi: 15.11.2026 → 25.11.2026", self.tg.sent[0]["text"])
        self.assertEqual(self.c.posts, [])
        req = ActionRequest.objects.get(question=q.pk)
        self.assertEqual(req.keys, ["route_extend"])
        card = next(m for m in self.tg.sent if m["buttons"] and str(m["buttons"]).count("apr:"))
        self.assertEqual(card["chat"], SV_TG)  # supervayzerning o'ziga
        upd = {"update_id": 901, "callback_query": {"id": "c1", "data": f"apr:{req.pk}:ok", "from": {"id": SV_TG},
                                                    "message": {"message_id": 1, "chat": {"id": SV_TG}}}}
        self.h().handle(upd)
        req.refresh_from_db()
        self.assertEqual(req.status, ActionRequest.DONE)
        self.assertEqual(self.c.posts, [("/integrations/route-extensions/",
                                         {"connection": 1, "end_date": "2026-11-25", "documents": ["doc-1"]})])
        e = AccessLog.objects.get(action="route_extend", ok=True)
        self.assertEqual((e.before["end_date"], e.after["end_date"]), ("2026-11-15", "2026-11-25"))
        self.assertIn("Muddat uzaytirildi", self.tg.sent[-1]["text"])

    def test_other_person_cannot_press(self):
        q = self.ask()
        req = ActionRequest.objects.get(question=q.pk)
        upd = {"update_id": 902, "callback_query": {"id": "c2", "data": f"apr:{req.pk}:ok", "from": {"id": 10},
                                                    "message": {"message_id": 1, "chat": {"id": -100}}}}
        self.h().handle(upd)
        req.refresh_from_db()
        self.assertEqual(req.status, ActionRequest.PENDING)

    def test_no_supervisor_goes_to_admin_chat(self):
        TgUser.objects.filter(tg_id=10).update(staff_person=None)
        self.ask()
        card = next(m for m in self.tg.sent if m["buttons"] and str(m["buttons"]).count("apr:"))
        self.assertEqual(card["chat"], 555)

    def test_off_or_not_extendable_no_offer(self):
        Connection.objects.filter(pk=1).update(action_rules={})
        q = self.ask()
        self.assertFalse(ActionRequest.objects.exists())
        self.assertIn("supervayzer PRBC", self.tg.sent[0]["text"])
        Message.objects.all().delete()
        Connection.objects.filter(pk=1).update(action_rules={"route_extend": {"mode": "approve"}})
        routes._cache.clear()
        self.c.periods = {"g1": [{**EXPIRED, "extendable": False}]}
        self.h().handle(group_msg(2, 10, "agentda 19 ta nuqta o'rniga 4 ta chiqyapti marshrutda"))
        self.assertFalse(ActionRequest.objects.exists())
        self.assertNotEqual(q.pk, None)

    def test_auto_mode_is_not_allowed_for_route_extend(self):
        from .actions import ACTION_MODES
        self.assertEqual(ACTION_MODES["route_extend"], ("off", "approve"))
