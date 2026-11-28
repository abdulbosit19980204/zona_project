"""PRBC ijrochisi = support qarori (KOORDINATSIYA 0p, 2026-11-28).

TASK-3283: support Saidabror'ni tanlagan (aksiya), PRBC'da «mavzu mas'uli: Xusniddin» (noto'g'ri yozuv #389).
TASK-3286: agent @StargroupSaid'ga yozgan, IT SUPPORT faqat «@Guzel_Taipova» deb uzatgan — PRBC'da «savolga javob
yozgan: IT SUPPORT» (Xusniddin). Endi: SupportTask.assignee birinchi; @belgi / «manga emas» / ism bilan uzatish —
javob emas; tashqi jamoaga uzatilgan savolga vazifa ochilmaydi."""
from support.models import Entry, Message, SupportTask, TgUser
from zona.models import Department, Member, TeamContact

from . import control, tasks
from .models import Person
from .tests_control import Base, OwnerPrbc


class AssigneeBase(Base):
    def setUp(self):
        super().setUp()
        self.fake = OwnerPrbc()
        dep = Department.objects.create(name="IT")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1",
                                          telegram="StargroupSaid")
        self.xus = Member.objects.create(name="Xusniddin", role="IT operator", department=dep, level="L1",
                                         telegram="ganiyevxusniddin")
        self.pt = Member.objects.create(name="Pro-target", role="ProTarget", department=dep, is_team=True, level="EXT")
        self.guzel = TeamContact.objects.create(member=self.pt, name="Guzel Taipova", telegram="Guzel_Taipova")
        self.eldar = TeamContact.objects.create(member=self.pt, name="Eldar", telegram="")
        common = Member.objects.create(name="IT support (umumiy akkaunt)", role="IT", department=dep, is_team=True,
                                       level="L1")
        self.it = TeamContact.objects.create(member=common, name="STAR GROUP | IT SUPPORT", telegram="IT_StarGroup",
                                             operator=self.xus)
        self.said_tg = TgUser.objects.create(tg_id=51, name="Said Abror", username="StargroupSaid", member=self.said)
        self.xus_tg = TgUser.objects.create(tg_id=167, name="Xusniddin", username="ganiyevxusniddin", member=self.xus)
        self.it_tg = TgUser.objects.create(tg_id=168, name="STAR GROUP | IT SUPPORT", username="IT_StarGroup",
                                           contact=self.it)
        self.guzel_tg = TgUser.objects.create(tg_id=77, name="Guzel", username="Guzel_Taipova", contact=self.guzel)
        Person.objects.create(prbc_user=51, full_name="Said Abror", name_key="said abror", in_roster=True,
                              tg_user=self.said_tg, member=self.said)
        Person.objects.filter(prbc_user=167).update(tg_user=self.xus_tg, member=self.xus)
        self.user.username = "agent_bobur"
        self.user.save(update_fields=["username"])

    def reply(self, q, user, text):
        return Message.objects.create(bot=self.bot, group=self.group, chat_id=-300,
                                      message_id=9000 + Message.objects.count(), kind=Message.STAFF, question=q,
                                      user=user, text=text)


class SupportDecisionFirstTests(AssigneeBase):
    def test_support_assignee_beats_entry_responsible_and_staff_reply(self):
        # TASK-3283: decide_task -> @StargroupSaid (aksiya), yozuv #389 mas'uli Xusniddin
        e = Entry.objects.create(kind=Entry.FAQ, title="Данные контрагента не получены", answer="x",
                                 status=Entry.APPROVED, responsible=self.xus)
        q = self.question("Здравствуйте скидку можно sr2 Urgench", entry=e)
        st = SupportTask(message=q, entry=e, assignee="StargroupSaid")
        self.assertEqual(control.pick_assignees(self.conn, st, q), ([51], "support qarori: @StargroupSaid"))
        self.reply(q, self.xus_tg, "hozir tekshirib beraman")  # boshqa xodim javobi ham support qarorini bekor qilmaydi
        self.assertEqual(control.pick_assignees(self.conn, st, q)[0], [51])

    def test_queue_sends_to_support_assignee(self):
        e = Entry.objects.create(kind=Entry.FAQ, title="Kontragent", answer="x", status=Entry.APPROVED,
                                 responsible=self.xus)
        q = self.question("Aksiya qushilmayapti", entry=e)
        SupportTask.objects.create(message=q, entry=e, assignee="StargroupSaid", title="Aksiya", text="Savol")
        self.assertEqual(tasks.process_support_queue(self.conn, self.fake), 1)
        kw = self.fake.created[-1]["kw"]
        self.assertEqual(kw["assignee_ids"], [51])
        self.assertIn("Ijrochi tanlandi: support qarori: @StargroupSaid", kw["description"])

    def test_generic_or_unknown_assignee_falls_back(self):
        q = self.question("Zakaz o'tmayapti")
        self.assertEqual(control.pick_assignees(self.conn, SupportTask(message=q, assignee="IT_StarGroup"), q),
                         ([167], "standart ijrochi"))


