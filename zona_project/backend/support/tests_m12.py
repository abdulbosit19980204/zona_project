"""M12 (PM 01.12 15:20), 28831: kadr almashuvi e'loni savol emas; AI bajarilmagan ishni «tasdiqlandi / nazoratga olindi» demaydi —
javob o'rniga mas'ulga."""
import json
from datetime import timedelta
from types import SimpleNamespace as Row
from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from zona.models import Department, Member, TeamContact

from . import control_report, conversation, engine, levels
from .models import Entry, Message, Settings, SupportTask, TgUser
from .tests import group_msg
from .tests_v21 import ThreadBase

T28831 = ("Здравствуйте, уважаемые коллеги!\n\nДовожу до вашего сведения, что в связи с переводом на другую должность Зокиров Дилмурод с "
          "27.11.2026 г. завершил свою деятельность на должности оператора Cosmo Prof (Schwarzkopf, Eveline, PUSY, Iberiya, Vivienne Sabo, "
          "Korea). \n\nВместо него с 30.11.2026 г. к обязанностям оператора Cosmo Prof приступает Ахмадалиев Ахмаджон.\n\nПо всем вопросам "
          "вы можете обращаться ко мне или напрямую к Ахмаджону:\n+998946995900 — Ахмаджон.")
BAD = "Ma'lumot uchun rahmat. O'zgarishlar tasdiqlandi va nazoratga olindi."


class AnnouncementTests(TestCase):
    def test_announcements(self):
        for t in (T28831, "Ma'lumot uchun: Dilmurod ishdan ketdi, o'rniga Ahmadjon tayinlandi", "Коллеги, вместо него приступает Ахмадалиев Ахмаджон",
                  "Маълумот учун Зокиров ишдан кетди, ўрнига Ахмаджон ишга кирди", "Сообщаем, что 8 декабря выходной день",
                  "Assalomu alaykum hammaga, Aliyev Vali ishdan bo'shadi", "Коллеги, доводим до сведения: с 1 декабря оператор Nonfood — Ахмаджон",
                  "Сообщаем, что с 01.12 изменился график отгрузки", "Karimov Vali ishdan bo'shadi, o'rniga Aliyev Ali ishga kirdi",
                  "Сообщаю, что я в отпуске до 10 декабря, вместо меня Сардор"):
            self.assertTrue(engine.announcement(t), t)
            self.assertFalse(engine.is_question(t), t)
            self.assertFalse(engine.is_question(t, has_photo=True), t)

    def test_request_or_problem_stays_question(self):
        for t in ("Довожу до сведения, что 1С не работает", "Сообщаю, что продукция распродана. Прошу отключить активность",
                  "SR7 agent ishdan ketdi o'rniga yangi agent keldi", "Aliyev ishdan ketdi, PRBC dan o'chirib qo'ying", "Агент уволился, удалите доступ",
                  "Новый агент вместо него, номер +998901234567", "Orniga yangi dukon qurilgan ozgartirishim kk",
                  "Мени пиратаргетимде доконларим орнига бошка вилоят доконлар турипти Ким тогрилаберади",
                  "@IT_StarGroup Aliyev ishdan ketdi bilib qo'yinglar", "Ishdan ketgan agentning klientlari menga o'tmayapti",
                  "вместо скидки 10% работает 5%", "Printer ishdan chiqdi Samarqand ofisda", "Приложение завершило работу само",
                  "Aksiya haqida ma'lumot uchun kimga yozaman", "Сообщаю о проблеме с заказом в 1С, заказ завис",
                  # PM 16:37 — muammo xabari e'lon deb izsiz yo'qolmasin
                  "Довожу до вашего сведения: скидка не применяется в заказе", "Довожу до сведения, что в базе Nonfood выходят заказы всех регионов",
                  "Ma'lumot uchun, aksiya 10% emas 5% chiqyapti", "Сообщаем, что отчет выходит пустой", "Информирую вас, что заказ 254966 завис",
                  "Сообщаем, что цены в 1С старые", "Довожу до сведения: остатки по складу неправильные",
                  "Ишдан кетди бу агент, ПРБСда турибди хали хам", "Vali ishdan ketdi, lekin Pro targetda hali aktiv turibdi",
                  "Vali ishdan bo'shadi, klientlari Aliga o'tishi lozim edi", "Сообщаем, что отгрузка не началась"):
            self.assertFalse(engine.announcement(t), t)
            self.assertTrue(engine.is_question(t), t)

    def test_not_counted_as_question(self):
        self.assertEqual(levels.not_question(Message(kind=Message.QUESTION, text=T28831)), "e'lon")


