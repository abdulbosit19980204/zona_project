"""AN17 (PM 01.12): vazifasiz ish — ochiq savolga reply qilingan boshqa ekran yangi savol (28739–28741 → #2371); «ask» da to'xtagan
savolga ichki mas'ul javobi — Done vazifa (28743); avto-yopilgan savoldagi «@xodim» hisobotda (28738)."""
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.utils import timezone

from support import control_report, engine
from support import tasks as st_tasks
from support.models import Entry, Message, Settings, SupportTask, TgUser
from support.tests import group_msg
from support.tests_v21 import ThreadBase
from zona.models import Department, Member, TeamContact

from . import control, tasks
from .tests_an9b import FixBase

ROUTE_OCR = "17:38 Оформление заказа КРЕМОВЫЙ КР 12 упак Для данной ТТ не найдены активные маршруты доставки Выберите дату доставки"


class OtherScreenTests(ThreadBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        dep = Department.objects.create(name="IT")
        self.said = Member.objects.create(name="Saidabror", role="Operator", department=dep, level="L1", telegram="StargroupSaid")
        pt = Member.objects.create(name="Pro-target", role="P", department=dep, level="EXT", is_team=True)
        Settings.objects.update(category_owners={"client": pt.pk, "delivery": self.said.pk}, task_all_escalated=True, ocr_enabled=True)
        self.mod = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, title="ProTarget: yangi nuqta moderatsiyaga yuborilgan",
                                        triggers=["отправлена на модерацию"], answer="Kuting")
        self.route = Entry.objects.create(kind=Entry.TEMPLATE, status=Entry.APPROVED, answer="Yetkazish marshruti yo'q — nuqta kodini yozing.",
                                          title="ProTarget: «Для данной ТТ не найдены активные маршруты доставки»",
                                          triggers=["не найдены активные маршруты доставки"], responsible=self.said)

    def root(self, mid, uid=700, **kw):
        q = self.escalated(mid, uid=uid)
        Message.objects.filter(pk=q.pk).update(status=Message.ANSWERED, answered_by="bot", stage="image", category="client", entry=self.mod,
                                               answered_at=timezone.now(), bot_reply_id=mid + 1, resolution="", next_ask_at=None, **kw)
        q.refresh_from_db()
        return q

    def photo(self, mid, uid, reply, ocr, text=""):
        h = self.h()

        def fake_ocr(q, media):
            q.ocr_text = ocr
        media = mock.Mock(kind="photo")
        with mock.patch.object(type(h), "_fetch_media", return_value=media), mock.patch.object(type(h), "_ocr", side_effect=fake_ocr), \
                mock.patch.object(type(h), "process_question", side_effect=lambda q, mode, skip_ask=False: q) as proc:
            h.handle(group_msg(mid, uid, text, reply_to=reply, photo=True))
        return proc

    def test_three_photos_are_one_new_question(self):
        q = self.root(900)
        proc = self.photo(902, 701, 901, ROUTE_OCR)                 # muallif boshqa odam (Тима)
        m = Message.objects.get(message_id=902)
        self.assertEqual((m.kind, m.question_id), (Message.QUESTION, None))
        self.assertEqual(proc.call_count, 1)
        self.assertEqual(self.photo(903, 701, 902, ROUTE_OCR).call_count, 0)  # o'zining xabariga reply (28740)
        self.assertEqual(self.photo(904, 701, 903, ROUTE_OCR).call_count, 0)  # 28741
        self.assertEqual(list(Message.objects.filter(message_id__in=(903, 904)).values_list("kind", "question_id")),
                         [(Message.INFO, m.pk), (Message.INFO, m.pk)])
        self.assertEqual(Message.objects.get(pk=q.pk).status, Message.ANSWERED)

    def test_same_topic_asked_photo_and_unknown_screen_stay_info(self):
        for i, (ocr, kw) in enumerate((("Торговая точка X отправлена на модерацию", {}),          # shu mavzu
                                       ("Фасад магазина", {}),                                    # tanilmagan ekran
                                       (ROUTE_OCR, {"category": "promo"}))):                      # ildiz klient oilasida emas
            q = self.root(920 + i * 10, uid=710 + i)
            Message.objects.filter(pk=q.pk).update(**kw)
            self.photo(922 + i * 10, 710 + i, 921 + i * 10, ocr)
            self.assertEqual(Message.objects.get(message_id=922 + i * 10).kind, Message.INFO, ocr)
        q = self.root(960, uid=720)
        Message.objects.filter(pk=q.pk).update(stage="ask", status=Message.NEW)                   # bot so'ragan rasm
        self.photo(962, 720, 961, ROUTE_OCR)
        self.assertEqual(Message.objects.get(message_id=962).kind, Message.INFO)

    def test_new_question_gets_standard_owner_and_task(self):
        with engine.no_ai():
            d = engine.decide(ROUTE_OCR, "ru", text="", ocr=ROUTE_OCR)
        self.assertEqual((d.entry, d.responsible[0]["name"]), (self.route, "Saidabror"))