class StaffReplyTests(AssigneeBase):
    def test_mention_only_redirect_to_ext_is_not_an_answer(self):
        # TASK-3286: IT SUPPORT faqat «@Guzel_Taipova» yozdi — IT SUPPORT (Xusniddin) ijrochi bo'lmaydi
        q = self.question("@StargroupSaid  Namangan Sr 1 johnson")
        self.reply(q, self.it_tg, "@Guzel_Taipova")
        self.assertEqual(control.reply_kind(self.conn, q, Message.objects.filter(question=q).first()),
                         ("redirect", [(None, "Guzel", True)]))
        route = control.staff_route(self.conn, q)
        self.assertTrue(route["ext"])
        self.assertIsNone(route["pid"])
        self.assertEqual(control.pick_assignees(self.conn, SupportTask(message=q, assignee=""), q),
                         ([167], "standart ijrochi"))  # tashqi jamoa — hech qachon ijrochi emas

    def test_redirect_to_ext_opens_no_task(self):
        q = self.question("@StargroupSaid  Namangan Sr 1 johnson")
        self.reply(q, self.it_tg, "@Guzel_Taipova")
        st = SupportTask.objects.create(message=q, assignee="StargroupSaid", title="Savol", text="Savol")
        self.assertEqual(tasks.process_support_queue(self.conn, self.fake), 0)
        st.refresh_from_db()
        self.assertEqual(st.status, SupportTask.SKIPPED)
        self.assertIn("tashqi jamoaga", st.error)
        self.assertEqual(self.fake.created, [])

    def test_redirect_to_internal_staff_picks_that_person(self):
        q = self.question("Klient kodi chiqmayapti")
        self.reply(q, self.it_tg, "@StargroupSaid караб бер")
        ids, why = control.pick_assignees(self.conn, SupportTask(message=q, assignee=""), q)
        self.assertEqual(ids, [51])
        self.assertEqual(why, "xodim yo'naltirdi (STAR GROUP | IT SUPPORT): Said Abror")

    def test_later_internal_redirect_wins_over_ext(self):
        q = self.question("Klient kodi chiqmayapti")
        self.reply(q, self.it_tg, "@Guzel_Taipova")
        self.reply(q, self.guzel_tg, "@StargroupSaid")  # Pro-target: bu Saidabror ishi
        route = control.staff_route(self.conn, q)
        self.assertEqual((route["pid"], route["ext"]), (51, False))

    def test_refusals_and_name_only_are_not_answers(self):
        q = self.question("Aksiya ishlamayapti")
        self.reply(q, self.xus_tg, "manga emas bu")
        self.reply(q, self.xus_tg, "к саиду")
        self.assertEqual(control.pick_assignees(self.conn, SupportTask(message=q, assignee=""), q),
                         ([167], "standart ijrochi"))
        self.assertFalse(control.staff_route(self.conn, q)["pid"])
        self.reply(q, self.xus_tg, "Eldar")  # ism bilan tashqi jamoaga
        self.assertTrue(control.staff_route(self.conn, q)["ext"])
        q2 = self.question("Zakaz o'tmayapti")
        self.reply(q2, self.it_tg, "@Shokhrux_Sherzodovich")  # xodim emas, lekin faqat @belgi — javob emas
        self.reply(q2, self.said_tg, "@agent_bobur")  # savol egasining o'zini belgilash ham (matnsiz)
        self.assertEqual(control.staff_route(self.conn, q2), {"pid": None, "why": "", "ext": False})

    def test_real_answers_count(self):
        for text in ("ko'ryapman", "Готово", "tekshiring", "@agent_bobur region kodingizni yozing ulab beraman"):
            q = self.question(f"Savol {text}")
            self.reply(q, self.said_tg, text)
            self.assertEqual(control.pick_assignees(self.conn, SupportTask(message=q, assignee=""), q),
                             ([51], "savolga javob yozgan: Said Abror"), text)

    def test_standard_assignee_reassigned_only_on_real_answer(self):
        q = self.question("Zakaz o'tmayapti")
        t = self.open_task(q)
        self.reply(q, self.xus_tg, "@Guzel_Taipova")
        control.push_status(self.conn, self.fake)
        t.refresh_from_db()
        self.assertFalse((t.sync or {}).get("reassigned"))  # uzatish — ijrochi almashmaydi
        self.reply(q, self.said_tg, "Tuzatildi, qayta kiring")
        control.push_status(self.conn, self.fake)
        t.refresh_from_db()
        self.assertEqual([p["id"] for p in t.people if p["role"] == "assignee"], [51])