class ClaimTests(TestCase):
    def test_claims(self):
        for t, q in ((BAD, T28831), ("Aksiya qo'shildi, qayta kiring.", "Aksiya qo'shib bering"), ("Ma'lumotingiz qabul qilindi.", ""),
                     ("Изменения внесены.", "измените адрес"), ("Ваш запрос передан Saidabror.", ""), ("Принято к сведению.", ""),
                     ("Взято на контроль", ""), ("Мы исправили ошибку, попробуйте снова.", "ошибка"), ("Promo tasdiqlandi.", "Promo tasdiqlab bering"),
                     ("So'rovingiz Saidabrorga yuborildi.", ""), ("Доступ открыт, клиент добавлен.", "добавьте клиента")):
            self.assertTrue(engine.claims_done(t, q), t)
        for t in ("Dostup berildi", "Скидка включена", "Geoteg tozalandi", "Xatolik bartaraf etildi", "Доступ предоставлен", "Заявка одобрена",
                  "Пароль сброшен", "Limit oshirildi", "Agent bloklandi", "So'rovingiz qayd etildi", "Aksiya ishga tushirildi",
                  "Muammo mutaxassisga yuborildi", "Маълумотлар янгиланди", "Узгартириш киритилди",  # PM 16:37 — 14 ta
                  "Geotegni tozaladik", "Мы проверили вашу точку, всё в порядке", "Лимит увеличен", "Акцию привязали", "Точка разблокирована",
                  "Muammo hal bo'ldi", "Не переживайте, доступ открыт", "Aksiya yoqildi, boshqa klientlar uchun ham", "Вы можете работать, доступ открыт"):
            self.assertTrue(engine.claims_done(t), t)

    def test_explanations_are_not_claims(self):
        for t, q in (("Если точка добавлена — синхронизируйте.", ""), ("Данные будут обновлены после проверки.", ""),
                     ("Nuqta qo'shilgach, qayta kiring.", ""), ("Точка добавлена в маршрут — ждите модерацию.", "Dz 02 добавила на таргет"),
                     ("«Точка подтверждена» yozuvi chiqsa — tayyor.", ""), ("Nuqta moderatsiyaga yuborildi — odatda o'zi tasdiqlanadi.", ""),
                     ("Клиент не добавлен в маршрут.", ""), ("Aksiya tasdiqlandi deb chiqsa, zakaz bering.", ""), ("Saidabror aksiyani yoqadi.", ""),
                     ("Клиент должен быть добавлен в 1С.", "")):
            self.assertEqual(engine.claims_done(t, q), "", t)
        for t in ("Точка привязана к другому агенту", "Bu klient boshqa agentga biriktirilgan", "Zakaz qabul qilinmagan bo'lsa qayta yuboring",
                  "Точка отправлена на модерацию — это нормально", "Результат: приходит уведомлением (подтверждена или отклонена)",
                  "Natija: tasdiqlandi yoki rad etilgan — bildirishnomada", "Клиент закреплён за другим агентом", "Проверьте, что включена геолокация",
                  "Возможно, координаты точки внесены неверно", "Закрыта — точку уберут из маршрута", "Mas'ul xodim ko'rib chiqadi",
                  "Он проверит, правильно ли акция привязана к клиенту", "Не привязана — Saidabror; привязана, но не работает — Разработчики",
                  "Ошибка означает, что клиент уже создан в 1С", "Вы уже отправили заявку — ждите ответ", "Для этого необходим код клиента"):
            self.assertEqual(engine.claims_done(t), "", t)

    def test_approved_entry_text_is_allowed(self):
        txt = "Arizangiz qabul qilindi: moderatorlar navbat bilan tekshiradi, natija ilovada bildirishnoma bo'lib keladi va saqlanadi."
        e = Row(pk=1, answer=txt, answer_ru="")
        self.assertTrue(engine.claims_done(txt))
        self.assertEqual(engine.claims_done(txt, "", [e]), "")


