"""PRBC takror vazifa (KOORDINATSIYA 0r, 2026-11-29): TASK-3281 = TASK-3284 — birinchi urinish PRBC'da vazifani yaratgan,
javob bizga yetmagan (timeout), ikkinchi urinish yana yaratgan. Endi qayta urinishdan oldin PRBC'da shu vazifa
qidiriladi; backfill shu odamning shu holatidagi vazifasiga takrorni bog'laydi."""
from django.utils import timezone

from support.models import Message, SupportTask

from . import control, tasks
from .client import PrbcError
from .models import Task
from .tests_control import Base, ControlPrbc


class LostReplyPrbc(ControlPrbc):
    """Birinchi create_task: PRBC'da yaratiladi, lekin javob o'rniga timeout."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fail_first = True

    def create_task(self, **kw):
        data = super().create_task(**kw)
        data["description"] = kw.get("description", "")
        data["created_at"] = timezone.now().isoformat()
        if self.fail_first:
            self.fail_first = False
            raise PrbcError("PRBC serveriga ulanib bo'lmadi: timed out")
        return data

    def get(self, path, params=None):
        if path == "/tasks/":
            want = (params or {}).get("search", "")
            return {"results": [{"id": c["id"], "code": c["code"], "title": c["title"], "created_at": c["created_at"],
                                 "status": c["status"], "project": c["project"]}
                                for c in self.created if want and want in c["title"]]}
        if path.startswith("/tasks/") and path.rstrip("/").split("/")[-1].isdigit():
            data = super().get(path, params)
            tid = int(path.rstrip("/").split("/")[-1])
            c = next((x for x in self.created if x["id"] == tid), {})
            return {**data, "description": c.get("description", "")}
        return super().get(path, params)


class LostReplyTests(Base):
    def test_no_second_task_when_first_reply_was_lost(self):
        q = self.question("Aksiya qushilmayapti")
        st = SupportTask.objects.create(message=q, assignee="", title="Aksiya", text="Savol\nHavola: https://t.me/c/1/586",
                                        link="https://t.me/c/1/586", status=SupportTask.QUEUED)
        fake = LostReplyPrbc()
        self.assertEqual(tasks.process_support_queue(self.conn, fake), 0)  # timeout — keyingi urinishga
        st.refresh_from_db()
        self.assertEqual((st.status, st.attempts), (SupportTask.QUEUED, 1))
        self.assertEqual(len(fake.created), 1)  # PRBC'da baribir yaratilgan
        self.assertEqual(tasks.process_support_queue(self.conn, fake), 1)
        st.refresh_from_db()
        self.assertEqual(len(fake.created), 1)  # ikkinchi vazifa yo'q — oldingisi topildi
        self.assertEqual(st.status, SupportTask.SENT)
        self.assertEqual(Task.objects.get(support_task=st).prbc_id, fake.created[0]["id"])

    def test_attempt_saved_before_prbc_call(self):
        q = self.question("Zakaz o'tmayapti")
        st = SupportTask.objects.create(message=q, assignee="", title="Zakaz", text="Savol", status=SupportTask.QUEUED)

        class Boom(ControlPrbc):
            def create_task(self, **kw):
                raise RuntimeError("jarayon yiqildi")
        try:
            tasks.process_support_queue(self.conn, Boom())
        except RuntimeError:
            pass
        st.refresh_from_db()
        self.assertEqual(st.attempts, 1)  # keyingi urinish — «qayta», avval PRBC tekshiriladi

    def test_other_title_or_link_not_adopted(self):
        q = self.question("Aksiya qushilmayapti")
        st = SupportTask.objects.create(message=q, assignee="", title="Aksiya", text="Savol", link="https://t.me/c/1/999",
                                        status=SupportTask.QUEUED, attempts=1)
        fake = LostReplyPrbc()
        fake.fail_first = False
        fake.created.append({"id": 8000, "code": "TASK-8000", "title": "boshqa",
                             "created_at": timezone.now().isoformat(), "description": "", "status": {"name": "New"},
                             "project": {"id": 15}, "kw": {"assignee_ids": []}})
        self.assertEqual(tasks.process_support_queue(self.conn, fake), 1)
        self.assertEqual(len(fake.created), 2)  # boshqa sarlavha — yangi vazifa ochildi


class BackfillDedupeTests(Base):
    def test_same_case_linked_not_new_task(self):
        first = self.question("1C bosa nega Protargetda korinmayapti «ASSORTI DISCOUNT MARKET 67»")
        st = SupportTask.objects.create(message=first, assignee="", title="ProTarget", text="Savol", status=SupportTask.SENT)
        again = self.question("1C bosa nega Protargetda korinmayapti «ASSORTI DISCOUNT MARKET 67»")
        Message.objects.filter(pk=again.pk).update(status=Message.ESCALATED)
        self.assertEqual(control.backfill(), 0)
        control.backfill()  # ikkinchi marta ham — takror qayta qo'shilmaydi
        st.refresh_from_db()
        self.assertEqual(st.duplicates, [again.pk])
        self.assertFalse(SupportTask.objects.filter(message=again).exists())
