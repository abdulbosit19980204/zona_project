"""AN39 (d)–(g), PM 15.12: agent guruhdan PRBC'ning o'z /vazifa'si bilan ochgan, ijrochisiz YANGI vazifa — (d) matnda @ichki xodim
(TASK-3909 «… @StargroupSaid» → Saidabror); (e) toifa egasi ichki xodim (TASK-3922 «акция для аптек не работает» → Saidabror);
(f) bir muallifning 10 daqiqa ichidagi o'xshash vazifasi (TASK-3923) — asosiysiga izoh, o'zi bekor; (g) Pro-target ishi (COSMOPROF
«udalet qilish kerak lokatsiyani» — vizit) — ijrochi qo'yilmaydi, hisobotda «Pro-target uchun». Eski vazifaga tegilmaydi.
Skaner guruhga bog'langan loyihani ham ko'radi (COSMOPROF-EVELIN ROP → «COSMOPROF ROP»)."""
from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from support import control_report
from support.models import Bot, Group, Settings
from zona.models import Department, Member

from . import group_tasks
from .models import Connection, Person, Task

STATUSES = [{"id": 1, "project": 41, "name": "New", "category": "new", "is_default": True},
            {"id": 2, "project": 41, "name": "In Progress", "category": "in_progress"},
            {"id": 3, "project": 41, "name": "Done", "category": "done"},
            {"id": 4, "project": 41, "name": "Cancelled", "category": "cancelled"}]
CHAT = -1003811871401


class Fake:
    def __init__(self):
        self.full, self.comments, self.posts, self.patches, self.listed = {}, [], [], [], []

    def get(self, path, params=None):
        return self.full[int(path.strip("/").split("/")[-1])]

    def post(self, path, body=None):
        tid = int(path.strip("/").split("/")[1])
        self.posts.append((tid, body))
        self.full[tid]["assignees"] = [{"user": {"id": body["user_id"], "full_name": f"User {body['user_id']}"}, "role": "assignee"}]
        return {}

    def patch(self, path, body=None):
        tid = int(path.strip("/").split("/")[-1])
        self.patches.append((tid, body))
        s = next(x for x in STATUSES if x["id"] == body["status"])
        self.full[tid]["status"] = {"id": s["id"], "name": s["name"], "category": s["category"]}
        return {}

    def request(self, method, path, body=None):
        return {}

    def comment(self, tid, text):
        self.comments.append((tid, text))

    def pages(self, path, params=None, max_pages=200, stop=None):
        if path == "/task-statuses/":
            yield from STATUSES
            return
        yield from self.listed


class Base(TestCase):
    def setUp(self):
        dep = Department.objects.create(name="IT")
        self.said = Member.objects.create(name="Saidabror", role="Op", department=dep, level="L1", telegram="StargroupSaid")
        self.pt = Member.objects.create(name="Pro-target", role="P", department=dep, level="EXT", is_team=True)
        Person.objects.create(prbc_user=51, full_name="SAID ABROR", name_key="said abror", in_roster=True, member=self.said)
        Settings.load()
        Settings.objects.update(category_owners={"promo": self.said.pk, "visit": self.pt.pk})
        from support import engine
        engine._PEOPLE_IDX.update(at=0.0, rows=[])
        bot = Bot.objects.create(name="S")
        self.g = Group.objects.create(bot=bot, chat_id=CHAT, title="COSMOPROF-EVELIN ROP")
        conn = Connection.get()
        conn.group_projects = {str(self.g.pk): 41}
        conn.save()
        self.fake = Fake()
        self.n = 0

    def task(self, title, creator="XOLBOYEVA DILSHODA", minutes_ago=1, description=""):
        self.n += 1
        pid = 4000 + self.n
        at = timezone.now() - timedelta(minutes=minutes_ago)
        self.fake.full[pid] = {"id": pid, "code": f"TASK-{3880 + self.n}", "title": title, "description": description,
                               "status": {"name": "New", "category": "new"}, "project": {"id": 41, "name": "COSMOPROF ROP"},
                               "assignees": [], "created_at": at.isoformat()}
        return Task.objects.create(prbc_id=pid, code=f"TASK-{3880 + self.n}", title=title, kind=group_tasks.GROUP,
                                   status_category="new", status_name="New", project_id=41, prbc_created_at=at,
                                   sync={"creator": creator, "tg_chat": CHAT, "tg_msg": 1000 + self.n})


class RouteTests(Base):
    def test_mention_category_dup_ext_and_old(self):
        a = self.task("подключите акцияю на салфетки @StargroupSaid", creator="TAJIYEVA DILNOZA", minutes_ago=30)
        b = self.task("акция для аптек не работает", creator="TAJIYEVA DILNOZA", minutes_ago=20)
        c = self.task("акция для аптек не работает", creator="TAJIYEVA DILNOZA", minutes_ago=19)
        d = self.task("udalet qilish kerak lokatsiyani", minutes_ago=5)
        e = self.task("Кушилмаяпти", minutes_ago=4)
        old = self.task("акция не работает", creator="BOSHQA", minutes_ago=24 * 60)
        self.assertEqual(group_tasks.route(self.fake), 5)
        for t in (a, b, c, d, e, old):
            t.refresh_from_db()
        self.assertEqual((a.sync["routed"], b.sync["routed"]), ("assigned", "assigned"))
        self.assertEqual({tid for tid, _b in self.fake.posts}, {a.prbc_id, b.prbc_id})
        self.assertIn("matnda @", a.sync["assignee_why"])
        self.assertIn("toifa egasi (promo)", b.sync["assignee_why"])
        self.assertEqual((c.sync["routed"], c.sync["dup_of"], c.status_category), ("dup", b.code, "cancelled"))
        self.assertTrue(any(tid == b.prbc_id and c.code in txt for tid, txt in self.fake.comments))
        self.assertEqual((d.sync["routed"], d.sync["ext"], d.assignee), ("ext", "Pro-target", ""))
        self.assertEqual(e.sync["routed"], "none")
        self.assertNotIn("routed", old.sync)  # eski vazifaga tegilmaydi
        self.assertEqual(group_tasks.route(self.fake), 0)  # bir marta
        lines = "".join(control_report._group_task_lines())
        self.assertIn("Pro-target uchun", lines)
        self.assertIn(d.code, lines.split("Pro-target uchun")[1])
        self.assertNotIn(c.code, lines)

    def test_scan_sees_group_project_with_other_name(self):
        pid = 4100
        full = {"id": pid, "code": "TASK-3880", "title": "udalet qilish kerak lokatsiyani", "description": "",
                "status": {"name": "New", "category": "new"}, "project": {"id": 41, "name": "COSMOPROF ROP"}, "assignees": [],
                "created_at": timezone.now().isoformat(), "updated_at": timezone.now().isoformat(),
                "created_by": {"id": 82, "full_name": "XOLBOYEVA DILSHODA"},
                "telegram_source": {"group_title": "COSMOPROF-EVELIN ROP", "message_id": 1054,
                                    "url": "https://t.me/c/3811871401/12/1054"}}
        self.fake.full[pid] = full
        self.fake.listed = [{k: v for k, v in full.items() if k != "telegram_source"}]
        with mock.patch("django.core.cache.cache.get", return_value=None):
            self.assertEqual(group_tasks.scan(self.fake), 1)
        self.assertTrue(Task.objects.filter(prbc_id=pid, kind=group_tasks.GROUP).exists())
