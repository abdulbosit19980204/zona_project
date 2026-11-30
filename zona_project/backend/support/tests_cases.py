"""AN6: «Mustaqil holat» va bot ulushi soxta o'smasin — bir odam, bir guruh, ≤30 daqiqa, client / visit / route oilasi,
boshqa identifikator yo'q — bitta holat; xodimning mazmunli javobi bo'lgan holat bot hal qilgani emas; «savol emas» sanalmaydi.
Ertalabki hisobot, /support holat paneli va bosh sahifa — bitta funksiya (support.cases)."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from zona.crypto import encrypt

from . import cases, control_report
from .models import Bot, Group, Message, Settings, TgUser


class CasesTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()  # holatlar soni keshda (AN14) — boshqa testning qiymati qolmasin
        Settings.load()
        self.bot = Bot.objects.create(name="S", token_enc=encrypt("1:x"))
        self.g = Group.objects.create(bot=self.bot, chat_id=-100500, title="E-Navoi")
        self.agent = TgUser.objects.create(tg_id=501, name="E-Navoi SR1")
        self.other = TgUser.objects.create(tg_id=502, name="Samarqand K1")
        self.staff_user = TgUser.objects.create(tg_id=503, name="Guzel")
        self.t0 = timezone.now() - timedelta(hours=4)
        self.n = 0

    def q(self, minutes, text, user=None, stage="ai", status=Message.ANSWERED, category="", **kw):
        self.n += 1
        m = Message.objects.create(bot=self.bot, group=self.g, chat_id=self.g.chat_id, message_id=1000 + self.n * 10,
                                   user=user or self.agent, kind=Message.QUESTION, text=text, stage=stage, status=status,
                                   category=category, **kw)
        Message.objects.filter(pk=m.pk).update(created_at=self.t0 + timedelta(minutes=minutes))
        m.refresh_from_db()
        return m

    def staff(self, q, text):
        self.n += 1
        return Message.objects.create(bot=self.bot, group=self.g, chat_id=self.g.chat_id, message_id=1000 + self.n * 10,
                                      user=self.staff_user, kind=Message.STAFF, question=q, text=text)

    def qs(self):
        return control_report.questions(self.t0 - timedelta(hours=1), timezone.now())

    def test_one_outlet_problem_in_four_messages_is_one_case_staff_solved(self):
        # 30.11: 28625, 28628, 28630, 28632 — bir agent, bir nuqta muammosi (klient / vizit), 30 daqiqa ichida
        a = self.q(0, "Klient podklyucheniyada chiqmayapti", category="client")
        self.q(6, "Vizitda ham ko'rinmayapti", category="visit")
        self.q(12, "Marshrutda bormi tekshirib bering", category="route")
        self.q(20, "Vizitga otmayaptu", category="visit")
        self.staff(a, "Переподключите точку, старый код отвяжите")
        self.assertEqual(cases.count(self.qs()), (1, 0))  # 4 savol — 1 holat; xodim tushuntirgan — bot emas
        self.assertEqual(control_report.independent(self.qs()), (1, 0))

    def test_other_identifier_or_other_person_or_gap_is_separate(self):
        self.q(0, "UZ-00011111 klient chiqmayapti", category="client")
        self.q(5, "UZ-00022222 klient ham chiqmayapti", category="client")  # boshqa klient — alohida
        self.q(8, "Klient chiqmayapti", user=self.other, category="client")  # boshqa odam
        self.q(80, "Vizit ochilmayapti", category="visit")  # 30 daqiqadan keyin
        self.q(160, "Aksiya chiqmayapti", category="promo")  # boshqa oila
        total, bot = cases.count(self.qs())
        self.assertEqual(total, 5)
        self.assertEqual(bot, 5)  # bot javob bergan, uzatilmagan, xodim yozmagan

    def test_thanks_not_counted_and_escalated_not_bot(self):
        self.q(0, "Aksiya chiqmayapti", category="promo", status=Message.ESCALATED, stage="staff")
        self.q(3, "Rahmat", category="")  # savol emas
        self.q(40, "Zakaz o'tmayapti", category="order")
        self.assertEqual(cases.count(self.qs()), (2, 1))

    def test_30_11_morning_shape(self):
        """30.11 ertalab (prod): Guzel'ning izohi eski «clarify» turida; xodim javobiga reply; javobdan keyin yana muammo."""
        a = self.q(0, "Tochka qoshdim podklyucheniyada sariq bolib qoldi", category="client")
        self.q(10, "Vizitga otmayaptu", category="visit")
        self.n += 1
        Message.objects.create(bot=self.bot, group=self.g, chat_id=self.g.chat_id, message_id=1000 + self.n * 10,
                               user=self.staff_user, kind=Message.CLARIFY, question=a,
                               text="переподключите, нельзя внутри магазина фотографировать")
        b = self.q(40, "Здравствуйте. В пятницу переподключила Muxayyo, заказ не проходит", user=self.other, category="client",
                   stage="staff")
        eldar = self.staff(b, "Добрый день! Исправил, пробейте пожалуйста заказ заново")
        self.q(55, "Уже заказ пробит накладные вышли. В следующий раз проверю.", user=self.other, category="order",
               reply_to_id=eldar.message_id)
        c = self.q(100, "Что нужно для подтверждения", category="")
        d = self.q(140, "E-NAVOI SR1 добавила клиента,но не выходит в визиты", user=self.other, category="client")
        Message.objects.filter(pk__in=[c.pk, d.pk]).update(answered_at=self.t0 + timedelta(minutes=145))
        self.n += 1
        Message.objects.create(bot=self.bot, group=self.g, chat_id=self.g.chat_id, message_id=1000 + self.n * 10,
                               user=self.other, kind=Message.INFO, question=d,
                               text="мои клиенты исчезли, добавляю заново они не появились")
        Message.objects.filter(kind=Message.INFO).update(created_at=self.t0 + timedelta(minutes=150))
        # 4 holat (PM qo'lda ham 4); bot javobidan keyin agent yana muammo yozgan holat — bot hal qilmagan
        self.assertEqual(cases.count(self.qs()), (4, 1))

    def test_panel_and_home_use_same_numbers(self):
        from django.contrib.auth.models import User
        from rest_framework.test import APIClient
        self.q(0, "Klient chiqmayapti", category="client")
        self.q(10, "Vizit ham yo'q", category="visit")
        self.q(100, "Aksiya chiqmayapti", category="promo", status=Message.ESCALATED, stage="staff")
        api = APIClient()
        api.force_authenticate(User.objects.create_superuser("adm", "a@x.uz", "x"))
        panel = api.get("/api/support/stats/", {"days": 7}).json()["panel"]["cases"]
        self.assertEqual(panel, {"total": 2, "bot": 1})
        from . import home
        start = timezone.now() - timedelta(days=7)
        b = home.questions_block(start, timezone.now() + timedelta(minutes=1))
        self.assertEqual((b["cases_total"], b["cases_bot"]), (2, 1))

    def test_an11_rules(self):
        """AN11: vazifa ochilgan / 👎 holat — bot emas; bir odamning 30 daqiqadagi bir toifali savoli odamga ketsa — oldingisi
        ham bot emas (bitta holat); bir mijoz + bir toifa 24 soatda — bitta holat; ikki xil odam — bitta holat emas."""
        from .models import SupportTask
        self.t0 = timezone.now() - timedelta(hours=20)
        t1 = self.q(0, "Login kira olmayapman", category="login")
        SupportTask.objects.create(message=t1, assignee="x", title="t")
        self.q(100, "Skidka chiqmayapti", category="promo", review="wrong")
        self.q(200, "Profilni yakunlab bo'lmayapti", category="prbc_outlet")
        self.q(215, "Hali ham bo'lmayapti profil", category="prbc_outlet", status=Message.ESCALATED, stage="staff")
        for i, m in enumerate((300, 340, 700, 1000)):
            self.q(m, f"UZ-00026479 skidka ishlamayapti {i}", category="promo")
        total, bot = cases.count(self.qs())
        self.assertEqual(total, 4)  # login, promo(wrong), prbc_outlet juftligi, UZ-00026479 aksiyasi (4 xabar — bitta)
        self.assertEqual(bot, 1)  # faqat UZ-00026479 holati (vazifa, 👎, odamga ketgan — bot emas)

    def test_same_standard_repeats_one_case(self):
        """AN11: 28628 → 28652 → 28675 — bir odamga bir xil standart (moderatsiya) 24 soatda — bitta holat."""
        from .models import Entry
        self.t0 = timezone.now() - timedelta(hours=10)
        e = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, title="Moderatsiya", answer="Kuting")
        for m in (0, 90, 200):
            self.q(m, "Yana shuqa bolyapti", stage="image", entry=e, category="client")
        self.assertEqual(cases.count(self.qs()), (1, 1))

    def test_other_outlet_is_separate_and_handed_next_not_bot(self):
        """AN11 (PM 21:40): bir standart, turli nuqta — alohida holat; 28727 → 28731 (30 daqiqada odamga ketgan) — bot emas."""
        from .models import Entry
        self.t0 = timezone.now() - timedelta(hours=10)
        e = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, title="Moderatsiya", answer="Kuting",
                                 extract=[r"Торговая точка\s+(?P<nom>.{3,60}?)\s+отправлена"])
        ocr = "Новая торговая точка Торговая точка {} отправлена на модерацию!"
        self.q(0, "", stage="image", entry=e, category="client", ocr_text=ocr.format("SULAYMONOV AZAMATALI"))
        self.q(10, "", stage="image", entry=e, category="client", ocr_text=ocr.format("ABROROV SIROJ"))
        self.assertEqual(cases.count(self.qs()), (2, 2))
        self.q(100, "", stage="image", entry=e, category="client", ocr_text=ocr.format("ABROROV SIROJ"))  # xuddi shu nuqta
        self.assertEqual(cases.count(self.qs())[0], 2)
        self.q(200, "Yana shuqa bolyapti", stage="image", entry=e, category="client", ocr_text=ocr.format("Mubin Market"))
        self.assertEqual(cases.count(self.qs())[0], 2)  # shikoyat — o'sha muammo
        self.q(300, "Введённые данные некорректны", user=self.other, stage="ai")
        self.q(328, "barbir ham bolmadi", user=self.other, stage="ask", status=Message.ESCALATED, category="visit")
        total, bot = cases.count(self.qs())
        self.assertEqual((total, bot), (4, 2))  # 300-daqiqadagi AI javobi bot hisobiga kirmaydi

    def test_gap_is_absolute_and_names_script_insensitive(self):
        """PM 01.12: a = [0, 300], b = [150 daq] — birlashmaydi (avval oraliq manfiy chiqib birlashardi); «Бизда Гроуп
        Махсудоти» / «BIZDA GROUP» — bitta nuqta."""
        from .tasks import norm_name, same_outlet
        self.t0 = timezone.now() - timedelta(hours=10)
        a0, a1 = self.q(0, "Klient chiqmayapti", category="client"), self.q(300, "Klient chiqmayapti yana", category="client")
        b = self.q(150, "Vizit boshlanmayapti", category="visit")
        self.assertFalse(cases._mergeable([a0, a1], [b]))
        near = self.q(280, "Vizit boshlanmayapti", category="visit")
        self.assertTrue(cases._mergeable([a0, a1], [near]))  # 20 daqiqa — eng yaqin savolgacha
        sig = ["nom:" + norm_name(x) for x in ("Бизда Гроуп Махсудоти", "BIZDA GROUP", "SULAYMONOV AZAMATALI")]
        self.assertTrue(same_outlet(sig[0], sig[1]))
        self.assertFalse(same_outlet(sig[0], sig[2]))
        self.assertFalse(same_outlet("", ""))
