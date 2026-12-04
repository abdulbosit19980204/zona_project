"""HR4 (PM 04.12): dublikat kadrlarni birlashtirish (prod: pk 397 ↔ 436, 404 ↔ 443 — 397 1C vazifasidan, bog'lanishlari bor; 436 PRBC
ro'yxatidan, HR shu bilan moslangan). Oldindan ko'rsatish, bitta tranzaksiya, o'chirilgan kadr nusxasi tarixda; ziddiyat — birlashtirilmaydi."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from inventory.models import Employee
from zona.models import Member, Profile

from . import merge
from .models import Change, Person, Task


class MergeTests(TestCase):
    def setUp(self):
        self.member = Member.objects.create(name="Aliyev", role="Agent")
        self.emp = Employee.objects.create(full_name="Aliyev Vali")
        self.drop = Person.objects.create(full_name="Aliyev Vali", name_key="aliyev vali", tab_number="T397", leave_task="TASK-1",
                                          member=self.member, inv_employee=self.emp, agent_code="SR1 Andijon", code_manual=True,
                                          sources=["1c"], link_manual=True)
        self.keep = Person.objects.create(full_name="ALIYEV VALI", name_key="aliyev vali", prbc_hr_id=436, prbc_employee=1436,
                                          position="Savdo vakili", sources=["hr"])
        Change.objects.create(person=self.drop, kind=Change.NEW, text="Yangi xodim: Aliyev Vali")
        self.task = Task.objects.create(prbc_id=9, code="TASK-9", title="t", person=self.drop)
        u = get_user_model().objects.create_user("vali", password="x")
        self.profile, _ = Profile.objects.update_or_create(user=u, defaults={"person": self.drop})

    def test_plan_then_merge_moves_everything(self):
        p = merge.plan(self.keep, self.drop)
        self.assertEqual({x["field"] for x in p["links"]}, {"member", "inv_employee"})
        self.assertIn("tab_number", p["fields"])
        self.assertEqual((p["refs"]["prbc.Task"], p["refs"]["zona.Profile"], p["conflicts"]), (1, 1, []))
        self.assertTrue(Person.objects.filter(pk=self.drop.pk).exists())          # plan hech narsani o'zgartirmaydi
        merge.merge(self.keep, self.drop, actor="admin")
        self.assertFalse(Person.objects.filter(pk=self.drop.pk).exists())
        k = Person.objects.get(pk=self.keep.pk)
        self.assertEqual((k.member_id, k.inv_employee_id, k.prbc_hr_id, k.tab_number, k.agent_code, k.code_manual, k.position),
                         (self.member.pk, self.emp.pk, 436, "T397", "SR1 Andijon", True, "Savdo vakili"))
        self.assertEqual(sorted(k.sources), ["1c", "hr"])
        self.task.refresh_from_db(); self.profile.refresh_from_db()
        self.assertEqual((self.task.person_id, self.profile.person_id), (k.pk, k.pk))
        self.assertTrue(Change.objects.filter(person=k, kind=Change.NEW).exists())  # tarix ko'chdi
        m = Change.objects.get(person=k, kind=merge.MERGED)
        self.assertEqual(m.data["dropped"]["id"], self.drop.pk)
        self.assertEqual(m.data["dropped"]["tab_number"], "T397")

    def test_conflict_not_merged(self):
        Person.objects.filter(pk=self.keep.pk).update(member=Member.objects.create(name="Boshqa", role="X"))
        self.keep.refresh_from_db()
        with self.assertRaises(ValueError):
            merge.merge(self.keep, self.drop)
        self.assertTrue(Person.objects.filter(pk=self.drop.pk).exists())
        self.assertEqual(Person.objects.get(pk=self.drop.pk).member_id, self.member.pk)

    def test_api_admin_only_and_dry_run(self):
        admin = get_user_model().objects.create_user("boss", password="x")
        Profile.objects.update_or_create(user=admin, defaults={"role": Profile.ADMIN})
        c = APIClient()
        c.force_authenticate(admin)
        r = c.post(f"/api/prbc/people/{self.keep.pk}/merge/", {"drop": self.drop.pk, "dry_run": True}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(Person.objects.filter(pk=self.drop.pk).exists())
        editor = get_user_model().objects.create_user("ed", password="x")
        Profile.objects.update_or_create(user=editor, defaults={"role": Profile.EDITOR, "modules": {"prbc": "edit"}})
        e = APIClient()
        e.force_authenticate(editor)
        self.assertEqual(e.post(f"/api/prbc/people/{self.keep.pk}/merge/", {"drop": self.drop.pk}, format="json").status_code, 403)
        r = c.post(f"/api/prbc/people/{self.keep.pk}/merge/", {"drop": self.drop.pk}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(Person.objects.filter(pk=self.drop.pk).exists())
