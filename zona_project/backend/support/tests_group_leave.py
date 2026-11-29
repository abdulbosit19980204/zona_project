"""Botni eski guruhdan webdan chiqarish: Telegram leaveChat, guruh arxivga; faqat admin."""
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from zona.crypto import encrypt

from .models import Bot, Group
from .telegram import TelegramError


class GroupLeaveTests(TestCase):
    def setUp(self):
        self.bot = Bot.objects.create(name="S", token_enc=encrypt("1:x"))
        self.g = Group.objects.create(bot=self.bot, chat_id=-100, title="HEINZ REGION", is_active=True, is_admin=True)
        self.api = APIClient()
        self.api.force_authenticate(User.objects.create_superuser("adm", "a@x.uz", "x"))

    def test_leave_calls_telegram_and_archives(self):
        with mock.patch("support.telegram.Client.call", return_value=True) as call:
            r = self.api.post(f"/api/support/groups/{self.g.pk}/leave/")
        self.assertEqual(r.status_code, 200, r.content)
        call.assert_called_once()
        self.assertEqual(call.call_args[0][0], "leaveChat")
        self.g.refresh_from_db()
        self.assertFalse(self.g.is_active)
        self.assertFalse(self.g.is_admin)

    def test_already_removed_is_just_archived(self):
        with mock.patch("support.telegram.Client.call", side_effect=TelegramError("Bad Request: chat not found", 400)):
            r = self.api.post(f"/api/support/groups/{self.g.pk}/leave/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("allaqachon", r.json()["note"])
        self.g.refresh_from_db()
        self.assertFalse(self.g.is_active)

    def test_network_error_keeps_group(self):
        with mock.patch("support.telegram.Client.call", side_effect=TelegramError("Tarmoq xatosi: timeout")):
            r = self.api.post(f"/api/support/groups/{self.g.pk}/leave/")
        self.assertEqual(r.status_code, 502)
        self.g.refresh_from_db()
        self.assertTrue(self.g.is_active)

    def test_viewer_cannot_leave(self):
        viewer = APIClient()
        viewer.force_authenticate(User.objects.create_user("v", "v@x.uz", "x"))
        with mock.patch("support.telegram.Client.call", return_value=True) as call:
            r = viewer.post(f"/api/support/groups/{self.g.pk}/leave/")
        self.assertIn(r.status_code, (401, 403))
        call.assert_not_called()
