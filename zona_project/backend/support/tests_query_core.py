"""FAQ qidiruvida savol yadrosi (KOORDINATSIYA 0j, 2026-11-28): salom, hudud/pozivnoy, shahar nomi va iltimos so'zlari
o'xshashlikni pasaytirmasin — «Ассаламу аликум Нукус Sr1 Подключения чикмаяпди» to'g'ri yozuvga 50% chiqardi (chegara 72)."""
from django.test import TestCase

from . import engine
from .models import Entry


class QueryCoreTests(TestCase):
    def test_noise_removed(self):
        self.assertEqual(engine.query_core("Ассаламу аликум Нукус Sr1  Подключения чикмаяпди"),
                         engine.toks("Подключения чикмаяпди"))
        core = engine.query_core("Ассаламу алайкум  Sr.1 bukhara программа секин ишлаяпти куриб беринг")
        self.assertEqual(core[-3:], engine.toks("программа секин ишлаяпти"))
        self.assertNotIn("bukhar", " ".join(core))

    def test_codes_names_links_removed(self):
        core = engine.query_core("@StargroupSaid UZ-00041761 \"AHMEDBEK VS\" Samarqand SR4 aksiya chiqmayapti https://x.uz/1")
        self.assertEqual(core, engine.toks("aksiya chiqmayapti"))

    def test_meaning_words_kept(self):
        # «kun» (tashrif kuni), «yo'q», «net» — muammo so'zlari, olib tashlanmaydi (faqat BOSHIDAGI salom olinadi)
        self.assertEqual(engine.query_core("tashrif kuni yo'q"), engine.toks("tashrif kuni yo'q"))


class MatchFaqCoreTests(TestCase):
    def setUp(self):
        self.e = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, answer="Supervayzer tekshiradi.",
                                      title="Nuqtani ulagandim, lekin vizitda chiqmayapti",
                                      questions=["подключения чикмаяпти"])
        self.other = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, answer="x",
                                          title="Aksiya yoki skidka chiqmayapti", questions=["skidka chiqmayapti"])

    def test_noisy_question_reaches_threshold(self):
        e, score = engine.match_faq("Ассаламу аликум Нукус Sr1  Подключения чикмаяпди", [self.e, self.other])
        self.assertEqual(e, self.e)
        self.assertGreaterEqual(score, 72)

    def test_greeting_and_region_only_matches_nothing_new(self):
        _e, score = engine.match_faq("Ассалом алейкум Самарканд Sr4", [self.e, self.other])
        self.assertLess(score, 72)