class AnsweredTaskTests(FixBase):
    def setUp(self):
        super().setUp()
        Settings.objects.update(category_owners={"promo": self.said.pk, "client": self.pt.pk}, task_all_escalated=True)

    def reply(self, q, user, text):
        from support.runner import Handler
        h = Handler.__new__(Handler)
        h.tg, h.bot, h.history, h.executor, h.settings = self.tg, self.bot, False, None, Settings.load()
        h._answered_task(q, user, text)
        return SupportTask.objects.filter(message=q).first()

    def test_internal_owner_answer_opens_and_closes_task(self):
        q = self.question("ноябрь декор и почему то разные скидки", category="promo")
        Message.objects.filter(pk=q.pk).update(stage="ask")
        st = self.reply(q, self.u_said, "Пролонгация Ноября на Декабрь до 06.12.2026")
        self.assertEqual((st.assignee, st.reason), ("StargroupSaid", "answered:Saidabror"))
        self.staff(q, "Пролонгация Ноября на Декабрь до 06.12.2026")
        tasks.process_support_queue(self.conn, self.fake)
        self.assertEqual(control.push_status(self.conn, self.fake), 1)
        from .models import Task
        t = Task.objects.get(support_task=st)
        self.assertEqual(t.status_category, "done")
        self.assertIn("Пролонгация Ноября", self.fake.comments[-1][1])
        self.assertEqual(control.push_status(self.conn, self.fake), 0)

    def test_promise_keeps_task_open_until_real_answer(self):
        """PM 12:40: va'da — vazifa ochiq (izoh bilan), Done emas; keyingi mazmunli javobda Done."""
        from .models import Task
        for i, text in enumerate(("Hozir tekshiraman", "tekshirib koramiz", "сейчас посмотрю", "Assalomu alaykum ok tekshirib koramiz",
                                  "хозир кураман", "Hozir to'g'rilab qo'yaman, kuting")):
            q = self.question(f"UZ-0000{4100 + i} skidka chiqmayapti", category="promo")
            Message.objects.filter(pk=q.pk).update(stage="ask")
            st = self.reply(q, self.u_said, text)
            self.assertIsNotNone(st, text)
            self.staff(q, text)
            tasks.process_support_queue(self.conn, self.fake)
            for _ in range(2):
                control.push_status(self.conn, self.fake)
            t = Task.objects.get(support_task=st)
            self.assertNotEqual(t.status_category, "done", text)
            waits = [c for c in self.fake.comments if c[0] == t.prbc_id and "Natijasi kutilmoqda" in c[1]]
            self.assertEqual(len(waits), 1, text)
        self.staff(q, "Aksiyani 06.12 gacha uzaytirdim, qayta kiring")
        control.push_status(self.conn, self.fake)
        t.refresh_from_db()
        self.assertEqual(t.status_category, "done")

    def test_ext_clarify_short_and_other_staff_do_not_open(self):
        for text, user in (("Вы фотографируете дорогу, переснимите", self.u_eldar), ("ok", self.u_said), ("Qaysi nuqta?", self.u_said)):
            q = self.question("savol " + text[:10], category="promo")
            self.assertIsNone(self.reply(q, user, text), text)
        q = self.question("klient chiqmayapti", category="client")  # mas'ul — Pro-target (EXT)
        # AN35 (PM 02.12 17:30): ishni ichki xodim qilyapti — ijrochi o'sha xodim (toifa egasi EXT bo'lsa ham)
        self.assertEqual(self.reply(q, self.u_said, "Hozir to'g'rilab qo'yaman, kuting").reason, "answered:Saidabror")

    def test_it_support_account_counts(self):
        it = Member.objects.create(name="IT support", role="IT", department=self.said.department, level="L1", is_team=True)
        c = TeamContact.objects.create(member=it, name="STAR GROUP | IT SUPPORT", telegram="IT_StarGroup", operator=self.said)
        u = TgUser.objects.create(tg_id=8200, name="IT", username="IT_StarGroup", contact=c)
        q = self.question("skidka chiqmayapti", category="promo")
        self.assertIsNotNone(self.reply(q, u, "Aksiya muddati uzaytirildi, qayta kiring"))


class AutoClosedMentionTests(FixBase):
    def test_auto_closed_with_mention_is_listed(self):
        q = self.question("Nimaga bunaqa", category="client")
        Message.objects.filter(pk=q.pk).update(resolution=Message.YES, resolved_by="avto: ma'lumot xabari", resolved_at=timezone.now())
        self.staff(q, "@StargroupSaid")
        start, end = timezone.now() - timedelta(hours=1), timezone.now() + timedelta(minutes=1)
        self.assertEqual([(x.pk, w) for x, w in control_report.taskless_inner(start, end)], [(q.pk, "Saidabror")])
        self.staff(q, "Yetkazish marshrutini qo'shdim, tekshiring")
        # AN35 (4): xodim javob berib yopgan, vazifasi yo'q — endi ham ro'yxatda (ijrochi — ishni qilgan xodim)
        self.assertEqual([(x.pk, w) for x, w in control_report.taskless_inner(start, end)], [(q.pk, "Saidabror")])
        ok = self.question("Rahmat oldim", category="client")
        Message.objects.filter(pk=ok.pk).update(resolution=Message.YES, resolved_by="avto: ma'lumot xabari", resolved_at=timezone.now())
        self.assertEqual([x.pk for x, _w in control_report.taskless_inner(start, end)], [q.pk])     # xodimsiz «Rahmat oldim» — yo'q
        self.assertIsNotNone(st_tasks.mentioned_internal("@StargroupSaid"))
