"""Agentning o'z arizalari (KOORDINATSIYA 3d P4): kodsiz «ariza moderatsiyada qachon o'tadi» — savol beruvchining PRBC
arizalari holati. PRBC so'rovi soxta."""
from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from support.models import Message, TgUser
from support.tests import group_msg
from support.tests_controls import ControlsBase

from . import mine
from .client import PrbcError

ROW = {"id": 7, "status": "pending_review", "outlet_name": "Bobirmirzo market", "inn": "301234567",
       "connection_code": "food", "updated_at": "2026-11-28T09:10:00+05:00"}


class FakeClient:
    def __init__(self, rows=(), fail=False):
        self.rows, self.fail, self.calls = list(rows), fail, []

    def get(self, path, params=None):
        self.calls.append((path, params))
        if self.fail:
            raise PrbcError("timeout", 504)
        return {"results": self.rows}


class MineTests(TestCase):
    def setUp(self):
        mine._cache.clear()
        self.user = TgUser.objects.create(tg_id=5, name="Agent", username="agent5")

    def test_detect(self):
        self.assertTrue(mine.is_question("tochka moderatsiyada qachon o'tadi?"))
        self.assertTrue(mine.is_question("", "Ожидает проверки"))
        self.assertFalse(mine.is_question("ariza UZ-00049130 holati"))          # kod bor — prbc.outlets kartasi
        self.assertFalse(mine.is_question("PRBC hisobim tasdiq kutilmoqda"))    # akkaunt tasdig'i — boshqa holat
        self.assertFalse(mine.is_question("aksiya chiqmayapti"))

    def test_card_for_askers_requests(self):
        c = FakeClient([ROW])
        with mock.patch("prbc.control._prbc_of_tg", return_value=42):
            text = mine.handle("tochkam moderatsiyada qachon o'tadi", "", self.user, "uz", client=c)
        self.assertIn("Sizning so'nggi arizalaringiz", text)
        self.assertIn("Bobirmirzo market", text)
        self.assertIn("Tekshiruv kutilmoqda", text)
        self.assertIn("moderator", text)  # nima qilish kerak: kutib turing
        self.assertEqual(c.calls[0][1]["created_by"], 42)
        with mock.patch("prbc.control._prbc_of_tg", return_value=42):
            ru = mine.handle("когда пройдёт модерация", "", self.user, "ru", client=FakeClient([ROW]))
        self.assertIn("Ваши последние заявки", ru)

    def test_nothing_when_unmapped_empty_or_down(self):
        with mock.patch("prbc.control._prbc_of_tg", return_value=None):
            self.assertEqual(mine.handle("ariza qachon o'tadi", "", self.user, client=FakeClient([ROW])), "")
        with mock.patch("prbc.control._prbc_of_tg", return_value=42):
            self.assertEqual(mine.handle("ariza qachon o'tadi", "", self.user, client=FakeClient([])), "")
        mine._cache.clear()
        with mock.patch("prbc.control._prbc_of_tg", return_value=43):
            self.assertEqual(mine.handle("ariza qachon o'tadi", "", self.user, client=FakeClient(fail=True)), "")


class FlowTests(ControlsBase):
    def test_bot_answers_with_own_requests(self):
        mine._cache.clear()
        with mock.patch("prbc.control._prbc_of_tg", return_value=42), \
                mock.patch("prbc.mine.connection", return_value=mock.Mock()), \
                mock.patch("prbc.client.Client", return_value=FakeClient([ROW])):
            self.handler().handle(group_msg(1, 10, "tochkam moderatsiyada, qachon o'tadi?"))
        out = self.tg.sent[-1]["text"]
        self.assertIn("Sizning so&#x27;nggi arizalaringiz", out.replace("'", "&#x27;"))
        self.assertIn("Bobirmirzo market", out)
        self.assertEqual(Message.objects.get(message_id=1).stage, "prbc")


def row(i, name, **kw):
    return {"id": i, "status": "sent", "outlet_name": name, "dms_outlet_code": f"UZ-000694{i:02d}", "connection_code": "nonfood",
            "protarget_state": "incomplete", "route_state": "in_route", "updated_at": "2026-12-01T08:12:00+05:00",
            "outcome_notes": {"protarget": "Строк ТЧ «Протаргет» без кода типа ProTarget: 3"}, **kw}


