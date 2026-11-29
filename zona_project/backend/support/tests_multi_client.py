"""Bitta xabarda bir nechta mijoz (KOORDINATSIYA T4, 2026-11-29): har mijoz — alohida holat. Vazifa bitta (bir mas'ul,
bir muammo), ichida har mijoz alohida band; bot javobida ro'yxat; takror qoidasi ko'p mijozli xabarni bitta mijozli eski
vazifaga yutib yubormaydi."""
from types import SimpleNamespace

from django.test import TestCase

from . import tasks
from .models import Bot, Group, Message, SupportTask, TgUser


class MultiClientTests(TestCase):
    def setUp(self):
        self.bot = Bot.objects.create(name="S", token_enc="x")
        self.group = Group.objects.create(bot=self.bot, chat_id=-500, title="HEINZ ROP")
        self.user = TgUser.objects.create(tg_id=77, name="Agent Ali")
        self.n = 0

    def q(self, text, ocr=""):
        self.n += 1
        return Message.objects.create(bot=self.bot, group=self.group, chat_id=-500, message_id=self.n, user=self.user,
                                      kind=Message.QUESTION, text=text, ocr_text=ocr, status=Message.ESCALATED)

    def test_clients_from_text_only(self):
        q = self.q("Skidka yoqib bering: UZ-00011111, Уз00022222 va UZ-000010703")
        self.assertEqual(tasks.case_clients(q), ["UZ-00011111", "UZ-00022222", "UZ-000010703"])
        self.assertEqual(tasks.case_clients(self.q("UZ-00011111 ga skidka")), [])  # bitta — oddiy holat
        lst = self.q("Buyam qo'shildimi?", ocr="Заявки на точки UZ-00011111 UZ-00022222 UZ-00033333")
        self.assertEqual(tasks.case_clients(lst), [])  # ro'yxat ekrani — so'rov emas

    def test_task_text_has_checklist_and_title_count(self):
        q = self.q("Skidka yoqib bering: UZ-00011111, UZ-00022222")
        text, _link = tasks.build_text(q, "Skidka", "StargroupSaid")
        self.assertIn("Mijozlar (2 ta", text)
        self.assertIn("☐ UZ-00011111", text)
        self.assertIn("☐ UZ-00022222", text)
        self.assertIn("2 ta mijoz", tasks.problem_text(q, "Skidka"))

    def test_answer_line(self):
        self.assertIn("2 ta mijoz: UZ-1, UZ-2", tasks.clients_line(["UZ-1", "UZ-2"], "uz"))
        self.assertIn("2 клиента", tasks.clients_line(["UZ-1", "UZ-2"], "ru"))
        self.assertEqual(tasks.clients_line([], "uz"), "")

    def test_multi_client_message_not_swallowed_by_single_client_task(self):
        old = self.q("UZ-00011111 ga skidka chiqmayapti")
        st = SupportTask.objects.create(message=old, assignee="", title="Skidka", text="Savol", status=SupportTask.SENT)
        d = SimpleNamespace(entry=None)
        self.assertIsNone(tasks._same_topic(self.q("Skidka chiqmayapti: UZ-00011111 va UZ-00022222"), d))  # yangi holatlar
        self.assertEqual(tasks._same_topic(self.q("UZ-00011111 da hali ham skidka yo'q"), d), st)  # shu mijoz — izoh
