"""AN36 (PM 02.12 17:30): Pro-target ishi Xusniddin nomiga tushgan (TASK-3461 ← 28877, TASK-3473 ← 28941, reason «responsible:Xusniddin»).
Yo'l (prod'da qayta hisoblandi): bot javob bergan savolga agent davom yozdi («Навоий sr3», «@anarbekoov Korinmadi») → `_reanswer` →
`engine.followup` (AI) ishonmadi → savol odamga → `maybe_create(root, d)` da d — davom matnining qarori: yozuvsiz, toifa yo'q →
`unknown_owner` (birinchi liniya, Xusniddin). Endi: vazifa ildizning yozuvi / toifa egasi bo'yicha (Pro-target — vazifa yo'q, kartada
1C tomoni — Saidabror); agent tashqi jamoa xodimini @ bilan yozgan so'rov — vazifa yo'q; takror faqat o'sha toifa oilasidan."""
from support import tasks as st_tasks
from support.engine import Decision, _person
from support.models import Entry, Message, Settings, SupportTask
from support.runner import Handler
from zona.models import Department, Member

from .tests_an9b import FixBase

CARD_1C = ("📋 Skrinshotdagi nuqta bo'yicha arizangiz (PRBC, jonli):\n🏪 «ALIMOVA SHARIFA»\n🟢 Ariza: **1C da yaratildi**\n"
           "🟢 Marshrut: **Marshrutda**\n🟡 ProTarget: **Qisman**\n   nuqta turi 1C'da to'liq belgilanmagan (1C tomoni)")
CARD_MOD = ("📋 Skrinshotdagi nuqta bo'yicha arizangiz (PRBC, jonli):\n🏪 «OCEAN ASY»\n🟢 Ariza: **1C da yaratildi**\n"
            "🟢 Marshrut: **Marshrutda**\n🟡 ProTarget: **Moderatsiyada**")


class Base(FixBase):
    def setUp(self):
        super().setUp()
        dep = Department.objects.get(name="IT")
        self.xus = Member.objects.create(name="Xusniddin", role="Operator", department=dep, level="L1", telegram="ganiyevxusniddin")
        Settings.objects.update(category_owners={"client": self.pt.pk, "price": self.said.pk, "prbc_outlet": self.xus.pk,
                                                 "login": self.xus.pk, "delivery": self.said.pk}, task_all_escalated=True)
        self.mod = Entry.objects.create(title="ProTarget: yangi nuqta moderatsiyaga yuborilgan", answer="Moderatsiya odatda 5–10 daqiqa.",
                                        responsible=self.pt, status=Entry.APPROVED)
        self.route = Entry.objects.create(title="ProTarget: nuqta uchun yetkazib berish marshruti topilmadi",
                                          answer="Nuqta kodini yozing — Saidabror qo'shadi.", responsible=self.said, status=Entry.APPROVED)

    def followup_escalation(self, root):
        """_reanswer_in dagi holat: davom matnining AI qarori — yozuvsiz, birinchi liniya (Xusniddin)."""
        guess = Decision("", None, 0, "", True, [_person(self.xus)])
        return st_tasks.maybe_create(root, Handler._root_decision(root, guess))


class FollowupOwnerTests(Base):
    def test_28941_moderation_with_ext_mention_no_task(self):
        root = self.question("Assalamu alekum urganch k3 korib bering @anarbekoov", entry=self.mod, category="client",
                             answer_text="Nuqta moderatsiyaga yuborildi — bu odatiy holat.")
        self.assertIsNone(self.followup_escalation(root))
        self.assertFalse(SupportTask.objects.exists())

    def test_28877_card_with_1c_side_goes_to_onec_owner(self):
        root = self.question("", entry=self.mod, category="client", answer_text=CARD_1C,
                             ocr_text="Новая торговая точка ALIMOVA SHARIFA отправлена на модерацию!")
        st = self.followup_escalation(root)
        self.assertEqual((st.assignee, st.reason.split(":")[-1]), ("StargroupSaid", "Saidabror"))

    def test_moderation_card_without_1c_note_no_task(self):
        root = self.question("", entry=self.mod, category="client", answer_text=CARD_MOD,
                             ocr_text="Новая торговая точка OCEAN ASY отправлена на модерацию!")
        self.assertIsNone(self.followup_escalation(root))

    def test_bare_root_keeps_followup_owner(self):
        root = self.question("Ishlamayapti bugun hech narsa")                       # toifasiz, yozuvsiz — AN15 birinchi liniya
        st = self.followup_escalation(root)
        self.assertEqual(st.assignee, "ganiyevxusniddin")

    def test_login_root_still_xusniddin(self):
        root = self.question("Rol Employee, kira olmayapman", category="login")       # 28858 / 28866 / 28926 — avvalgidek
        st = self.followup_escalation(root)
        self.assertEqual(st.assignee, "ganiyevxusniddin")


class ExtMentionTests(Base):
    def test_mentions_ext(self):
        self.assertTrue(st_tasks.mentions_ext("urganch k3 korib bering @anarbekoov"))
        self.assertFalse(st_tasks.mentions_ext("@anarbekoov @StargroupSaid ko'ring"))              # ichki xodim ham — oddiy yo'l
        self.assertFalse(st_tasks.mentions_ext("@StargroupSaid ko'ring"))
        self.assertFalse(st_tasks.mentions_ext("hech kim yo'q"))

    def test_ext_contact_without_telegram_found_by_tg_user(self):
        from zona.models import TeamContact
        from support.models import TgUser
        c = TeamContact.objects.create(member=self.pt, name="Eldar 2", telegram="")      # prod: kontaktda Telegram yozilmagan
        TgUser.objects.create(tg_id=8190, name="Eldar 2", username="eldar_pt2", contact=c)
        self.assertTrue(st_tasks.mentions_ext("urganch k3 korib bering @eldar_pt2"))

    def test_decide_task_ext_mention_not_moved_to_other_staff(self):
        q = self.question("Assalamu alekum urganch k3 korib bering @anarbekoov")
        d = Decision("", None, 0, "", True, [_person(self.xus)])
        self.assertEqual(st_tasks.decide_task(q, d), (False, "", "ext"))


class FamilyDedupeTests(Base):
    def test_28963_delivery_not_added_to_moderation_task(self):
        root = self.question("Urganch k3 do'kon ko'rinmayapti", entry=self.mod, category="client")
        SupportTask.objects.create(message=root, entry=self.mod, assignee="ganiyevxusniddin", title="Moderatsiya")
        q = self.question("urganch k3", category="delivery", photo_file_id="big")
        self.assertIsNone(st_tasks._same_topic(q, Decision("template", self.route, 90, "x", True, [])))
        same = self.question("urganch k3 do'kon ko'rinmayapti hali ham", category="client")
        self.assertIsNotNone(st_tasks._same_topic(same, Decision("", None, 0, "", True, [])))   # o'sha oila — avvalgidek
