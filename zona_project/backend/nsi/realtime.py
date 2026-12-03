"""NSI jonli kanali: ws/nsi/ — har bo'lim alohida guruh (faqat ruxsati borlar oladi).

{"type": "item", section, id, version, status, by} — qaror; {"type": "focus", section, id, user} — kim nimani ochgan.
"""
from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from channels.layers import get_channel_layer
from django.db import transaction


@database_sync_to_async
def _allowed(user):
    from .access import sections_of
    return sections_of(user)


class NsiConsumer(AsyncJsonWebsocketConsumer):
    sections = ()

    async def connect(self):
        user = self.scope.get("user")
        if not (user and user.is_authenticated):
            await self.close(code=4401)
            return
        from zona.modules import enabled
        if not enabled("nsi"):
            await self.close(code=4403)
            return
        self.sections = await _allowed(user)
        if not self.sections:
            await self.close(code=4403)
            return
        self.who = user.get_full_name() or user.get_username()
        for s in self.sections:
            await self.channel_layer.group_add(f"nsi_{s}", self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        for s in self.sections:
            await self.channel_layer.group_discard(f"nsi_{s}", self.channel_name)

    async def receive_json(self, content, **kwargs):
        t = content.get("type")
        if t == "ping":
            self.sections = await _allowed(self.scope["user"])  # ruxsat olinsa — keyingi ping'da to'xtaydi
            if not self.sections:
                await self.close(code=4403)
                return
            for s in self.sections:
                await self.channel_layer.group_add(f"nsi_{s}", self.channel_name)
            await self.send_json({"type": "pong"})
        elif t == "focus" and content.get("section") in self.sections:
            await self.channel_layer.group_send(f"nsi_{content['section']}", {"type": "nsi.message", "payload": {
                "type": "focus", "section": content["section"], "id": int(content.get("id") or 0), "user": self.who,
                "uid": self.scope["user"].pk}})

    async def nsi_message(self, message):
        if message["payload"].get("section") in self.sections:
            await self.send_json(message["payload"])


def broadcast(section, payload):
    layer = get_channel_layer()
    if layer is None:
        return

    def send():
        try:
            async_to_sync(layer.group_send)(f"nsi_{section}", {"type": "nsi.message", "payload": {"section": section, **payload}})
        except Exception:  # noqa: BLE001 — jonli yangilanish ixtiyoriy
            pass
    transaction.on_commit(send)
