"""Javob mediasi (30.11): matn va media bitta xabarda, fayl ko'rinishi, chernovik, o'chirish, takrorlamaslik."""
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from zona.crypto import encrypt

from . import answer_media, runner
from . import telegram as T
from .models import Bot, Entry, Media, Message, Settings, TgUser


class Tg:
    EDIT_KINDS = T.Client.EDIT_KINDS

    def __init__(self, fail=False):
        self.log, self.fail = [], fail

    def edit_media(self, chat, mid, item, caption, buttons=None):
        self.log.append(("edit_media", item["kind"], caption, buttons))
        if self.fail:
            raise T.TelegramError("Bad Request: nope", 400)
        return {}, "NEW"

    def edit_text(self, chat, mid, text, **k):
        self.log.append(("edit_text", text))

    def send_captioned(self, chat, item, caption, reply_to=None, buttons=None):
        self.log.append(("captioned", item["kind"], caption))
        return {"message_id": 55}, "X"

    def send_media(self, chat, items, reply_to=None):
        self.log.append(("send_media", [i["kind"] for i in items]))
        return ["F"] * len(items)


class AnswerMediaTests(TestCase):
    def setUp(self):
        self.bot = Bot.objects.create(name="b", token_enc=encrypt("1:x"), admin_chat_id=-5)
        self.user = TgUser.objects.create(tg_id=1, name="A")
        self.m = Media.objects.create(kind=Media.PHOTO, name="a.png", tg_file_ids={f"{self.bot.id}:doc": "DOC", str(self.bot.id): "PH"})
        self.e = Entry.objects.create(kind=Entry.FAQ, title="T", answer="a", status=Entry.APPROVED, attachments=[self.m.id])
        self.s = Settings.load()

    def q(self, **k):
        return Message.objects.create(bot=self.bot, chat_id=-1, message_id=Message.objects.count() + 1, user=self.user,
                                      kind=Message.QUESTION, text="x", **k)

    def send(self, tg, entry=None, body="javob", pg=True):
        h = runner.Handler.__new__(runner.Handler)
        h.tg, h.bot, h.executor, h.history, h.settings = tg, self.bot, None, False, self.s
        h._safe_send = lambda *a, **k: tg.log.append(("send", a[1])) or {"message_id": 9}
        q = self.q()
        p = None
        if pg:
            p = runner.Progress(tg, q, True, existing=7)
        return h._send_with_media(q, body, entry or self.e, [[{"text": "👍"}]], p)

    def test_ready_file_is_one_message(self):
        tg = Tg()
        self.assertEqual(self.send(tg)["message_id"], 7)
        self.assertEqual(tg.log, [("edit_media", "document", "javob", [[{"text": "👍"}]])])

    def test_no_progress_message_sends_captioned(self):
        tg = Tg()
        self.send(tg, pg=False)
        self.assertEqual([x[0] for x in tg.log], ["captioned"])

    def test_not_cached_text_first_then_same_message(self):
        Media.objects.filter(pk=self.m.pk).update(tg_file_ids={})
        tg = Tg()
        with mock.patch("support.runner.slim.best_bytes", return_value=b"1"):
            self.send(tg)
        self.assertEqual([x[0] for x in tg.log], ["edit_text", "edit_media"])
        self.m.refresh_from_db()
        self.assertEqual(self.m.tg_file_ids, {f"{self.bot.id}:doc": "NEW"})

    def test_failed_edit_falls_back(self):
        tg = Tg(fail=True)
        self.send(tg)
        self.assertEqual([x[0] for x in tg.log], ["edit_media", "edit_text", "send_media"])

    def test_long_text_keeps_text_and_sends_file_apart(self):
        tg = Tg()
        self.send(tg, body="j" * 1100)
        self.assertEqual([x[0] for x in tg.log], ["edit_text", "send_media"])

    def test_off_draft_and_mode(self):
        for upd in ({"media_mode": "off"}, {"media_drafts": [self.m.id]}):
            Entry.objects.filter(pk=self.e.pk).update(media_mode="", media_drafts=None)
            Entry.objects.filter(pk=self.e.pk).update(**upd)
            tg = Tg()
            self.send(tg, Entry.objects.get(pk=self.e.pk))
            self.assertEqual([x[0] for x in tg.log], ["edit_text"], upd)
        Entry.objects.filter(pk=self.e.pk).update(media_mode="photo", media_drafts=None)
        Settings.objects.update(media_mode="off")
        tg = Tg()
        self.send(tg, Entry.objects.get(pk=self.e.pk))
        self.assertEqual(tg.log[0][:2], ("edit_media", "photo"))  # yozuv sozlamasi umumiydan ustun
        self.e.refresh_from_db()
        self.e.media_mode = ""
        tg = Tg()
        self.send(tg, self.e)
        self.assertEqual([x[0] for x in tg.log], ["edit_text"])

    def test_same_person_not_repeated(self):
        self.q(entry=self.e, answered_by="bot", answered_at=timezone.now())
        tg = Tg()
        self.send(tg)
        self.assertEqual([x[0] for x in tg.log], ["edit_text"])
        Settings.objects.update(media_repeat_hours=0)
        tg = Tg()
        self.send(tg)
        self.assertEqual([x[0] for x in tg.log], ["edit_media"])

    def test_max_files(self):
        m2 = Media.objects.create(kind=Media.PHOTO, name="b.png", tg_file_ids={f"{self.bot.id}:doc": "D2"})
        self.e.attachments = [self.m.id, m2.id]
        tg = Tg()
        self.send(tg)
        self.assertEqual([x[0] for x in tg.log], ["edit_media"])
        Settings.objects.update(media_max=3)
        tg = Tg()
        self.send(tg)
        self.assertEqual([x[0] for x in tg.log], ["edit_media", "send_media"])

    def test_edit_text_on_media_message_edits_caption(self):
        c = T.Client("1:x")
        calls = []

        def call(method, params=None, **k):
            calls.append(method)
            if method == "editMessageText":
                raise T.TelegramError("Bad Request: there is no text in the message to edit", 400)
            return True
        with mock.patch.object(c, "call", side_effect=call):
            c.edit_text(1, 2, "<b>" + "x" * 1200 + "</b>")
        self.assertEqual(calls, ["editMessageText", "editMessageCaption"])

    def test_visible_len(self):
        self.assertEqual(answer_media.visible_len("<b>a&amp;b</b>"), 3)
        self.assertEqual(answer_media.visible_len("📎"), 2)


