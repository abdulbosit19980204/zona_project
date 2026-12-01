"""M12 (d), PM 01.12 18:50 (guruh 20 jonliga o'tishidan oldin): e'longa xodim javobi — savol va vazifa; tizim / hujjat so'zi — savol;
e'lon albomi; da'vo fe'llari. O2 — va'da dalil emas, «0 daqiqa kechikdi», «Хал бумади бу». O5 — parol niqoblanadi."""
from types import SimpleNamespace as Row
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from prbc import control, tasks
from prbc.tests_an9b import FixBase
from zona.models import Department, Member, TeamContact

from . import engine, resolution
from .models import Message, Settings, SupportTask, TgUser
from .secrets_mask import MASK, mask, mask_message
from .tests import group_msg
from .tests_m12 import T28831
from .tests_v21 import ThreadBase


class AnnounceTests(TestCase):
    def test_system_and_document_words_are_questions(self):
        for t in ("Сообщаю, что у меня 1С закрывается сама", "Доводим до сведения, что по Самарканду программа закрывается сама",
                  "Информируем вас, что в накладной вместо 10 штук стоит 100", "Сообщаем, что банк выписка загрузилась дважды",
                  "Маълумот учун, накладнойда сумма ноль чикди", "Сообщаем что у трёх филиалов одновременно погас экран",
                  "Довожу до сведения, что номенклатура перепутана", "Vali ishdan bo'shadi, 1C dagi dokumentlari Aliga o'tsin"):
            self.assertFalse(engine.announcement(t), t)
        for t in (T28831, "Коллеги, доводим до сведения: с 1 декабря оператор Nonfood — Ахмаджон", "Сообщаем, что 8 декабря выходной день",
                  "Сообщаем, что с 01.12 изменился график отгрузки", "Karimov Vali ishdan bo'shadi, o'rniga Aliyev Ali ishga kirdi"):
            self.assertTrue(engine.announcement(t), t)

    def test_claims(self):
        for t in ("Saidabror aksiyani yoqib berdi", "mas'ul xodim aksiyani yoqib berdi", "Klient bazaga qo'shib qo'yilgan", "Готово, проверьте",
                  "Лимит поднят", "Доступ дан", "Я включил акцию", "Я добавила клиента", "Уже включил", "Hammasi tayyor, kiraverishingiz mumkin",
                  "Dostup ochiq, kiring", "Ваш вопрос решился"):
            self.assertTrue(engine.claims_done(t), t)
        for t in ("Bu klient boshqa agentga biriktirilgan", "Nuqta boshqa agentga o'tkazilgan", "Точка привязана к другому агенту",
                  "Saidabror aksiyani yoqib beradi", "Если готово — проверьте", "Нажмите «Готово»", "Вы уже отправили заявку — ждите ответ",
                  "Данные точки проверьте в 1С", "Доступ открывает Saidabror"):
            self.assertEqual(engine.claims_done(t), "", t)
        e = Row(pk=1, answer="Когда заявка прошла проверку и всё готово, обновите приложение, точка появится в списке визитов.", answer_ru="")
        self.assertEqual(engine.claims_done("Готово: обновите приложение, заявка прошла проверку, точка появится в списке визитов.", "", [e]), "")


