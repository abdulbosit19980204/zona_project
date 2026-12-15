"""AN61 (PM 10.12 / 11.12): «bot hal qildi» ulushiga guruhga yuborilmagan qoralama (`drafted`, 30081 — Операторы, template) va «xato»
belgilangan javob (`review=wrong`, 30098) kirib qolardi. Endi: levels.bot_solved / bot_q, panel, holatlar va ertalabki hisobot ularni
sanamaydi — alohida «ulushga kirmagan» qatori."""
from django.test import TestCase

from zona.crypto import encrypt

from . import cases, levels
from .models import Bot, Group, Message, TgUser


class BotShareTests(TestCase):
    def setUp(self):
        self.bot = Bot.objects.create(name="S", token_enc=encrypt("1:x"))
        self.group = Group.objects.create(bot=self.bot, chat_id=-300, title="Операторы")
        self.user = TgUser.objects.create(tg_id=991, name="Agent")

    def q(self, stage, status, review=""):
        return Message.objects.create(bot=self.bot, group=self.group, chat_id=-300, message_id=500 + Message.objects.count(),
                                      user=self.user, kind=Message.QUESTION, text="savol", stage=stage, status=status, review=review)

    def test_drafted_and_wrong_not_counted(self):
        ok = self.q("template", Message.ANSWERED)
        drafted = self.q("template", Message.DRAFTED)               # 30081
        wrong = self.q("ai", Message.ANSWERED, review="wrong")      # 30098
        self.q("faq", Message.ESCALATED)
        self.assertTrue(levels.bot_solved(ok))
        self.assertFalse(levels.bot_solved(drafted))
        self.assertFalse(levels.bot_solved(wrong))
        qs = Message.objects.filter(kind=Message.QUESTION)
        self.assertEqual(list(qs.filter(levels.bot_q()).values_list("pk", flat=True)), [ok.pk])
        self.assertEqual(levels.not_counted(qs), (1, 1))

    def test_case_with_only_drafted_not_solved(self):
        drafted = self.q("template", Message.DRAFTED)
        self.assertFalse(cases.solved([drafted], staff=[], tasked=set()))
