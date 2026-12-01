"""AN19 / AN20 (PM 01.12): bir ishni supervayzer yozsa — bitta holat; botning har qanday xabariga boshqa odamning izohi — info;
1C dastur xatosi — alohida toifa (IT support), faqat skrinshotdan olingan toifa egasi nomi AI javobida yozilmaydi."""
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.utils import timezone

from zona.models import Department, Member, StaffPerson, StaffProject, TeamContact

from . import cases, conversation, engine, systems, telegram
from .models import Message, Settings, TgUser
from .tests import group_msg
from .tests_v21 import ThreadBase

NIGORA = "Мени пиратаргетимде доконларим орнига бошка вилоят доконлар турипти Ким тогрилаберади"
SAMIR = "Каерга и нимага Нигора Абдулаева Тошкент мр2 . Ктото зашол на ее тошкент мр 2 и поменял все добавили бухарские точки"
ERR = ("Возврат товаров и услуг (создание) Продажи Товары на складах Отчет об ошибке Документ.ВозвратТоваровИУслуг.Форма.ФормаДокумента."
       "Форма(97)")


class ColleagueTests(ThreadBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        proj = StaffProject.objects.create(name="MDLZ")
        self.boss = StaffPerson.objects.create(project=proj, name="Mustafayev Samir Vladimirovich", role="SVR")
        self.sp = StaffPerson.objects.create(project=proj, name="Abdulaeva Nigora Valijon qizi", role="MER", manager=self.boss)

    def people(self, agent=800, boss=801):
        a = TgUser.objects.create(tg_id=agent, name="НИГОРА АБДУЛЛАЙЕВА", staff_person=self.sp)
        b = TgUser.objects.create(tg_id=boss, name="Самир Мустафаев", staff_person=self.boss)
        return a, b

    def ask(self, mid, uid, text=NIGORA):
        self.h().handle(group_msg(mid, uid, text))
        return Message.objects.get(message_id=mid)

    def test_supervisor_message_with_agent_name_joins_case(self):
        self.people()
        q = self.ask(100, 800)
        self.h().handle(group_msg(101, 801, SAMIR))
        m = Message.objects.get(message_id=101)
        self.assertEqual((m.kind, m.question_id), (Message.INFO, q.pk))  # 28763 → 28750
        self.h().handle(group_msg(102, 802, SAMIR))                       # supervayzer bo'lmasa ham ism-familiya yetarli
        self.assertEqual(Message.objects.get(message_id=102).question_id, q.pk)

    def test_supervisor_same_work_without_name_but_other_topic_is_separate(self):
        self.people()
        q = self.ask(110, 800)
        self.h().handle(group_msg(111, 801, "Посмотрите пожалуйста срочно, агент стоит"))
        self.assertEqual(Message.objects.get(message_id=111).question_id, q.pk)
        self.h().handle(group_msg(112, 801, "UZ-00012345 klientga skidka chiqmayapti, aksiyani tekshirib bering"))
        self.assertEqual(Message.objects.get(message_id=112).kind, Message.QUESTION)  # boshqa mavzu — alohida

    def test_supervisor_own_case_thanks_and_announcement(self):
        """PM 12:40: bir oiladagi boshqa toifa (215), «У меня тоже…», «Rahmat», «Ok», e'lon — yutilmaydi va savolni qayta ochmaydi."""
        self.people()
        q = self.ask(115, 800, "Клиент киритиб булмаяпти шуни куриб беринглар")
        Message.objects.filter(pk=q.pk).update(status=Message.ANSWERED, answered_by="staff", category="client")
        for i, t in enumerate(("Почему время визита агента указано вечерняя время", "У меня тоже программа не открывается",
                               "Rahmat", "Ok", "Bugun soat 5 da yig'ilish, hamma kelsin")):
            self.h().handle(group_msg(116 + i, 801, t))
            self.assertFalse(Message.objects.filter(message_id=116 + i, question=q).exists(), t)
            self.assertEqual(Message.objects.get(pk=q.pk).status, Message.ANSWERED, t)
        boss = TgUser.objects.get(tg_id=801)
        self.assertEqual(conversation.colleague_root(q.bot, q.chat_id, boss, "@Guzel_Taipova"), q)  # 25204: xodimni chaqirdi
        self.assertIsNone(conversation.colleague_root(q.bot, q.chat_id, boss, "время визита неправильно указано, почему?"))

    def test_two_different_name_words_are_needed(self):
        a, _b = self.people()
        self.assertTrue(conversation.names_person("Нигора Абдулаева Тошкент мр2", a))
        self.assertFalse(conversation.names_person("Абдуллаев Абдулла клиент чикмаяпти", a))
        self.assertFalse(conversation.names_person("Нигора опа", a))

    def test_stranger_one_name_word_old_and_closed_are_separate(self):
        self.people()
        q = self.ask(120, 800)
        self.h().handle(group_msg(121, 803, "Nigora degan klient vizitda chiqmayapti nima qilay"))
        self.assertEqual(Message.objects.get(message_id=121).kind, Message.QUESTION)
        Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timedelta(minutes=50))
        self.assertIsNone(conversation.colleague_root(q.bot, q.chat_id, TgUser.objects.get(tg_id=801), SAMIR))
        Message.objects.filter(pk=q.pk).update(created_at=timezone.now(), resolution=Message.YES)
        self.assertIsNone(conversation.colleague_root(q.bot, q.chat_id, TgUser.objects.get(tg_id=801), SAMIR))

    def test_reply_to_any_bot_message_by_other_person_is_info(self):
        q = self.ask(130, 800)
        telegram.remember_reply(q.chat_id, 140, 130)     # bot: 👎 dan keyingi «mutaxassis qayta ko'radi» (Message'da yo'q)
        telegram.remember_reply(q.chat_id, 141, 140)     # bot xabariga bot javobi — zanjir
        self.h().handle(group_msg(142, 805, "До этого у него всё работало", reply_to=141))
        m = Message.objects.get(message_id=142)
        self.assertEqual((m.kind, m.question_id), (Message.INFO, q.pk))  # 28761 → 28749
        for i, t in enumerate(("Но сейчас эти статусы не повлияют на наше выполнение?",    # 28379
                               "Programmaya odam qosholmayabman ochilmeyabti")):            # 28234
            self.h().handle(group_msg(150 + i, 806 + i, t, reply_to=141))
            self.assertEqual(Message.objects.get(message_id=150 + i).kind, Message.QUESTION, t)

    def test_client_send_remembers_reply(self):
        c = telegram.Client("1:T")
        with mock.patch.object(c, "call", return_value={"message_id": 77}), mock.patch.object(c, "_throttle"):
            c.send(-100, "x", reply_to=5)
            c.send(100, "x", reply_to=5)
        self.assertEqual((telegram.replied_to(-100, 77), telegram.replied_to(100, 77)), (5, None))

    def test_cases_count_as_one(self):
        a, b = self.people()
        q = self.ask(160, 800)

        def mk(mid, user, text, minutes, **kw):
            m = Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=mid, user=user, kind=Message.QUESTION,
                                       text=text, status=Message.ESCALATED, source="live", **kw)
            Message.objects.filter(pk=m.pk).update(created_at=q.created_at + timedelta(minutes=minutes))
            return m
        Message.objects.filter(pk=q.pk).update(bot_reply_id=161)
        mk(170, b, SAMIR, 18, category="client")
        mk(171, TgUser.objects.create(tg_id=820, name="Дарья"), "До этого у него всё работало", 19, reply_to_id=165)
        mk(172, TgUser.objects.create(tg_id=821, name="Boshqa"), "Skidka chiqmayapti UZ-00012345", 20, category="promo")
        cs = cases.build(Message.objects.filter(kind=Message.QUESTION, chat_id=q.chat_id))
        self.assertEqual(sorted(len(c) for c in cs), [1, 3])


