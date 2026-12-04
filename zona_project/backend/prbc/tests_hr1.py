"""HR1 (egasi 04.12): kadrlar to'liq PRBC HR'dan (`/hr/persons/`, faqat GET) — moslash (HR id → PRBC xodim id → user id → tabel →
ism + telefon), dublikat yo'q, ishdan bo'shagan — holat, qo'lda bog'langanlarga tegilmaydi, JShShIR saqlanmaydi, PRBC'ga yozilmaydi."""
from django.test import TestCase
from django.utils import timezone

from .models import Connection, Person
from .people import hr_due, sync_hr_persons


def hr(pid, name, emp=None, user=None, tab="T1", status="hired", phone="+998901112233", position="Savdo vakili", dept="Sotuv"):
    return {"id": pid, "base": "sd-acc", "full_name": name, "pinfl": "12345678901234", "phone": phone, "telegram_username": "",
            "employee": {"id": emp, "user": user, "full_name": name, "position": position} if emp else None,
            "employments": [{"tabel_number": tab, "legal_entity": "Star Group", "department": dept, "position": position, "kind": "main",
                             "status": status, "hire_date": "2025-03-01", "dismissal_date": "2026-11-30" if status == "dismissed" else ""}]}


class FakeHr:
    def __init__(self, rows):
        self.rows, self.writes = rows, []

    def pages(self, path, params=None, max_pages=1, stop=None):
        assert path == "/hr/persons/"
        yield from self.rows

    def post(self, *a, **k):
        self.writes.append(a)

    patch = put = post


class HrSyncTests(TestCase):
    def setUp(self):
        self.conn = Connection.get()

    def stats(self):
        return {"new": 0, "updated": 0, "left": 0, "sources": {}}

    def test_creates_matches_and_no_duplicates(self):
        old = Person.objects.create(prbc_user=501, full_name="Aliyev Vali", name_key="aliyev vali")
        tabbed = Person.objects.create(full_name="Karimova Lola", name_key="karimova lola", tab_number="T77")
        manual = Person.objects.create(full_name="Saidov Said", name_key="saidov said", phone="+998935554433", link_manual=True,
                                       agent_code="SR1 Tashkent", code_manual=True)
        fake = FakeHr([hr(1, "ALIYEV VALI", emp=11, user=501), hr(2, "KARIMOVA LOLA", tab="T77"),
                       hr(3, "Saidov Said", phone="+998935554433", position="Supervayzer"), hr(4, "Yangi Xodim", emp=14, user=504)])
        st = sync_hr_persons(fake, self.stats(), self.conn)
        self.assertEqual((st["hr"], st["new"]), (4, 1))
        old.refresh_from_db(); tabbed.refresh_from_db(); manual.refresh_from_db()
        self.assertEqual((old.prbc_hr_id, old.prbc_employee, old.full_name, old.position, old.company), (1, 11, "ALIYEV VALI", "Savdo vakili", "Star Group"))
        self.assertEqual(tabbed.prbc_hr_id, 2)
        self.assertEqual((manual.prbc_hr_id, manual.position, manual.agent_code, manual.link_manual), (3, "Supervayzer", "SR1 Tashkent", True))
        self.assertEqual(Person.objects.get(prbc_hr_id=4).prbc_user, 504)
        self.assertNotIn("pinfl", old.raw)                                          # JShShIR saqlanmaydi
        self.assertEqual(fake.writes, [])                                            # PRBC'ga hech narsa yozilmadi
        sync_hr_persons(fake, self.stats(), self.conn)                               # qayta — dublikat yo'q
        self.assertEqual(Person.objects.count(), 4)
        self.conn.refresh_from_db()
        self.assertIsNotNone(self.conn.hr_sync_at)
        self.assertFalse(hr_due(self.conn))

    def test_dismissed_marks_left_once(self):
        p = Person.objects.create(full_name="Bo'shagan Xodim", name_key="boshagan xodim", tab_number="T9")
        sync_hr_persons(FakeHr([hr(9, "Bo'shagan Xodim", tab="T9", status="dismissed")]), self.stats(), self.conn)
        p.refresh_from_db()
        self.assertEqual((p.status, str(p.left_on)), (Person.LEFT, "2026-11-30"))

    def test_due_every_6_hours_or_requested(self):
        self.assertTrue(hr_due(self.conn))
        Connection.objects.filter(pk=1).update(hr_sync_at=timezone.now())
        self.conn.refresh_from_db()
        self.assertFalse(hr_due(self.conn))
        Connection.objects.filter(pk=1).update(hr_sync_requested=True)
        self.conn.refresh_from_db()
        self.assertTrue(hr_due(self.conn))
