"""Mas'uliyat auditoriyasi (KOORDINATSIYA 0i C, 2026-11-29): agent — ROP guruhlari (support bot shu bo'yicha
yo'naltiradi), ofis — ofis xodimlarining ichki IT jarayoni (printer, server): agent savoliga mas'ul bo'lib chiqmaydi,
lekin «Kimga murojaat qilish» qidiruvida (auditoriyasiz) ko'rinaveradi."""
from django.test import TestCase

from support import engine

from .models import Department, Member, Task
from .search.engine import search


class AudienceTests(TestCase):
    def setUp(self):
        dep = Department.objects.create(name="IT")
        self.jah = Member.objects.create(name="Jahongir", role="Tizim administratori", department=dep)
        self.xus = Member.objects.create(name="Xusniddin", role="IT operator", department=dep)
        self.office = Task.objects.create(title="Printer qog'ozni tortmayapti, printer ishlamayapti", owner=self.jah,
                                          audience="ofis", examples=["printer ishlamayapti"])
        self.agent = Task.objects.create(title="Agent ilovaga kira olmayapti, parol xato", owner=self.xus,
                                         examples=["parol xato kira olmayapman"])

    def test_default_is_agent(self):
        self.assertEqual(self.agent.audience, "agent")

    def test_search_filter(self):
        ids = [t["id"] for t in search("printer ishlamayapti")["tasks"]]
        self.assertIn(self.office.id, ids)  # umumiy qidiruv — hammasi
        ids = [t["id"] for t in search("printer ishlamayapti", audience="agent")["tasks"]]
        self.assertNotIn(self.office.id, ids)

    def test_support_bot_routes_only_agent_tasks(self):
        task, _conf, _resp = engine.rule_answer("printer ishlamayapti", "uz")
        self.assertNotEqual(task, self.office)
        task, _conf, resp = engine.rule_answer("parol xato kira olmayapman", "uz")
        self.assertEqual(task, self.agent)
        self.assertEqual(resp[0]["name"], "Xusniddin")

    def test_serializer_exposes_and_validates_audience(self):
        from .serializers import TaskSerializer
        self.assertEqual(TaskSerializer(self.office).data["audience"], "ofis")
        ok = TaskSerializer(self.agent, data={"audience": "ofis"}, partial=True)
        self.assertTrue(ok.is_valid(), ok.errors)
        self.assertFalse(TaskSerializer(self.agent, data={"audience": "boshqa"}, partial=True).is_valid())
