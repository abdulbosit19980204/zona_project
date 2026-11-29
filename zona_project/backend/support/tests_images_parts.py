"""Rasm turlari sahifasi qismlarga bo'lingan (KOORDINATSIYA A2, 30.11: bitta javob 650 KB / 4 s edi): ?part=types (sonlar +
turlar), new (turga kirmagan guruhlar), answers (sahifalab), ignored; yengil namunalar (media_lite)."""
from .models import Entry, Media
from .tests_controls import ControlsBase


class ImagePartsTests(ControlsBase):
    def setUp(self):
        super().setUp()
        e = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Vizit", answer="x")
        for i in range(3):
            Media.objects.create(kind=Media.PHOTO, sha256=f"l{i}", dhash="f0f0f0f0f0f0f0f0", dhash_mid="f0f0f0f0f0f0f0f0",
                                 path=f"/tmp/l{i}.jpg", label=e)
        Media.objects.create(kind=Media.PHOTO, sha256="u1", dhash="0f0f0f0f0f0f0f0f", dhash_mid="0f0f0f0f0f0f0f0f",
                             path="/tmp/u1.jpg", ocr_text="Новая торговая точка " * 30)

    def get(self, url):
        self.login("viewer")
        r = self.call("get", url)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def test_types_part_has_counts_not_heavy_lists(self):
        d = self.get("support/images/?part=types")
        self.assertIn("screens", d)
        self.assertNotIn("unlabeled", d)
        self.assertNotIn("labeled", d)
        self.assertEqual((d["total"], d["counts"]["new_photos"], d["counts"]["labeled"]), (4, 1, 1))

    def test_types_samples_are_thumbs_only(self):
        from .views import media_thumb
        m = Media.objects.filter(ocr_text__gt="").first()
        self.assertEqual(set(media_thumb(m)), {"id", "kind", "width", "height", "available", "slim", "link"})

    def test_new_part_lite_samples(self):
        d = self.get("support/images/?part=new")
        g = d["unlabeled"][0]
        self.assertEqual(g["count"], 1)
        sample = g["samples"][0]
        self.assertLessEqual(len(sample["ocr"]), 160)
        self.assertNotIn("mime", sample)
        self.assertNotIn("created_at", sample)

    def test_answers_part_paged(self):
        d = self.get("support/images/?part=answers&limit=1&offset=0")
        self.assertEqual((d["count"], len(d["results"]), d["next"]), (1, 1, None))
        self.assertEqual(d["results"][0]["count"], 3)

    def test_default_still_full(self):
        d = self.get("support/images/")
        for k in ("labeled", "unlabeled", "ignored", "screens", "storage"):
            self.assertIn(k, d)
