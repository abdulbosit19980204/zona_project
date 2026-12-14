"""AI sarfi: Claude akkauntlari va qurilmalarning token sarfi. Faqat yangi jadvallar (aiusage_*).

Qurilma xom so'rov emas, soatlik yig'indi yuboradi (UsageHour). Prompt, javob, fayl mazmuni, OAuth token hech qachon saqlanmaydi.
"""
import uuid

from django.conf import settings
from django.db import models


class ClaudeAccount(models.Model):
    PLANS = [("team_standard", "Team Standard"), ("team_premium", "Team Premium"), ("pro", "Pro"), ("max", "Max"), ("ultra", "Ultra"),
             ("enterprise", "Enterprise"), ("api", "API")]
    email = models.CharField(max_length=200, unique=True)
    account_uuid = models.CharField(max_length=64, blank=True, db_index=True)
    organization_uuid = models.CharField(max_length=64, blank=True)
    organization_name = models.CharField(max_length=200, blank=True)
    plan = models.CharField(max_length=16, choices=PLANS, blank=True)
    monthly_cost_usd = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    billing = models.CharField(max_length=8, choices=[("monthly", "Oylik"), ("yearly", "Yillik")], default="monthly")
    renew_on = models.DateField(null=True, blank=True)
    person = models.ForeignKey("prbc.Person", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    weekly_new_token_limit = models.BigIntegerField(null=True, blank=True)  # taxminiy, admin o'zgartiradi
    is_active = models.BooleanField(default=True)
    note = models.CharField(max_length=300, blank=True)
    # qo'lda ro'yxat: kimga berilgan va holati (sinovda — administrator o'zi tekshirmoqda; yopilgan — endi ishlatilmaydi)
    holder = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="claude_accounts")
    # zaxira foydalanuvchilar: asosiy egasi bo'lmaganda shu akkauntni almashtirib ishlatadiganlar (bitta tarif, bitta limit)
    backups = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="claude_backup_accounts")
    stage = models.CharField(max_length=8, default="active", choices=[("test", "Sinovda"), ("active", "Faol"), ("closed", "Yopilgan")])
    manual = models.BooleanField(default=False)  # administrator qo'lda qo'shgan (agent hali ko'rmagan bo'lishi mumkin)
    # claude.ai limiti (Claude Code status satri beradi): haftalik va 5 soatlik foiz, yangilanish vaqti
    week_pct = models.FloatField(null=True, blank=True)
    week_resets_at = models.DateTimeField(null=True, blank=True)
    five_pct = models.FloatField(null=True, blank=True)
    five_resets_at = models.DateTimeField(null=True, blank=True)
    limits_at = models.DateTimeField(null=True, blank=True)
    limits_source = models.CharField(max_length=8, blank=True)  # status (Claude Code) / manual (claude.ai dan qo'lda)
    # haqiqiy foizdan hisoblangan haftalik limit (API narxi ekvivalentida): foiz = shu haftadagi sarf / limit
    week_limit_usd = models.FloatField(null=True, blank=True)
    # Claude Code ~/.claude.json dan: tarif turi va limit darajasi (masalan claude_max / default_claude_max_20x), haftalik taqsimot
    org_type = models.CharField(max_length=40, blank=True)
    rate_tier = models.CharField(max_length=60, blank=True)
    usage_breakdown = models.JSONField(null=True, blank=True)  # [{key: claude_code|chat|cowork|other, percent}]
    first_seen = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["email"]


