"""AN21 / AN22 (PM 01.12 17:25): bot so'ragan ma'lumotga muddat (28851 — vazifasiz qolgan), «yoqib bering»da nuqta + tovar (sozlama),
hisobotda qotib qolgan `ask`; mavzu tugmasidan keyin so'rov, bo'sh karta / vazifa yo'q (28848 → TASK-3450), «maxfan»."""
from datetime import datetime, timedelta
from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from zona.models import Department, Member

from . import clarify, control_report, engine, promo, systems, workload
from .models import Entry, Message, Settings, SupportTask
from .tests import group_msg
from .tests_v20 import cb
from .tests_v21 import ThreadBase

T28851 = "Аптекага скидка йокиб беринг, Johnson масла"
OCR28851 = ('16:53 18965 Визиты 29.11 30.11 1.12 212 3.12 Вт План Посещено Заказы Сумма "AXBOROT SERVIS FARM" 01.12.2026 16:51 UZ-00067998 | '
            "ФИТРАТ КУЧАСИ Визиты Каталог Задачи Корзина Профиль")


class Base(ThreadBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        dep = Department.objects.create(name="IT")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1", telegram="StargroupSaid")
        self.pt = Member.objects.create(name="Pro-target", role="P", department=dep, level="EXT", is_team=True, telegram="Guzel_Taipova")
        Settings.objects.update(tasks_enabled=True, task_mode="api", task_all_escalated=True, ai_enabled=False, ask_first_prompt=True,
                                work_from=0, work_to=24, work_days="0,1,2,3,4,5,6", category_owners={"promo": self.said.pk, "client": self.pt.pk})
        workload._HOURS["key"] = None

    def ask(self, text, mid=10, uid=1, ocr=""):
        with mock.patch("support.runner.ocr.read_text", return_value=ocr), mock.patch("support.runner.ocr.red_text", return_value="", create=True):
            self.h().handle(group_msg(mid, uid, text, photo=bool(ocr)))
        q = Message.objects.get(message_id=mid, kind=Message.QUESTION)
        if ocr and not q.ocr_text:
            Message.objects.filter(pk=q.pk).update(ocr_text=ocr)
            q.refresh_from_db()
        return q

    def expire(self, q):
        Message.objects.filter(pk=q.pk).update(next_ask_at=timezone.now() - timedelta(minutes=1))
        return clarify.timeouts(self.h())


class AskDeadlineTests(Base):
    def test_28851_timeout_opens_task_with_what_is_known(self):
        q = self.ask(T28851, ocr=OCR28851)
        self.assertEqual((q.stage, q.status), ("ask", Message.NEW))
        self.assertLessEqual(abs((q.next_ask_at - timezone.now()).total_seconds() - 600), 30)
        self.assertFalse(SupportTask.objects.filter(message=q).exists())
        n = len(self.tg.sent)
        self.assertEqual(self.expire(q), 1)
        q.refresh_from_db()
        st = SupportTask.objects.get(message=q)
        self.assertEqual((q.status, st.assignee), (Message.ESCALATED, "StargroupSaid"))
        self.assertIn("UZ-00067998", st.text)
        self.assertIn("Yetishmadi: ", st.text)
        self.assertIn("Bot so'radi, agent javob bermadi", st.text)
        self.assertGreater(len(self.tg.sent), n)                                # agent ham ko'radi: mas'ulga o'tdi
        self.assertEqual(clarify.timeouts(self.h()), 0)
        self.assertEqual(SupportTask.objects.filter(message=q).count(), 1)

    def test_answer_before_deadline_gives_one_task(self):
        q = self.ask(T28851, ocr=OCR28851)
        self.h().handle(group_msg(11, 1, "Johnson 15% skidka, Buxoro SR1"))
        q.refresh_from_db()
        self.assertEqual(SupportTask.objects.filter(message=q).count(), 1)
        self.assertNotEqual(q.stage, "ask")
        self.assertEqual(self.expire(q) if q.stage == "ask" else clarify.timeouts(self.h()), 0)
        self.assertEqual(SupportTask.objects.count(), 1)

    def test_every_ask_path_has_deadline_and_ext_gets_no_task(self):
        e = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, title="Klient ko'chirish", triggers=["boshqa agentga o'tkaz"],
                                 answer="Pro-target ko'rib chiqadi: kodni yozing.", ask_first="Nuqta kodi (UZ-…)", responsible=self.pt)
        q = self.ask("Klientni boshqa agentga o'tkazish kerak edi", mid=30)
        self.assertEqual((q.stage, q.entry_id, q.next_ask_at is not None), ("ask", e.pk, True))
        self.assertEqual(self.expire(q), 1)
        q.refresh_from_db()
        self.assertNotEqual((q.stage, q.status), ("ask", Message.NEW))
        self.assertFalse(SupportTask.objects.filter(message=q).exists())        # EXT — odatdagi yo'l, vazifasiz

    def test_stuck_ask_is_not_processed_retroactively(self):
        q = self.ask(T28851, ocr=OCR28851)
        Message.objects.filter(pk=q.pk).update(next_ask_at=timezone.now() - timedelta(days=2))
        self.assertEqual(clarify.timeouts(self.h()), 0)
        Message.objects.filter(pk=q.pk).update(next_ask_at=None)                # eski kodda qolgan (28851) — vazifa orqaga ochilmaydi
        self.assertEqual(clarify.timeouts(self.h()), 0)
        self.assertFalse(SupportTask.objects.exists())

    def test_report_lists_stuck_ask(self):
        q = self.ask(T28851, ocr=OCR28851)
        start, end = timezone.now() - timedelta(hours=3), timezone.now() + timedelta(minutes=1)
        self.assertEqual(control_report.taskless_inner(start, end), [])
        Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timedelta(hours=1))
        self.assertEqual([(x.pk, w) for x, w in control_report.taskless_inner(start, end)], [(q.pk, "Saidabror")])
        Message.objects.filter(pk=q.pk).update(category="client", entry=None)   # mas'ul — tashqi jamoa
        self.assertEqual(control_report.taskless_inner(start, end), [])

    def test_short_add_setting(self):
        """Standart — aksiya nomi so'raladi; yoqilsa nuqta + tovar yetadi (28851)."""
        info = promo.analyse(T28851 + " Buxoro SR1", OCR28851, True, None)
        self.assertEqual((info.intent, info.missing), ("add", ["promo"]))
        self.assertIn("johnson", info.product)
        self.assertIn("UZ-00067998", info.outlet)
        Settings.objects.update(promo_add_short=True)
        self.assertEqual(promo.analyse(T28851 + " Buxoro SR1", OCR28851, True, None).missing, [])
        self.assertEqual(promo.analyse("shampunga skidka qo'shib bering", "", False, None).missing, ["outlet", "promo", "territory"])

    def test_deadline_outside_work_hours(self):
        Settings.objects.update(work_from=8, work_to=18, work_days="0,1,2,3,4", ask_timeout=10)
        workload._HOURS["key"] = None
        tz = workload.TZ
        self.assertEqual(clarify.ask_deadline(datetime(2026, 12, 1, 10, 0, tzinfo=tz)), datetime(2026, 12, 1, 10, 10, tzinfo=tz))
        self.assertEqual(clarify.ask_deadline(datetime(2026, 12, 1, 6, 0, tzinfo=tz)).hour, 8)
        self.assertEqual(clarify.ask_deadline(datetime(2026, 12, 1, 20, 0, tzinfo=tz)).date(), datetime(2026, 12, 2).date())
        self.assertEqual(clarify.ask_deadline(datetime(2026, 12, 4, 19, 0, tzinfo=tz)).date(), datetime(2026, 12, 7).date())  # juma → dushanba