PT_UZ = "Yangi savdo nuqtasi\nSavdo nuqtasi Bekzod Mini Market\nmoderatsiyaga yuborildi!\nModeratsiyadan o'tgandan keyin ushbu nuqta uchun\nbuyurtma bera olasiz."
PT_RU = "Новая торговая точка\nТорговая точка {}\nотправлена на модерацию!\nПосле прохождения модерации вы сможете\nделать заказы для точки."


class ProTargetScreenTests(TestCase):
    """AN18 (PM 01.12): ProTarget moderatsiya skrinshotiga agentning begona nuqtalari kartasi chiqmaydi — faqat o'sha nuqta."""

    def setUp(self):
        mine._cache.clear()
        self.user = TgUser.objects.create(tg_id=6, name="Agent", username="agent6")

    def ask(self, text, ocr, rows, lang="uz"):
        mine._cache.clear()
        with mock.patch("prbc.control._prbc_of_tg", return_value=42):
            return mine.handle(text, ocr, self.user, lang, client=FakeClient(rows))

    def test_five_prod_cards(self):
        mine_rows = [row(22, '"XIVA TUMAN INNOVATSION TOMORQA XIZMATI" MAS\'ULIYATI CHEKLANGAN JAMIYAT'),
                     row(20, '"XORAZM MINTAQALARARO TAVAR YARMARKASI" MAS\'ULIYATI CHEKLANGAN JAMIYAT'), row(19, "MATYOQUBOV")]
        self.assertEqual(self.ask("Oʻtkazib bering", PT_UZ, mine_rows), "")      # 28746
        self.assertEqual(self.ask("Endi oʻtkazing", PT_UZ, mine_rows), "")       # 28748
        self.assertEqual(self.ask("", PT_RU.format("ZAKIROV АТХАМ\nAXATOVICH"), [row(63, "Temirov Ramziddin")]), "")  # 28726
        navoi = [row(21, "FARMONOV DIYORBEK CHINPO‘LAT O‘G‘LI"), row(11, '"NAVOIY NOZANIN OMAD" OILAVIY KORXONA')]
        self.assertEqual(self.ask("E-Navoi SR1  Одобрите пожалуйста", PT_RU.format('"E\'ZOZA MUHAMMADJON"\nOILAVIY KORXONA'), navoi, "ru"), "")  # 28781
        rows = [row(i, f"BOSHQA NUQTA {i}") for i in range(1, 6)] + [row(6, "KOMILOVA ZUMRAD ISOYEVNA")]
        got = self.ask("", PT_RU.format("Komilova Zumrad"), rows)                # 28672 — 6-o'rindagi ariza ham topiladi
        self.assertIn("KOMILOVA ZUMRAD ISOYEVNA", got)
        self.assertNotIn("BOSHQA NUQTA", got)
        self.assertIn("Skrinshotdagi nuqta bo'yicha", got)

    def test_cyrillic_latin_and_generic_words(self):
        self.assertTrue(mine.same_name("Бизда Гроуп", "BIZDA GROUP"))
        self.assertTrue(mine.same_name('"MUBIN" MCHJ', "Mubin"))
        self.assertFalse(mine.same_name("Mini Market", "Bekzod Mini Market"))  # faqat umumiy so'zlar
        self.assertTrue(mine.same_name("FARMONOV DIYORBEK CHINPO'ʻLAT ОС", "FARMONOV DIYORBEK CHINPO‘LAT O‘G‘LI"))  # 28787: OCR xatosi
        self.assertFalse(mine.same_name("ALIYEV AZIZ KARIMOVICH", "ALIYEV AZIZ OLIMOVICH"))  # otasining ismi boshqa — boshqa odam
        for x, y in (("FARMONOV SARDOR CHINPO'LAT O'G'LI", "FARMONOV DIYORBEK CHINPO'LAT O'G'LI"),      # aka-uka (PM 12:40)
                     ("TOSHMATOV SARDOR ANVAR O'G'LI", "TOSHMATOV SARDOR ALISHER O'G'LI"),
                     ("JABBOROVA MALIKA HUSNIDDIN QIZI", "JABBOROVA MADINA HUSNIDDIN QIZI"),
                     ("ЖАББОРОВА МАЛИКА ХУСНИДДИН ҚИЗИ", "JABBOROVA MADINA HUSNIDDIN QIZI")):
            self.assertFalse(mine.same_name(x, y), (x, y))
        self.assertTrue(mine.same_name("Komilova Zumrad", "KOMILOVA ZUMRAD ISOYEVNA"))
        self.assertFalse(mine.same_name("A OILAVIY KORXONA", "B OILAVIY KORXONA"))

    def test_question_rules(self):
        self.assertTrue(mine.is_question("ariza qachon o'tadi?"))
        self.assertTrue(mine.is_question("", "Заявка № 3862 Ожидает проверки"))
        self.assertFalse(mine.is_question("", "Одобрить заявки Настройки"))     # OCR'dagi oddiy so'z — savol emas
        self.assertIn("Sizning so'nggi arizalaringiz", self.ask("ariza qachon o'tadi?", "", [row(1, "Bobir market")]))

    def test_agent_gets_short_1c_note_task_gets_full(self):
        got = self.ask("", PT_RU.format("Komilova Zumrad"), [row(6, "KOMILOVA ZUMRAD ISOYEVNA")])
        self.assertNotIn("ТЧ", got)
        self.assertIn("nuqta turi 1C'da to'liq belgilanmagan (1C tomoni)", got)
        from . import outlets
        outlets._cache.clear()
        full = outlets.staff_notes(got, client=FakeClient([row(6, "KOMILOVA ZUMRAD ISOYEVNA", inn="309035202")]))
        self.assertEqual(full, ["UZ-00069406: Строк ТЧ «Протаргет» без кода типа ProTarget: 3"])
        self.assertEqual(outlets.staff_notes("Oddiy javob UZ-00069406"), [])


