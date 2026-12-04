import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from zona.models import Profile

from . import xls
from .models import Access, Ack, Batch, History, Item, Ref

User = get_user_model()
GOODS = ["Бренд", "Код Бух", "Наименование Бух", "Артикул Бух", "Ед. Бух", "Остаток Бух 01.11", "Код ДМС", "Наименование ДМС", "Артикул ДМС", "Ед. ДМС", "Что проверить",
         "✎ Пара верна?", "✎ Правильный код ДМС", "✎ Комментарий"]
DMS = ["База ДМС", "Код ДМС", "Наименование ДМС", "Артикул бух. ДМС", "PLU", "Ед. ДМС", "Остаток ДМС 01.11", "Бух по складу", "✎ Код товара Бух", "✎ Комментарий"]
DUP = ["Группа", "Товар ДМС (код)", "Наименование ДМС", "Код Бух", "Наименование Бух", "Ед. Бух", "Остаток Бух 01.11", "Последнее движение", "Предлагаем основную", "✎ Основная", "✎ Комментарий"]
DUPD = ["Группа", "Артикул бух.", "Код ДМС", "Наименование", "PLU", "Торговая марка", "Остаток ДМС 01.11", "✎ Дубль?", "✎ Основная", "✎ Комментарий"]


def sheet(wb, title, header_row, head, rows):
    ws = wb.create_sheet(title)
    for i in range(header_row - 1):
        ws.append([f"izoh {i}"])
    ws.append(head)
    for r in rows:
        ws.append(r)


def goods(path, change=False):
    wb = Workbook()
    del wb["Sheet"]
    sheet(wb, "Бух STAR", 6, GOODS, [
        ["B", "001", "Шампунь 400 мл", "A1", "шт", 5, "D1", "Шампунь 250 мл" if change else "Шампунь 400 мл", "A1", "шт.", "дубль в Бух (см. файл дублей)"],
        ["B", "002", "Шампунь 400мл", "A1", "шт", 1, "D1", "Шампунь 400 мл", "A1", "шт.", "дубль в Бух (см. файл дублей)"],
        ["B", "003", "Мыло", "A3", "шт", 9, None, None, None, None, "нет пары в ДМС"],
        ["C", "004", "=Крем", "A4", "шт", 0, "D4", "Крем", "A4", "шт.", None]])
    sheet(wb, "Бух SUPP", 6, GOODS, [["B", "001", "Другой", "Z", "шт", 2, "D4", "Крем", "A4", "шт.", None]])
    sheet(wb, "ДМС без пары", 5, DMS, [["food", "D9", "Вафли", "Z9", "F1", "шт.", 3, "STAR"], ["nonfood", "D9", "Тушь", "Y9", "N1", "шт.", 4, "SUPP"]])
    wb.save(path)


MERGED = ["№", "Риск", "База", "Когда объединены", "Дубль: код", "Дубль: наименование", "Дубль: остаток", "→ Основная: код", "Основная: наименование", "Почему подозрительно",
          "✎ Решение", "✎ Комментарий (Шерзод)"]


def merged(path):
    wb = Workbook()
    del wb["Sheet"]
    sheet(wb, "Проверить пары", 3, MERGED, [
        [1, "Подтверждено", "STAR", "01.12 (Операция)", "002", "Шампунь 400мл", 5, "001", "Шампунь 400 мл", "скрин", "Разные — разъединить", "вернуть"],
        [2, "Средний", "STAR", "01.12", "002", "Шампунь  400мл", 5, "001", "Шампунь 400 мл", "признак"],
        [3, "Низкий", "SUPP", "24.11", "099", "Крем", 2, "001", "Другой", "признак"],
        [4, "Низкий", "STAR", "24.11", "x1", "А", 0, "x2", "Б", "признак"]])
    wb.create_sheet("Как разъединить").append(["matn"])
    wb.save(path)


