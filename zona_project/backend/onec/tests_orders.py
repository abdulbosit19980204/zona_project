"""Zakaz holati 1C'dan (KOORDINATSIYA 1C-2). 1C so'rovi soxta (status-orders javobi shaklida); haqiqiy 1C'ga so'rov yo'q."""
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from support.models import Entry, Message
from support.tests import group_msg
from support.tests_controls import ControlsBase
from zona.crypto import encrypt

from . import orders
from .models import Connection

ROWS = [{"sub_order_id": "254966/1", "status": "assembled", "delivery_date": "2026-11-25T00:00:00", "invoice_number": "SGF-1"},
        {"sub_order_id": "254966/2", "status": "approved", "delivery_date": "2026-11-26T00:00:00", "invoice_number": ""},
        {"sub_order_id": "359649/1", "status": "rejected", "delivery_date": "", "invoice_number": ""},
        {"sub_order_id": "194654/1", "status": "completed", "delivery_date": "2026-11-20T00:00:00", "invoice_number": "SGF-9"}]


def ready_base():
    Connection.ensure()
    Connection.objects.filter(code="nonfood").update(enabled=True, login="bot", password_enc=encrypt("x"))


class OrdersTests(TestCase):
    def setUp(self):
        cache.clear()
        orders._mass.update(at=[], alerted=0.0)

    # 26.11 LOREAL ROP hodisasi — 8 ta asl xabar (matn va skrinshot OCR, prod, faqat o'qish), muallif user_id bilan
    INCIDENT_26 = [
            (28366, 381, "Добрый день\nСр 18, мне приходят уведомления от программы о смене статуса заказа, хотя эти заказы давно отправлены", ""),
            (28369, 381, "Здравствуйте, на скрине есть заказы", ""),
            (28371, 511, "Добрый день.  Ср 3. Очень много заказов вышло сейчас мы статусе отменен. Хотя давно отгружено. И так же не меняются статусы заказов многих.\nОтгруженые неделю назад, пишет что подтвержден", ""),
            (28373, 381, "Вот такая же история", ""),
            (28374, 373, "Добрый день! У меня тоже все заказы отменены стоит", ""),
            (28379, 511, "Но сейчас эти статусы не повлияют на наше выполнение?", ""),
            (28381, 375, "Здравствуйте ,у меня один за одним приходят сообщения что сьатус заказа изменен,на отменен", "11:08 & P КИТ 98)\n<— Детали заказа\nЗаказ: №194654\nTURDINIYOZOV MUXTORJON NIZOM O'G'LI,\nTURDINIYOZOV MUXTORJON NIZOM O'G'LI\nTURDINIYOZOV MUXTORJON NIZOM O'G'LI\nДата доставки: 03.08.2026\nДата создания: 31.07.2026\nСпособ оплаты: Безналичными\nОбщая сумма: 5764 020 UZS\nСумма скидки: 247 480 UZS\nТовары nw\nТональный крем L'Oreal Paris\nInfaillible Fresh Wear ToH 130 30\n= мл\n= a Артикул: A960190¢\n= Б упак = 1шт\n= Зшт\n141 300 UZS/wt\n423 900 UZS\nТональный крем L'Oreal Paris\n== Infaillible Fresh Wear тон 15 30 мл\n|] Артикул: 49601806\nос\n9 50 = =\nВизиты Каталог Задачи Корзина Профиль\nШ О <"),
            (28382, 315, "Ср 25 ман шунака увидемления келиб тинмайопти бу нимаа \n@StargroupSaid", "MANA “5 wll 260)\n< Уведомления YA\nПоиск\nе Статус заказа изменен\nИзменился статус заказа на отклонен, номер\nзаказа 254966\n26.11.2026 11:23\nСтатус заказа изменен\nИзменился статус заказа на отклонен, номер\nзаказа 254662\n26.11.2026 11:23\nСтатус заказа изменен\nИзменился статус заказа на отклонен, номер\nзаказа 245070\n26.11.2026 11:21\nСтатус заказа изменен\nИзменился статус заказа на отклонен, номер\nзаказа 203592\nrene”"),
    ]

    def test_real_incident_26_11_one_event_no_number_asked(self):
        """M5a (PM 14:15): asl 8 xabar — 3-xil odamda «first»; raqam so'ralmaydi; davom xabarlari shu hodisaga; odam sanaladi."""
        ready_base()
        orders._incident.update(users={}, notified=0.0)
        got = {}
        for pk, uid, text, ocr in self.INCIDENT_26:
            r = orders.handle(text, ocr, lang="ru", user_id=uid, live=True)
            got[pk] = (r.kind, r.incident) if r is not None else None
            self.assertFalse(r is not None and r.kind == "ask", (pk, text))  # raqam so'ralmaydi
        self.assertEqual(got[28366], ("card", "single"))
        self.assertEqual(got[28371], ("card", "single"))
        self.assertEqual(got[28374], ("card", "first"))  # uchinchi xil odam
        for pk in (28369, 28373, 28379):
            self.assertEqual(got[pk], ("card", "follow"), pk)  # davom xabari — o'sha hodisa
        self.assertEqual(got[28381], ("card", "known"))
        self.assertEqual(got[28382], ("card", "known"))  # «увидемления» + skrinshotda «Статус заказа изменен»

    def test_incident_counts_people_not_messages_and_recheck_is_read_only(self):
        ready_base()
        orders._incident.update(users={}, notified=0.0)
        t = "у меня один за одним приходят сообщения что статус заказа изменен на отменен"
        self.assertEqual([orders.handle(t, lang="ru", user_id=7, live=True).incident for _ in range(3)], ["single"] * 3)
        self.assertEqual(orders.handle(t, lang="ru", user_id=8).incident, "single")  # live=False — hisoblagich o'zgarmaydi
        self.assertEqual(list(orders._incident["users"]), [7])
        for cmd in ("Отмените все заказы по этой точке, у меня тоже", "Все заказы отменил клиент, у меня тоже"):
            self.assertFalse(orders.is_mass(cmd), cmd)  # buyruq / klient bekor qildi — hodisa emas

    FALSE_OCR = {
        "28630": [
                "Rad etildi bolduku nima sababdan",
                "09:20 4 =, ® + 9 Bul 64\n< Уведомления 57\nПоиск\n= Заявка на регистрацию ТТ\nотклонена\nТорговая точка отклонена.\n30.11.2026 09:14\nЗаявка на регистрацию ТТ одобрена\nТорговая точка «Doston Market» успешно\nактивирована.\n30.11.2026 09:01\nТорговая точка привязана\nТТ «Begzod Chuqur Bozor» привязана к\n«KAMOLJONOV BEGZODJON RAXMONBERDI\nO'G'LI».\n30.11.2026 09:01\nСтатус заказа изменен\nИзменился статус заказа на отклонен,\nномер заказа 381748\n25.11.2026 13:01\nШ О <"
        ],
        "28595": [
                "",
                "15:58 4 -** sal GD!\n< Уведомления 52\nПоиск\nЗаявка на регистрацию ТТ отклонена\nТорговая точка отклонена.\n27.11.2026 14:47\nЗаявка на регистрацию ТТ отклонена\nТорговая точка отклонена.\n7.11.2026 13:33\nСтатус заказа изменен\nИзменился статус заказа на отклонен,\nномер заказа 364350\n26.11.2026 15:1\nСтатус заказа изменен\nИзменился статус заказа на отклонен,\nномер заказа 364799\nОткрыть\nоо\n9 60 v 2\nВизиты Каталог Задачи Корзина Профиль\nа © 4"
        ],
        "26585": [
                "Добрый день. \nПроблема не добавляет тт в протаргет\nТретий раз уже отклоняет\n@StargroupSaid можете помочь почему идет отклонение в протаргете",
                "\n---\n10:54 И\n< Уведомления 52\nПоиск\n© Заявка на регистрацию ТТ\nотклонена\nТорговая точка отклонена.\nЗаявка на регистрацию ТТ\nотклонена\nТорговая точка отклонена.\nЗаявка на регистрацию ТТ\nотклонена\nТорговая точка отклонена.\nТорговая точка привязана\nТТ «QODIROV NUSRAT PO'LATOVICH»\nпривязана к «\"NODIR SANJAR BUSINESS\"\nMAS'ULIYATI CHEKLANGAN JAMIYAT»\nЗаявка на регистрацию-РТ одобрена\n---\n10:55 a\nПодключения\nПоиск Отменить\n10 15.10 16.10 17.10 18.10 19,10\nJ Чт Пт сб Вс Пн\nKADIROVA NODIRA\nBAXTIYOROVNA\nИнформация\nUZ-00067767 | Узбекистан, город\nТашкент, Шайхантахурский район,\nShayxontoxur tumani Beltepa MFY,\nTXAY yoqasi ko'chasi, 2-uy.,\nУзбекистан, город Ташкент,\nШайхантахурский район,\nShayxontoxur tumani Beltepa MFY,\nTXAY yoqasi ko'chasi, 2-uy.\nB 80 |= 2\nВизиты Каталог Задачи Корзина Профиль\n---\nТорговая точка создана в 1С: )\nKADIROVA NODIRA BAXTIYOROVNA м\n«KADIROVA NODIRA с\nBAXTIYOROVNA» (1с DMS nonfoodd) —\nсоздана в DMS. Код: UZ-00067767. —\n10:30 №\n424) — о |\nги Открыть заявку\n‘GWE\n© kas. © ©"
        ],
        "24207": [
                "Д18 ман\nЗаказ урдим ошибка довоти\nКуриб берила",
                "Заказ: №337506 | ошибка |\n\"IDEAL VKUSA\" MCHJ\nЯккасарайский, \"IDEAL VKUSA\" ^\nMAS'ULIYATI CHEKLANGAN JAMIYAT\nДата доставки 31.10.2026\nДата создания 30.10.2026\nСпособ оплаты Наличными\nОбщая сумма 1585 408,92 UZS\n9 о ia) EX\nВизиты Каталог Задачи Корзина Профиль\n---\n= Protarget PRO Protarget PRO 10:59 A\nЗаказ не оформлен\nЗаказ №337506 не оформлен: на\nскладе «MDLZ Ханабад» недостаточно\nостатка для 1 товарной позиции:\n2000001441. Откройте заказ, чтобы\nпосмотреть список.\n= Protarget PRO Protarget PRO 10:59 ^\nСтатус заказа изменен\nИзменился статус заказа на не\nобработан, номер заказа 337492\n$ Настройки уведомлений Очистить"
        ],
        "26908": [
                "У меня тоже также",
                "PRBC\n< Назад Ai ©\n€ с I аро ® Отклонена 1С\n\"XALQ RETAIL\"\nMAS'ULIYATI\nCHEKLANGAN JAMIYAT\nXORIJIY KORXONA\n1C DMS отклонила заявку. Исправьте и отправьте\nснова.\nDMS refused: sales_rep.subdivision_guid: REF_MISMATCH\nПодразделение не относится к сотруднику\nREF_MISMATCH - sales_rep.subdivision_guid — Подразделение не\nотносится к сотруднику\nо 08.10.2026, 13:38\no 1\n@ Редактировать Отменить заявку\nТорговая точка\nФак ческ здре Узбекистан, Ташкент, Мирзо-\nУлугбекский район\nKr Ad ja аст ГОРОД ТАШКЕНТ (26)\nK G т МИРЗО УЛУГБЕКСКИЙ РАЙОН\n(2602)\nл Карасу 6\nJon pc 198\nссифик о Полное совпадение\nМесто о A 41.319354, 69.356347\nF эн / территория Мирзо-Улугбекский район\nип точки С-Гипермаркет\nт 001\nчал продаж Ногеса\nD осещени UT\n1 499899150895:"
        ]
    }

    def test_pm_16_45_false_incidents_follow_and_commands(self):
        """M5a (PM 16:45): «Уведомления» ekrani (moderatsiya rad etilgan) — hodisa emas; davom xabari faqat status haqida;
        buyruq / klientning o'z bekor qilishi — hodisa emas."""
        for pk, (text, ocr) in self.FALSE_OCR.items():
            self.assertFalse(orders.is_mass(text, ocr), pk)
        self.assertTrue(orders.is_mass("Ср 25 ман шунака увидемления келиб тинмайопти", self.INCIDENT_26[-1][3]))
        for t in ("Заказ не отправляется, ошибка 500", "Безнал тоже не выходит", "Почему на заказ скидка не применяется"):
            self.assertFalse(orders.is_follow(t), t)
        for t in ("Вот такая же история", "Здравствуйте, на скрине есть заказы", "у меня тоже статусы поменялись"):
            self.assertTrue(orders.is_follow(t), t)
        for cmd in ("Bekor qilish kerak hamma zakaz", "hamma zakazlarni bekor qilib qo'ying",
                    "Клиент отказался, отменил все заказы", "Все заказы клиента отменены по его просьбе"):
            self.assertFalse(orders.is_mass(cmd), cmd)
        ready_base()
        orders._incident.update(users={}, notified=0.0)
        t = "у меня один за одним приходят сообщения что статус заказа изменен на отменен"
        orders.handle(t, lang="ru", user_id=9, live=True)  # «single» — hodisa hali yo'q
        r = orders.handle("Заказ не отправляется, ошибка 500", lang="ru", user_id=9, live=True)
        self.assertFalse(r is not None and r.incident == "follow")  # xato — oddiy yo'l, yutilmaydi
        self.assertIsNone(orders.handle("Rad etildi bolduku nima sababdan", self.FALSE_OCR["28630"][1], user_id=10, live=True))
        r = orders.handle(t, lang="ru", user_id=11, live=True, standard=True)
        self.assertFalse(r is not None and r.kind == "card" and r.incident)  # standart topilgan — hodisa kartasi qo'yilmaydi

    def test_numbers_and_detect(self):
        self.assertEqual(orders.numbers("статус изменен на отклонен, №254966"), ["254966"])
        self.assertEqual(orders.numbers("подзаказы 359649/1 отклонены"), ["359649/1"])
        self.assertEqual(orders.numbers("tel 998901234567, STIR 302563046"), [])
        self.assertTrue(orders.is_question("Заказ №194654 отменен, хотя отгружено"))
        self.assertTrue(orders.is_question("359649/1 отклонен"))
        self.assertFalse(orders.is_question("aksiya chiqmayapti"))

    def test_nothing_without_ready_connection(self):
        self.assertIsNone(orders.handle("zakaz №254966 qayerda"))  # 1C ulanmagan — oddiy oqim

    def test_status_texts_and_query_once(self):
        ready_base()
        with mock.patch("onec.orders.Client") as C:
            C.return_value.query.return_value = ROWS
            r = orders.handle("Заказ №254966 где?", "", "ru")
            orders.handle("zakaz №254966 qayerda", "", "uz")
        self.assertEqual(C.return_value.query.call_count, 1)  # 30 daqiqa kesh
        args = C.return_value.query.call_args
        self.assertEqual(args.args[0], "status-orders")
        self.assertIn("Заказ №254966/1 собран и передан в доставку (25.11.2026)", r.text)
        self.assertIn("Заказ №254966/2 принят в 1С, ещё не отгружен", r.text)
        self.assertIn("Проверено в 1С сейчас", r.text)
        self.assertFalse(r.escalate)

    def test_rejected_and_app_cancel_but_ok_escalate(self):
        ready_base()
        with mock.patch("onec.orders.Client") as C:
            C.return_value.query.return_value = ROWS
            r = orders.handle("1С не приняла заказ: подзаказы 359649/1 отклонены", "", "ru")
            self.assertTrue(r.escalate)
            self.assertIn("Повторить отправку", r.text)
            r = orders.handle("zakaz №194654 otmenen bo'lib qoldi", "", "uz")
        self.assertTrue(r.app_cancel_ok and r.escalate)
        self.assertIn("ProTarget tomonidan", r.text)

    def test_ask_and_not_found(self):
        ready_base()
        r = orders.handle("zakaz statusi otmenen bo'lib qoldi")
        self.assertEqual(r.kind, "ask")
        self.assertIsNone(orders.handle("zakaz statusi otmenen", asked=True))
        with mock.patch("onec.orders.Client") as C:
            C.return_value.query.return_value = ROWS
            r = orders.handle("zakaz №111111 qayerda")
        self.assertIn("topilmadi", r.text)

    def test_warm_fills_cache_in_background(self):
        ready_base()
        with mock.patch("onec.orders.Client") as C:
            C.return_value.query.return_value = ROWS
            self.assertEqual(orders.warm(), 1)
            self.assertTrue(C.call_args.kwargs["background"])  # fon: 180 s
            orders.handle("zakaz №254966 qayerda")
        self.assertEqual(C.return_value.query.call_count, 1)  # savol keshdan — 1C qayta so'ralmadi

    def test_mass_event_once_per_hour(self):
        self.assertEqual([orders.mass_event() for _ in range(5)], [False, False, True, False, False])


class FlowTests(ControlsBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        ready_base()

    def test_bot_answers_order_status(self):
        with mock.patch("onec.orders.Client") as C:
            C.return_value.query.return_value = ROWS
            self.handler().handle(group_msg(1, 10, "Zakaz №254966 qayerda, yetkazildimi?"))
        out = self.tg.sent[-1]["text"]
        self.assertIn("254966/1 yig&#x27;ilgan", out.replace("'", "&#x27;"))
        self.assertEqual(Message.objects.get(message_id=1).stage, "onec")

    def test_specific_standard_not_replaced_by_number_question(self):
        Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Заказ не оформлен: недостаточно остатка",
                             answer="Qoldiq yetmaydi — miqdorni kamaytiring.", questions=["zakaz o'tmayapti ostatka yetmaydi"])
        self.handler().handle(group_msg(1, 10, "zakaz o'tmayapti ostatka yetmaydi"))
        self.assertIn("Qoldiq yetmaydi", self.tg.sent[-1]["text"])
        self.assertNotEqual(Message.objects.get(message_id=1).stage, "ask")
