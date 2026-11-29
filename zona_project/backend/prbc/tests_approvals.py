"""«Tasdiq bilan» oqimi (KOORDINATSIYA L2-2): bot kerakli amalni tayyorlaydi, mas'ulga karta (oldin → keyin) va
✅ Bajarish / ✖ Rad; ✅ — bot bajaradi va agentga javob beradi; ✖ — savol xodimda; 24 soatda bekor."""
from unittest import mock

from django.utils import timezone

from support.models import Message, Settings
from support.tests import group_msg, visible
from support.tests_v6 import FlowBase
from zona.crypto import encrypt
from zona.models import Member

from . import approvals
from .models import AccessLog, ActionRequest, Connection
from .tests_access import FakePrbc

ADMIN = 555
TEXT = "PRBC da vazifalar ko'rinmayapti"


def cb(uid, data, n=1, username=""):
    return {"update_id": 900 + n, "callback_query": {"id": f"c{n}", "data": data,
                                                     "from": {"id": uid, "username": username},
                                                     "message": {"message_id": 1, "chat": {"id": ADMIN}}}}


def staff_cb(data, n=1):
    return cb(77, data, n, username="xusniddin_it")


class ApprovalFlowTests(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.objects.update(ai_enabled=False, ai_primary=False)
        self.bot.admin_chat_id = ADMIN
        self.bot.save(update_fields=["admin_chat_id"])
        Connection.objects.update_or_create(pk=1, defaults={
            "enabled": True, "phone": "998900000000", "password_enc": encrypt("x"),
            "action_rules": {"task_seat": {"mode": "approve"}}})
        self.p = FakePrbc()
        for target in ("prbc.access.make_client", "prbc.modules.make_client"):
            patcher = mock.patch(target, return_value=self.p)
            patcher.start()
            self.addCleanup(patcher.stop)
        Member.objects.create(name="Xusniddin", telegram="@xusniddin_it")

    def ask(self):
        self.h().handle(group_msg(1, 10, TEXT))
        return Message.objects.get(kind=Message.QUESTION)

    def card(self):
        return next(m for m in self.tg.sent if m["chat"] == ADMIN and m["buttons"]
                    and m["buttons"][0][0]["callback_data"].startswith("apr:"))

    def test_question_goes_to_staff_with_approval_card(self):
        q = self.ask()
        self.assertEqual(q.status, Message.ESCALATED)
        self.assertEqual(self.p.writes, [])  # tasdiqsiz hech narsa o'zgarmadi
        self.assertIn("tasdiqlasa bot bajaradi", visible(self.tg)[0]["text"])
        req = ActionRequest.objects.get(question=q.pk)
        self.assertEqual((req.keys, req.status), (["task_seat"], ActionRequest.PENDING))
        card = self.card()
        self.assertIn("Tasdiq kerak", card["text"])
        self.assertIn("«Vazifalar» moduli", card["text"])
        self.assertIn("kerak: A&#x27;zo", card["text"])  # hozir → kerak (HTML)
        self.assertEqual(req.cards, [[ADMIN, self.tg.sent.index(card) + 1001]])
        self.assertTrue(AccessLog.objects.filter(action="approval", question=q.pk).exists())

    def test_approve_executes_and_answers_agent(self):
        q = self.ask()
        req = ActionRequest.objects.get(question=q.pk)
        self.h().handle(staff_cb(f"apr:{req.pk}:ok"))
        req.refresh_from_db()
        q.refresh_from_db()
        self.assertEqual(req.status, ActionRequest.DONE)
        self.assertEqual(req.decided_by, "Xusniddin")
        self.assertEqual(self.tg.sent[-1]["chat"], -100)  # agentga guruhda javob
        self.assertEqual(self.p.mod_seats["task"][10], "member")
        self.assertEqual(q.status, Message.ANSWERED)
        self.assertIn("berildi", q.answer_text)
        self.assertTrue(AccessLog.objects.filter(action="task_seat", ok=True, question=q.pk).exists())
        self.assertIn("Bajarildi", self.tg.edits[-1]["text"])
        self.assertEqual(ActionRequest.objects.count(), 1)  # tasdiqlangan qayta ishlash yangi so'rov ochmaydi

    def test_reject_keeps_question_with_staff(self):
        q = self.ask()
        req = ActionRequest.objects.get(question=q.pk)
        self.h().handle(staff_cb(f"apr:{req.pk}:no"))
        req.refresh_from_db()
        q.refresh_from_db()
        self.assertEqual(req.status, ActionRequest.REJECTED)
        self.assertEqual(q.status, Message.ESCALATED)
        self.assertEqual(self.p.writes, [])
        self.assertIn("Rad etildi", self.tg.edits[-1]["text"])
        self.h().handle(staff_cb(f"apr:{req.pk}:ok", n=2))  # ikkinchi bosish — hech narsa
        self.assertIn("Allaqachon", self.tg.callbacks[-1])
        self.assertEqual(self.p.writes, [])

    def test_non_staff_cannot_approve(self):
        q = self.ask()
        req = ActionRequest.objects.get(question=q.pk)
        upd = cb(10, f"apr:{req.pk}:ok")
        upd["callback_query"]["message"]["chat"]["id"] = -100  # guruhda (admin chati emas), agent — xodim emas
        self.h().handle(upd)
        req.refresh_from_db()
        self.assertEqual(req.status, ActionRequest.PENDING)
        self.assertIn("Ruxsat yo'q", self.tg.callbacks[-1])

    def test_expired_after_24h(self):
        q = self.ask()
        req = ActionRequest.objects.get(question=q.pk)
        ActionRequest.objects.filter(pk=req.pk).update(expires_at=timezone.now() - timezone.timedelta(minutes=1))
        self.h().handle(staff_cb(f"apr:{req.pk}:ok"))
        req.refresh_from_db()
        self.assertEqual(req.status, ActionRequest.EXPIRED)
        self.assertEqual(self.p.writes, [])
        self.assertIn("Muddati o'tdi", self.tg.edits[-1]["text"])
        req2 = ActionRequest.objects.create(question=q.pk, keys=["task_seat"], expires_at=timezone.now())
        self.assertEqual(approvals.expire_due(self.h()), 1)
        req2.refresh_from_db()
        self.assertEqual(req2.status, ActionRequest.EXPIRED)

    def test_mode_changed_before_approval_does_nothing(self):
        q = self.ask()
        req = ActionRequest.objects.get(question=q.pk)
        Connection.objects.filter(pk=1).update(action_rules={"task_seat": {"mode": "off"}})
        self.h().handle(staff_cb(f"apr:{req.pk}:ok"))
        req.refresh_from_db()
        self.assertEqual(req.status, ActionRequest.FAILED)
        self.assertEqual(self.p.writes, [])

    def test_auto_and_off_modes_create_no_request(self):
        Connection.objects.filter(pk=1).update(action_rules={"task_seat": {"mode": "auto"}})
        q = self.ask()
        self.assertEqual(q.status, Message.ANSWERED)
        self.assertFalse(ActionRequest.objects.exists())
