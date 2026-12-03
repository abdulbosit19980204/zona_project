"""AN38 (PM 02.12 17:30): o'rganish filtri — bugun #2475–#2490 (16 ta) suhbat bo'laklaridan yozuv yaratilgan, tasdiq navbati 21 → 37.
Yo'naltirish («это не ко мне», «Обратитесь к супервайзеру»), aniqlashtirish / ma'lumot so'rash («Видео запишите…», «Toliq yozing»),
savolga savol, aniq holatda bajarilgan ish («Ikkalasini alohida ajratip berdim», «✅✅✅ chiqib qayta kriing»), salom — yozuv emas.
Sarlavha salom / @ / «Screenshot (…)» siz; mazmunsiz — yozuv yo'q. Mas'ul — javob bergan ichki xodim (umumiy akkaunt — operatori)."""
from django.test import TestCase

from zona.models import Department, Member, TeamContact

from .models import Bot, Entry, Group, Message, Settings, TgUser
from .runner import learn, learn_question, staff_knowledge

# (yozuv, savol, xodim javobi, yozuv bo'ladimi) — prod 02.12 dagi 16 ta manba
SIXTEEN = [
    (2475, "Салом алейкум Фаргона шахарга янги агент олодим кириб булмаябди про таргетга", "yangi login parol yuborildi kirib tekshirib korsin", False),
    (2476, "Как мне добавить моих ребят", "Assalomu alaykum", False),
    (2477, "", "programmadan chiqib qayta kirib tekshirib koring", False),
    (2478, "Добрый день. Самарканд база Nonfood. Выходят заказы всех регионов.", "Добрый день.", False),
    (2479, "кеши тозалагандан кейин возврат кабул клшга кирсамам шу ошибка чикв",
     "Assalomu alaykum! Aka anydesk yozib yuborsez va nima qilganizda chiqib qolyatganini korsatsez bollar qarab ber", False),
    (2480, "Здравствуйте не могу зарегистрировать Тор.точку", "Toliq yozing", False),
    (2481, "Assalamu alekum urganch k3 korib bering @anarbekoov", "Ikkalasini alohida ajratip berdim", False),
    (2483, "Агент новый, помогите пожалуйста разобраться, как сделать визиты и как пробить заказы", "Супервайзер меняет день визита", True),
    (2484, "Здравствуйте нужно удалить точку sr2 Urgench Акбар Корейский", "Обратитесь к супервайзеру", False),
    (2485, "Делали, но опять возвращается в исходное положение", "В уведомлениях что написано? Там причина почему отклонена", False),
    (2486, "Новый торговля точку не могу делать визит пробить заказ", "Создать новую торговую точку нажмите", True),
    (2487, "Уже несколько раз делаем", "Видео запишите, а то мне непонятно что именно у вас не получается", False),
    (2488, "@Guzel_Taipova E-Navoi SR1", "это не ко мне, супервайзер", False),
    (2489, "Асалому алекум По Нигоре Абдулаевой тошкент мр2 тт не исправлены", "Пусть корректируют маршрут через 1с", False),
    (2490, "Когда добавляю точку, не могу изменить торгового представителя. Эта кнопка не работает.",
     "Только агент создает себе клиента, а если клиент уже создан заранее, он добавляет его в свой маршрут визитов.", True),
]


class FilterTests(TestCase):
    def test_answer_filter(self):
        for pk, _q, a, ok in SIXTEEN:
            if pk != 2480:  # «Toliq yozing» — endi aniqlashtirish (CLARIFY), learn'gacha yetmaydi
                self.assertEqual(staff_knowledge(a), ok, (pk, a))

    def test_question_clean(self):
        self.assertEqual(learn_question("Assalamu alekum urganch k3 korib bering @anarbekoov"), "urganch k3 korib bering")
        self.assertEqual(learn_question("Screenshot (2 дек. 2026 г. 14:29:16)"), "")
        self.assertEqual(learn_question("@Guzel_Taipova E-Navoi SR1"), "E-Navoi SR1")


class LearnTests(TestCase):
    def setUp(self):
        Settings.load()
        dep = Department.objects.create(name="IT")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1", telegram="StargroupSaid")
        self.xus = Member.objects.create(name="Xusniddin", role="Operator", department=dep, level="L1", telegram="ganiyevxusniddin")
        self.pt = Member.objects.create(name="Pro-target", role="P", department=dep, level="EXT", is_team=True)
        team = Member.objects.create(name="IT support", role="T", department=dep, level="L1", is_team=True)
        self.it = TgUser.objects.create(tg_id=8301, name="IT", username="IT_StarGroup",
                                        contact=TeamContact.objects.create(member=team, name="STAR GROUP | IT SUPPORT",
                                                                           telegram="IT_StarGroup", operator=self.xus))
        self.u_said = TgUser.objects.create(tg_id=8302, name="Said", username="StargroupSaid", member=self.said)
        Settings.objects.update(category_owners={"client": self.pt.pk})
        self.bot = Bot.objects.create(name="S")
        self.group = Group.objects.create(bot=self.bot, chat_id=-77, title="HEINZ ROP")
        self.agent = TgUser.objects.create(tg_id=8303, name="Agent")
        self.n = 0

    def q(self, text, **kw):
        self.n += 1
        return Message.objects.create(bot=self.bot, group=self.group, chat_id=-77, message_id=self.n, user=self.agent,
                                      kind=Message.QUESTION, text=text, **kw)

    def test_sixteen_sources_give_at_most_three_entries(self):
        made = []
        for pk, qt, a, _ok in SIXTEEN:
            e, new = learn(self.q(qt), a, "Xodim")
            if new:
                made.append(pk)
        self.assertEqual(made, [2483, 2486, 2490])

    def test_responsible_is_answering_staff_and_title_clean(self):
        e, new = learn(self.q("Assalomu alaykum hammaga, klient qo'shganda savdo vakilini o'zgartirib bo'lmayapti @StargroupSaid"),
                       "Klientni faqat agentning o'zi yaratadi; oldin yaratilgan bo'lsa — o'z marshrutiga qo'shadi.", "Saidabror",
                       responsible=self.said)
        self.assertTrue(new)
        self.assertEqual(e.responsible, self.said)                                   # toifa egasi (Pro-target) emas
        self.assertEqual(e.title, "klient qo'shganda savdo vakilini o'zgartirib bo'lmayapti")

    def test_meaningless_screenshot_title_no_entry(self):
        e, new = learn(self.q("Screenshot (2 дек. 2026 г. 14:29:16)", photo_file_id="big", ocr_text="Ваш доступ"),
                       "Сфотографируйте пожалуйста входную часть ТТ (фасад) и нажмите «Создать новую тт»", "Eldar")
        self.assertFalse(new)