class AnnounceFlowTests(ThreadBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        dep = Department.objects.create(name="IT")
        self.xus = Member.objects.create(name="Xusniddin", role="IT", department=dep, level="L1", telegram="ganiyevxusniddin")
        it = Member.objects.create(name="IT support (umumiy akkaunt)", role="IT", department=dep, level="L1", is_team=True)
        c = TeamContact.objects.create(member=it, name="STAR GROUP | IT SUPPORT", telegram="IT_StarGroup", operator=self.xus)
        TgUser.objects.create(tg_id=8300, name="IT", username="IT_StarGroup", contact=c)
        pt = Member.objects.create(name="Pro-target", role="P", department=dep, level="EXT", is_team=True)
        e = TeamContact.objects.create(member=pt, name="Eldar", telegram="anarbekoov")
        TgUser.objects.create(tg_id=8301, name="Eldar", username="anarbekoov", contact=e)
        Settings.objects.update(tasks_enabled=True, task_mode="api", task_all_escalated=True, ai_enabled=False)

    def announce(self, mid, **kw):
        self.h().handle(group_msg(mid, 1, T28831, **kw))
        return Message.objects.get(message_id=mid)

    def test_staff_reply_turns_announcement_into_question(self):
        a = self.announce(600)
        self.h().handle(group_msg(601, 8300, "Исправил, проверьте", "IT_StarGroup", reply_to=600))
        a.refresh_from_db()
        self.assertEqual((a.kind, a.status), (Message.QUESTION, Message.ANSWERED))
        st = SupportTask.objects.get(message=a)
        self.assertEqual((st.assignee, st.reason), ("ganiyevxusniddin", "answered:Xusniddin"))
        self.assertTrue(Message.objects.filter(message_id=601, kind=Message.STAFF, question=a).exists())

    def test_thanks_ok_and_ext_do_not(self):
        a = self.announce(610)
        for i, (uid, name, text) in enumerate(((8300, "IT_StarGroup", "rahmat"), (8300, "IT_StarGroup", "ok"), (8300, "IT_StarGroup", "Принято"),
                                               (8301, "anarbekoov", "Вопрос решен, проверьте"))):
            self.h().handle(group_msg(611 + i, uid, text, name, reply_to=610))
        a.refresh_from_db()
        self.assertEqual((a.kind, a.stage), (Message.INFO, Message.ANNOUNCE))
        self.assertFalse(SupportTask.objects.exists())

    def test_album_second_photo_is_not_a_question(self):
        m = group_msg(620, 1, T28831, photo=True)
        m["message"]["media_group_id"] = "alb1"
        self.h().handle(m)
        m2 = group_msg(621, 1, "", photo=True)
        m2["message"]["media_group_id"] = "alb1"
        n = len(self.tg.sent)
        with mock.patch("support.runner.ocr.read_text", return_value=""):
            self.h().handle(m2)
        self.assertFalse(Message.objects.filter(message_id=621, kind=Message.QUESTION).exists())
        self.assertEqual(len(self.tg.sent), n)


class PromiseProofTests(FixBase):
    def test_promise_is_not_done_proof(self):
        """28780: xodim «ok tekshirib koramiz» dedi, PRBC'da Done — «hal bo'ldi» emas, agentdan so'raladi."""
        q = self.question("shu ошибка чиквоти")
        t = self.open_task(q)
        self.staff(q, "Assalomu alaykum ok tekshirib koramiz")
        t.refresh_from_db()
        self.assertEqual(tasks.done_proof(t, [q.pk]), "")
        self.staff(q, "Tuzatdim, qayta kirib ko'ring")
        self.assertEqual(tasks.done_proof(t, [q.pk]), "guruh")

    def test_overdue_note_has_no_zero_minutes(self):
        q = self.question("shu ошибка чиквоти")
        t = self.open_task(q)
        tasks.Task.objects.filter(pk=t.pk).update(due_at=timezone.now() - timezone.timedelta(seconds=20))
        self.conn.overdue_alert = True
        self.conn.save()
        control.watch_overdue(self.conn, self.fake)
        notes = [c[1] for c in self.fake.comments if "Muddat o'tdi" in c[1]]
        self.assertEqual(len(notes), 1)
        self.assertNotIn("kechikdi", notes[0])


class NotYetTests(ThreadBase):
    def test_cyrillic_not_solved(self):
        for t in ("Хал бумади бу", "Хал булмади", "бўлмади", "Hal bo'madi", "хали хам ишламаяпти"):
            self.assertEqual(resolution.feedback_kind(t), resolution.NO, t)
        self.assertEqual(resolution.feedback_kind("Rahmat, bo'ldi"), resolution.YES)

    def test_reply_to_bot_report_reopens(self):
        q = self.escalated(700, uid=9)
        Message.objects.filter(pk=q.pk).update(resolution=Message.YES, status=Message.ANSWERED, resolved_by="prbc: TASK-3410 bajarildi (Said Abror)",
                                               resolved_at=timezone.now())
        with mock.patch("support.runner.Handler._bot_message_question", return_value=Message.objects.get(pk=q.pk)):
            self.h().handle(group_msg(702, 9, "Хал бумади бу", reply_to=701))
        q.refresh_from_db()
        self.assertEqual(q.resolution, Message.NO)
        self.assertEqual(Message.objects.get(message_id=702).question_id, q.pk)


class SecretMaskTests(SimpleTestCase):
    def test_values_are_masked(self):
        for t, secret in (("🔑 Parol: Qwerty12", "Qwerty12"), ("Логин: ali\nПароль: 778899", "778899"), ("пароль - abc123", "abc123"),
                          ("parol Samarqand2026", "Samarqand2026"), ("Login / parol: ali / 12345", "12345"), ("password=S3cret!", "S3cret!"),
                          ("пин-код: 4821", "4821"), ("Вот ваш логин и пароль:\n+998 99 602 11 55\nsup12345", "sup12345")):
            self.assertNotIn(secret, mask(t), t)
            self.assertIn(MASK, mask(t), t)

    def test_questions_are_unchanged(self):
        for t in ("Parol ishlamayapti", "Парол берин к6 Фергана", "Забыл пароль, помогите", "Parol: ishlamayapti", "пароль: не подходит",
                  "parolni unutdim", "Пароль нужен для UZ-00012345", "Zakaz 254966 parol so'rayapti", "1C ishlamayapti", "parol UZ-00012345 uchun kerak"):
            self.assertEqual(mask(t), t, t)

    def test_message_and_reply_masked(self):
        m = mask_message({"text": "parol: abc12345", "reply_to_message": {"caption": "Пароль: 99887766"}})
        self.assertNotIn("abc12345", m["text"])
        self.assertNotIn("99887766", m["reply_to_message"]["caption"])


class SecretFlowTests(ThreadBase):
    def test_password_is_not_stored_sent_or_learned(self):
        cache.clear()
        Settings.objects.update(ai_enabled=True, ai_primary=True)
        with mock.patch.object(engine, "ai_answer", return_value=None) as ai:
            self.h().handle(group_msg(800, 1, "SmartPOS ga kira olmayapman, login ali parol: Qwerty2026 deb kiritdim"))
        q = Message.objects.get(message_id=800)
        self.assertNotIn("Qwerty2026", q.text)
        self.assertNotIn("Qwerty2026", str(ai.call_args))
        self.assertFalse(engine.learnable_answer(f"Yangi parol: {MASK}, qayta kiring va saqlab qo'ying"))
