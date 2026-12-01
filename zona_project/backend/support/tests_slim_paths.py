"""Slim rasmlar (136a649: diskka yozilmagan yoki eskizga almashgan) — rasm baytlarini o'qiydigan HAR yo'l:
OCR / qizil yozuv, albom bo'lagi, PRBC vazifa biriktirmasi, admin xabari, javob biriktirmasi, o'rganish (OCR namunalari),
panel ko'rinishi. Qoida: xotira → diskdagi asl → Telegram'dan asli → (oxirgi chora) eskiz; boshqa rasmning baytlari — hech qachon."""
import os
from pathlib import Path
from unittest import mock

from . import adminmsg, mining, runner, slim
from .models import Entry, Media, Message
from .telegram import TelegramError
from .tests_controls import ControlsBase
from .tests_media_store import png

MAIN, PART, FULL, THUMB = b"main-photo", b"album-part", b"full-original", b"small-thumb"


class SlimPathTests(ControlsBase):
    def setUp(self):
        super().setUp()
        self.n = 0
        # testda hech qachon haqiqiy Telegram'ga chiqilmasin
        p = mock.patch.object(slim, "full_bytes", return_value=None)
        self.full = p.start()
        self.addCleanup(p.stop)

    def q(self, **kw):
        self.n += 1
        return Message.objects.create(bot=self.bot, chat_id=-1, message_id=self.n, kind=Message.QUESTION, text="rasm", **kw)

    def thumb_file(self):
        p = Path(os.environ["ZONA_SUPPORT_MEDIA"]) / "thumbs" / "ab" / "ab.webp"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(THUMB)
        return str(p)

    def test_album_part_never_reads_the_main_photo(self):
        # albomdagi 2-rasm (slim, diskda yo'q) eng yaxshi moslik bo'lsa — OCR asosiy rasmdan emas, o'zidan o'qilsin
        q = self.q(photo_file_id="fid-main")
        part = Media.objects.create(kind=Media.PHOTO, path="", slim=True, name="album:7", message=q,
                                    tg_file_ids={str(self.bot.pk): "fid-part"})
        h = self.handler()
        h.photo_bytes[q.message_id] = MAIN
        h.tg.download = mock.Mock(return_value=PART)
        self.assertEqual(h._media_bytes(q, part), PART)
        h.tg.download.assert_called_once_with("fid-part", max_bytes=10 * 1024 * 1024)
        with mock.patch("support.runner.ocr.read_text", return_value="xato matni") as rt, \
                mock.patch("support.runner.ocr.red_text", return_value="") as red:
            h._ocr(q, part)
            h._alert(q, part)
        rt.assert_called_once_with(PART)
        red.assert_called_once_with(PART, timeout=runner.ALERT_SECONDS)
        self.assertEqual(h.tg.download.call_count, 1)  # qizil yozuv qayta yuklamadi (baytlar obyektda)

    def test_thumbnailed_photo_reads_the_telegram_original_then_falls_back_to_thumb(self):
        q = self.q(photo_file_id="fid")
        m = Media.objects.create(kind=Media.PHOTO, path=self.thumb_file(), slim=True, message=q,
                                 tg_file_ids={str(self.bot.pk): "fid"})
        h = self.handler()
        h.tg.download = mock.Mock(return_value=FULL)
        self.assertEqual(h._media_bytes(q, m), FULL)  # eskiz emas — asli
        m2 = Media.objects.get(pk=m.pk)
        h.tg.download = mock.Mock(side_effect=TelegramError("file is too old"))
        self.assertEqual(h._media_bytes(q, m2), THUMB)  # Telegram'da yo'q — hech bo'lmasa eskiz

    def test_history_mode_does_not_call_telegram(self):
        q = self.q(photo_file_id="fid")
        m = Media.objects.create(kind=Media.PHOTO, path="", slim=True, message=q, tg_file_ids={str(self.bot.pk): "fid"})
        h = self.handler()
        h.history = True
        h.tg.download = mock.Mock(return_value=FULL)
        self.assertIsNone(h._media_bytes(q, m))
        h.tg.download.assert_not_called()
        self.full.assert_not_called()

    def test_prbc_attachment_prefers_original_over_thumb(self):
        from prbc import tasks as ptasks
        q = self.q(photo_file_id="fid")
        m = Media.objects.create(kind=Media.PHOTO, path=self.thumb_file(), slim=True, message=q)
        tg = mock.Mock()
        tg.download.return_value = FULL
        with mock.patch.object(ptasks, "_bot_client", return_value=tg):
            self.assertEqual(ptasks._file_bytes(m, q, {}), FULL)
        tg.download.assert_called_once()
        self.assertEqual(tg.download.call_args[0][0], "fid")
        tg.download.side_effect = RuntimeError("deleted")
        with mock.patch.object(ptasks, "_bot_client", return_value=tg):
            self.assertEqual(ptasks._file_bytes(m, q, {}), THUMB)

    def test_admin_message_sends_slim_photo_from_telegram(self):
        q = self.q(photo_file_id="fid")
        Media.objects.create(kind=Media.PHOTO, path="", slim=True, message=q, tg_file_ids={"999": "other-bot"})
        self.full.return_value = FULL
        tg = mock.Mock()
        adminmsg.send(tg, 555, q, "savol")
        items = tg.send_media.call_args[0][1]
        self.assertEqual(items[0]["data"], FULL)

    def test_answer_attachment_without_file_id_or_file(self):
        e = Entry.objects.create(kind=Entry.FAQ, title="Javob", answer="x", status=Entry.APPROVED)
        q = self.q()
        att = Media.objects.create(kind=Media.PHOTO, path="", slim=True, message=self.q(photo_file_id="f2"),
                                   tg_file_ids={"999": "other-bot"})
        e.attachments = [att.pk]
        e.save()
        self.full.return_value = FULL
        h = self.handler()
        h.tg.send_media = mock.Mock(return_value=["new-fid"])
        h._send_files(q, [{"media": att, "kind": "photo", "name": "a", "key": str(self.bot.pk), "file_id": None}])
        self.assertEqual(h.tg.send_media.call_args[0][1][0]["data"], FULL)
        att.refresh_from_db()
        self.assertEqual(att.tg_file_ids[str(self.bot.pk)], "new-fid")

    def test_learning_keeps_text_of_slim_samples_and_skips_ocr_of_thumbs(self):
        e = Entry.objects.create(kind=Entry.FAQ, title="Ekran", answer="x", status=Entry.APPROVED)
        Media.objects.create(kind=Media.PHOTO, path="", slim=True, label=e, ocr_text="Данные контрагента не получены")
        Media.objects.create(kind=Media.PHOTO, path=self.thumb_file(), slim=True, label=e)
        with mock.patch("support.mining.ocr.read_text") as rt:
            out = mining.ensure_ocr(e)
        rt.assert_not_called()
        self.assertEqual(out, ["Данные контрагента не получены"])

    def test_cleanup_keeps_a_file_shared_by_a_newer_question(self):
        from django.utils import timezone

        from . import vision
        data = png()
        old = vision.store(data, kind=Media.PHOTO, source="question", message=self.q())
        new = vision.store(data, kind=Media.PHOTO, source="question", message=self.q())
        self.assertEqual(old.path, new.path)  # bir xil rasm — bitta fayl
        Media.objects.filter(pk=old.pk).update(created_at=timezone.now() - timezone.timedelta(days=40))
        vision.cleanup(30)
        old.refresh_from_db()
        new.refresh_from_db()
        self.assertEqual(old.path, "")
        self.assertTrue(Path(new.path).exists())  # yangi savolning rasmi yo'qolmadi

    def test_panel_shows_slim_photo_via_telegram_thumbnail(self):
        from .views import media_dict
        q = self.q(photo_file_id="fid")
        m = Media.objects.create(kind=Media.PHOTO, path="", slim=True, message=q, sha256="cafe01")
        self.assertTrue(media_dict(m)["available"])
        lost = Media.objects.create(kind=Media.PHOTO, path="", slim=True, name="album:3", message=q)
        self.assertFalse(media_dict(lost)["available"])  # albom bo'lagining file_id'si yo'q — faqat havola
        self.full.return_value = png()
        self.login("viewer")
        r = self.call("get", f"support/media/{m.pk}/file/?thumb=1")
        self.assertEqual(r.status_code, 200)
        self.assertLess(len(r.content), len(png()))
        r = self.call("get", f"support/media/{m.pk}/file/?thumb=1")  # ikkinchi marta — keshdan
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.full.call_count, 1)
        self.assertFalse(list(Path(os.environ["ZONA_SUPPORT_MEDIA"]).glob("files/**/*")))  # asli diskka yozilmadi
