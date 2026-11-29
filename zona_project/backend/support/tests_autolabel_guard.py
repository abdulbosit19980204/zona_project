"""Avtomatik rasm yorliqlash qoidasi (KOORDINATSIYA T12, PM qarori 29.11): ekrandagi matn yozuvga zid bo'lsa yoki rasm
yozuvning qo'lda qo'yilgan namunalaridan juda uzoq (> vision.AUTO_FAR) va ekran matni yozuvga mos kelmasa — rasm
avtomatik yorliqlanmaydi. Qo'lda (admin) yorliqlash — har doim."""
from django.test import TestCase

from . import vision
from .models import Entry, Media

H = "f0f0f0f0f0f0f0f0"
NEAR = "f0f0f0f0f0f0f0f1"  # 1 bit farq
FAR = "0f0f0f0f0f0f0f0f"   # butunlay boshqa ekran


class AutoLabelGuardTests(TestCase):
    def setUp(self):
        self.visit = Entry.objects.create(
            kind=Entry.TEMPLATE, status=Entry.APPROVED, title="ProTarget: vizitni (tashrifni) boshlab bo'lmayapti",
            answer="Vizitni boshlash uchun nuqtaga yaqinlashing va qayta urinib ko'ring.",
            triggers=["не удалось начать визит"], questions=["vizit boshlanmayapti", "не могу начать визит"])
        for i in range(3):
            Media.objects.create(kind=Media.PHOTO, sha256=f"m{i}", dhash=H, dhash_mid=H, label=self.visit)

    def media(self, dh, ocr="", **kw):
        return Media.objects.create(kind=Media.PHOTO, sha256=dh + ocr[:20], dhash=dh, dhash_mid=dh, ocr_text=ocr, **kw)

    def labeled(self, m):
        m.refresh_from_db()
        return m.label_id == self.visit.pk

    def test_near_manual_samples_is_labeled(self):
        m = self.media(NEAR)
        self.assertEqual(vision.label([m], self.visit, "bot", auto=True), 1)
        self.assertTrue(self.labeled(m))
        self.assertTrue(m.label_auto)

    def test_far_without_text_is_not_labeled(self):
        m = self.media(FAR)
        self.assertEqual(vision.label([m], self.visit, "bot", auto=True), 0)
        self.assertFalse(self.labeled(m))
        self.assertEqual(vision.auto_ok(m, self.visit), (False, "qo'lda namunalardan uzoq"))

    def test_far_other_screen_text_is_not_labeled(self):
        m = self.media(FAR, "Способ оплаты\nНаличными\nПеречислением\nПодтвердить")
        self.assertEqual(vision.label([m], self.visit, "bot", auto=True), 0)

    def test_far_but_text_fits_entry_is_labeled(self):
        m = self.media(FAR, "Ошибка\nНе удалось начать визит\nПопробуйте снова")
        self.assertEqual(vision.label([m], self.visit, "bot", auto=True), 1)

    def test_contradicting_text_blocks_even_near(self):
        m = self.media(NEAR, "Заявка на регистрацию ТТ отклонена")  # rad etish ekrani — yozuv rad etish haqida emas
        self.assertEqual(vision.auto_ok(m, self.visit), (False, "ekran matni zid"))
        self.assertEqual(vision.label([m], self.visit, "bot", auto=True), 0)

    def test_manual_label_always_applies(self):
        m = self.media(FAR)
        self.assertEqual(vision.label([m], self.visit, "admin"), 1)
        self.assertTrue(self.labeled(m))
        self.assertFalse(m.label_auto)

    def test_no_manual_samples_only_text_rule(self):
        other = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Buyurtma statusi", answer="x")
        Media.objects.create(kind=Media.PHOTO, sha256="a1", dhash=H, dhash_mid=H, label=other, label_auto=True)
        m = self.media(FAR)
        self.assertEqual(vision.label([m], other, "bot", auto=True), 1)  # qo'lda namuna yo'q — masofa tekshirilmaydi