class FlowTests(ThreadBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        dep = Department.objects.create(name="IT")
        self.xus = Member.objects.create(name="Xusniddin", role="IT", department=dep, level="L1", telegram="ganiyevxusniddin")
        it = Member.objects.create(name="IT support (umumiy akkaunt)", role="IT", department=dep, level="L1", is_team=True)
        TeamContact.objects.create(member=it, name="STAR GROUP | IT SUPPORT", telegram="IT_StarGroup", operator=self.xus)
        Settings.objects.update(tasks_enabled=True, task_mode="api", task_all_escalated=True, ai_enabled=True, ai_primary=True)

    def test_28831_is_kept_silently_and_listed(self):
        n, sent = self.questions(), len(self.tg.sent)
        with mock.patch.object(engine, "ai_answer") as ai:
            self.h().handle(group_msg(600, 1, T28831))
            self.h().handle(group_msg(600, 1, T28831))                          # takroriy yangilanish
        self.assertFalse(ai.called)
        self.assertEqual((self.questions(), len(self.tg.sent)), (n, sent))
        m = Message.objects.get(message_id=600)
        self.assertEqual((m.kind, m.status, m.stage, m.question_id), (Message.INFO, Message.CLOSED, Message.ANNOUNCE, None))
        start, end = timezone.now() - timedelta(hours=1), timezone.now() + timedelta(minutes=1)
        lines = control_report._announce_lines(start, end)
        self.assertIn("E'lon deb olindi (bot jim):</b> 1", lines[0])
        self.assertIn("Довожу до вашего сведения", lines[1])
        m.group.is_test = True
        m.group.save()
        self.assertEqual(control_report._announce_lines(start, end), [])

    def test_replies_to_announcement_and_open_case_survive(self):
        q = self.escalated(605, uid=5)
        Message.objects.create(bot=q.bot, group=q.group, chat_id=q.chat_id, message_id=606, user=q.user, kind=Message.INFO, text=T28831,
                               status=Message.CLOSED, stage=Message.ANNOUNCE)
        self.assertEqual(conversation.open_root(q.bot, q.chat_id, q.user, 15), q)   # e'lon ochiq suhbatni yopib qo'ymaydi
        TgUser.objects.create(tg_id=8300, name="IT", username="IT_StarGroup", contact=TeamContact.objects.get(telegram="IT_StarGroup"))
        self.h().handle(group_msg(607, 8300, "Tushunarli, rahmat", "IT_StarGroup", reply_to=606))
        self.h().handle(group_msg(608, 6, "Bu operatorga klient qo'shishda STIR xato deb chiqyapti", reply_to=606))
        self.assertEqual(Message.objects.get(message_id=608).kind, Message.QUESTION)

    def test_problem_in_official_style_is_question(self):
        with mock.patch.object(engine, "ai_answer", return_value=None):
            self.h().handle(group_msg(609, 7, "Довожу до сведения, что в базе Nonfood выходят заказы всех регионов"))
        q = Message.objects.get(message_id=609)
        self.assertEqual((q.kind, q.status), (Message.QUESTION, Message.ESCALATED))

    def run_ai(self, mid, text, answer, conf=0.95):
        data = {"answer": answer, "confidence": conf, "needs_human": False, "reason": "aniq"}
        with mock.patch("zona.ai.service.run", return_value=(data, {})) as run, mock.patch.object(engine, "ai_quota_left", return_value=10):
            self.h().handle(group_msg(mid, 1, text))
        self.assertTrue(run.called)
        return Message.objects.get(message_id=mid)

    def test_claiming_answer_goes_to_owner(self):
        q = self.run_ai(610, "Umumiy hisobotdagi ustunlar joyini almashtirish kerak edi", "Ustunlar joyi o'zgartirildi va nazoratga olindi.")
        self.assertEqual((q.status, q.answered_by), (Message.ESCALATED, ""))
        texts = json.dumps([str(x) for x in self.tg.sent], ensure_ascii=False)
        self.assertNotIn("nazoratga olindi", texts)
        self.assertEqual(SupportTask.objects.get(message=q).assignee, "ganiyevxusniddin")

    def test_followup_claim_goes_to_owner(self):
        fake = {"answer": "So'rovingiz qabul qilindi, aksiya qo'shildi.", "confidence": 0.95, "needs_human": False, "reason": ""}
        with mock.patch("zona.ai.service.run", return_value=(fake, {})), mock.patch.object(engine, "ai_quota_left", return_value=10):
            d = engine.followup("Hali ham o'zgarmadi bu hisobot", "uz", "")
        self.assertTrue(d.needs_human)
        self.assertEqual(d.responsible[0]["name"], "Xusniddin")

    def test_normal_answer_is_sent(self):
        q = self.run_ai(630, "Umumiy hisobotdagi ustunlar joyini almashtirish kerak edi", "Hisobot sozlamasida ustunlarni suring va saqlang.")
        self.assertEqual((q.status, q.answered_by), (Message.ANSWERED, "bot"))

    def test_prompt_forbids_claims(self):
        self.assertIn("nazoratga olindi", engine.AI_SYSTEM)
        self.assertIn("довожу до сведения", engine.AI_SYSTEM)
        self.assertFalse(Entry.objects.filter(answer__icontains="nazoratga olindi").exists())