class OnecErrorTests(ThreadBase):
    def setUp(self):
        super().setUp()
        dep = Department.objects.create(name="IT")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1", telegram="StargroupSaid")
        self.xus = Member.objects.create(name="Xusniddin", role="IT", department=dep, level="L1", telegram="ganiyevxusniddin")
        it = Member.objects.create(name="IT support (umumiy akkaunt)", role="IT", department=dep, level="L1", is_team=True)
        TeamContact.objects.create(member=it, name="STAR GROUP | IT SUPPORT", telegram="IT_StarGroup", operator=self.xus)
        Settings.objects.update(category_owners={"product": self.said.pk, "price": self.said.pk}, ai_enabled=True, ai_primary=True)

    def test_category_and_owner(self):
        t = "кеши тозалагандан кейин возврат кабул клшга кирсамам реализатцияга кирсамам шу ошибка чиквоти"
        self.assertEqual(systems.detect(t, ERR)["category"], "onec_error")   # 28780: OCR'dagi «Товары» emas
        self.assertEqual(engine.category_owner("onec_error"), self.xus)      # egasi tanlamagan — IT support
        Settings.objects.update(category_owners={"onec_error": self.said.pk})
        self.assertEqual(engine.category_owner("onec_error"), self.said)     # sozlamada tanlansa — o'sha
        self.assertEqual(systems.detect("", "Каталог Товары Корзина")["category"], "order")  # oddiy skrinshot o'zgarmaydi

    def test_ai_does_not_name_owner_from_screenshot_words(self):
        txt = "Ushbu masala bo'yicha **Saidabror**ga murojaat qiling, u tuzatadi."
        fake = {"text": txt, "confidence": 90, "needs_human": False, "reason": "", "meta": {}}
        with mock.patch.object(engine, "ai_answer", return_value=fake):
            d = engine.decide("shu xatolik chiqyapti " + ERR, "uz", text="shu xatolik chiqyapti nima qilay", ocr=ERR)
        self.assertNotIn("Saidabror", d.text)
        self.assertEqual(d.responsible[0]["name"], "Xusniddin")
        self.assertNotIn("Saidabror", engine.drop_names("Saidabror tuzatadi", "uz", "shu nima", "Остаток товара на складе"))  # toifa faqat OCR'dan
        self.assertIn("Saidabror", engine.drop_names("Saidabror tuzatadi", "uz", "narx noto'g'ri chiqyapti"))                  # toifa matndan
