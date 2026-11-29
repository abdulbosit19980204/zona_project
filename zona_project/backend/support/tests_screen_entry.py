"""Ekran turiga biriktirilgan standart javob (KOORDINATSIYA 0i A, 2026-11-29): «Вы не в активной зоне», «Новая торговая
точка» kabi ekran turiga admin yozuv biriktirsa — o'rgatilgan namunaga aynan mos kelmagan rasm ham shu standartni oladi
(«aniq» emas: OCR o'qiladi, matn boshqa holatni aytsa — matn ustun). Biriktirilmagan / yashirin tur — hech narsa."""
from django.test import TestCase

from . import engine, vision
from .models import Entry, Media, ScreenType

H, HM = "f0f0f0f0f0f0f0f0", "0f0f0f0f0f0f0f0f"
NEAR = "f0f0f0f0f0f0f0f1"  # 1 bit farq — shu ekran turi


class ScreenEntryTests(TestCase):
    def setUp(self):
        self.geo = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, title="Nuqta joylashuvidan uzoqda",
                                        answer="📍 Siz nuqtadan uzoqdasiz — nuqtaga yaqinlashib qayta urinib ko'ring.",
                                        triggers=["активной зоне"])
        self.type = ScreenType.objects.create(title="Вы не в активной зоне", hashes=[[H, HM]], count=497, entry=self.geo)

    def media(self, dh=NEAR, dm=HM, **kw):
        return Media.objects.create(kind=Media.PHOTO, sha256=dh + dm, dhash=dh, dhash_mid=dm, **kw)

    def test_type_entry_used_when_no_labeled_example(self):
        e, dist, ex = vision.match(self.media(), 10)
        self.assertEqual((e, dist, ex), (self.geo, 10, None))
        self.assertLess(vision.confidence(dist), 94)  # «aniq» emas — runner OCR'ni kutadi

    def test_labeled_example_still_wins(self):
        other = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Boshqa", answer="x")
        self.media(dh=H, label=other)
        e, dist, ex = vision.match(self.media(), 10)
        self.assertEqual(e, other)
        self.assertIsNotNone(ex)

    def test_no_entry_hidden_or_unapproved_type_gives_nothing(self):
        ScreenType.objects.filter(pk=self.type.pk).update(entry=None)
        self.assertIsNone(vision.match(self.media(), 10)[0])
        ScreenType.objects.filter(pk=self.type.pk).update(entry=self.geo, hidden=True)
        self.assertIsNone(vision.match(self.media(), 10)[0])
        ScreenType.objects.filter(pk=self.type.pk).update(hidden=False)
        Entry.objects.filter(pk=self.geo.pk).update(status=Entry.REVIEW)
        self.assertIsNone(vision.match(self.media(), 10)[0])
        self.assertIsNotNone(vision.match(self.media(), 10, include_unapproved=True)[0])

    def test_far_image_not_matched(self):
        self.assertIsNone(vision.match(self.media(dh="0000000000000000", dm="ffffffffffffffff"), 10)[0])

    def test_answer_through_engine(self):
        m = self.media()
        e, dist, _ex = vision.match(m, 10)
        with engine.no_ai():
            d = engine.decide("", "ru", images=[(e, vision.confidence(dist), 0)])
        self.assertEqual((d.stage, d.entry, d.needs_human), ("image", self.geo, False))
