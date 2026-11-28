"""1C (DMS) bazasiga ulanish — FAQAT O'QISH (`tapi` HTTP-servisi). FOOD va NONFOOD — alohida yozuvlar.

Login va parolni egasi panelda o'zi kiritadi (Support bot → 1C ulanishi). Parol `zona.crypto` bilan shifrlangan holda
saqlanadi, API javobida qaytarilmaydi (faqat «o'rnatilgan»). Repo, env yoki jurnalga yozilmaydi."""
from django.db import models

DEFAULTS = {
    "food": ("FOOD", "https://dms.stargroup.uz/food"),
    "nonfood": ("NONFOOD", "https://dms.stargroup.uz/nonfood"),
}


class Connection(models.Model):
    code = models.CharField("Baza kodi", max_length=20, unique=True)
    name = models.CharField("Nomi", max_length=80, blank=True)
    base_url = models.CharField("Publikatsiya manzili", max_length=200)
    login = models.CharField("Login", max_length=120, blank=True)
    password_enc = models.TextField(blank=True)
    enabled = models.BooleanField("Yoqilgan", default=False)
    checked_at = models.DateTimeField(null=True, blank=True)
    check_ok = models.BooleanField(null=True, blank=True)
    check_ms = models.PositiveIntegerField(null=True, blank=True)
    check_error = models.CharField(max_length=300, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.CharField(max_length=150, blank=True)

    class Meta:
        ordering = ["code"]
        verbose_name = "1C ulanishi"
        verbose_name_plural = "1C ulanishlari"

    def __str__(self):
        return f"{self.name or self.code} ({self.base_url})"

    @property
    def ready(self):
        return bool(self.enabled and self.base_url and self.login and self.password_enc)

    @classmethod
    def ensure(cls):
        """FOOD va NONFOOD yozuvlari bo'lmasa — standart manzil bilan yaratiladi (o'chiq, loginsiz)."""
        for code, (name, url) in DEFAULTS.items():
            cls.objects.get_or_create(code=code, defaults={"name": name, "base_url": url})
        return cls.objects.all()
