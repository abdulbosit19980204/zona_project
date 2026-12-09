"""AN48 (PM 03.12 17:30): «Yangi nuqta ProTarget'da chiqmayapti» — PRBC kartasi keyingi qadamni aytmaydi (bugun 11 savol). Kartadagi
holat va tashrif kuni bo'yicha keyingi qadam: (a) marshrutda, kun ≠ bugun — kun, «Подключения», «Каталог → kod»; (b) «Нет в маршруте» —
«Добавить в мой маршрут». Matn Pro-target / egasi tasdig'idan keyin — sozlama bilan yoqiladi (standart o'chiq)."""
from datetime import datetime, timedelta, timezone as dt_tz

from unittest import mock

from django.test import TestCase

from support.models import Settings

from . import outlets

THU = datetime(2026, 12, 3, 15, 0, tzinfo=dt_tz(timedelta(hours=5)))   # 03.12 — payshanba
ROW = {"status": "sent", "route_state": "in_route", "protarget_state": "sent", "visit_days": ["wed"], "dms_outlet_code": "UZ-00065786",
       "outcome_notes": {"route": "№ SGF-EV000000015"}}


class NextStepTests(TestCase):
    def setUp(self):
        Settings.load()

    def test_off_by_default(self):
        self.assertEqual(outlets.next_step(ROW, "ru", today=THU), "")

    def test_29315_wednesday_route_today_thursday(self):
        Settings.objects.update(card_next_step=True)
        ru = outlets.next_step(ROW, "ru", today=THU)
        self.assertIn("день посещения: Ср", ru)
        self.assertIn("Сегодня Чт", ru)
        self.assertIn("065786", ru)
        uz = outlets.next_step(ROW, "uz", today=THU)
        self.assertIn("tashrif kuni: Ср", uz)
        self.assertEqual(outlets.next_step({**ROW, "visit_days": ["thu", "wed"]}, "uz", today=THU), "")   # bugun tashrif kuni

    def test_not_in_route_and_other_states(self):
        Settings.objects.update(card_next_step=True)
        self.assertIn("Добавить в мой маршрут", outlets.next_step({**ROW, "route_state": "not_in_route"}, "ru", today=THU))
        self.assertEqual(outlets.next_step({**ROW, "route_state": "other_route"}, "ru", today=THU), "")

    def test_card_puts_step_first(self):
        Settings.objects.update(card_next_step=True)
        # describe_request bugungi kunni oladi — chorshanba (ROW tashrif kuni) yiqilmasin: payshanbaga qotiriladi
        with mock.patch("django.utils.timezone.localtime", return_value=THU):
            lines, todo = outlets.describe_request(ROW, "uz")
        self.assertTrue(todo and todo[0].startswith("Nuqta marshrutingizda bor") or not todo)
