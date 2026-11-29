"""«Avtomatik amallar» boshqaruvi (KOORDINATSIYA L2-1): har amal 3 rejim (o'chiq / tasdiq bilan / avtomatik), soatlik va
kunlik limit, faqat ish vaqtida, guruhlar, «Hammasini to'xtatish»; eski auto_actions (ha/yo'q) — avtomatik / o'chiq."""
from datetime import datetime, time as dtime, timedelta

from django.test import TestCase

from support.models import Bot, Group
from zona.crypto import encrypt
from zona.tests import Base as ZBase

from . import actions, outlets
from .models import AccessLog, Change, Connection
from .tests_access import ALL, Base, FakePrbc  # noqa: F401
from .control import TZ


class RuleTests(TestCase):
    def setUp(self):
        self.conn, _ = Connection.objects.update_or_create(pk=1, defaults={"enabled": True, "auto_actions": {"seat": True}})

    def c(self):
        return Connection.get()

    def test_legacy_flag_is_auto_and_rules_override(self):
        self.assertEqual(actions.rule(self.c(), "seat")["mode"], actions.AUTO)
        self.assertEqual(actions.rule(self.c(), "role")["mode"], actions.OFF)
        self.assertTrue(actions.allowed(self.c(), "seat"))
        Connection.objects.filter(pk=1).update(action_rules={"seat": {"mode": "approve"}, "role": {"mode": "bogus"}})
        self.assertEqual(actions.rule(self.c(), "seat")["mode"], actions.APPROVE)
        self.assertFalse(actions.allowed(self.c(), "seat"))  # tasdiq bilan — bot o'zi bajarmaydi
        self.assertEqual(actions.rule(self.c(), "role")["mode"], actions.OFF)

    def test_pause_stops_everything(self):
        Connection.objects.filter(pk=1).update(actions_paused=True)
        self.assertFalse(actions.allowed(self.c(), "seat"))
        self.assertEqual(actions.blocked(self.c(), "seat"), "hammasi to'xtatilgan")

    def test_groups_limit_to_listed_groups(self):
        bot = Bot.objects.create(name="S", token_enc=encrypt("1:x"))
        g1 = Group.objects.create(bot=bot, chat_id=-1001, title="LOREAL ROP")
        g2 = Group.objects.create(bot=bot, chat_id=-1002, title="Boshqa")
        Connection.objects.filter(pk=1).update(action_rules={"seat": {"mode": "auto", "groups": [g1.pk]}})
        with actions.context(question=1, group=g1.pk):
            self.assertTrue(actions.allowed(self.c(), "seat"))
        with actions.context(question=2, group=g2.pk):
            self.assertFalse(actions.allowed(self.c(), "seat"))
            self.assertEqual(actions.blocked(self.c(), "seat"), "bu guruhda o'chiq")
        self.assertFalse(actions.allowed(self.c(), "seat"))  # savolsiz (guruh noma'lum) — cheklangan amal yo'q

    def test_work_hours_only(self):
        Connection.objects.filter(pk=1).update(work_start=9, work_end=18, work_days=[0, 1, 2, 3, 4, 5],
                                               action_rules={"seat": {"mode": "auto", "work_hours": True}})
        monday = datetime.now(TZ).date() - timedelta(days=datetime.now(TZ).weekday())
        self.assertEqual(actions.mode(self.c(), "seat", now=datetime.combine(monday, dtime(10, 0), TZ)), actions.AUTO)
        self.assertEqual(actions.mode(self.c(), "seat", now=datetime.combine(monday, dtime(20, 0), TZ)), actions.OFF)
        sunday = monday + timedelta(days=6)
        self.assertEqual(actions.blocked(self.c(), "seat", now=datetime.combine(sunday, dtime(11, 0), TZ)),
                         "ish vaqtidan tashqari")

    def test_hour_and_day_limits(self):
        Connection.objects.filter(pk=1).update(action_rules={"seat": {"mode": "auto", "per_hour": 2, "per_day": 3}})
        for _ in range(2):
            AccessLog.objects.create(action="seat", ok=True, text="x")
        AccessLog.objects.create(action="seat", ok=False, text="xato")  # muvaffaqiyatsizi sanalmaydi
        self.assertEqual(actions.blocked(self.c(), "seat"), "soatlik limit (2) tugadi")
        AccessLog.objects.filter(action="seat").update(at=datetime.now(TZ) - timedelta(hours=3))
        AccessLog.objects.create(action="seat", ok=True, text="x")
        self.assertEqual(actions.blocked(self.c(), "seat"), "kunlik limit (3) tugadi")
        AccessLog.objects.filter(action="seat").update(at=datetime.now(TZ) - timedelta(days=2))
        self.assertTrue(actions.allowed(self.c(), "seat"))


class ResendRespectsRulesTests(Base):
    def test_outlet_resend_off_when_paused(self):
        busy = {"id": 5, "status": "failed", "can_send": True, "outlet_name": "Do'kon", "inn": "301111111",
                "last_error": "DMS refused: База занята другим пользователем"}
        Connection.objects.filter(pk=1).update(actions_paused=True)
        lines = outlets.resend_failed({"301111111": {"requests": [busy]}}, client=self.p, conn=Connection.get())
        self.assertEqual(self.p.writes, [])
        self.assertIn("mutaxassis bajaradi", lines[0])


class PanelTests(ZBase):
    def setUp(self):
        super().setUp()
        Connection.objects.update_or_create(pk=1, defaults={"enabled": True, "auto_actions": {"seat": True}})

    def test_patch_rules_pause_and_payload(self):
        z = self
        z.login("admin")
        r = z.call("patch", "prbc/access/", {"action_rules": {
            "seat": {"mode": "approve", "per_hour": 5, "per_day": "20", "work_hours": True, "groups": [3, "x"]},
            "nope": {"mode": "auto"}}})
        self.assertEqual(r.status_code, 200, r.content)
        seat = next(a for a in r.json()["actions"] if a["key"] == "seat")
        self.assertEqual((seat["mode"], seat["enabled"]), ("approve", False))
        self.assertEqual(seat["rule"], {"mode": "approve", "per_hour": 5, "per_day": 20, "work_hours": True, "groups": [3]})
        c = Connection.get()
        self.assertFalse(c.auto_actions["seat"])  # eski maydon ham mos
        self.assertIn("seat (mode: auto → approve", Change.objects.latest("id").text)
        r = z.call("patch", "prbc/access/", {"actions_paused": True}).json()
        self.assertTrue(r["paused"])
        self.assertIn("hammasi to'xtatildi", Change.objects.latest("id").text)
        r = z.call("patch", "prbc/access/", {"auto_actions": {"role": True}}).json()  # eski panel so'rovi
        self.assertEqual(next(a for a in r["actions"] if a["key"] == "role")["mode"], "auto")
        self.assertIn("groups", r)