class Device(models.Model):
    PENDING, ACTIVE, REVOKED = "pending", "active", "revoked"
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    hostname = models.CharField(max_length=200, blank=True)
    os_user = models.CharField(max_length=120, blank=True)
    os = models.CharField(max_length=120, blank=True)  # «Windows 11 Pro 10.0.26300», «macOS 26.1»
    platform = models.CharField(max_length=8, blank=True)  # windows / mac
    machine_guid = models.CharField(max_length=80, blank=True, db_index=True)
    serial = models.CharField(max_length=120, blank=True, db_index=True)
    model_name = models.CharField(max_length=200, blank=True)
    person = models.ForeignKey("prbc.Person", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    inv_item = models.ForeignKey("inventory.Item", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")  # ishlatilmaydi (04.12)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="ai_devices")
    # boshqa xodim shu kompyuterni o'z kodi bilan ulasa: egasi darhol almashmaydi, taklif turadi (yangi xodim yoki admin tasdiqlaydi)
    pending_owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    account = models.ForeignKey(ClaudeAccount, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")  # hozir kirilgan akkaunt
    account_seen_at = models.DateTimeField(null=True, blank=True)
    token_hash = models.CharField(max_length=128, blank=True, db_index=True)
    status = models.CharField(max_length=8, default=PENDING, choices=[(PENDING, "Kutilmoqda"), (ACTIVE, "Faol"), (REVOKED, "Bekor qilingan")])
    agent_version = models.CharField(max_length=40, blank=True)
    otel_enabled = models.BooleanField(default=False)
    log_until = models.DateTimeField(null=True, blank=True)  # agent shu vaqtgacha loglarni o'qib bo'lgan
    diag = models.JSONField(default=dict, blank=True)  # agent o'z-o'zini tekshiruvi (1.3.1+): Claude papkasi, akkaunt, loglar soni, oxirgi xato
    diag_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    last_ip = models.GenericIPAddressField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["hostname", "os_user"]


class EnrollCode(models.Model):
    code_hash = models.CharField(max_length=128, unique=True)
    person = models.ForeignKey("prbc.Person", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    inv_item = models.ForeignKey("inventory.Item", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    platform = models.CharField(max_length=8, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    device = models.ForeignKey(Device, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)


class ModelPrice(models.Model):
    """1M token uchun USD. Model nomidagi kalit so'z bo'yicha (masalan «opus», «sonnet-5-5»): eng uzun mos keladigani."""
    match = models.CharField(max_length=80, unique=True)
    input = models.DecimalField(max_digits=9, decimal_places=4)
    output = models.DecimalField(max_digits=9, decimal_places=4)
    cache_write_5m = models.DecimalField(max_digits=9, decimal_places=4)
    cache_write_1h = models.DecimalField(max_digits=9, decimal_places=4)
    cache_read = models.DecimalField(max_digits=9, decimal_places=4)
    note = models.CharField(max_length=200, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class UsageHour(models.Model):
    """1 soat × qurilma × akkaunt × model × manba. Hisobotda OTel ustun, log faqat OTel yo'q soatni to'ldiradi."""
    OTEL, LOG = "otel", "log"
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="usage")
    account = models.ForeignKey(ClaudeAccount, null=True, on_delete=models.SET_NULL, related_name="usage")
    hour = models.DateTimeField()  # UTC, soatga yaxlitlangan
    model = models.CharField(max_length=80)
    source = models.CharField(max_length=4, choices=[(OTEL, "OpenTelemetry"), (LOG, "Lokal log")])
    input = models.BigIntegerField(default=0)
    output = models.BigIntegerField(default=0)
    cache_write = models.BigIntegerField(default=0)  # 5 daqiqalik + 1 soatlik birga
    cache_write_1h = models.BigIntegerField(default=0)
    cache_read = models.BigIntegerField(default=0)
    requests = models.IntegerField(default=0)
    cost_usd = models.DecimalField(max_digits=12, decimal_places=6, default=0)
    active_seconds = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["device", "account", "hour", "model", "source"], name="aiusage_hour_key")]
        indexes = [models.Index(fields=["hour"], name="aiusage_hour"), models.Index(fields=["device", "hour"], name="aiusage_dev_hour"),
                   models.Index(fields=["account", "hour"], name="aiusage_acc_hour")]


class Audit(models.Model):
    """Kim nima qildi: akkaunt biriktirish, qurilma bekor qilish, kod yaratish."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=40)
    target = models.CharField(max_length=200, blank=True)
    data = models.JSONField(default=dict)
    at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-id"]


class OtelSeries(models.Model):
    """Cumulative OTel hisoblagichining oxirgi qiymati (delta hisoblash uchun). Standart delta rejimida ishlatilmaydi."""
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="+")
    key = models.CharField(max_length=64)
    value = models.FloatField(default=0)
    start = models.CharField(max_length=32, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["device", "key"], name="aiusage_series_key")]


class UsageSlice(models.Model):
    """Soatlik sarf bo'laklari: dim=project (Claude Code ish papkasi) yoki dim=tool (skill / MCP / subagent / oddiy suhbat)."""
    PROJECT, TOOL = "project", "tool"
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="+")
    hour = models.DateTimeField()
    dim = models.CharField(max_length=8)
    key = models.CharField(max_length=120)
    model = models.CharField(max_length=80)
    input = models.BigIntegerField(default=0)
    output = models.BigIntegerField(default=0)
    cache_write = models.BigIntegerField(default=0)
    cache_write_1h = models.BigIntegerField(default=0)
    cache_read = models.BigIntegerField(default=0)
    requests = models.IntegerField(default=0)
    cost_usd = models.DecimalField(max_digits=12, decimal_places=6, default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["device", "hour", "dim", "key", "model"], name="aiusage_slice_key")]
        indexes = [models.Index(fields=["dim", "hour"], name="aiusage_slice_dim_hour")]


class LimitSample(models.Model):
    """Akkaunt limiti tarixi (sur'at va «qachon tugaydi» bashorati uchun). Soatiga ko'pi bilan bittadan."""
    account = models.ForeignKey(ClaudeAccount, on_delete=models.CASCADE, related_name="+")
    at = models.DateTimeField()
    week_pct = models.FloatField(null=True)
    five_pct = models.FloatField(null=True)
    week_resets_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [models.Index(fields=["account", "at"], name="aiusage_limit_acc_at")]


class DeviceInventory(models.Model):
    """Qurilmadagi Claude muhiti: skill, plugin, MCP, agent, buyruq, rejalashtirilgan vazifa, hook, loyiha, ochiq sessiyalar, sozlamalar.
    Agent faqat o'zgargan bo'limlarni yuboradi (har bo'lim xeshi). Matn: nomlar va qisqa tavsiflar; suhbat matni va kalitlar yo'q."""
    device = models.OneToOneField(Device, on_delete=models.CASCADE, related_name="inventory")
    sections = models.JSONField(default=dict)
    hashes = models.JSONField(default=dict)
    changed = models.JSONField(default=dict)  # bo'lim -> oxirgi o'zgargan vaqt
    updated_at = models.DateTimeField(auto_now=True)


class ClaudeSession(models.Model):
    """Claude Code sessiyasi (log bo'yicha): loyiha, akkaunt, vaqt oralig'i, token. Agent o'zgargan sessiyalarni to'liq jami bilan yuboradi."""
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="sessions")
    session_id = models.CharField(max_length=64)
    account = models.ForeignKey(ClaudeAccount, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    project = models.CharField(max_length=120, blank=True)
    entrypoint = models.CharField(max_length=40, blank=True)
    first_at = models.DateTimeField()
    last_at = models.DateTimeField(db_index=True)
    requests = models.IntegerField(default=0)
    input = models.BigIntegerField(default=0)
    output = models.BigIntegerField(default=0)
    cache_write = models.BigIntegerField(default=0)
    cache_read = models.BigIntegerField(default=0)
    cost_usd = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    models_used = models.JSONField(default=dict)  # model -> yangi token
    tools = models.JSONField(default=dict)  # chat / subagent / skill:x / mcp:y -> yangi token

    class Meta:
        constraints = [models.UniqueConstraint(fields=["device", "session_id"], name="aiusage_session_key")]


class PlanPrice(models.Model):
    """Claude tariflari va narxlari (claude.com/pricing, soliqsiz). Administrator o'zgartiradi; NDS — AiConfig.vat_pct."""
    key = models.CharField(max_length=16, unique=True)  # ClaudeAccount.PLANS kaliti
    name = models.CharField(max_length=60)
    monthly_usd = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)  # oylik to'lovda
    annual_monthly_usd = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)  # yillik to'lovda, oyiga
    usage_x = models.FloatField(null=True, blank=True)  # haftalik limit, Pro = 1
    per_seat = models.BooleanField(default=False)
    note = models.CharField(max_length=200, blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "key"]


