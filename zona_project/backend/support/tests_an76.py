"""PM 15.12 17:00 — AN76 (a) ommaviy holat aksiya bo'yicha va AN77 aksiya kartasi.

AN76 (a): MDLZ «200+43» Alpen Gold — 30533 (12:14) ga Saidabror 12:18 da «Limit tugagan» deb javob berdi (TASK-3948 bajarildi), keyin yana
30562, 30669, 30681 — har biri alohida vazifa yoki ko'rsatma oldi. Endi: shu guruhda shu aksiya bo'yicha xodim javobi bor — bot o'sha javobni
beradi, savol birinchi vazifaga takror, yangi vazifa yo'q, bajarilgan vazifa qayta ochilmaydi.
AN77: 30669 / 30598 / 30681 kartalari — «200+43 · Alpen Gold · Янгиюль К2», «14,95% · Юбилейное · Наманган К-2», «200+43 · Alpen Gold»."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from prbc.control import _dup_again
from prbc.models import Task as PrbcTask
from zona.models import Member

from . import promo, runner
from .models import Message, Settings, SupportTask, TgUser
from .tests import group_msg
from .tests_v6 import FlowBase

T30533 = "Karshi k2 200+43 aksiya chiqmayobdi"
O30533 = "< Итог\n= АЛЪПЕН ГОЛЬД шоколад молочный\neg с фундуком и изюмом 23х80 г\n3 Акция применена"
T30562 = "Вот же ответ 200+43"
T30669 = "Здравствуйте почему акция на альпин гольд не выходит 200+43\nЯнгиюль К2"
O30669 = ("\"EZA 2 MINI MARKET\" MCHJ\n15.12.2026 15:44\nИнформация\nUZ-00032174 | ТАШКЕНТСКАЯ _\nОБЛАСТЬ, ЯНГИИУЛЬСКИИ РАИОН,\n"
          "Намуна МФИ, 79-уй")
T30681 = "@StargroupSaid \nАКЦИЯ НА АЛЬПЕН ГОЛЬД 200 +43 \nЕСТЬ ЛИ ЛИМИТ ?\nНе работает акция / скидка"
T30598 = "Не работает акция / скидка\nНаманган К-2"
O30598 = ("Е =” =: OWN oe\nate | Pine 2\nши C195 года я ‘ ts\nЮбилейное (2 4\nТРАДИЦИОННОЕ AKI —\n-14.95%\nЮБИЛЕЙНОЕ печенье\n"
          "витаминизированное\nтрадиционное 60х112г\nАртикул: 4057980")


class PromoCardTests(TestCase):
    def test_three_cards(self):
        self.assertEqual(promo.card_line(promo.analyse(T30669, O30669, True)), "200+43 · Alpen Gold · Янгиюль К2")
        self.assertEqual(promo.card_line(promo.analyse(T30598, O30598, True)), "14,95% · Юбилейное · Наманган К-2")
        self.assertEqual(promo.card_line(promo.analyse(T30681, "", False)), "200+43 · Alpen Gold")

    def test_product_without_preposition_and_percent_whole(self):
        i = promo.analyse("Скидка не выходит на печенье 7,5% Самарканд SR2", "", False)
        self.assertEqual((i.promo, i.product), ("7,5%", "pechene"))  # «на» siz
        self.assertEqual(promo.analyse("+998 90 123 45 67 aksiya chiqmayapti", "", False).promo, "")  # telefon — «N+M» emas

    def test_promo_key(self):
        a = promo.promo_key(T30533, O30533)
        self.assertEqual(a, ("200+43", "Alpen Gold"))
        self.assertTrue(promo.same_promo(a, promo.promo_key(T30562)))         # brendsiz — shu naqsh
        self.assertTrue(promo.same_promo(a, promo.promo_key(T30681)))
        self.assertFalse(promo.same_promo(a, ("200+43", "Milka")))             # boshqa brend
        self.assertFalse(promo.same_promo(a, promo.promo_key("15% skidka chiqmayapti")))
        self.assertIsNone(promo.promo_key("aksiya chiqmayapti"))


class Base(FlowBase):
    def setUp(self):
        super().setUp()
        self.said = Member.objects.create(name="Saidabror", role="Operator", level="L1", telegram="StargroupSaid")
        s = Settings.load()
        s.ai_enabled = s.ai_primary = False
        s.tasks_enabled, s.task_all_escalated, s.task_mode, s.merge_window = True, True, "api", 0
        s.category_owners = {"promo": self.said.pk}
        s.save()
        self.root = Message.objects.create(bot=self.bot, chat_id=-100, message_id=10, kind=Message.QUESTION, status=Message.ANSWERED,
                                           user=self.tgu(46), text=T30533, ocr_text=O30533, category="promo")
        self.st = SupportTask.objects.create(message=self.root, assignee="StargroupSaid", title="Aksiya", status=SupportTask.DONE)

    def tgu(self, uid, **kw):
        return TgUser.objects.get_or_create(tg_id=uid, defaults={"name": f"U{uid}", **kw})[0]

    def ask(self, mid, uid, text):
        runner.Handler._answered.clear()
        self.h().handle(group_msg(mid, uid, text))
        return Message.objects.get(message_id=mid, chat_id=-100)

    def staff_answer(self, text="Limit tugagan"):
        staff = self.tgu(777, member=self.said)
        return Message.objects.create(bot=self.bot, chat_id=-100, message_id=11, kind=Message.STAFF, question=self.root, user=staff,
                                      text=text)


class PromoAnswerTests(Base):
    def test_staff_answer_reused_no_new_task(self):
        """Qabul mezoni: 30533 + «Limit tugagan» + 30562 / 30669 / 30681 — uchalasida «limit tugagan», yangi vazifa 0, duplicates da 3 ta."""
        t = PrbcTask.objects.create(prbc_id=3948, code="TASK-3948", title="x", kind=PrbcTask.OURS, status_category="done",
                                    completed_at=timezone.now() - timedelta(minutes=50), support_task=self.st)
        Message.objects.filter(pk=self.root.pk).update(created_at=timezone.now() - timedelta(hours=1))
        ans = self.staff_answer()
        qs = [self.ask(20, 51, T30562), self.ask(21, 44, T30669), self.ask(22, 45, T30681)]
        for q in qs:
            self.assertIn("limit tugagan", q.answer_text.lower(), q.text)
            self.assertIn("Saidabror", q.answer_text)
            self.assertEqual((q.timing or {}).get("mass_ans"), ans.pk)
        self.assertEqual(SupportTask.objects.count(), 1)
        self.st.refresh_from_db()
        self.assertEqual(sorted(self.st.duplicates), sorted(q.pk for q in qs))
        t.refresh_from_db()
        self.assertIsNone(_dup_again(t))  # bajarilgan TASK-3948 shu sabab qayta ochilmaydi
        Message.objects.filter(pk=qs[1].pk).update(resolution=Message.NO, resolved_at=timezone.now())
        self.assertEqual(_dup_again(t).pk, qs[1].pk)  # agent «hal bo'lmadi» bossa — qayta ochiladi

    def test_not_meaningful_staff_reply_ignored(self):
        self.staff_answer("@StargroupSaid ???")
        self.assertFalse(runner.meaningful_answer("Благодарю"))
        self.assertTrue(runner.meaningful_answer("Limit bor ekan"))
        q = self.ask(20, 51, T30669)
        self.assertNotIn("javob berdi", q.answer_text)

    def test_other_group_and_setting_off(self):
        self.staff_answer()
        runner.Handler._answered.clear()
        self.h().handle(group_msg(30, 51, T30669, chat=-200))
        self.assertNotIn("javob berdi", Message.objects.get(message_id=30, chat_id=-200).answer_text)
        Settings.objects.update(mass_answer_hours=0)
        q = self.ask(31, 52, T30669)
        self.assertNotIn("javob berdi", q.answer_text)


class PromoMassNoAnswerTests(Base):
    def test_mass_short_from_count(self):
        PrbcTask.objects.create(prbc_id=3948, code="TASK-3948", title="x", kind=PrbcTask.OURS, status_category="in_progress",
                                support_task=self.st)
        SupportTask.objects.filter(pk=self.st.pk).update(status=SupportTask.SENT)
        Message.objects.create(bot=self.bot, chat_id=-100, message_id=12, kind=Message.QUESTION, status=Message.ESCALATED,
                               user=self.tgu(47), text="Aksiya yonmebdi 200+43\nUz- 00026686\n\nJizzax K1", category="promo")
        q = self.ask(20, 44, T30669)  # 3-savol (mass_count = 3), javob hali yo'q
        self.assertIn("TASK-3948", q.answer_text)
        self.assertIn("3", q.answer_text)
        self.st.refresh_from_db()
        self.assertIn(q.pk, self.st.duplicates)
        self.assertEqual(SupportTask.objects.count(), 1)


class TaskTitleTests(TestCase):
    """AN79: TASK-3947 / 3968 / 3970 — sarlavha «Skrinshot: <guruh> (…)» emas, mazmun bilan."""

    def setUp(self):
        from .models import Bot, Group
        self.bot = Bot.objects.create(name="S")
        self.group = Group.objects.create(bot=self.bot, chat_id=-100, title="LOREAL ROP")
        self.user = TgUser.objects.create(tg_id=5, name="Amangul Fayzullaeva")

    def q(self, text, ocr):
        n = Message.objects.count() + 1
        return Message.objects.create(bot=self.bot, group=self.group, chat_id=-100, message_id=n, kind=Message.QUESTION, user=self.user,
                                      text=text, ocr_text=ocr, photo_file_id="big")

    def test_three_titles(self):
        from .tasks import problem_text
        info = ("Опт Фергана\nИнформация\nUZ-00027408 | ОЛМАЛИК ШАХАР\nA.A.IBN SINO М.Е.У ULUG`BEK")
        t1 = problem_text(self.q("Наманган к2", info), "Наманган к2")                      # ST346 / TASK-3947
        t2 = problem_text(self.q("", "15.12.2026 14:58\nИнформация\nUZ-000005867 | Кунградский район"), "Skrinshot: LOREAL ROP")  # 3968
        t3 = problem_text(self.q("", "Код учетной системы: UZ-00052541\nВизиты Каталог Задачи Корз"), "Нет скидки")  # ST366 / 3970
        for t in (t1, t2, t3):
            self.assertFalse(t.startswith("Skrinshot"), t)
        self.assertTrue(t1.startswith("Nuqta ma'lumoti ekrani"), t1)
        self.assertIn("UZ-00027408", t1)
        self.assertTrue(t2.startswith("Nuqta ma'lumoti ekrani"), t2)
        self.assertTrue(t3.startswith("Нет скидки"), t3)
        self.assertIn("UZ-00052541", t3)
