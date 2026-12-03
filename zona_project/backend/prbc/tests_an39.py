"""AN39 (PM 02.12 17:30): guruhdan PRBC'ning o'z /vazifa'si bilan ochilgan vazifalar (TASK-3465 ← 28895, TASK-3478 ← 28970) — ijrochisiz,
savolga bog'lanmagan. Faqat o'qib nusxalanadi (kind=group), savolga bog'lanadi, bog'langan savolga AN35 vazifasi ochilmaydi; PRBC'ga
hech narsa yozilmaydi; hisobotda «Ijrochisiz PRBC vazifalari (guruhdan)»."""
from datetime import timedelta

from django.utils import timezone

from support import control_report
from support.models import Group, Message, SupportTask

from . import group_tasks
from .models import Task
from .tests_an35 import Base


class FakeList:
    def __init__(self, rows, full=None):
        self.rows, self.full, self.gets, self.writes = rows, full or {}, [], []

    def get(self, path, params=None):
        self.gets.append(path)
        if path == "/tasks/":
            return {"results": self.rows}
        return self.full[int(path.strip("/").split("/")[-1])]

    def pages(self, path, params=None, max_pages=1, stop=None):
        yield from self.get(path, params)["results"]

    def post(self, *a, **k):
        self.writes.append(a)

    patch = put = post


def row(pid, code, mid, chat="300", topic=32, created=None, assignees=(), title="подключить акцию @StargroupSaid"):
    return {"id": pid, "code": code, "title": title, "status": {"name": "New", "category": "new"}, "assignees": list(assignees),
            "project": {"id": 43, "name": "J&J-JOHNSON ROP"}, "created_at": (created or timezone.now()).isoformat(),
            "updated_at": (created or timezone.now()).isoformat(),
            "telegram_source": {"group_title": "J&J-JOHNSON ROP", "message_id": mid, "url": f"https://t.me/c/{chat}/{topic}/{mid}"}}