class TopicButtonTests(Base):
    def clarified(self, text="Alpengol maxfan?", mid=50):
        with mock.patch.object(clarify, "needed", return_value=True):
            q = self.ask(text, mid=mid)
        self.assertEqual(q.stage, "ask")
        return q

    def test_28848_button_asks_and_opens_no_task(self):
        q = self.clarified()
        self.h().handle(cb(1, f"clr:{q.pk}:promo"))
        q.refresh_from_db()
        self.assertEqual((q.stage, q.status), ("ask", Message.NEW))             # promo o'z so'rovini berdi
        self.assertIn("UZ-", q.answer_text)
        self.assertIsNotNone(q.next_ask_at)
        self.assertNotIn("chiqmayapti", q.text)                                 # «maxfan?» — savol, muammo emas
        self.assertFalse(SupportTask.objects.exists())
        self.assertNotIn("ko‘rsatilmagan", str(self.tg.sent))
        self.h().handle(group_msg(52, 1, "UZ-00067998 Toshkent K5"))
        q.refresh_from_db()
        self.assertEqual(SupportTask.objects.filter(message=q).count(), 1)
        self.assertIn("UZ-00067998", SupportTask.objects.get(message=q).text)

    def test_no_data_no_card_task_with_mark_after_deadline(self):
        q = self.clarified("Chiqmayapti buyam", mid=60)
        self.h().handle(cb(1, f"clr:{q.pk}:promo"))
        q.refresh_from_db()
        self.assertEqual(q.stage, "ask")
        self.assertEqual(self.expire(q), 1)
        q.refresh_from_db()
        self.assertEqual(q.status, Message.ESCALATED)
        self.assertNotIn("ko‘rsatilmagan", str(self.tg.sent))                   # bo'sh karta yo'q
        st = SupportTask.objects.get(message=q)
        self.assertEqual(st.assignee, "StargroupSaid")
        self.assertIn("Ma'lumot berilmadi", st.text)

    def test_max_fun_words(self):
        for t in ("Alpengol maxfan?", "max fun bormi?", "макс фан бормикан?", "Max Fun?"):
            self.assertTrue(promo.KIND_RX.search(engine.fold(t)), t)
        self.assertEqual(promo.kind_name("maksfan"), "Max Fun")
        self.assertEqual(systems.detect("Alpengol maxfan?")["category"], "promo")
        self.assertTrue(promo.info_question("Alpengol maxfan?"))
        self.assertFalse(promo.info_question("Maxfan chiqmayapti, nega?"))
        info = promo.analyse("Alpengol maxfan?", "", False, None)
        self.assertEqual((info.intent, info.promo, info.product), ("info", "Max Fun", "Alpen Gold"))  # AN77: brend lug'ati

    def test_known_cases_unchanged(self):
        q = promo.analyse("Ассаламу алайкум, sr1 bukhara, аптека бу скидка йокиб беринг илтимос\nJohnson bebi maslalariga skidka",
                          "UZ-00067950 ГИЖДУВОНИЙ", True, None)                 # 28788
        self.assertEqual((q.intent, q.missing), ("add", ["promo"]))
        b = promo.analyse("Шу аптекага скидка ишламаябти", "Код учетной системы: UZ-00069441", True, None)  # 28840
        self.assertEqual(b.intent, "broken")
        self.assertNotIn("aptek", b.product)                                     # «aptekaga» — tovar emas (AN25)


class ProductWordTests(TestCase):
    def test_pharmacy_is_not_product(self):
        self.assertFalse(promo.PRODUCT_RX.search(engine.fold("Шу аптекага скидка ишламаябти")))
        self.assertTrue(promo.PRODUCT_WORD_RX.search(engine.fold("шампунь акция")))
