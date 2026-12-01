"""NSI tozalash: Бух ↔ ДМС ma'lumotnomalarini solishtirish. Faqat yangi jadvallar (nsi_*); 1C ga hech narsa yozilmaydi."""
from django.conf import settings
from django.db import models


class Batch(models.Model):
    """Yuklangan Excel fayl (asl nusxasi diskda: eksport shu ko'rinishda qaytariladi)."""

    kind = models.CharField(max_length=8)  # wh / goods / units / dups
    filename = models.CharField(max_length=200)
    path = models.CharField(max_length=400)
    stats = models.JSONField(default=dict)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


class Item(models.Model):
    """Bitta qaror: tovar juftligi, ombor, birlik yoki dubl guruhi (guruh — bitta yozuv, kartalari data.cards da)."""

    OPEN, DONE, LATER, RECHECK = "open", "done", "later", "recheck"
    STATUSES = [(OPEN, "Qilinmagan"), (DONE, "Qilingan"), (LATER, "Keyinroq"), (RECHECK, "Qayta ko'rish")]

    section = models.CharField(max_length=14)
    key = models.CharField(max_length=160)
    title = models.CharField(max_length=300, blank=True)
    data = models.JSONField(default=dict)
    search = models.TextField(blank=True)  # kichik harfda: kod, nom, artikul
    brand = models.CharField(max_length=120, blank=True)
    issue = models.CharField(max_length=60, blank=True)  # «Что проверить» turi
    need = models.BooleanField(default=False)  # qo'lda ko'rish shart
    weight = models.FloatField(default=0)  # qoldiq: kattasi birinchi
    row = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)  # oxirgi importda bor
    covered = models.BooleanField(default=False, db_default=False)  # dubl guruhi ichida ko'rsatiladi — alohida chiqmaydi
    cards = models.PositiveSmallIntegerField(default=1, db_default=1)  # nechta kartani birlashtiradi
    status = models.CharField(max_length=8, choices=STATUSES, default=OPEN)
    verdict = models.CharField(max_length=16, blank=True)
    answer = models.JSONField(default=dict)
    comment = models.CharField(max_length=500, blank=True)
    version = models.PositiveIntegerField(default=0)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["section", "key"], name="nsi_item_key")]
        indexes = [models.Index(fields=["section", "active", "status", "-need", "-weight", "id"], name="nsi_item_queue"),
                   models.Index(fields=["section", "active", "issue"], name="nsi_item_issue"),
                   models.Index(fields=["section", "active", "brand"], name="nsi_item_brand")]


class History(models.Model):
    """O'zgarishlar tarixi: hech qachon o'chirilmaydi. Bekor qilish ham yangi yozuv."""

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="history")
    section = models.CharField(max_length=14)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=10)  # decide / bulk / auto / undo / import
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
    bulk = models.CharField(max_length=32, blank=True, db_index=True)
    undone = models.BooleanField(default=False)
    at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["section", "-id"], name="nsi_hist_section"),
                   models.Index(fields=["user", "-id"], name="nsi_hist_user")]


class Ref(models.Model):
    """Tanlash ro'yxatlari: DMS va Бух tovarlari, Бух omborlari, bo'linmalari."""

    kind = models.CharField(max_length=10)  # dms / star / supp / wh_star / wh_supp / dep_star / dep_supp
    code = models.CharField(max_length=40, blank=True)
    name = models.CharField(max_length=300)
    extra = models.JSONField(default=dict)
    search = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["kind", "code", "name"], name="nsi_ref_key")]


class Access(models.Model):
    MANAGER, EDITOR, VIEWER = "manager", "editor", "viewer"
    LEVELS = [(MANAGER, "Boshqaruvchi"), (EDITOR, "Tozalovchi"), (VIEWER, "Kuzatuvchi")]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="nsi_access")
    level = models.CharField(max_length=8, choices=LEVELS, default=EDITOR)
    sections = models.JSONField(default=list)  # har bo'lim alohida beriladi
    note = models.CharField(max_length=200, blank=True)
    ack_at = models.DateTimeField(null=True, blank=True)  # javobgarlik ogohlantirishini qabul qilgan
    ack_version = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class Ack(models.Model):
    """Ogohlantirish qabul qilingan yozuv (matn versiyasi bilan) — o'zgarmaydi."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    version = models.PositiveSmallIntegerField()
    text = models.TextField()
    at = models.DateTimeField(auto_now_add=True)