def dups(path):
    wb = Workbook()
    del wb["Sheet"]
    sheet(wb, "Бух STAR", 7, DUP, [[1, "D1", "Шампунь 400 мл", "001", "Шампунь 400 мл", "шт", 5, "2026-11-02", "да"], [1, "D1", "Шампунь 400 мл", "002", "Шампунь 400мл", "шт", 1],
                                   [2, "D4", "Крем", "010", "Крем", "шт", 5, None, "да"], [2, "D4", "Крем", "011", "Крем уп", "уп", 2]])
    sheet(wb, "Бух SUPP", 7, DUP, [[1, "D4", "Крем", "001", "Другой", "шт", 2, None, "да"], [1, "D4", "Крем", "099", "Крем", "шт", 2]])
    sheet(wb, "ДМС Food", 6, DUPD, [[1, "A", "F1", "Стойка", "P", "M", 2], [1, "A", "F2", "Стойка 2", "P", "M", 0]])
    sheet(wb, "ДМС NonFood", 6, DUPD, [[1, "A", "N1", "Кисть", "P", "M", 2], [1, "A", "N2", "Кисть 2", "P", "M", 0]])
    wb.save(path)


@override_settings(NSI_INLINE_JOBS=True)
class NsiTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.g, self.d = self.dir / "g.xlsx", self.dir / "d.xlsx"
        goods(self.g)
        dups(self.d)
        xls.run_import(str(self.g), "goods.xlsx", apply=True)
        xls.run_import(str(self.d), "dups.xlsx", apply=True)
        self.admin = User.objects.create_user("boss", password="x")
        Profile.objects.update_or_create(user=self.admin, defaults={"role": Profile.ADMIN})
        self.star = self.person("star", ["goods_star", "dup_star"])
        self.supp = self.person("supp", ["goods_supp", "dup_supp"])

    def person(self, name, sections, level=Access.EDITOR, ack=True):
        u = User.objects.create_user(name, password="x")
        Profile.objects.update_or_create(user=u, defaults={"role": Profile.NSI})
        Access.objects.create(user=u, level=level, sections=sections)
        if ack:
            Ack.objects.create(user=u, version=1, text="t")
        return u

    def api(self, user):
        c = APIClient()
        c.force_authenticate(User.objects.get(pk=user.pk))
        return c

    def it(self, section, key):
        return Item.objects.get(section=section, key=key)

    def dec(self, user, it, verdict, answer=None, comment="", version=None):
        return self.api(user).post(f"/api/nsi/items/{it.pk}/decide/", {"verdict": verdict, "answer": answer or {}, "comment": comment,
                                                                        "version": it.version if version is None else version}, format="json")

    # ------------------------------------------------------------------ dostup
    def test_sections_isolated(self):
        c = self.api(self.star)
        self.assertEqual(c.get("/api/nsi/s/goods_star/").status_code, 200)
        for s in ("goods_supp", "dup_supp", "dup_food", "wh"):
            self.assertEqual(c.get(f"/api/nsi/s/{s}/").status_code, 403)
        x = self.it("goods_supp", "001")
        self.assertEqual(c.get(f"/api/nsi/items/{x.pk}/").status_code, 404)
        self.assertEqual(self.dec(self.star, x, "yes").status_code, 404)
        self.assertEqual(set(c.get("/api/nsi/bootstrap/").data["counts"]), {"goods_star", "dup_star"})
        self.assertEqual(set(c.get("/api/nsi/stats/").data["counts"]), {"goods_star", "dup_star"})
        for u in ("/api/nsi/batches/", "/api/nsi/users/"):
            self.assertEqual(c.get(u).status_code, 403)
        self.assertEqual(c.get("/api/nsi/lookup/?kind=supp&q=").data, [])

    def test_nsi_role_closed_elsewhere(self):
        c = self.api(self.star)
        for u in ("/api/members/", "/api/support/stats/", "/api/inventory/bootstrap/"):
            self.assertIn(c.get(u).status_code, (403, 404), u)
        self.assertEqual(c.get("/api/state/").json()["members"], [])

    def test_plain_user_and_viewer(self):
        u = User.objects.create_user("plain", password="x")
        self.assertEqual(self.api(u).get("/api/nsi/bootstrap/").status_code, 403)
        v = self.person("view", ["goods_star"], Access.VIEWER)
        self.assertEqual(self.dec(v, self.it("goods_star", "004"), "yes").status_code, 403)

    def test_ack_required(self):
        u = self.person("noack", ["goods_star"], ack=False)
        x = self.it("goods_star", "004")
        r = self.dec(u, x, "yes")
        self.assertEqual((r.status_code, r.data["code"]), (403, "ack"))
        self.assertEqual(self.api(u).post("/api/nsi/ack/", {"version": 1}, format="json").status_code, 400)
        self.api(u).post("/api/nsi/ack/", {"version": 1, "agree": True}, format="json")
        self.assertEqual(self.dec(u, x, "yes").status_code, 200)
        self.assertIn("javobgar", Ack.objects.get(user=u).text)

    # ------------------------------------------------------------------ qarorlar
    def test_decide_history_conflict_undo(self):
        x = self.it("goods_star", "004")
        r = self.dec(self.star, x, "yes")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.dec(self.admin, x, "none", version=0).status_code, 403)  # ogohlantirish qabul qilinmagan
        Ack.objects.create(user=self.admin, version=1, text="t")
        r2 = self.dec(self.admin, x, "none", version=0)
        self.assertEqual(r2.status_code, 409)
        self.assertEqual(r2.data["item"]["verdict"], "yes")
        u = self.api(self.star).post("/api/nsi/undo/", {"history": r.data["history"]}, format="json")
        self.assertEqual(u.status_code, 200)
        x.refresh_from_db()
        self.assertEqual((x.status, x.verdict), ("open", ""))
        self.assertEqual(History.objects.filter(item=x).count(), 2)
        self.assertEqual(self.api(self.star).post("/api/nsi/undo/", {"history": r.data["history"]}, format="json").status_code, 404)

    def test_undo_only_own(self):
        r = self.dec(self.star, self.it("goods_star", "004"), "yes")
        other = self.person("star2", ["goods_star"])
        self.assertEqual(self.api(other).post("/api/nsi/undo/", {"history": r.data["history"]}, format="json").status_code, 404)

    def test_code_needs_name_when_ambiguous(self):
        x = self.it("goods_star", "003")
        self.assertEqual(self.dec(self.star, x, "yes").status_code, 400)
        self.assertEqual(self.dec(self.star, x, "code", {"code": "YOQ"}).status_code, 400)
        self.assertEqual(Ref.objects.filter(kind="dms", code="D9").count(), 2)
        self.assertEqual(self.dec(self.star, x, "code", {"code": "D9"}).status_code, 400)
        r = self.dec(self.star, x, "code", {"code": "D9", "name": "Тушь"})
        self.assertEqual(r.data["item"]["answer"]["name"], "Тушь")

    def test_dup_merge_closes_goods_rows(self):
        g = self.it("dup_star", "D1")
        self.assertEqual(self.dec(self.star, g, "merge", {"main": "YOQ"}).status_code, 400)
        self.assertEqual(self.dec(self.star, g, "merge", {"main": "001", "out": ["002"]}).status_code, 400)
        self.assertEqual(self.dec(self.star, g, "merge", {"main": "001"}).status_code, 200)
        for k in ("001", "002"):
            self.assertEqual((self.it("goods_star", k).status, self.it("goods_star", k).verdict), ("done", "yes"))
        self.assertEqual(self.it("goods_supp", "001").status, "open")
        g.refresh_from_db()
        self.assertEqual(self.dec(self.star, g, "reopen").status_code, 200)
        self.assertEqual(self.it("goods_star", "001").status, "open")

    def test_same_product_shown_once(self):
        c = self.api(self.star).get("/api/nsi/bootstrap/").data["counts"]
        self.assertEqual((c["goods_star"]["total"], c["dup_star"]["total"], c["dup_star"]["cards"]), (2, 2, 4))
        g = self.it("dup_star", "D1")
        self.assertEqual([x["art"] for x in g.data["cards"]], ["A1", "A1"])
        self.dec(self.star, g, "merge", {"main": "001", "out": []})
        self.assertTrue(self.it("goods_star", "002").covered)
        g.refresh_from_db()
        self.dec(self.star, g, "notdup")  # dubl emas — kartalar alohida ko'rib chiqiladi
        for k in ("001", "002"):
            x = self.it("goods_star", k)
            self.assertEqual((x.covered, x.status), (False, "open"))
        self.dec(self.star, self.it("goods_star", "001"), "yes")
        g.refresh_from_db()
        self.dec(self.star, g, "reopen")
        self.assertEqual((self.it("goods_star", "001").covered, self.it("goods_star", "002").covered), (False, True))

    def test_cluster_missing_in_file4(self):
        wb = load_workbook(self.g)
        wb["Бух STAR"].append(["C", "005", "Крем 2", "A4", "шт", 7, "D4", "Крем", "A4", "шт."])
        wb["Бух STAR"].append(["C", "006", "Тушь", "A4", "шт", 7, "D4", "Тушь NF", "A4", "шт."])  # kod bir xil, tovar boshqa
        wb.save(self.dir / "g3.xlsx")
        xls.run_import(str(self.dir / "g3.xlsx"), "g.xlsx", apply=True)
        grp = Item.objects.get(section="goods_star", key__startswith="grp|", active=True)
        self.assertEqual(sorted(x["code"] for x in grp.data["cards"]), ["004", "005"])
        self.assertEqual(self.api(self.star).get("/api/nsi/s/goods_star/").data["count"], 3)  # 003, 006, guruh
        self.assertEqual(self.dec(self.star, grp, "yes").status_code, 400)
        self.assertEqual(self.dec(self.star, grp, "merge", {"main": "005"}).status_code, 200)
        self.assertEqual(self.it("goods_star", "004").verdict, "yes")
        r = self.api(self.star).get("/api/nsi/export/goods/")
        p = self.dir / "o3.xlsx"
        p.write_bytes(r.content)
        ws = load_workbook(p)["Бух STAR"]
        self.assertEqual([ws.cell(r_, 14).value for r_ in (10, 11)], ["дубль, основная 005", "основная карточка"])
        xls.run_import(str(self.dir / "g3.xlsx"), "g.xlsx", apply=True)  # qayta import qarorni buzmaydi
        grp.refresh_from_db()
        self.assertEqual((grp.status, grp.active), ("done", True))
        self.assertTrue(self.it("goods_star", "004").covered)

    def test_dup_undo_reopens_goods(self):
        g = self.it("dup_star", "D1")
        r = self.dec(self.star, g, "merge", {"main": "001"})
        self.api(self.star).post("/api/nsi/undo/", {"history": r.data["history"]}, format="json")
        self.assertEqual(self.it("goods_star", "002").status, "open")

    def test_unit_key(self):
        self.assertEqual({xls.unit_key(u) for u in ("шт", "шт.", "Туба=1 шт.", "пачка=1 шт")}, {"шт"})
        self.assertNotEqual(xls.unit_key("пачка=5 шт."), "шт")
        self.assertNotEqual(xls.unit_key("пачка=10 шт."), xls.unit_key("шт"))
        self.assertNotEqual(xls.unit_key("пачка=0.08 килограмм"), "килограмм")

    def test_dup_units_need_coef(self):
        g = self.it("dup_star", "D4")
        self.assertEqual(self.dec(self.star, g, "merge", {"main": "010"}).status_code, 400)
        r = self.dec(self.star, g, "merge", {"main": "010", "coef": {"011": "12"}})
        self.assertEqual(r.data["item"]["answer"]["coef"], {"011": 12})
        g.refresh_from_db()
        r = self.dec(self.star, g, "merge", {"main": "010", "coef": {"011": 12}, "added": ["003"]})
        self.assertEqual(r.data["item"]["answer"]["added"], ["003"])

    def test_bulk(self):
        rows = [{"id": self.it("goods_star", k).pk, "version": 0} for k in ("001", "003", "004")]
        r = self.api(self.star).post("/api/nsi/s/goods_star/bulk/", {"verdict": "yes", "items": rows}, format="json")
        self.assertEqual((r.data["ok"], r.data["skipped_count"]), (2, 1))
        self.assertEqual(self.api(self.star).post("/api/nsi/s/goods_star/bulk/", {"verdict": "none", "items": rows}, format="json").status_code, 400)
        u = self.api(self.star).post("/api/nsi/undo/", {"bulk": r.data["bulk"]}, format="json")
        self.assertEqual(u.data["ok"], 2)
        self.assertEqual(Item.objects.filter(section="goods_star", status="done").count(), 0)

    def test_dms_skip_needs_reason(self):
        a = self.person("dms", ["goods_dms"])
        x = self.it("goods_dms", "food|D9")
        self.assertEqual(self.dec(a, x, "skip").status_code, 400)
        self.assertEqual(self.dec(a, x, "skip", comment="tester").status_code, 200)

    def test_filters(self):
        self.dec(self.star, self.it("goods_star", "004"), "yes")
        c = self.api(self.star)
        self.assertEqual(c.get("/api/nsi/s/goods_star/?status=done").data["count"], 1)
        self.assertEqual(c.get("/api/nsi/s/goods_star/?status=todo").data["count"], 1)  # 001 va 002 dubl guruhida — takrorlanmaydi
        self.assertEqual(c.get("/api/nsi/s/goods_star/?q=МЫЛО").data["count"], 1)
        self.assertEqual(c.get("/api/nsi/s/goods_star/?issue=none").data["count"], 1)
        self.assertEqual(c.get("/api/nsi/s/goods_star/?brand=C").data["count"], 1)
        self.assertEqual(c.get("/api/nsi/s/goods_star/?mine=1").data["count"], 1)

    # ------------------------------------------------------------------ 5-fayl
    def load5(self):
        merged(self.dir / "m.xlsx")
        return xls.run_import(str(self.dir / "m.xlsx"), "m.xlsx", apply=True)

    def test_merged_import(self):
        rep = self.load5()
        self.assertEqual({k: v["new"] for k, v in rep["sections"].items()}, {"merged_star": 2, "merged_supp": 1})
        m = self.it("merged_star", "002>001")
        self.assertEqual((m.status, m.verdict, m.issue, m.comment, m.data["_rows"]), ("done", "split", "r_conf", "вернуть", [4, 5]))
        self.assertIn("признак", m.data["Почему подозрительно"])
        self.assertEqual(m.data["_a"]["art"], "A1")
        self.assertEqual(self.it("dup_star", "D1").data["risk"][0]["risk"], "r_conf")
        rep = xls.run_import(str(self.dir / "m.xlsx"), "m.xlsx", apply=True)
        self.assertEqual((rep["sections"]["merged_star"]["changed"], rep["sections"]["merged_star"]["missing"]), (0, 0))

    def test_merged_clash_with_dups(self):
        self.load5()
        a = self.person("mstar", ["merged_star", "dup_star", "goods_star"])
        g, m = self.it("dup_star", "D1"), self.it("merged_star", "002>001")
        r = self.dec(a, g, "merge", {"main": "001"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("002", r.data["detail"])
        self.assertEqual(self.dec(a, m, "same").status_code, 200)
        self.assertEqual(self.dec(a, g, "merge", {"main": "001"}).status_code, 200)
        m.refresh_from_db()
        self.assertEqual(self.dec(a, m, "split").status_code, 400)
        g.refresh_from_db()
        self.assertEqual(self.dec(a, g, "reopen").status_code, 200)
        self.assertEqual(self.dec(a, m, "split").status_code, 200)
        types = {x["type"] for x in self.api(a).get(f"/api/nsi/items/{g.pk}/").data["related"]}
        self.assertIn("merged", types)

    def test_merged_unknown_and_access(self):
        self.load5()
        a = self.person("mstar", ["merged_star"])
        x = self.it("merged_star", "x1>x2")
        r = self.dec(a, x, "unknown", comment="so'rayman")
        self.assertEqual((r.data["item"]["status"], r.data["item"]["verdict"]), ("later", "unknown"))
        self.assertEqual(self.api(a).get("/api/nsi/s/merged_supp/").status_code, 403)
        self.assertEqual(self.dec(a, self.it("merged_supp", "099>001"), "same").status_code, 404)
        self.assertEqual(self.api(self.star).get("/api/nsi/original/merged/").status_code, 403)
        p = self.dir / "o5.xlsx"
        for u in ("export", "original"):  # boshqa baza qatorlari chiqmaydi
            p.write_bytes(self.api(a).get(f"/api/nsi/{u}/merged/").content)
            ws = load_workbook(p)["Проверить пары"]
            self.assertEqual([ws.cell(r_, 3).value for r_ in range(4, 8)], ["STAR", "STAR", "STAR", None], u)
        p.write_bytes(self.api(a).get("/api/nsi/export/merged/").content)
        ws = load_workbook(p)["Проверить пары"]
        self.assertEqual([ws.cell(r_, 11).value for r_ in (4, 5, 6)], ["Разные — разъединить"] * 2 + ["Не знаю"])
        self.assertEqual(ws.cell(6, 12).value, "so'rayman")
        rep = xls.run_import(str(p), "back.xlsx", apply=True)  # bitta baza fayli ikkinchisiga tegmaydi
        self.assertTrue(rep["partial"])
        self.assertTrue(self.it("merged_supp", "099>001").active)

    def test_original_bytes(self):
        self.load5()
        self.assertEqual(self.api(self.admin).get("/api/nsi/original/merged/").content, (self.dir / "m.xlsx").read_bytes())
        self.assertEqual(self.api(self.admin).get("/api/nsi/original/dups/").content, self.d.read_bytes())
        p = self.dir / "o6.xlsx"
        p.write_bytes(self.api(self.star).get("/api/nsi/original/dups/").content)
        self.assertEqual(load_workbook(p).sheetnames, ["Бух STAR"])

    # ------------------------------------------------------------------ import / eksport
    def test_reimport_keeps_and_rechecks(self):
        self.dec(self.star, self.it("goods_star", "001"), "yes")
        self.dec(self.star, self.it("goods_star", "004"), "yes")
        goods(self.dir / "g2.xlsx", change=True)
        dry = xls.run_import(str(self.dir / "g2.xlsx"), "g.xlsx")
        self.assertEqual(dry["sections"]["goods_star"]["recheck"], 1)
        self.assertEqual(self.it("goods_star", "001").status, "done")
        xls.run_import(str(self.dir / "g2.xlsx"), "g.xlsx", apply=True)
        self.assertEqual(self.it("goods_star", "001").status, "recheck")
        self.assertEqual(self.it("goods_star", "004").status, "done")

    def test_export_roundtrip(self):
        self.dec(self.star, self.it("goods_star", "004"), "yes", comment="=1+1")
        self.dec(self.star, self.it("goods_star", "003"), "code", {"code": "D9", "name": "Тушь"})
        self.dec(self.star, self.it("dup_star", "D1"), "merge", {"main": "002"})
        r = self.api(self.star).get("/api/nsi/export/goods/")
        self.assertEqual(r.status_code, 200)
        p = self.dir / "o.xlsx"
        p.write_bytes(r.content)
        wb = load_workbook(p)
        self.assertEqual(wb.sheetnames, ["Бух STAR", "Журнал"])  # boshqa bo'limlar varag'i chiqmaydi
        ws = wb["Бух STAR"]
        self.assertEqual([ws.cell(10, c).value for c in (12, 14)], ["да", "'=1+1"])
        self.assertEqual([ws.cell(9, c).value for c in (12, 13, 14)], ["нет", "D9", "Тушь"])
        self.assertEqual(ws.cell(7, 12).value, "да")  # dubl guruhidan (qator yashirin bo'lsa ham faylga yoziladi)
        r = self.api(self.star).get("/api/nsi/export/dups/")
        p.write_bytes(r.content)
        ws = load_workbook(p)["Бух STAR"]
        self.assertEqual((ws.cell(8, 10).value, ws.cell(9, 10).value), (None, "да"))
        # eksportni toza bazaga qayta yuklash qarorlarni tiklaydi
        Item.objects.filter(section="dup_star").update(status="open", verdict="", answer={})
        rep = xls.run_import(str(p), "back.xlsx", apply=True)
        self.assertEqual(rep["sections"]["dup_star"]["decisions"], 1)
        self.assertEqual(self.it("dup_star", "D1").answer["main"], "002")
        self.assertEqual(Item.objects.filter(section="dup_supp", active=True).count(), 1)  # bitta bo'lim fayli boshqalarga tegmaydi
        self.assertEqual(Batch.objects.filter(kind="dups").count(), 1)
        self.assertEqual(self.api(self.star).get("/api/nsi/export/units/").status_code, 403)

    def test_import_api(self):
        with self.settings(NSI_INLINE_JOBS=True):
            import os
            os.environ["ZONA_NSI_FILES"] = str(self.dir / "files")
            self.addCleanup(os.environ.pop, "ZONA_NSI_FILES", None)
            c = self.api(self.admin)
            f = SimpleUploadedFile("goods.xlsx", self.g.read_bytes())
            r = c.post("/api/nsi/import/", {"file": f}, format="multipart")
            self.assertEqual((r.status_code, r.data["applied"]), (200, False))
            r2 = c.post("/api/nsi/import/", {"token": r.data["token"], "filename": "goods.xlsx"}, format="json")
            self.assertEqual((r2.status_code, r2.data["applied"]), (200, True))
            self.assertEqual(c.post("/api/nsi/import/", {"token": r.data["token"]}, format="json").status_code, 400)
            self.assertEqual(c.post("/api/nsi/import/", {"token": "../../x"}, format="json").status_code, 400)
            self.assertEqual(c.post("/api/nsi/import/", {"file": SimpleUploadedFile("a.xlsx", b"zzz")}, format="multipart").status_code, 400)
            self.assertEqual(self.api(self.star).post("/api/nsi/import/", {"token": "x"}, format="json").status_code, 403)
        self.assertEqual(Batch.objects.filter(kind="goods").count(), 2)

    def test_users(self):
        c = self.api(self.admin)
        r = c.post("/api/nsi/users/", {"username": "nilufar", "level": "editor", "sections": ["dup_food"]}, format="json")
        self.assertEqual(r.status_code, 201)
        u = User.objects.get(username="nilufar")
        self.assertTrue(u.check_password(r.data["password"]))
        self.assertEqual(u.zona_profile.role, "nsi")
        self.assertNotIn("password", {k for x in c.get("/api/nsi/users/").data for k in x if x.get(k)})
        self.assertEqual(c.post("/api/nsi/users/", {"username": "abc", "level": "editor", "sections": []}, format="json").status_code, 400)
        self.assertFalse(User.objects.filter(username="abc").exists())
        self.assertEqual(c.delete(f"/api/nsi/users/{r.data['id']}/").status_code, 204)
        u.refresh_from_db()
        self.assertFalse(u.is_active)

    def test_existing_login_password_not_changed(self):
        c = self.api(self.admin)
        u = User.objects.create_user("viewer1", password="old")
        Profile.objects.update_or_create(user=u, defaults={"role": Profile.VIEWER})
        r = c.post("/api/nsi/users/", {"existing": "viewer1", "level": "viewer", "sections": ["wh"]}, format="json")
        c.patch(f"/api/nsi/users/{r.data['id']}/", {"reset": True, "active": False}, format="json")
        u.refresh_from_db()
        self.assertTrue(u.check_password("old") and u.is_active)

    def test_stats(self):
        self.dec(self.star, self.it("goods_star", "004"), "yes")
        d = self.api(self.admin).get("/api/nsi/stats/").data
        p = next(x for x in d["people"] if x["name"] == "star")
        self.assertEqual((p["decisions"], p["today"], p["done"]), (1, 1, 1))
        self.assertEqual(d["daily"][-1]["n"], 1)
        self.assertEqual(self.api(self.star).get("/api/nsi/history/").data["count"], 1)
        self.assertEqual(self.api(self.supp).get("/api/nsi/history/").data["count"], 0)