class GroupTaskTests(Base):
    def setUp(self):
        super().setUp()
        Group.objects.filter(pk=self.group.pk).update(chat_id=-100300)
        self.group.refresh_from_db()

    def q(self, mid, text, **kw):
        return Message.objects.create(bot=self.bot, group=self.group, chat_id=-100300, message_id=mid, user=self.user, kind=Message.QUESTION,
                                      text=text, reply_to_id=32, status=Message.ANSWERED, answered_by="bot", **kw)

    def test_task_3478_linked_by_message_and_no_an35_task(self):
        q = self.q(341, "")                                                               # 28970 (rasm)
        info = Message.objects.create(bot=self.bot, group=self.group, chat_id=-100300, message_id=351, user=self.user, kind=Message.INFO,
                                      question=q, text="подключить акцию @StargroupSaid")
        fake = FakeList([row(9001, "TASK-3478", info.message_id)])
        self.assertEqual(group_tasks.scan(fake), 1)
        t = Task.objects.get(prbc_id=9001)
        self.assertEqual((t.kind, t.assignee, t.sync["question"]), ("group", "", q.pk))
        self.assertEqual(SupportTask.objects.get(message=q).reason, "group-task:TASK-3478")
        self.assertEqual(fake.writes, [])                                                 # PRBC'ga hech narsa yozilmadi
        q.refresh_from_db()
        self.say(q, self.u_said, "☑️")                                                    # AN35 vazifasi ochilmaydi (bog'langan)
        self.assertEqual(list(SupportTask.objects.filter(message=q).values_list("reason", flat=True)), ["group-task:TASK-3478"])

    def test_task_3465_linked_by_time_in_topic(self):
        q = self.q(330, "акция кушиб беринг")                                             # 28895
        Message.objects.filter(pk=q.pk).update(created_at=timezone.now() - timedelta(minutes=2))
        group_tasks.scan(FakeList([row(9002, "TASK-3465", 999, title="акция кушиб Беринг")]))
        self.assertEqual(Task.objects.get(prbc_id=9002).sync["question"], q.pk)

    def test_task_3478_linked_to_creator_question_6_minutes_before(self):
        """Prod: TASK-3478 09:58:59, xabar 351 bazada yo'q; 28970 o'sha agentniki — 09:52:48 (6 daqiqa oldin)."""
        from support.models import TgUser
        agent = TgUser.objects.create(tg_id=7701, name="Шахноза Юлдошова")
        q = self.q(341, "")
        Message.objects.filter(pk=q.pk).update(user=agent, created_at=timezone.now() - timedelta(minutes=6))
        r = row(9010, "TASK-3478", 351)
        r["created_by"] = {"id": 294, "full_name": "YULDOSHOVA SHAXNOZA XAMDILLAYEVNA"}
        group_tasks.scan(FakeList([r]))
        self.assertEqual(Task.objects.get(prbc_id=9010).sync["question"], q.pk)

    def test_old_unlinked_copy_without_creator_is_reread_once(self):
        from support.models import TgUser
        agent = TgUser.objects.create(tg_id=7702, name="Шахноза Юлдошова")
        q = self.q(342, "")
        Message.objects.filter(pk=q.pk).update(user=agent, created_at=timezone.now() - timedelta(minutes=6))
        r = row(9011, "TASK-3478", 351)
        Task.objects.create(prbc_id=9011, code="TASK-3478", title="x", kind="group", prbc_updated_at=r["updated_at"],
                            sync={"tg_chat": -100300, "tg_topic": 32, "tg_msg": 351, "question": None, "creator": ""})  # prod holati
        full = {**r, "created_by": {"id": 294, "full_name": "YULDOSHOVA SHAXNOZA XAMDILLAYEVNA"}}
        lst = dict(r)
        lst.pop("telegram_source")
        fake = FakeList([lst], full={9011: full})
        group_tasks.scan(fake)
        self.assertEqual(Task.objects.get(prbc_id=9011).sync["question"], q.pk)
        self.assertEqual(fake.gets.count("/tasks/9011/"), 1)

    def test_foreign_chat_or_our_task_ignored_and_report_line(self):
        group_tasks.scan(FakeList([row(9003, "TASK-1", 5, chat="999999")]))               # boshqa chat
        self.assertFalse(Task.objects.filter(prbc_id=9003).exists())
        Task.objects.create(prbc_id=9004, code="TASK-2", title="biz", kind=Task.OURS)
        group_tasks.scan(FakeList([row(9004, "TASK-2", 5)]))
        self.assertEqual(Task.objects.get(prbc_id=9004).kind, Task.OURS)                 # biz yaratgan — tegilmaydi
        group_tasks.scan(FakeList([row(9005, "TASK-3476", 7), row(9006, "TASK-3477", 8, assignees=[
            {"user": {"id": 5, "full_name": "SAIDABROR"}, "role": "assignee"}])]))
        lines = control_report._group_task_lines()
        self.assertIn("Ijrochisiz PRBC vazifalari (guruhdan):</b> 1 —", lines[0])
        self.assertIn("TASK-3476", lines[0])
        self.assertNotIn("TASK-3477", lines[0])

    def test_list_without_source_reads_details_only_for_group_projects_once(self):
        Group.objects.filter(pk=self.group.pk).update(title="J&J-JOHNSON ROP")
        r = row(9007, "TASK-3479", 7)
        src = dict(r)
        r.pop("telegram_source")
        other = {**row(9008, "TASK-9", 8), "project": {"id": 1, "name": "IT bo'limi"}}
        other.pop("telegram_source")
        nogroup = {**row(9009, "TASK-10", 9), "telegram_source": None}
        lst = dict(nogroup)
        lst.pop("telegram_source")
        fake = FakeList([r, other, lst], full={9007: src, 9009: nogroup})
        from django.core.cache import cache
        cache.clear()
        self.assertEqual(group_tasks.scan(fake), 1)
        self.assertEqual(fake.gets.count("/tasks/9007/"), 1)
        self.assertNotIn("/tasks/9008/", fake.gets)                                       # boshqa loyiha — o'qilmaydi
        self.assertEqual(fake.gets.count("/tasks/9009/"), 1)
        group_tasks.scan(fake)                                                            # ikkinchi aylanish — qayta o'qilmaydi
        self.assertEqual((fake.gets.count("/tasks/9007/"), fake.gets.count("/tasks/9009/")), (1, 1))
