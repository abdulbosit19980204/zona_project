"""Bosh sahifa — bot tahlili (KOORDINATSIYA K-1 / N8-3): bitta so'rovda hamma bo'lim; biri yiqilsa — qolgani ishlaydi."""
from unittest import mock

from .models import Message, Settings
from .tests_controls import ControlsBase


class HomeTests(ControlsBase):
    def test_home_payload_sections(self):
        Settings.load()
        Message.objects.create(bot=self.bot, chat_id=-1, message_id=1, kind=Message.QUESTION, stage="faq",
                               status=Message.ANSWERED, text="Vizit boshlanmayapti nima qilay")
        Message.objects.create(bot=self.bot, chat_id=-1, message_id=2, kind=Message.QUESTION, status=Message.ESCALATED,
                               text="Ilovada yangi bo'lim ko'rinmayapti nima qilish kerak")
        self.login("viewer")
        r = self.call("get", "support/home/?days=7")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        for k in ("questions", "levels", "staff", "prbc", "approvals", "ai", "connections"):
            self.assertIn(k, d)
        self.assertEqual((d["questions"]["total"], d["questions"]["bot"], d["questions"]["bot_pct"]), (2, 1, 50))
        self.assertEqual((d["levels"]["l1"], d["levels"]["l1_staff"]), (2, 1))
        self.assertEqual(d["connections"]["bots"][0]["name"], self.bot.name)
        self.assertIn("by_assignee", d["prbc"])

    def test_one_section_failing_does_not_break_page(self):
        self.login("viewer")
        with mock.patch("support.home.staff_block", side_effect=RuntimeError("x")):
            d = self.call("get", "support/home/").json()
        self.assertIsNone(d["staff"])
        self.assertIsNotNone(d["questions"])

    def test_anonymous_rejected(self):
        self.assertEqual(self.client.get("/api/support/home/").status_code, 401)
