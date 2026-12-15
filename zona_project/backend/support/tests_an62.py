"""AN62 (b) / (c) (PM 11.12 17:00): 30186 / 30190 / 30191 (MDLZ ROP, 15:04–15:07, uch agent) — ProTarget «Ошибка 95: обратитесь к вашему
администратору … Локация ТТ не имеет покрытия ни одного склада»: 30186 ga 174 «Buyurtma yuborishda texnik xato» (mos emas), toifa order
(Pro-target) — hech kimga vazifa yo'q. Endi: 174 berilmaydi, toifa yetkazish (egasi Saidabror, 1C ombor xaritasi), bitta vazifa,
qolgan agentlar — takror (duplicates)."""
from unittest import mock

from zona.models import Member

from . import engine, systems
from .models import Entry, Message, Settings, SupportTask
from .tests import group_msg
from .tests_v6 import FlowBase


def err_ocr(code_tt, loc):
    return ("15:03 LTE\nКатегории\n| XOLBO'TAYEV ABDULVOSIT JUMAN... v |\nОшибка 95: обратитесь к\nвашему администратору\n"
            "Локация ТТ не имеет покрытия ни одного\nсклада. Обратитесь к администратору.\nДанные для администратора\n"
            f"Код ТТ: {code_tt}\nЛокация: {loc}\nПортфель: Mondelez\ninternational")


class AdminErrorTests(FlowBase):
    def setUp(self):
        super().setUp()
        self.said = Member.objects.create(name="Saidabror", role="Operator", level="L1", telegram="StargroupSaid")
        pt = Member.objects.create(name="Pro-target", role="T", level="EXT", is_team=True)
        self.e174 = Entry.objects.create(kind=Entry.FAQ, status=Entry.APPROVED, title="Buyurtma yuborishda texnik xato chiqyapti (diagnostika)",
                                         questions=["Zakaz yuborilmayapti", "zakaz ura olmaypman"], answer="Diagnostika: …")
        s = Settings.load()
        s.ai_enabled = s.ai_primary = False
        s.tasks_enabled, s.task_all_escalated, s.task_mode, s.merge_window = True, True, "api", 0
        s.category_owners = {"delivery": self.said.pk, "order": pt.pk}
        s.save()

    def ask(self, mid, uid, text, ocr):
        with mock.patch("support.runner.ocr.read_text", return_value=ocr), mock.patch("support.runner.ocr.red_text", return_value=""):
            self.h().handle(group_msg(mid, uid, text, photo=True))
        return Message.objects.get(message_id=mid, chat_id=-100)

    def test_detect_and_decide_not_174(self):
        ocr = err_ocr(10199, "ГОРОД НУРАФШОН")
        self.assertEqual(systems.detect("Zakaz yuborilmayapti", ocr)["category"], "delivery")
        self.assertEqual(systems.admin_error_key(ocr), "err95")
        d = engine.decide("Zakaz yuborilmayapti\n" + ocr, "uz", text="Zakaz yuborilmayapti", ocr=ocr)
        self.assertNotEqual(d.entry, self.e174)
        self.assertTrue(d.needs_human)
        self.assertEqual([r["name"] for r in d.responsible], ["Saidabror"])

    def test_three_agents_one_task(self):
        q1 = self.ask(1, 701, "Zakaz yuborilmayapti", err_ocr(10199, "ГОРОД НУРАФШОН"))
        self.assertNotEqual(q1.entry_id, self.e174.pk)
        self.assertEqual((q1.status, q1.category), (Message.ESCALATED, "delivery"))
        st = SupportTask.objects.get(message=q1)
        self.assertEqual(st.assignee, "StargroupSaid")
        q2 = self.ask(2, 702, "@StargroupSaid  zakaz ura olmaypman", err_ocr(15586, "ЯШНАБАДСКИЙ РАЙОН"))
        q3 = self.ask(3, 703, "Nma boldi?", err_ocr(3343, "МИРЗО УЛУГБЕКСКИЙ РАЙОН"))
        self.assertEqual(SupportTask.objects.count(), 1)
        st.refresh_from_db()
        self.assertEqual(set(st.duplicates), {q2.pk, q3.pk})

    def test_other_group_or_old_error_new_task(self):
        q1 = self.ask(1, 701, "Zakaz yuborilmayapti", err_ocr(10199, "ГОРОД НУРАФШОН"))
        Message.objects.filter(pk=q1.pk).update(created_at=q1.created_at - systems_minutes(15))
        self.ask(2, 702, "Zakaz yuborilmayapti", err_ocr(15586, "ЯШНАБАДСКИЙ РАЙОН"))
        self.assertEqual(SupportTask.objects.count(), 2)  # 10 daqiqadan keyin — alohida holat

    def test_plain_order_question_unchanged(self):
        self.assertEqual(systems.detect("Zakaz yuborilmayapti", "Корзина\nОформить заказ")["category"], "order")
        self.assertEqual(systems.admin_error_key("Ошибка при отправке заказа"), "")


def systems_minutes(n):
    from datetime import timedelta
    return timedelta(minutes=n)