class HideMediaTests(TestCase):
    """M11: «xato» deb yashirilgan mediali javobda fayl xabarda qolmaydi — o'chirilib, qisqa matnli xabar qoladi."""

    class Tg:
        EDIT_KINDS = T.Client.EDIT_KINDS

        def __init__(self, media=True, fail_send=False, fail_delete=()):
            self.media, self.fail_send, self.fail_delete, self.log = media, fail_send, fail_delete, []

        def edit_media(self, chat, mid, item, caption, buttons=None):
            self.log.append(("edit_media", mid, item["kind"]))
            return {}, "F"

        def edit_text(self, chat_id, mid, text, **kw):
            self.log.append(("edit", mid))
            return {"message_id": mid, "document": {"file_id": "x"}} if self.media else {"message_id": mid, "text": text}

        def send(self, chat_id, text, reply_to=None, **kw):
            if self.fail_send:
                raise RuntimeError("telegram")
            self.log.append(("send", reply_to))
            return {"message_id": 777}

        def delete(self, chat_id, mid):
            self.log.append(("delete", mid))
            return None if mid in self.fail_delete else True

    def question(self):
        bot = Bot.objects.create(name="HM")
        return Message.objects.create(bot=bot, chat_id=-5, message_id=10, kind=Message.QUESTION, text="x", status=Message.ANSWERED,
                                      answered_by="bot", answer_text="javob", bot_reply_id=500)

    def test_media_message_replaced_by_short_text(self):
        from . import review
        q, tg = self.question(), self.Tg()
        self.assertTrue(review.hide(tg, q))
        q.refresh_from_db()
        self.assertEqual((tg.log, q.bot_reply_id, q.answer_hidden), ([("edit", 500), ("send", 10), ("delete", 500)], 777, True))

    def test_text_answer_is_only_edited_and_failed_send_keeps_old(self):
        from . import review
        q, tg = self.question(), self.Tg(media=False)
        self.assertTrue(review.hide(tg, q))
        self.assertEqual(tg.log, [("edit", 500)])
        Message.objects.all().delete()
        q, tg = self.question(), self.Tg(fail_send=True)
        self.assertTrue(review.hide(tg, q))
        q.refresh_from_db()
        self.assertEqual((tg.log, q.bot_reply_id, q.answer_hidden), ([("edit", 500)], 500, True))  # o'chirilmaydi

    def test_delete_failure_leaves_single_message(self):
        """PM 01.12: eski xabar o'chmasa — guruhda ikkita «♻️» qolmaydi (yangisi olib tashlanadi)."""
        from . import review
        q, tg = self.question(), self.Tg(fail_delete=(500,))
        self.assertTrue(review.hide(tg, q))
        q.refresh_from_db()
        self.assertEqual((tg.log, q.bot_reply_id), ([("edit", 500), ("send", 10), ("delete", 500), ("delete", 777)], 500))

    def test_restore_returns_file_of_media_entry(self):
        """PM 01.12: javob to'g'ri chiqsa — matn bilan birga fayl ham qaytadi; matnli yozuvda / caption'dan uzun matnda — yo'q."""
        from . import review
        q = self.question()
        m = Media.objects.create(kind=Media.PHOTO, name="a.png", tg_file_ids={f"{q.bot_id}:doc": "DOC"})
        e = Entry.objects.create(kind=Entry.FAQ, title="T", answer="a", status=Entry.APPROVED, attachments=[m.id])
        Message.objects.filter(pk=q.pk).update(entry=e, answer_hidden=True, bot_reply_id=777)
        q.refresh_from_db()
        tg = self.Tg(media=False)
        self.assertTrue(review.restore(tg, q))
        self.assertEqual(tg.log, [("edit", 777), ("edit_media", 777, "document")])
        q.refresh_from_db()
        self.assertFalse(q.answer_hidden)
        Message.objects.filter(pk=q.pk).update(answer_hidden=True, answer_text="uzun " * 400)
        q.refresh_from_db()
        tg = self.Tg(media=False)
        review.restore(tg, q)
        self.assertEqual(tg.log, [("edit", 777)])  # matn caption'dan uzun — fayl alohida xabarda qolgan edi
        Message.objects.filter(pk=q.pk).update(answer_hidden=True, answer_text="javob", entry=None)
        q.refresh_from_db()
        tg = self.Tg(media=False)
        review.restore(tg, q)
        self.assertEqual(tg.log, [("edit", 777)])
