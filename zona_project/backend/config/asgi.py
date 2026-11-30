"""ASGI: HTTP (Django) + WebSocket (Channels). runserver (daphne) va ishlab chiqarish shu faylni ishlatadi:
    daphne -b 0.0.0.0 -p 8000 config.asgi:application
"""
import logging
import os
import re

from django.core.asgi import get_asgi_application


class MaskTokenFilter(logging.Filter):
    """Kirish jurnalida (uvicorn / gunicorn access) so'rov manzilidagi token yashiriladi: «/ws/events/?token=…» → «token=***»
    (WebSocket ulanishi tokenni query'da yuboradi; jurnalni ko'rgan kishi 30 daqiqa ichida undan foydalana olmasin)."""
    RX = re.compile(r"((?:access_)?token=)[^&\s\"']+")

    def mask(self, value):
        return self.RX.sub(lambda m: m.group(1) + "***", value) if isinstance(value, str) else value

    def filter(self, record):
        if isinstance(record.args, tuple):
            record.args = tuple(self.mask(a) for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: self.mask(v) for k, v in record.args.items()}
        record.msg = self.mask(record.msg)
        return True


# WebSocket qatorini («… "WebSocket /ws/events/?token=…" [accepted] / 403») uvicorn «uvicorn.error» logger'i yozadi (PM 30.11 14:15)
for _name in ("uvicorn.access", "uvicorn.error", "gunicorn.access", "gunicorn.error"):
    logging.getLogger(_name).addFilter(MaskTokenFilter())

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django_app = get_asgi_application()  # modellar yuklanishi uchun avval

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402

from zona.routing import websocket_urlpatterns  # noqa: E402

application = ProtocolTypeRouter({
    "http": django_app,
    "websocket": AllowedHostsOriginValidator(URLRouter(websocket_urlpatterns)),
})
