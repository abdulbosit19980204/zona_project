"""PM 03.12 12:35 qaytarishi: AN38 — #2496 («@anarbekoov Почему сегодня много запросов» — xodimlararo savol, mas'ul Pro-target bo'lib
qolgan), #2497 («Не знаю, это вопрос к @IT_StarGroup», «К Саиду тогда»), #2499 (bog'lanmagan @stargroupUlugbek javobi, summa va hujjat
raqami bilan avto-tasdiqlangan); #2498 — to'g'ri bilim. AN41 qo'shimchasi (PM 10:45): «Nima muommo», «Yaxshi, ishlaringizga omad» —
ish emas; «Hozir tekshiraman» — ish (va'da)."""
from django.test import TestCase

from zona.models import Department, Member, TeamContact

from .models import Bot, Entry, Group, Message, Settings, TgUser
from .runner import CASE_NUMBER_RX, learn, staff_knowledge
from .tasks import reply_kind


class ReplyKindTests(TestCase):
    def test_an41_addition(self):
        for t in ("Nima muommo", "Yaxshi, ishlaringizga omad", "Понятно", "Не знаю, это вопрос к @IT_StarGroup", "К Саиду тогда"):
            self.assertEqual(reply_kind(t), "", t)
        for t in ("Hozir tekshiraman", "Yaxshi, endi qayta kiring", "Проверьте", "☑️"):
            self.assertEqual(reply_kind(t), "done", t)


class LearnFilterTests(TestCase):
    def setUp(self):
        Settings.load()
        dep = Department.objects.create(name="IT")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1", telegram="StargroupSaid")
        self.pt = Member.objects.create(name="Pro-target", role="P", department=dep, level="EXT", is_team=True)
        TeamContact.objects.create(member=self.pt, name="Eldar", telegram="anarbekoov")
        self.bot = Bot.objects.create(name="S")
        self.group = Group.objects.create(bot=self.bot, chat_id=-78, title="J&J ROP")
        self.agent = TgUser.objects.create(tg_id=8401, name="Agent")
        self.n = 0

    def q(self, text):
        self.n += 1
        return Message.objects.create(bot=self.bot, group=self.group, chat_id=-78, message_id=self.n, user=self.agent,
                                      kind=Message.QUESTION, text=text)

    def test_three_fragments_no_entry_and_2498_entry(self):
        for qt, a in (("Ср 25 число йоколмайооман, заказ не проходит", "@anarbekoov  Почему сегодня много запросов"),
                      ("супер на территории это я, можете помочь с данной точкой", "Не знаю, это вопрос к @IT_StarGroup"),
                      ("супер на территории это я, можете помочь с данной точкой", "К Саиду тогда")):
            self.assertFalse(staff_knowledge(a), a)
            self.assertFalse(learn(self.q(qt), a, "Xodim")[1], a)
        e, new = learn(self.q("Кнопка доставки не работает, sr 6"), "Нужно сначала дату доставки выбрать и доставщик определится", "Guzel")
        self.assertTrue(new)

    def test_internal_responsible_not_replaced_by_ext(self):
        e, new = learn(self.q("Akt sverka chiqmayapti, 1C da qanday olsa bo'ladi"), "Akt sverkani 1C da Hisobotlar bo'limidan oling",
                       "Saidabror", responsible=self.said)
        self.assertTrue(new)
        e2, new2 = learn(self.q("akt sverka chiqmayapti 1C da qanday olsa bo'ladi"), "Akt sverkani 1C dagi Hisobotlar bo'limidan oling",
                         "Eldar", responsible=self.pt)
        self.assertFalse(new2)
        self.assertEqual(Entry.objects.get(pk=e.pk).responsible, self.said)          # #2496: Pro-target bilan almashmaydi

    def test_case_numbers_block_auto_approve(self):
        self.assertTrue(CASE_NUMBER_RX.search("оплата 822 000 пришла как LOREAL, выписка FIL-00000009800 от 30.11"))
        self.assertFalse(CASE_NUMBER_RX.search("Нужно сначала дату доставки выбрать и доставщик определится"))
