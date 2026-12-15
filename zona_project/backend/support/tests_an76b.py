"""PM 15.12 17:00 — AN76 (b): ommaviy holat e'loni.

1C dubl tozalash: 30498, 30565, 30649 (MDLZ), 30518 (BIC), 30528, 30570, 30634, 30688 (LOREAL) — 8 savol, 4 guruh; Guzel 14:54 da e'lon
qildi (30619). Endi: (1) panelda e'lon (kalit so'zlar + matn + guruhlar + muddat) — muddat ichida bot shu matnni beradi, vazifa yo'q,
hisoblagich; (2) xodimning uzun e'loni admin chatiga «Ommaviy holat qilib qo'yilsinmi?» tugmasi bilan — tugma o'chiq qoralama ochadi.
Qabul mezoni: e'lon yoqilganda 30518 / 30565 matnlari — e'lon javobi, `escalated` emas."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from zona.models import Member

from . import runner
from .models import Group, MassNotice, Message, Settings, SupportTask, TgUser
from .tests import group_msg
from .tests_v6 import FlowBase

T30518 = "Valixodjayev avaz adilovich - shu klent programmada yöq böpqibti"
T30565 = "Shu doʻkon D-7 agentni pragrammasida koʻrinmayapti"
T30619 = ("Уважаемые торговые представители!\n\nВ результате проведённой очистки дублей торговых точек вы могли заметить, что некоторые "
          "точки в подключении отображаются со старыми названиями, а новые исчезли. Это связано с объединением карточек в 1С. "
          "Пожалуйста, не подключайте старые точки повторно — данные будут исправлены в течение дня. По вопросам обращаться к "
          "ответственным по вашему проекту.")
ANSWER = "1C'da dubl nuqtalar tozalandi — ba'zi nuqtalar vaqtincha ko'rinmaydi, bugun tuzatiladi. Qayta ulamang."


class NoticeTests(FlowBase):
    def setUp(self):
        super().setUp()
        s = Settings.load()
        s.ai_enabled = s.ai_primary = False
        s.tasks_enabled, s.task_all_escalated, s.task_mode, s.merge_window = True, True, "api", 0
        s.save()
        self.group = Group.objects.create(bot=self.bot, chat_id=-100, title="BIC-SILVER-СХЗ ROP")
        self.n = MassNotice.objects.create(title="1C dubl tozalash", keywords=["programmada yoq", "pragrammasida korinmay"], text=ANSWER,
                                           active=True, ends_at=timezone.now() + timedelta(hours=24))

    def ask(self, mid, uid, text, chat=-100):
        runner.Handler._answered.clear()
        self.h().handle(group_msg(mid, uid, text, chat=chat))
        return Message.objects.get(message_id=mid, chat_id=chat)

    def test_notice_answers_without_task(self):
        """Qabul mezoni: 30518 / 30565 — e'lon javobi, `escalated` emas, vazifa 0, hisoblagich 2."""
        for mid, text in ((1, T30518), (2, T30565)):
            q = self.ask(mid, 200 + mid, text)
            self.assertIn("dubl nuqtalar tozalandi", q.answer_text, text)
            self.assertNotEqual(q.status, Message.ESCALATED)
            self.assertEqual((q.timing or {}).get("notice"), self.n.pk)
        self.assertEqual(SupportTask.objects.count(), 0)
        self.n.refresh_from_db()
        self.assertEqual(self.n.hits, 2)

    def test_group_filter_expired_and_inactive(self):
        other = Group.objects.create(bot=self.bot, chat_id=-200, title="MDLZ ROP")
        self.n.groups.add(other)
        q = self.ask(1, 201, T30518)  # boshqa guruh — e'lon yo'q
        self.assertNotIn("dubl nuqtalar", q.answer_text)
        self.n.groups.clear()
        MassNotice.objects.filter(pk=self.n.pk).update(ends_at=timezone.now() - timedelta(minutes=1))
        self.assertNotIn("dubl nuqtalar", self.ask(2, 202, T30518).answer_text)
        MassNotice.objects.filter(pk=self.n.pk).update(ends_at=timezone.now() + timedelta(hours=1), active=False)
        self.assertNotIn("dubl nuqtalar", self.ask(3, 203, T30518).answer_text)

    def test_staff_announcement_offer_and_draft(self):
        self.bot.admin_chat_id = -999
        self.bot.save()
        said = Member.objects.create(name="Guzel", role="Operator", level="L1", telegram="Guzel_Taipova")
        TgUser.objects.create(tg_id=15, name="Guzel", member=said)
        q = self.ask(5, 205, "Сейчас проблема в том, что новые точки исчезли")
        runner.Handler._answered.clear()
        self.h().handle(group_msg(6, 15, T30619, username="Guzel_Taipova", reply_to=q.message_id))
        offers = [s for s in self.tg.sent if s["chat"] == -999 and "Ommaviy holat qilib" in s["text"]]
        self.assertEqual(len(offers), 1)
        data = offers[0]["buttons"][0][0]["callback_data"]
        self.assertEqual(data, "ntc:-100:6")
        self.h().handle({"update_id": 99, "callback_query": {"id": "c1", "data": data, "from": {"id": 15, "first_name": "Guzel", "username": "Guzel_Taipova"},
                                                             "message": {"message_id": 1001, "chat": {"id": -999}}}})
        d = MassNotice.objects.exclude(pk=self.n.pk).get()
        self.assertFalse(d.active)  # qoralama — admin tekshirib yoqadi
        self.assertIn("очистки дублей", d.text)
        self.assertEqual(list(d.groups.values_list("chat_id", flat=True)), [-100])
        self.assertTrue(d.keywords)
        self.h().handle({"update_id": 100, "callback_query": {"id": "c2", "data": data, "from": {"id": 15, "first_name": "Guzel", "username": "Guzel_Taipova"},
                                                              "message": {"message_id": 1001, "chat": {"id": -999}}}})
        self.assertEqual(MassNotice.objects.count(), 2)  # qayta bosish — yangi qoralama yo'q
        self.assertFalse(runner.notice_candidate("Уважаемые коллеги, спасибо"))  # qisqa — taklif yo'q

    def test_api_crud(self):
        u = get_user_model().objects.create_superuser("adm76b", password="x12345678X")
        c = APIClient()
        c.force_authenticate(u)
        r = c.post("/api/support/notices/", {"title": "Test", "keywords": ["aaa"], "text": "Matn", "groups": [self.group.pk],
                                             "ends_at": (timezone.now() + timedelta(hours=2)).isoformat(), "active": True}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        nid = r.json()["id"]
        self.assertTrue(r.json()["live"])
        rows = c.get("/api/support/notices/").json()
        rows = rows.get("results", rows) if isinstance(rows, dict) else rows
        self.assertIn(nid, [x["id"] for x in rows])
        r = c.patch(f"/api/support/notices/{nid}/", {"active": False}, format="json")
        self.assertFalse(r.json()["live"])
        self.assertEqual(c.delete(f"/api/support/notices/{nid}/").status_code, 204)