class AiConfig(models.Model):
    """Bitta qator: AI sarfi sozlamalari."""
    vat_pct = models.DecimalField(max_digits=5, decimal_places=2, default=12)  # O'zbekiston QQS (NDS)
    prices_checked_at = models.DateField(null=True, blank=True)

    @classmethod
    def get(cls):
        return cls.objects.get_or_create(pk=1)[0]


class AccountSpan(models.Model):
    """Qurilmada qaysi Claude akkaunti qachondan qachongacha ishlatilgani (egasi 09.12: «akkauntlarni almashtirib ishlatgan to'liq tarix»).
    Manba: agentning akkaunt tarixi (har ishga tushishda hozirgi akkaunt, almashganda yangi yozuv) va heartbeat. `end` — shu akkaunt
    oxirgi marta ko'rilgan vaqt (keyingi akkauntga o'tilgan bo'lsa — o'sha vaqt)."""
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="spans")
    account = models.ForeignKey(ClaudeAccount, null=True, blank=True, on_delete=models.SET_NULL, related_name="spans")
    start = models.DateTimeField(db_index=True)
    end = models.DateTimeField()
    source = models.CharField(max_length=8, default="agent")  # agent (qurilma tarixi) / beat (heartbeat)

    class Meta:
        ordering = ["-start"]
        indexes = [models.Index(fields=["device", "start"], name="aiusage_span_dev_start"),
                   models.Index(fields=["account", "start"], name="aiusage_span_acc_start")]


class AccountSeen(models.Model):
    """Akkaunt qayerda ko'ringan (egasi 14.12: «qaysi qurilma, IP manzillari — hammasini yozib ketsin, shunga qarab aniqlab olish»):
    qurilma × manba × IP — birinchi / oxirgi marta va necha marta. Manba: cli (Claude Code'da kirilgan), desktop (desktop ilovada kirilgan),
    plan (desktop limit foizi), history (qurilmadagi almashish tarixi), log (sarf qatori)."""
    account = models.ForeignKey(ClaudeAccount, on_delete=models.CASCADE, related_name="seen")
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="+")
    source = models.CharField(max_length=8)
    ip = models.GenericIPAddressField(null=True, blank=True)
    first_at = models.DateTimeField()
    last_at = models.DateTimeField()
    count = models.IntegerField(default=1)

    class Meta:
        ordering = ["-last_at"]
        constraints = [models.UniqueConstraint(fields=["account", "device", "source", "ip"], name="aiusage_seen_key")]
