from django.apps import AppConfig


class ZonaConfig(AppConfig):
    name = "zona"
    label = "zona"
    verbose_name = "Responsibility Architecture"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from . import signals  # noqa: F401 — WebSocket tarqatish signallari
        from . import net
        net.install()  # AN40 (2): Telegram va PRBC — IPv4 (server IPv6 ulanishi davriy uziladi)
