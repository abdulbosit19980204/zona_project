"""Pro-target paketi (KOORDINATSIYA N8-1 / L2-4, PM qarori 30.11): D2 geoteg — 4 bandni so'rash rejimida yig'ish (faqat
yetishmagani; savol egasining 30 daqiqa ichidagi rasm / video / lokatsiyasi shu savolga), to'liq bo'lsa — guruhda 📦 paket
Pro-target @belgisi bilan, 4 ish soatida hal bo'lmasa — bitta eslatma; D1 moderatsiya — «hali tasdiqlanmadi» bo'lsa paket.
Standart O'chiq («Avtomatik amallar» — Pro-target)."""
from datetime import timedelta
from unittest import mock

from django.utils import timezone

from prbc.models import AccessLog, Connection
from zona.models import Member, TeamContact

from . import protarget
from .models import Entry, Message, Settings
from .tests import group_msg, visible
from .tests_v6 import FlowBase
from .tests_v21 import location

GEO_Q = "Nuqtaning geotegini o'zgartirib bering, lokatsiya noto'g'ri turibdi"


def video_note(mid, uid):
    m = group_msg(mid, uid, "")
    m["message"].pop("text")
    m["message"]["video_note"] = {"file_id": f"v{mid}", "length": 240}
    return m


class GeotagTests(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.objects.update(ai_enabled=False, ai_primary=False, thread_window=2)
        pt = Member.objects.create(name="Pro-target", level="EXT", is_team=True)
        TeamContact.objects.create(member=pt, name="Ali", telegram="pt_ali")
        self.geo = Entry.objects.create(
            kind=Entry.FAQ, status=Entry.APPROVED, responsible=pt,
            title="ProTarget: savdo nuqtasi geolokatsiyasini (geoteg) o'zgartirish",
            questions=["nuqtaning geotegini o'zgartirib bering", "lokatsiya noto'g'ri turibdi geoteg",
                       "геотег точки изменить"],
            answer="Geotegni o'zgartirish uchun bir xabarda yuboring: skrinshot, TT kodi, lokatsiya, video.")
        Connection.objects.update_or_create(pk=1, defaults={"action_rules": {"pt_geotag": {"mode": "auto"}}})
        p = mock.patch("support.runner.ocr.read_text", return_value="")
        p.start()
        self.addCleanup(p.stop)

    def q(self):
        return Message.objects.get(kind=Message.QUESTION)

    def later(self, q, minutes=5):
        Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timedelta(minutes=minutes))

    def test_collects_items_then_sends_package(self):
        h = self.h()
        h.handle(group_msg(1, 10, GEO_Q))
        q = self.q()
        self.assertEqual((q.stage, q.status), ("ask", Message.NEW))
        first = visible(self.tg)[-1]["text"]
        self.assertIn("Pro-target", first)
        for item in ("skrinshot", "TT) kodi", "geolokatsiya", "video"):
            self.assertIn(item, first)
        self.later(q)  # 5 daqiqa o'tdi — suhbat oynasidan (2 daq) tashqari, lekin 30 daqiqa ichida
        h.handle(location(2, 10))
        q.refresh_from_db()
        self.assertEqual(Message.objects.filter(kind=Message.QUESTION).count(), 1)  # yangi savol emas
        again = visible(self.tg)[-1]["text"]
        self.assertIn("Yana kerak", again)
        self.assertNotIn("geolokatsiya", again)
        h.handle(group_msg(3, 10, "", photo=True))
        h.handle(group_msg(4, 10, "UZ-00012345"))
        q.refresh_from_db()
        self.assertEqual(q.stage, "ask")
        self.assertIn("video", visible(self.tg)[-1]["text"])
        h.handle(video_note(5, 10))
        q.refresh_from_db()
        self.assertEqual((q.stage, q.status), (protarget.GEOTAG, Message.ESCALATED))
        pack = visible(self.tg)[-1]["text"]
        self.assertIn("📦", pack)
        self.assertIn("UZ-00012345", pack)
        self.assertIn("maps.google.com/?q=41.311081,69.240562", pack)
        self.assertIn("@pt_ali", pack)
        self.assertIsNotNone(q.next_ask_at)
        self.assertEqual(AccessLog.objects.filter(action=protarget.GEOTAG, question=q.pk).count(), 1)
        self.assertEqual(Message.objects.filter(kind=Message.QUESTION).count(), 1)

    def test_reminder_once_after_deadline(self):
        self.h().handle(group_msg(1, 10, GEO_Q))
        q = self.q()
        Message.objects.filter(pk=q.pk).update(stage=protarget.GEOTAG, status=Message.ESCALATED,
                                               next_ask_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(protarget.reminders(self.h()), 1)
        self.assertIn("⏰", visible(self.tg)[-1]["text"])
        self.assertIn("@pt_ali", visible(self.tg)[-1]["text"])
        self.assertEqual(protarget.reminders(self.h()), 0)

    def test_other_users_photo_is_not_attached(self):
        h = self.h()
        h.handle(group_msg(1, 10, GEO_Q))
        h.handle(group_msg(2, 11, "Klient qo'shishda STIR xato chiqyapti nima qilish kerak"))
        self.assertEqual(Message.objects.filter(kind=Message.QUESTION).count(), 2)

    def test_off_mode_answers_normally(self):
        Connection.objects.filter(pk=1).update(action_rules={})
        self.h().handle(group_msg(1, 10, GEO_Q))
        q = self.q()
        self.assertNotEqual(q.stage, "ask")
        self.assertIn("bir xabarda yuboring", visible(self.tg)[-1]["text"])

    def test_outlet_code_ignores_coordinates(self):
        m = Message(text="📍 Lokatsiya: https://maps.google.com/?q=41.311081,69.240562")
        self.assertEqual(protarget.outlet_code([m]), "")
        self.assertEqual(protarget.outlet_code([Message(text="kod 4512378")]), "4512378")


class ModerationTests(FlowBase):
    def setUp(self):
        super().setUp()
        Settings.objects.update(ai_enabled=False, ai_primary=False)
        pt = Member.objects.create(name="Pro-target", level="EXT", is_team=True)
        TeamContact.objects.create(member=pt, name="Ali", telegram="pt_ali")
        Entry.objects.filter(title__icontains="moderatsiya").update(responsible=pt)  # seed #3 — mas'uli Pro-target
        self.mod = Entry.objects.filter(title="ProTarget: yangi nuqta moderatsiyaga yuborilgan").first()
        Connection.objects.update_or_create(pk=1, defaults={"action_rules": {"pt_moder": {"mode": "auto"}}})

    def test_not_yet_approved_sends_package(self):
        h = self.h()
        h.handle(group_msg(1, 10, "Nuqta moderatsiyaga yuborildi qachon tasdiqlanadi"))
        q = Message.objects.get(kind=Message.QUESTION)
        self.assertEqual(q.entry, self.mod)
        h.handle(group_msg(2, 10, "hali ham tasdiqlanmadi", reply_to=q.bot_reply_id))
        q.refresh_from_db()
        self.assertEqual((q.stage, q.status), (protarget.MODER, Message.ESCALATED))
        pack = visible(self.tg)[-1]["text"]
        self.assertIn("Moderatsiya kutilmoqda", pack)
        self.assertIn("@pt_ali", pack)
        self.assertEqual(AccessLog.objects.filter(action=protarget.MODER, question=q.pk).count(), 1)

    def test_off_mode_no_package(self):
        Connection.objects.filter(pk=1).update(action_rules={})
        h = self.h()
        h.handle(group_msg(1, 10, "Nuqta moderatsiyaga yuborildi qachon tasdiqlanadi"))
        q = Message.objects.get(kind=Message.QUESTION)
        h.handle(group_msg(2, 10, "hali ham tasdiqlanmadi", reply_to=q.bot_reply_id))
        self.assertFalse(AccessLog.objects.filter(action=protarget.MODER).exists())


class ReportTests(FlowBase):
    def test_morning_report_lists_packages_and_overdue(self):
        from . import control_report
        from .models import Group
        g = Group.objects.create(bot=self.bot, chat_id=-1001234, title="LOREAL ROP")
        q = Message.objects.create(bot=self.bot, group=g, chat_id=g.chat_id, message_id=7, kind=Message.QUESTION, text="x")
        yday = timezone.localtime(timezone.now(), control_report._tz()).date() - timedelta(days=1)
        start, _end = control_report.day_bounds(yday)
        for action in ("pt_geotag", "pt_moder", "pt_geotag_remind"):
            AccessLog.objects.create(action=action, ok=True, question=q.pk, text="x")
        AccessLog.objects.update(at=start + timedelta(hours=11))
        text = control_report.build(day=yday)
        self.assertIn("Pro-target</b>: paket 2 (geoteg 1, moderatsiya 1) · muddatida hal bo'lmadi (eslatma) 1", text)
        self.assertIn('href="https://t.me/c/1234/7"', text)
