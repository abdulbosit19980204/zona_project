"""«Account is disabled» (prbc.disabled): tanish, akkauntni topish, sabab/sana, 1C bog'lanishi, so'rash — soxta PRBC bilan.
Javob shakli prbc.uz'dagi haqiqiy /auth/admin/users/{id}/ (blocks) va /hr/persons/ dan (28.11, faqat GET)."""
from django.test import TestCase

from zona.crypto import encrypt

from . import disabled
from .models import AccessLog, Connection

TG = 1209619850


class FakePrbc:
    def __init__(self):
        self.timeout = 30
        self.writes = []
        self.users = [
            {"id": 45, "username": f"tg_{TG}", "full_name": "To'ychiyev Abdulbosit", "telegram_id": TG,
             "telegram_username": "abdulbosit_tatu", "status": "disabled", "is_active": False, "phone": None,
             "employee_id": 1054, "employee_active": True, "date_joined": "2026-08-03T05:17:37Z",
             "primary_node_path": "HD / IT departament / VAZIFALAR",
             "blocks": [{"reason": "manual", "in_force": True, "effective_at": "2026-11-05T00:39:29Z", "hold": ""}]},
            {"id": 495, "username": "uzdev", "full_name": "TO'YCHIYEV ABDULBOSIT ORIBJON O'G'LI", "telegram_id": 77,
             "telegram_username": "uzdev7", "status": "active", "is_active": True, "phone": "+998900066639"},
            {"id": 60, "username": "tg_60", "full_name": "BOSHQA ODAM", "telegram_id": 60, "status": "active",
             "is_active": True, "phone": "+998911112233"},
        ]
        self.persons = [{"id": 803, "full_name": "TO'YCHIYEV ABDULBOSIT ORIBJON O'G'LI",
                         "employee": {"id": 486, "user": 495, "position": "Инженер DevOps"},
                         "employments": [{"status": "hired", "dismissal_date": ""}]}]

    def get(self, path, params=None):
        if path == "/auth/admin/users/":
            return list(self.users)
        if path.startswith("/auth/admin/users/"):
            uid = int(path.strip("/").split("/")[-1])
            return dict(next(u for u in self.users if u["id"] == uid))
        if path == "/hr/persons/":
            return {"count": len(self.persons), "next": None, "results": list(self.persons)}
        raise AssertionError(path)


class DisabledTests(TestCase):
    def setUp(self):
        Connection.objects.update_or_create(pk=1, defaults={"enabled": True, "phone": "998900000000",
                                                            "password_enc": encrypt("x"), "auto_actions": {}})
        self.p = FakePrbc()

    def run_h(self, text="", ocr="PRBC Sign-in failed Account is disabled. Try again @prbc_bot", tg=TG, q=5):
        return disabled.handle(text, ocr, tg_id=tg, question=q, client=self.p, conn=Connection.get())

    def test_detects_prbc_screen_not_protarget(self):
        self.assertTrue(disabled.is_disabled_question("", "Sign-in failed Account is disabled."))
        self.assertTrue(disabled.is_disabled_question("prbc botda akkaunt o'chirilgan deyapti"))
        self.assertFalse(disabled.is_disabled_question("Inactive user account"))       # ProTarget — boshqa ilova
        self.assertFalse(disabled.is_disabled_question("aksiya chiqmayapti"))

    def test_own_account_reason_date_and_linked_active_account(self):
        r = self.run_h()
        self.assertEqual(r.kind, "escalate")
        self.assertIn("To'xtatilgan", r.text)
        self.assertIn("05.11.2026", r.text)
        self.assertIn("administratori qo'lda", r.text)
        self.assertIn("#495", r.text)
        self.assertIn("@uzdev7", r.text)
        self.assertIn("faol akkaunt (#495) bilan kiring", r.text)
        self.assertNotIn("G2", r.text)
        self.assertIn("user=45", r.note)
        self.assertEqual(self.p.writes, [])

    def test_forwarded_screenshot_asks_then_finds_by_phone(self):
        r = self.run_h(tg=60)                                  # boshqa odam (faol akkaunti bor) yuborgan, raqamsiz
        self.assertEqual(r.kind, "ask")
        self.assertIn("telefon raqami", r.text)
        self.assertEqual(AccessLog.objects.filter(action="disabled_ask").count(), 1)
        self.p.users[0]["phone"] = "+998901234567"
        r = self.run_h(text="Account is disabled\n+998 90 123 45 67 To'ychiyev Abdulbosit", ocr="", tg=60)
        self.assertEqual(r.kind, "escalate")
        self.assertIn("#45", r.text)

    def test_not_found_after_asking_goes_to_specialist(self):
        self.run_h(tg=60)
        r = self.run_h(tg=60)
        self.assertEqual(r.kind, "escalate")
        self.assertIn("topilmadi", r.text)
