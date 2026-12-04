"""HR2 (2-qism, egasi 04.12): Mas'uliyat a'zosi, inventar xodimi, support kontakti — PRBC kadridan tanlanadi va bog'lanadi.
Bog'langanda maydonlar kadrdan (a'zo ismi — yo'q), keyin har sinxronda yangilanadi; qo'lda o'zgartirilgani ustidan yozilmaydi;
huquq — yozuv turi moduli bo'yicha (a'zo — Mas'uliyat platformasi, kontakt — Support bot, inventar — inventarizatsiya)."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from inventory.models import Employee
from support.models import TgUser
from zona.models import Member, Profile

from . import hrlink
from .models import Change, Person


class HrLinkBase(TestCase):
    def setUp(self):
        self.p = Person.objects.create(full_name="GANIYEV XUSNIDDIN", name_key="ganiyev xusniddin", position="IT mutaxassis",
                                       department="IT bo'limi", phone="+998901234567", email="xus@example.uz", tab_number="T15",
                                       prbc_hr_id=15)
        self.member = Member.objects.create(name="Xusniddin", role="IT", phone="")
        self.emp = Employee.objects.create(full_name="Ganiyev X.", position="")
        self.tg = TgUser.objects.create(tg_id=5150, name="Xusniddin", username="xus")

    def client_for(self, modules):
        u = get_user_model().objects.create_user(f"u{len(modules)}{Profile.objects.count()}", password="x")
        Profile.objects.update_or_create(user=u, defaults={"role": Profile.EDITOR, "modules": modules})
        c = APIClient()
        c.force_authenticate(u)
        return c


class FillTests(HrLinkBase):
    def test_member_link_fills_but_keeps_name_then_sync_updates(self):
        hrlink.link("member", self.member, self.p, actor="t")
        self.member.refresh_from_db()
        self.assertEqual((self.member.name, self.member.role, self.member.phone, self.member.email),
                         ("Xusniddin", "IT mutaxassis", "+998901234567", "xus@example.uz"))
        self.p.refresh_from_db()
        self.assertEqual((self.p.member_id, self.p.link_manual), (self.member.pk, True))
        Person.objects.filter(pk=self.p.pk).update(position="IT bo'lim boshlig'i")
        self.assertEqual(hrlink.refresh_links(), 1)
        self.member.refresh_from_db()
        self.assertEqual(self.member.role, "IT bo'lim boshlig'i")

    def test_manual_edit_kept(self):
        hrlink.link("tg_user", self.tg, self.p)
        TgUser.objects.filter(pk=self.tg.pk).update(position="Support rahbari")          # qo'lda
        Person.objects.filter(pk=self.p.pk).update(position="Boshqa", phone="+998909999999")
        hrlink.refresh_links()
        self.tg.refresh_from_db()
        self.assertEqual((self.tg.real_name, self.tg.position, self.tg.phone), ("GANIYEV XUSNIDDIN", "Support rahbari", "+998909999999"))
        self.p.refresh_from_db()
        self.assertEqual(hrlink.manual_fields(self.p, self.tg, "tg_user"), ["position"])

    def test_empty_prbc_value_does_not_wipe(self):
        Person.objects.filter(pk=self.p.pk).update(department="")
        self.p.refresh_from_db()
        Employee.objects.filter(pk=self.emp.pk).update(department="Ombor")
        self.emp.refresh_from_db()
        hrlink.link("inv_employee", self.emp, self.p)
        self.emp.refresh_from_db()
        self.assertEqual((self.emp.full_name, self.emp.position, self.emp.department), ("GANIYEV XUSNIDDIN", "IT mutaxassis", "Ombor"))

    def test_conflict_and_move(self):
        hrlink.link("member", self.member, self.p)
        other = Member.objects.create(name="Boshqa", role="X")
        with self.assertRaises(hrlink.Conflict):
            hrlink.link("member", other, self.p)
        hrlink.link("member", other, self.p, move=True)
        self.p.refresh_from_db()
        self.assertEqual(self.p.member_id, other.pk)
        self.assertIsNone(hrlink.linked_person("member", self.member))

    def test_relink_object_to_other_person_unlinks_old(self):
        hrlink.link("tg_user", self.tg, self.p)
        p2 = Person.objects.create(full_name="Boshqa Xodim", name_key="boshqa xodim", position="Supervayzer")
        hrlink.link("tg_user", self.tg, p2)
        self.p.refresh_from_db()
        self.assertIsNone(self.p.tg_user_id)
        self.assertNotIn("tg_user", self.p.hr_filled or {})
        self.tg.refresh_from_db()
        self.assertEqual(self.tg.position, "Supervayzer")
        hrlink.link("tg_user", self.tg, None)
        self.assertIsNone(hrlink.linked_person("tg_user", self.tg))
        self.assertTrue(Change.objects.filter(kind=Change.LINKED, text__startswith="Qo'lda uzildi").exists())


class ApiTests(HrLinkBase):
    def test_module_rights(self):
        support = self.client_for({"support": "edit"})
        r = support.get("/api/hr/people/", {"q": "ganiyev", "target": "tg_user"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual([x["id"] for x in r.data["items"]], [self.p.pk])
        self.assertEqual(support.get("/api/hr/people/", {"q": "ganiyev", "target": "member"}).status_code, 403)
        self.assertEqual(support.post("/api/hr/link/", {"target": "member", "id": self.member.pk, "person": self.p.pk}, format="json").status_code, 403)
        viewer = self.client_for({"support": "view"})
        self.assertEqual(viewer.post("/api/hr/link/", {"target": "tg_user", "id": self.tg.pk, "person": self.p.pk}, format="json").status_code, 403)
        r = support.post("/api/hr/link/", {"target": "tg_user", "id": self.tg.pk, "person": self.p.pk}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.data["person"]["id"], r.data["values"]["real_name"]), (self.p.pk, "GANIYEV XUSNIDDIN"))
        row = next(u for u in support.get("/api/support/tg-users/").data if u["id"] == self.tg.pk)
        self.assertEqual(row["person_card"]["full_name"], "GANIYEV XUSNIDDIN")

    def test_conflict_409_then_move(self):
        zona = self.client_for({"zona": "edit"})
        self.assertEqual(zona.post("/api/hr/link/", {"target": "member", "id": self.member.pk, "person": self.p.pk}, format="json").status_code, 200)
        other = Member.objects.create(name="Boshqa", role="X")
        r = zona.post("/api/hr/link/", {"target": "member", "id": other.pk, "person": self.p.pk}, format="json")
        self.assertEqual((r.status_code, r.data["taken"]), (409, "Xusniddin"))
        r = zona.post("/api/hr/link/", {"target": "member", "id": other.pk, "person": self.p.pk, "move": True}, format="json")
        self.assertEqual(r.status_code, 200)
        r = zona.get("/api/hr/link/", {"target": "member", "id": self.member.pk})
        self.assertIsNone(r.data["person"])

    def test_inventory_collector_only_own_branch(self):
        from inventory.models import Access, Branch
        b1, b2 = Branch.objects.create(code="B1", name="Filial 1"), Branch.objects.create(code="B2", name="Filial 2")
        c = self.client_for({"inventory": "edit"})
        u = get_user_model().objects.order_by("-pk").first()
        acc = Access.objects.create(user=u, level=Access.COLLECTOR)
        acc.branches.add(b1)
        Employee.objects.filter(pk=self.emp.pk).update(branch=b2)
        self.assertEqual(c.post("/api/hr/link/", {"target": "inv_employee", "id": self.emp.pk, "person": self.p.pk}, format="json").status_code, 403)
        Employee.objects.filter(pk=self.emp.pk).update(branch=b1)
        self.assertEqual(c.post("/api/hr/link/", {"target": "inv_employee", "id": self.emp.pk, "person": self.p.pk}, format="json").status_code, 200)


class CardsTests(HrLinkBase):
    """HR3: kadr ma'lumoti bir manbadan — ro'yxatlar uchun kartalar, ko'rish huquqi bilan; lavozim PRBC'da o'zgarsa — keyingi
    sinxrondan keyin kartada yangi (avtomatik bog'langan yozuv ham)."""

    def test_cards_view_right_and_position_change(self):
        Person.objects.filter(pk=self.p.pk).update(member=self.member)        # avtomatik bog'langan (link_manual=False)
        viewer = self.client_for({"zona": "view"})
        r = viewer.get("/api/hr/cards/", {"target": "member"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["items"][self.member.pk]["position"], "IT mutaxassis")
        r = viewer.get("/api/hr/link/", {"target": "member", "id": self.member.pk})
        self.assertEqual((r.status_code, r.data["can_edit"], r.data["person"]["full_name"]), (200, False, "GANIYEV XUSNIDDIN"))
        self.assertEqual(viewer.post("/api/hr/link/", {"target": "member", "id": self.member.pk, "person": None}, format="json").status_code, 403)
        Person.objects.filter(pk=self.p.pk).update(position="IT bo'lim boshlig'i", status=Person.LEFT)
        item = viewer.get("/api/hr/cards/", {"target": "member"}).data["items"][self.member.pk]
        self.assertEqual((item["position"], item["status"]), ("IT bo'lim boshlig'i", "left"))
        self.assertEqual(self.client_for({"support": "view"}).get("/api/hr/cards/", {"target": "member"}).status_code, 403)

    def test_inventory_cards_scoped_by_branch(self):
        from inventory.models import Access, Branch
        b1, b2 = Branch.objects.create(code="B1", name="Filial 1"), Branch.objects.create(code="B2", name="Filial 2")
        c = self.client_for({"inventory": "edit"})
        u = get_user_model().objects.order_by("-pk").first()
        Access.objects.create(user=u, level=Access.COLLECTOR).branches.add(b1)
        Employee.objects.filter(pk=self.emp.pk).update(branch=b2)
        Person.objects.filter(pk=self.p.pk).update(inv_employee=self.emp)
        self.assertEqual(c.get("/api/hr/cards/", {"target": "inv_employee"}).data["items"], {})
        self.assertEqual(c.get("/api/hr/link/", {"target": "inv_employee", "id": self.emp.pk}).status_code, 403)
        Employee.objects.filter(pk=self.emp.pk).update(branch=b1)
        self.assertIn(self.emp.pk, c.get("/api/hr/cards/", {"target": "inv_employee"}).data["items"])
