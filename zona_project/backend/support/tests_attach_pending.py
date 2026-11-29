"""Tasdiqlangan yozuvga muharrir bo'lmagan odam biriktirma qo'shsa — tahrir tasdiqlanganda biriktirma ham qo'llanadi."""
from django.test import TestCase

from . import runner
from .models import Entry


class PendingAttachmentsTests(TestCase):
    def test_approve_applies_pending_attachments(self):
        e = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="t", answer="a", attachments=[1],
                                 pending={"attachments": [1, 2], "by": "x"})
        runner.approve(e, "pm")
        e.refresh_from_db()
        self.assertEqual(e.attachments, [1, 2])
        self.assertIsNone(e.pending)
