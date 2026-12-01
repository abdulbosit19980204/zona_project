"""Og'ir Excel ishi alohida jarayonda (sayt worker'i band bo'lmaydi): manage.py nsi_job '{"job": "import", ...}'."""
import json

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from nsi import xls


def execute(a):
    try:
        if a["job"] == "import":
            user = get_user_model().objects.filter(pk=a.get("user")).first()
            return xls.run_import(a["path"], a["filename"], user, bool(a.get("apply")))
        if a["job"] == "original":
            return {"name": xls.run_original(a["kind"], a["sections"], a["out"])}
        return {"name": xls.run_export(a["kind"], a["sections"], a["out"])}
    except xls.ImportError_ as e:
        return {"error": str(e)}
    except Exception as e:  # noqa: BLE001 — buzilgan fayl: foydalanuvchiga tushunarli xabar
        import logging
        logging.getLogger(__name__).exception("nsi_job")
        return {"error": f"Faylni o'qib bo'lmadi ({type(e).__name__})."}


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("args_json")

    def handle(self, *args, args_json, **kw):
        self.stdout.write("NSI_RESULT " + json.dumps(execute(json.loads(args_json)), ensure_ascii=True, default=str))
