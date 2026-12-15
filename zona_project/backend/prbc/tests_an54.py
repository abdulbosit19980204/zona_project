"""AN54 (a) / (f) (PM 09.12–11.12): 29857, 30064, 30091 — PRBC jonli tekshiruvi «raqam boshqa akkauntga bog'langan … avtomatik bog'lab
bo'lmaydi … IT mutaxassisi ko'rib chiqadi» bilan tugagan: savol `escalated`, toifa bo'sh, handler yo'q, vazifa yo'q (Xusniddin 35 daqiqadan
keyin o'zi yozgach ochilgan). Endi: toifa login, mas'ul — kirish toifasi egasi (Xusniddin), vazifa darhol (sabab `prbc-check`)."""
from support.models import Message, Settings, SupportTask
from support.tests import group_msg
from zona.models import Member

from . import tests_binding as tb
from .models import Connection


class PrbcCheckTaskTests(tb.FlowBase):
    def setUp(self):
        super().setUp()
        Settings.objects.update(ai_enabled=False, ai_primary=False)
        Connection.objects.update_or_create(pk=1, defaults={"enabled": True, "phone": "998900000000",
                                                            "password_enc": tb.encrypt("x"), "auto_actions": dict(tb.CORE)})
        self.p = tb.FakeHr()
        for target in ("prbc.binding.make_client", "prbc.access.make_client"):
            patcher = tb.mock.patch(target, return_value=self.p)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.xus = Member.objects.create(name="Xusniddin", role="IT", level="L1", telegram="ganiyevxusniddin")
        st = Settings.load()
        st.category_owners, st.tasks_enabled, st.task_all_escalated = {"login": self.xus.pk}, True, True
        st.save()
        Connection.objects.filter(pk=1).update(auto_actions={})

    def test_escalated_card_gets_login_owner_and_task(self):
        self.h().handle(group_msg(1, tb.TG, "This number belongs to another PRBC account"))
        q = Message.objects.get(kind=Message.QUESTION)
        self.assertEqual((q.status, q.category), (Message.ESCALATED, "login"))
        st = SupportTask.objects.filter(message=q).first()
        self.assertIsNotNone(st)
        self.assertTrue(st.reason.startswith("prbc-check:Xusniddin"), st.reason)