class RepeatCardTests(FlowTests):
    """M8 (AN18): shu odamga aynan shu karta 24 soatda qayta — qisqa holat; 3-marta — mas'ulga; holat o'zgarsa — to'liq karta."""

    def test_bot_answers_with_own_requests(self):
        pass

    def setUp(self):
        super().setUp()
        # PM 04.12 00:35: «shu kun» qoidasi (AN37) — yarim tundan keyin (00:00–01:40) 100 daqiqa oldingi savol kechagi kunga o'tib
        # ketardi; vaqt shu kunning o'rtasiga qotiriladi (Toshkent 12:00)
        local = timezone.localtime()
        noon = local.replace(hour=12, minute=0, second=0, microsecond=0)
        p = mock.patch("django.utils.timezone.now", return_value=noon)
        p.start()
        self.addCleanup(p.stop)

    def ask(self, n, rows):
        mine._cache.clear()
        with mock.patch("prbc.control._prbc_of_tg", return_value=42), \
                mock.patch("prbc.mine.connection", return_value=mock.Mock()), \
                mock.patch("prbc.client.Client", return_value=FakeClient(rows)):
            self.handler().handle(group_msg(n, 10, f"arizam moderatsiyada qachon o'tadi {n}?"))
        m = Message.objects.get(message_id=n)
        ago = timedelta(minutes=25 * (5 - n))  # 100, 75, 50, 25 daqiqa oldin — shu kun, ≤ 3 soat (AN37)
        Message.objects.filter(pk=m.pk).update(created_at=timezone.now() - ago, answered_at=timezone.now() - ago)
        return m

    def test_same_card_is_short_changed_card_is_full(self):
        from support.models import Settings
        Settings.objects.update(thread_window=0)
        a = self.ask(1, [ROW])
        self.assertIn("Sizning so'nggi arizalaringiz", a.answer_text)
        b = self.ask(2, [ROW])
        # AN37 (PM 02.12 17:30, 28870): aynan shu karta 10 daqiqadan keyin yana so'raldi — hal bo'lmagan, mas'ulga («o'sha holat» emas);
        # 10 daqiqadan tez qayta yuborish — qisqa holat (support.tests_an37)
        self.assertEqual(b.status, Message.ESCALATED)
        c = self.ask(3, [{**ROW, "status": "approved"}])
        self.assertIn("Sizning so'nggi arizalaringiz", c.answer_text)  # holat o'zgardi — to'liq karta
        d = self.ask(4, [ROW])
        self.assertEqual(d.status, Message.ESCALATED)  # 3-marta aynan shu holat — mas'ulga
