"""AN20 (2): savolda boshqa ichki xodim @ bilan chaqirilgan va javob bergan — vazifaga «ijrochini almashtiring» izohi (28780)."""
from support.models import Message, TgUser
from zona.models import Member, TeamContact

from . import control
from .tests_an9b import FixBase


class SwapHintTests(FixBase):
    def test_called_staff_answered_adds_one_comment(self):
        xus = Member.objects.create(name="Xusniddin", role="IT", department=self.said.department, level="L1", telegram="ganiyevxusniddin")
        it = Member.objects.create(name="IT support", role="IT", department=self.said.department, level="L1", is_team=True)
        c = TeamContact.objects.create(member=it, name="STAR GROUP | IT SUPPORT", telegram="IT_StarGroup", operator=xus)
        u_it = TgUser.objects.create(tg_id=8300, name="IT", username="IT_StarGroup", contact=c)
        q = self.question("возвратда ошибка чиквоти")
        t = self.open_task(q)
        t.support_task.assignee = "StargroupSaid"
        t.support_task.save()
        self.staff(q, "Aomonboev 8049 @IT_StarGroup", user=self.u_said, kind=Message.INFO)
        self.assertEqual(control.swap_hint(t, q), "")                     # chaqirildi, hali javob yo'q
        self.staff(q, "Assalomu alaykum ok tekshirib koramiz", user=u_it)
        before = len(self.fake.comments)
        control.push_status(self.conn, self.fake)
        hints = [c_ for c_ in self.fake.comments[before:] if "ijrochini almashtiring" in c_[1]]
        self.assertEqual(len(hints), 1)
        self.assertIn("@ganiyevxusniddin", hints[0][1])
        control.push_status(self.conn, self.fake)
        self.assertEqual(sum("ijrochini almashtiring" in c_[1] for c_ in self.fake.comments), 1)  # bir marta

    def test_assignee_himself_or_uncalled_staff_no_hint(self):
        q = self.question("skidka chiqmayapti")
        t = self.open_task(q)
        t.support_task.assignee = "StargroupSaid"
        t.support_task.save()
        self.staff(q, "@StargroupSaid korib bering", kind=Message.INFO)
        self.staff(q, "Profilni tekshiryapman, hozir to'g'rilayman")      # ijrochining o'zi
        self.assertEqual(control.swap_hint(t, q), "")
        self.staff(q, "Переподключите точку, старый код отвяжите", user=self.u_eldar)  # chaqirilmagan / EXT
        self.assertEqual(control.swap_hint(t, q), "")
