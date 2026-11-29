"""Bilim bazasi sahifasi: yengil sahifalangan ro'yxat, serverdagi filtrlar va smart qidiruv."""
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from . import smart_search
from .models import Entry


class KbLiteTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(User.objects.create_superuser("adm", "a@x.uz", "x"))
        for i in range(45):
            Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title=f"Savol {i}", answer="Javob matni " * 5, uses=i)
        self.route = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Aksiya chiqmayapti",
                                          answer="Buni **Saidabror** hal qiladi.", uses=1, creates_task=True,
                                          questions=["skidka chiqmayapti"])
        Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.REJECTED, title="Rad", answer="x", triggers=["a"])

    def get(self, **params):
        r = self.api.get("/api/support/entries/", {"status": "approved", "lite": 1, **params})
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def test_paging_and_light_fields(self):
        d = self.get(limit=30, facets=1)
        self.assertEqual(d["count"], 46)
        self.assertEqual(len(d["results"]), 30)
        self.assertEqual(d["next"], 30)
        self.assertNotIn("questions", d["results"][0])
        self.assertEqual(d["results"][0]["uses"], 44)  # ko'p ishlatiladigan birinchi
        self.assertEqual(d["facets"]["status"]["approved"], 46)
        self.assertEqual(d["facets"]["status"]["rejected"], 1)
        self.assertEqual(d["facets"]["routing"], 1)
        d2 = self.get(limit=30, offset=30)
        self.assertEqual(len(d2["results"]), 16)
        self.assertIsNone(d2["next"])

    def test_server_filters(self):
        self.assertEqual([x["id"] for x in self.get(flags="routing")["results"]], [self.route.pk])
        self.assertEqual([x["id"] for x in self.get(flags="task")["results"]], [self.route.pk])
        self.assertEqual(self.get(sort="new", limit=1)["results"][0]["id"], self.route.pk)

    def test_smart_search_cyrillic_and_typo(self):
        self.assertEqual(self.get(q="скидка")["results"][0]["id"], self.route.pk)   # kirill → lotin
        self.assertEqual(self.get(q="aksya chiqmayapti")["count"], 1)              # bitta harf xatosi
        self.assertEqual(self.get(q="mavjud emas so'z")["count"], 0)

    def test_score_matches_frontend_rules(self):
        self.assertGreater(smart_search.score("Aksiya chiqmayapti", "aks"), 0)
        self.assertEqual(smart_search.score("Aksiya", "zakaz"), 0)
