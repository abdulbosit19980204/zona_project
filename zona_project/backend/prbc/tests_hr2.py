"""HR2 (egasi 04.12): panel foydalanuvchisini PRBC kadriga bog'lash — lavozim / telefon kadrdan, sinxron bilan yangilanadi,
qo'lda o'zgartirilgan maydon ustidan yozilmaydi; ro'yxatda kadr kartasi va bo'shagan kadr belgisi."""
from django.contrib.auth.models import User
from django.test import TestCase

from zona.models import Profile
from zona.serializers import UserAdminSerializer, user_payload

from .models import Person
from .people import refresh_profiles


class ProfilePersonTests(TestCase):
    def setUp(self):
        self.p = Person.objects.create(full_name="Ganiyev Xusniddin", name_key="ganiyev xusniddin", position="IT mutaxassis",
                                       department="IT", phone="+998901234567", tab_number="T15", prbc_hr_id=15)

    def save(self, data, user=None):
        s = UserAdminSerializer(instance=user, data=data, partial=bool(user))
        s.is_valid(raise_exception=True)
        return s.save()

    def test_link_fills_and_sync_updates(self):
        u = self.save({"username": "xus", "password": "Str0ngPass!word", "person": self.p.pk})
        pr = Profile.objects.get(user=u)
        self.assertEqual((pr.person_id, pr.position, pr.phone), (self.p.pk, "IT mutaxassis", "+998901234567"))
        card = user_payload(u)["person_card"]
        self.assertEqual((card["full_name"], card["tab_number"], card["status"]), ("Ganiyev Xusniddin", "T15", "active"))
        Person.objects.filter(pk=self.p.pk).update(position="IT bo'lim boshlig'i")
        self.assertEqual(refresh_profiles(), 1)
        pr.refresh_from_db()
        self.assertEqual(pr.position, "IT bo'lim boshlig'i")

    def test_manual_edit_is_kept(self):
        u = self.save({"username": "xus2", "password": "Str0ngPass!word", "person": self.p.pk})
        self.save({"position": "Support rahbari"}, user=u)
        pr = Profile.objects.get(user=u)
        self.assertIn("position", pr.manual_fields)
        Person.objects.filter(pk=self.p.pk).update(position="Boshqa lavozim", phone="+998909999999")
        refresh_profiles()
        pr.refresh_from_db()
        self.assertEqual((pr.position, pr.phone), ("Support rahbari", "+998909999999"))   # qo'lda — qoladi, telefon — yangilanadi

    def test_left_person_flagged(self):
        u = self.save({"username": "old", "password": "Str0ngPass!word", "person": self.p.pk})
        Person.objects.filter(pk=self.p.pk).update(status=Person.LEFT)
        u = User.objects.get(pk=u.pk)
        self.assertEqual(user_payload(u)["person_card"]["status"], "left")
