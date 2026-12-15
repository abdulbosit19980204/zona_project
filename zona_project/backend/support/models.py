"""Support bot: guruhlardagi savollarga avto-javob, bilim bazasi va xodimlar javoblaridan o'rganish.

Faqat yangi jadvallar (support_*). Zona jadvallariga faqat o'qish uchun bog'lanadi (Member, TeamContact, Zone):
xodim yoki jamoa o'chirilsa, bu yerdagi bog'lanish bo'shaydi (SET_NULL), hech narsa yo'qolmaydi.
"""
from django.db import models
from django.utils import timezone

from zona.models import Member, StaffPerson, TeamContact, Zone


class Settings(models.Model):
    """Umumiy sozlamalar (bitta qator). Telegram API ID/hash — barcha botlar uchun bir xil (egasining nomida)."""

    api_id = models.CharField("Telegram API ID", max_length=20, blank=True)
    api_hash_enc = models.TextField(blank=True)
    ai_enabled = models.BooleanField("AI javoblari yoqilgan", default=False)
    ai_daily_limit = models.PositiveIntegerField("AI: kunlik so'rov limiti", default=200)
    ai_min_confidence = models.PositiveIntegerField("AI: minimal ishonch (%)", default=70)
    faq_threshold = models.PositiveIntegerField("Bazadan javob: o'xshashlik chegarasi (%)", default=72)
    route_threshold = models.PositiveIntegerField("Qoida bo'yicha javob: ishonch chegarasi (%)", default=60)
    learn_from_staff = models.BooleanField("Xodimlar javoblaridan o'rganish", default=True)
    ocr_enabled = models.BooleanField("Rasmdagi matnni o'qish (OCR)", default=True)
    media_days = models.PositiveIntegerField("O'rgatilmagan rasmlarni saqlash (kun, 0 — doim)", default=0)
    image_match = models.BooleanField("Rasm turini o'rgatilgan namunalar bo'yicha tanish", default=True)
    image_threshold = models.PositiveIntegerField("Rasm o'xshashligi chegarasi (0–64, kichik — qattiqroq)", default=10)
    image_autolabel = models.BooleanField("Xodim javobi va ishonchli moslikdan rasmni avtomatik o'rgatish", default=True)
    signature = models.CharField("Javob imzosi", max_length=120, blank=True, default="🤖 Avto-javob")
    # --- xatti-harakat (har biri yoqib/o'chiriladi) ---
    drafts_to_admin = models.BooleanField("Soya rejimi: javob taklifini admin chatiga yuborish", default=True)
    escalation_ack = models.BooleanField("Jonli: javob topilmasa guruhga «qabul qilindi» deb yozish", default=True)
    mention_responsible = models.BooleanField("Jonli: mas'ulni @ bilan belgilash", default=True)
    feedback_buttons = models.BooleanField("Jonli: javob ostida 👍/👎 tugmalari", default=True)
    notify_candidates = models.BooleanField("Yangi javob nomzodini admin chatiga yuborish (✅/❌)", default=True)
    learn_clarifications = models.BooleanField("Xodimning aniqlashtiruvchi savollarini javob deb olmaslik", default=True)
    ask_first_prompt = models.BooleanField("Jonli: kerakli ma'lumot yo'q bo'lsa avval uni so'rash", default=True)
    ask_timeout = models.PositiveIntegerField("Bot ma'lumot so'ragan savol: agent javob bermasa necha daqiqadan keyin mas'ulga o'tsin", default=10,
                                              db_default=10)
    # AN57: bitta guruhda bitta standart (vazifa ochadigan) bo'yicha shu daqiqa ichida shuncha savol — ommaviy holat: bitta vazifa, qisqa javob
    mass_window = models.PositiveIntegerField("Ommaviy holat: oyna (daqiqa)", default=60, db_default=60)
    mass_count = models.PositiveIntegerField("Ommaviy holat: nechta savoldan (0 — o'chiq)", default=3, db_default=3)
    # AN76 (a): bitta aksiya (guruh + «200+43» / «14,95%» + brend) bo'yicha xodimning javobi shuncha soat keyingi savollarga beriladi
    mass_answer_hours = models.PositiveIntegerField("Ommaviy holat: aksiya bo'yicha xodim javobi necha soat amal qiladi (0 — o'chiq)",
                                                    default=24, db_default=24)
    promo_add_short = models.BooleanField("Aksiya / skidka yoqish so'rovi: nuqta va tovar bo'lsa aksiya nomi so'ralmasin", default=False,
                                          db_default=False)
    card_next_step = models.BooleanField("PRBC kartasi: keyingi qadam (tashrif kuni bugun emas / marshrutda yo'q) — AN48, standart "
                                         "tasdiqlangach", default=False, db_default=False)
    mention_asker = models.BooleanField("Jonli: javobda savol beruvchini belgilash", default=True)
    mention_supervisor = models.BooleanField("Jonli: supervayzer harakati kerak bo'lsa — savol beruvchining supervayzerini belgilash", default=True)
    workers = models.PositiveIntegerField("Bir vaqtda qayta ishlanadigan savollar", default=10)
    contact_lookup = models.BooleanField("Kontakt qidiruvi (shaxsiy chatda, xodimlar va rahbarlar uchun)", default=True)
    ai_primary = models.BooleanField("AI asosiy javob beradi (bilim bazasi asosida javob tuzadi)", default=True)
    ai_primary_below = models.PositiveIntegerField("Bazadan moslik shundan past bo'lsa — javobni AI tuzadi (%)", default=95)
    album_window = models.PositiveIntegerField("Bir xodimning ketma-ket rasmlari bitta savol (soniya)", default=90)
    # --- guruh tarixini o'rganish (MTProto, egasining akkaunti orqali, faqat o'qish) ---
    history_days = models.PositiveIntegerField("Tarix: necha kunlik", default=30)
    history_photos = models.BooleanField("Tarix: rasmlarni ham o'qish (OCR)", default=True)
    history_max = models.PositiveIntegerField("Tarix: bitta guruhdan ko'pi bilan xabar", default=5000)
    mtproto_session_enc = models.TextField(blank=True)
    mtproto_user = models.CharField("Ulangan akkaunt", max_length=150, blank=True)
    mtproto_pending_enc = models.TextField(blank=True)  # kod kutilmoqda: telefon, hash, vaqtinchalik seans
    # --- PRBC vazifalari: ulangan akkaunt PRBC botiga shaxsiy chatda "/vazifa @user matn" yuboradi (guruhda ko'rinmaydi) ---
    tasks_enabled = models.BooleanField("PRBC vazifalari yoqilgan", default=False)
    # command — bot savolga reply qilib "/vazifa@prbc_bot @ijrochi muammo" yozadi, PRBC vazifani o'zi yaratadi (tavsiya;
    #           @BotFather'da Bot-to-Bot Communication Mode yoqilgan bo'lishi kerak);
    # remind — bot mas'ul xodimga /vazifa ochishni eslatadi; account — ulangan akkaunt orqali (tavsiya etilmaydi)
    task_mode = models.CharField("Vazifa rejimi", max_length=8, default="command", db_default="command")
    task_remind_group = models.BooleanField("Guruhda qisqa eslatma (@mas'ul)", default=True, db_default=True)
    task_remind_dm = models.BooleanField("Mas'ulga shaxsiy xabarda tafsilot", default=True, db_default=True)
    # standard — faqat "Standart holat" javoblari; kb — standart + tasdiqlangan savol-javoblar; all — hammasi (AI ham).
    # Doiradan tashqari savolga bot javob yozmaydi ("qabul qilindi") va xodim javobidan o'rganadi.
    answer_policy = models.CharField("Bot chatda javob beradigan savollar", max_length=8, default="all", db_default="all")
    progress_messages = models.BooleanField("Sekin javobda oraliq xabar (\"ko'ryapman…\") va kutish davomida yangilanib turish",
                                            default=True, db_default=True)
    answer_variety = models.BooleanField("Javoblarni har safar biroz boshqacha (mazmuni o'zgarmagan holda) yozish",
                                         default=True, db_default=True)
    self_learning = models.BooleanField("O'z-o'zini o'qitish (chatlardan o'rganish)", default=True, db_default=True)
    auto_approve_level = models.CharField("Xodim tuzatishi darhol qo'llanadigan daraja", max_length=4, default="l2",
                                          db_default="l2")  # off / lead / l2 / all
    merge_window = models.PositiveIntegerField("Bir muallifning ketma-ket xabarlari bitta savol (soniya)", default=12,
                                               db_default=12)
    task_bot = models.CharField("PRBC bot (username)", max_length=64, blank=True)
    task_default_assignee = models.CharField("Jamoa savollari uchun ijrochi (username)", max_length=64, blank=True)
    task_departments = models.JSONField("Vazifa yaratiladigan bo'limlar (zona Department id)", default=list, blank=True)
    task_members = models.JSONField("Vazifa yaratiladigan xodimlar (zona Member id)", default=list, blank=True)
    task_all_escalated = models.BooleanField("Odamga uzatilgan har bir savolga vazifa (mas'ul bo'lmasa — standart ijrochiga)",
                                             default=True, db_default=True)
    task_daily_limit = models.PositiveIntegerField("Kuniga ko'pi bilan vazifa", default=40)
    task_gap = models.PositiveIntegerField("Vazifalar orasidagi tanaffus (soniya)", default=20)
    task_attach = models.BooleanField("Savoldagi fayllarni vazifaga biriktirish", default=True)
    # --- savol yopildimi: savol egasining tasdig'i ---
    confirm_resolution = models.BooleanField("Xodim javobi / vazifadan keyin savol egasidan \"hal bo'ldimi?\" deb so'rash",
                                             default=True, db_default=True)
    confirm_after = models.PositiveIntegerField("Tasdiq so'rash: xodim javobidan keyin (daqiqa)", default=10, db_default=10)
    thanks_reaction = models.BooleanField("\"Rahmat\", \"готово\" yozilsa — 👍 reaksiya va savol yopiladi", default=True,
                                          db_default=True)
    # --- suhbat: bir odamning ketma-ket xabarlari (matn, lokatsiya, rasmlar) — bitta mavzu, bitta savol ---
    thread_window = models.PositiveIntegerField("Bitta suhbat: oxirgi xabardan keyin (daqiqa); 0 — o'chiq", default=15,
                                                db_default=15)
    # --- guruh tarixi: tungi oyna (Toshkent vaqti) — "faqat tunda" vazifalar shu oraliqda ishlaydi ---
    history_night_from = models.PositiveSmallIntegerField("Tungi oyna boshlanishi (soat)", default=22, db_default=22)
    history_night_to = models.PositiveSmallIntegerField("Tungi oyna tugashi (soat)", default=7, db_default=7)
    # toifa bo'yicha mas'ul — butun tizimda ustun: {"promo": <Member id>} (masalan, barcha aksiya savollari — operatorga)
    category_owners = models.JSONField("Toifa bo'yicha mas'ul", null=True, blank=True)
    # zaxira mas'ul (aralash ishlar, masalan aksiya): javobda asosiy bilan birga belgilanadi, PRBC'da hamijrochi
    category_backups = models.JSONField("Toifa bo'yicha zaxira mas'ul", null=True, blank=True)
    # operatorlar guruhi (Group.profile = operators): toifa mas'uli va zaxirasi; yo'q bo'lsa — yuqoridagi (tashqi jamoa — hech qachon)
    operator_owners = models.JSONField("Operatorlar guruhi: toifa mas'uli", null=True, blank=True)
    operator_backups = models.JSONField("Operatorlar guruhi: zaxira mas'ul", null=True, blank=True)
    # AI'siz semantik qidiruv (support.semantic): FAQ topilmasa — eng yaqin yozuv, o'xshashlik chegaradan yuqori bo'lsa
    semantic_enabled = models.BooleanField("Semantik qidiruv (AI'siz)", default=False, db_default=False)
    semantic_threshold = models.PositiveSmallIntegerField("Semantik qidiruv chegarasi (%)", default=90, db_default=90)
    # --- bot javoblarini baholash ---
    answer_keep_days = models.PositiveIntegerField("Bot javoblari skrinshotlarini saqlash (kun)", default=90, db_default=90)
    answer_test_note = models.BooleanField("Javob tagida: avto-javob, test rejimi, fikringiz muhim", default=True,
                                           db_default=True)
    review_button = models.BooleanField("Javob ostida \"⚠️ Xato javob\" tugmasi (xodimlar uchun)", default=True,
                                        db_default=True)
    # --- savol ochiq qolmasin: xodim reaksiyasi = qabul qildi; savol egasi / xodimdan so'rash va eslatish ---
    react_accept = models.BooleanField("Xodim savolga reaksiya (emoji) qo'ysa — savol qabul qilindi", default=True,
                                       db_default=True)
    ask_staff_after = models.PositiveIntegerField("Savol egasi belgilamasa — javob bergan xodimdan so'rash (daqiqa)",
                                                  default=60, db_default=60)
    reask_after = models.PositiveIntegerField("Hal bo'lmadi / jarayonda — qayta so'rash va eslatish (daqiqa)", default=120,
                                              db_default=120)
    remind_max = models.PositiveSmallIntegerField("Bitta savol bo'yicha ko'pi bilan eslatma", default=3, db_default=3)
    # guruh uzun javoblar bilan to'lib ketmasin: N daqiqadan keyin javob yig'iladi (bosib ochiladigan iqtibos); 0 — o'chiq
    collapse_after = models.PositiveSmallIntegerField("Javobni yig'ish (daqiqa, 0 — yig'ilmaydi)", default=3, db_default=3)
    # --- rasmlar joyi: asl nusxa N kun (tanilmagan / ochiq savollar); keyin kichik eskiz + Telegram havolasi ---
    media_full_days = models.PositiveSmallIntegerField("Asl rasmni saqlash (kun); keyin — eskiz", default=3, db_default=3)
    # --- ish vaqti: javob vaqti faqat shu oraliqda hisoblanadi (tun va dam olish kunlari kutish hisoblanmaydi) ---
    work_from = models.PositiveSmallIntegerField("Ish boshlanishi (soat)", default=9, db_default=9)
    work_to = models.PositiveSmallIntegerField("Ish tugashi (soat)", default=19, db_default=19)
    work_days = models.CharField("Ish kunlari (0 — dushanba … 6 — yakshanba)", max_length=20, default="0,1,2,3,4",
                                 db_default="0,1,2,3,4")
    # bosh sahifa «tejalgan xodim vaqti» so'mda (0 — faqat soat ko'rsatiladi)
    hour_cost = models.PositiveIntegerField("1 soat xodim ishi narxi (so'm)", default=0, db_default=0)
    # javob mediasi (30.11): matn va media bitta xabarda; fayl ko'rinishida guruhda joy kam egallaydi
    MEDIA_MODES = [("file", "Fayl ko'rinishida"), ("photo", "Rasm / video ko'rinishida"), ("off", "Yuborilmaydi")]
    media_mode = models.CharField("Javob mediasi", max_length=6, choices=MEDIA_MODES, default="file", db_default="file")
    media_max = models.PositiveSmallIntegerField("Bitta javobda ko'pi bilan nechta fayl", default=1, db_default=1)
    media_repeat_hours = models.PositiveSmallIntegerField("Shu odamga shu media qayta yuborilmaydi (soat, 0 — har safar)",
                                                          default=24, db_default=24)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Support sozlamalari"
        verbose_name_plural = "Support sozlamalari"

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


MODE_OFF, MODE_COLLECT, MODE_SHADOW, MODE_LIVE = "off", "collect", "shadow", "live"
MODES = [(MODE_OFF, "O'chiq"), (MODE_COLLECT, "Faqat yig'ish (hech kimga yozmaydi)"),
         (MODE_SHADOW, "Soya rejimi (faqat admin chatiga)"), (MODE_LIVE, "Jonli (guruhga javob)")]


class Bot(models.Model):
    """Telegram bot. Token shifrlangan; admin paneldan qo'shiladi, o'zgartiriladi, o'chiriladi."""

    name = models.CharField("Nomi", max_length=80)
    username = models.CharField("Username", max_length=64, blank=True)
    tg_id = models.BigIntegerField(null=True, blank=True)
    # Telegram: can_read_all_group_messages (privacy o'chiq) — admin bo'lmagan guruhlardagi xabarlarni ham ko'radi
    read_all = models.BooleanField(null=True, blank=True)
    token_enc = models.TextField(blank=True)
    enabled = models.BooleanField("Yoqilgan", default=True)
    mode = models.CharField("Rejim", max_length=8, choices=MODES, default=MODE_SHADOW)
    admin_chat_id = models.BigIntegerField("Admin chat ID", null=True, blank=True,
                                           help_text="Soya rejimidagi javoblar va tasdiqlash so'rovlari shu chatga keladi")
    welcome = models.TextField("Shaxsiy chatdagi salom matni", blank=True)
    last_update_id = models.BigIntegerField(default=0)
    last_ok_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "Support bot"
        verbose_name_plural = "Support botlar"

    def __str__(self):
        return f"{self.name} (@{self.username})" if self.username else self.name


class Group(models.Model):
    """Bot qo'shilgan Telegram guruh. Rejim guruh bo'yicha alohida (standart — bot rejimi)."""

    INHERIT = "inherit"
    AGENTS, OPERATORS = "agents", "operators"
    PROFILES = [(AGENTS, "Savdo agentlari"), (OPERATORS, "1C operatorlari (ofis)")]
    bot = models.ForeignKey(Bot, on_delete=models.CASCADE, related_name="groups")
    chat_id = models.BigIntegerField()
    title = models.CharField(max_length=200, blank=True)
    username = models.CharField(max_length=64, blank=True)  # ochiq guruh: t.me/<username>/<id>
    mode = models.CharField(max_length=8, choices=[(INHERIT, "Bot rejimi"), *MODES], default=INHERIT)
    is_active = models.BooleanField(default=True)
    is_admin = models.BooleanField("Bot guruhda admin", default=False)
    # tahlilga kiradimi: test guruhlari (masalan, botni sinash vazifalari) statistikani buzmasin
    in_analytics = models.BooleanField("Tahlilga qo'shiladi", default=True, db_default=True)
    # test guruh (VAZIFALAR — egasi botni sinaydi): bot jonli javob beradi, lekin statistika, eval, nazorat hisoblari,
    # o'rganish va «hal bo'ldimi» eslatmalaridan chiqariladi; PRBC vazifasi «[TEST]», muddat/eskalatsiyasiz (T1)
    is_test = models.BooleanField("Test guruh", default=False, db_default=False)
    creates_tasks = models.BooleanField("Savollardan PRBC vazifa ochiladi", default=True, db_default=True)
    # profil (O1): operatorlar guruhida tashqi jamoa (Pro-target) mas'ul emas, toifa mas'ullari va yozuvlar alohida
    profile = models.CharField("Guruh profili", max_length=10, choices=PROFILES, default=AGENTS, db_default=AGENTS)
    # eski guruh: savollarga javob berilmaydi — yozgan odamga "savolingizni yangi guruhga yozing" (havola bilan)
    redirect_to = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="redirected_from")
    invite_link = models.CharField("Guruhga taklif havolasi", max_length=200, blank=True, default="", db_default="")
    redirect_count = models.PositiveIntegerField(default=0, db_default=0)
    joined_at = models.DateTimeField(auto_now_add=True)
    last_message_at = models.DateTimeField(null=True, blank=True)

    def message_link(self, message_id):
        """Telegram'dagi aniq manzil: ochiq guruh — t.me/<username>/<id>, yopiq superguruh — t.me/c/<ichki_id>/<id>."""
        if self.username:
            return f"https://t.me/{self.username}/{message_id}"
        cid = str(self.chat_id)
        return f"https://t.me/c/{cid[4:]}/{message_id}" if cid.startswith("-100") else ""

    class Meta:
        ordering = ["title", "id"]
        constraints = [models.UniqueConstraint(fields=["bot", "chat_id"], name="support_unique_group")]

    def effective_mode(self):
        if not self.is_active or not self.bot.enabled:
            return MODE_OFF
        return self.bot.mode if self.mode == self.INHERIT else self.mode

    def __str__(self):
        return self.title or str(self.chat_id)


class Entry(models.Model):
    """Bilim bazasi yozuvi: standart holat (shablon) yoki savol-javob.

    Hayot sikli: new → review → approved (bot ishlatadi) / rejected; approved → archived.
    Tasdiqlangan javob tahrirlansa — tahrir `pending` da turadi, tasdiqlanmaguncha bot eski javobni ishlatadi.
    """

    TEMPLATE, FAQ = "template", "faq"
    KINDS = [(TEMPLATE, "Standart holat (shablon)"), (FAQ, "Savol-javob")]
    NEW, REVIEW, APPROVED, REJECTED, ARCHIVED = "new", "review", "approved", "rejected", "archived"
    STATUSES = [(NEW, "Yangi"), (REVIEW, "Ko'rib chiqilmoqda"), (APPROVED, "Tasdiqlangan"),
                (REJECTED, "Rad etilgan"), (ARCHIVED, "Arxiv")]
    SOURCES = [("manual", "Qo'lda"), ("staff", "Xodim javobi"), ("history", "Guruh tarixi"), ("bot", "Bot yig'di"),
               ("seed", "Boshlang'ich"),
               ("panel", "Paneldan javob")]

    kind = models.CharField(max_length=10, choices=KINDS, default=FAQ)
    title = models.CharField("Sarlavha", max_length=200)
    questions = models.JSONField("Savol ko'rinishlari", default=list, blank=True)
    triggers = models.JSONField("Shartlar (shablon)", default=list, blank=True,
                                help_text="Har biri: 'so'z' yoki 'so'z && boshqa so'z' yoki 're:regex'")
    extract = models.JSONField("Ajratib olinadigan maydonlar (regex, nomli guruh)", default=list, blank=True)
    answer = models.TextField("Javob (uz)")
    answer_ru = models.TextField("Javob (ru)", blank=True)
    zone = models.ForeignKey(Zone, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    responsible = models.ForeignKey(Member, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=10, choices=STATUSES, default=NEW)
    source = models.CharField(max_length=8, choices=SOURCES, default="manual")
    priority = models.BooleanField("Ustuvor (bot javobini xodim tuzatgan)", default=False)
    pending = models.JSONField("Tasdiq kutayotgan tahrir", null=True, blank=True)
    attachments = models.JSONField("Javob bilan yuboriladigan fayllar (Media id)", default=list, blank=True)
    media_drafts = models.JSONField("Chernovik fayllar (Media id) — yozuvda turadi, guruhga yuborilmaydi", null=True, blank=True)
    media_mode = models.CharField("Media: '' — umumiy sozlama, file / photo / off", max_length=6, blank=True, default="",
                                  db_default="", choices=[("", "Umumiy"), ("file", "Fayl"), ("photo", "Rasm"), ("off", "Yo'q")])
    # qaysi savollardan o'rganilgan (Message id) — tasdiqlashda savol matni va barcha fayllari ko'rsatiladi
    sources = models.JSONField("Manba savollar (Message id)", null=True, blank=True)
    audience = models.CharField("Qaysi guruhlarda: '' — hamma, agents — savdo agentlari, operators — 1C operatorlari", max_length=10,
                                blank=True, default="", db_default="")
    answer_mode = models.CharField("Chatda javob: '' — umumiy sozlama, on — har doim, off — faqat o'rganish",
                                   max_length=3, blank=True, default="", db_default="")
    variants = models.JSONField("Javobning qayta yozilgan variantlari (AI, mazmuni bir xil)", null=True, blank=True)
    creates_task = models.BooleanField("Bu turdagi savolga PRBC vazifa yaratiladi", default=False, db_default=False)
    # ma'lumot xabari (masalan, "nuqta moderatsiyaga yuborildi") — muammo emas: "hal bo'ldimi?" so'ralmaydi,
    # N daqiqadan keyin savol avtomatik "hal bo'ldi" deb yopiladi (0 — odatdagidek)
    auto_close = models.PositiveSmallIntegerField("Avto yopish (daqiqa)", default=0, db_default=0)
    task_assignee = models.CharField("Vazifa ijrochisi (username, bo'sh — mas'ul)", max_length=64, blank=True, default="",
                                     db_default="")
    ask_first = models.TextField("Javobdan oldin so'raladigan ma'lumot", blank=True,
                                 help_text="Xodimlar odatda avval nimani so'raydi (masalan: STIR, skrinshot)")
    author = models.CharField(max_length=150, blank=True)
    # Claude ko'rib chiqqan o'rganilgan yozuv: nima qilingani (tasdiqlashda tez ajratish uchun) va mos standart javob
    claude_kind = models.CharField(max_length=10, blank=True, default="", db_default="", db_index=True)  # status/handoff/same/general
    claude_note = models.CharField(max_length=300, blank=True, default="", db_default="")
    claude_target = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="claude_covers")
    approved_by = models.CharField(max_length=150, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    uses = models.PositiveIntegerField(default=0)
    likes = models.PositiveIntegerField(default=0)
    dislikes = models.PositiveIntegerField(default=0)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        """Javob matni o'zgarsa — AI variantlari eskiradi (mazmuni boshqa), ular o'chiriladi."""
        if self.pk and self.variants:
            old = Entry.objects.filter(pk=self.pk).values("answer", "answer_ru").first()
            if old and (old["answer"] != self.answer or old["answer_ru"] != self.answer_ru):
                self.variants = None
                if kwargs.get("update_fields") is not None:
                    kwargs["update_fields"] = list({*kwargs["update_fields"], "variants"})
        super().save(*args, **kwargs)

    class Meta:
        ordering = ["-priority", "-updated_at", "-id"]
        verbose_name = "Bilim bazasi yozuvi"
        verbose_name_plural = "Bilim bazasi"

    def __str__(self):
        return self.title


class EntryVersion(models.Model):
    """Yozuvning oldingi holati: kim, qachon, nimani o'zgartirgan; bir tugma bilan qaytariladi."""

    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="versions")
    title = models.CharField(max_length=200)
    questions = models.JSONField(default=list)
    triggers = models.JSONField(default=list)
    extract = models.JSONField(default=list)
    answer = models.TextField()
    answer_ru = models.TextField(blank=True)
    editor = models.CharField(max_length=150, blank=True)
    note = models.CharField(max_length=200, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-at", "-id"]


class TgUser(models.Model):
    """Guruhlarda yozgan Telegram foydalanuvchi; xodim bo'lsa — Member yoki jamoa kontaktiga bog'lanadi."""

    tg_id = models.BigIntegerField(unique=True)
    username = models.CharField(max_length=64, blank=True)
    name = models.CharField(max_length=150, blank=True)
    member = models.ForeignKey(Member, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    contact = models.ForeignKey(TeamContact, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # kontaktlardagi dala xodimi (agent/supervayzer): supervayzerini topish uchun. auto — ism bo'yicha aniq moslik, manual — paneldan
    staff_person = models.ForeignKey(StaffPerson, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    staff_link = models.CharField(max_length=8, blank=True)
    # "asli kim" — PRBC / 1C dagi ma'lumot (strukturada bo'lmagan xodim ham tanilsin): to'liq ism, lavozim, bo'lim, telefon
    real_name = models.CharField(max_length=150, blank=True, default="", db_default="")
    position = models.CharField(max_length=120, blank=True, default="", db_default="")
    department = models.CharField(max_length=200, blank=True, default="", db_default="")
    phone = models.CharField(max_length=40, blank=True, default="", db_default="")
    msg_count = models.PositiveIntegerField("Guruhlardagi xabarlari", default=0)  # faollik (xodimlar ishi tahlili uchun)
    last_msg_at = models.DateTimeField(null=True, blank=True)
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)

    @property
    def is_staff(self):
        return bool(self.member_id or self.contact_id)

    def staff_name(self):
        if self.contact_id:
            return self.contact.name
        if self.member_id:
            return self.member.name
        return self.name

    def staff_level(self):
        m = self.contact.member if self.contact_id else self.member
        return m.level if m else ""

    def __str__(self):
        return f"{self.name} (@{self.username})" if self.username else self.name


class Message(models.Model):
    """Guruhga kelgan xabar (savol yoki xodim javobi) va bot nima qilgani."""

    QUESTION, STAFF, CLARIFY, INFO, OTHER = "question", "staff", "clarify", "info", "other"
    FEEDBACK = "feedback"  # savol egasining "rahmat / готово / ishlamadi" xabari
    ANNOUNCE = "elon"  # stage: e'lon / ma'lumot xabari (M12) — INFO, savolga bog'lanmagan
    YES, NO, ASKED = "yes", "no", "asked"  # resolution: hal bo'ldi / bo'lmadi / tasdiq so'raldi ("" — noma'lum)
    WORK = "work"  # xodim "⏳ jarayonda" deb belgiladi
    NEW, ANSWERED, DRAFTED, ESCALATED, IGNORED, CLOSED = "new", "answered", "drafted", "escalated", "ignored", "closed"
    STATUSES = [(NEW, "Yangi"), (ANSWERED, "Javob berildi"), (DRAFTED, "Qoralama (soya rejimi)"),
                (ESCALATED, "Odamga uzatildi"), (IGNORED, "Savol emas"), (CLOSED, "Yopildi")]

    bot = models.ForeignKey(Bot, on_delete=models.CASCADE, related_name="messages")
    group = models.ForeignKey(Group, null=True, blank=True, on_delete=models.SET_NULL, related_name="messages")
    chat_id = models.BigIntegerField()
    message_id = models.BigIntegerField()
    reply_to_id = models.BigIntegerField(null=True, blank=True)
    # reply qilingan xabar muallifining Telegram ID'si (bot saqlamagan xabar bo'lsa ham) — davom qoidasi va baholash (T8)
    reply_to_from = models.BigIntegerField(null=True, blank=True)
    user = models.ForeignKey(TgUser, null=True, blank=True, on_delete=models.SET_NULL, related_name="messages")
    kind = models.CharField(max_length=10, default=QUESTION)
    text = models.TextField(blank=True)
    photo_file_id = models.CharField(max_length=200, blank=True)
    photo_path = models.CharField(max_length=300, blank=True)
    ocr_text = models.TextField(blank=True)
    lang = models.CharField(max_length=5, blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=NEW)
    stage = models.CharField(max_length=10, blank=True)  # template / faq / rule / ai / staff / panel
    source = models.CharField(max_length=8, default="live")  # live / history
    media_group_id = models.CharField(max_length=64, blank=True, db_index=True)  # albom: bir nechta rasm — bitta savol
    entry = models.ForeignKey(Entry, null=True, blank=True, on_delete=models.SET_NULL, related_name="messages")
    confidence = models.PositiveIntegerField(default=0)
    answer_text = models.TextField(blank=True)
    answered_by = models.CharField(max_length=150, blank=True)
    bot_reply_id = models.BigIntegerField(null=True, blank=True)
    question = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="staff_replies")
    feedback = models.SmallIntegerField(default=0)  # 1 / -1
    # tezlik: {"recv": Telegram->bot, "queue": navbatda, "ocr", "decide", "send", "total"} (ms)
    timing = models.JSONField(null=True, blank=True)
    learned = models.BooleanField(default=False, db_default=False)  # o'z-o'zini o'qitishda ko'rib chiqilgan
    error = models.CharField(max_length=300, blank=True)
    # muammo: savolning qisqa mazmuni (aniq matn, tanilgan holat nomi yoki "Rasmli savol")
    problem = models.CharField(max_length=300, blank=True, default="", db_default="")
    resolution = models.CharField(max_length=6, blank=True, default="", db_default="", db_index=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.CharField(max_length=150, blank=True, default="", db_default="")
    confirm_msg_id = models.BigIntegerField(null=True, blank=True)  # "hal bo'ldimi?" xabari
    # tizim belgilari (systems.py): ilova — muammo qayerda ko'rindi, manba — xato qaysi tizimdan; toifa; yechim
    app = models.CharField(max_length=12, blank=True, default="", db_default="", db_index=True)
    origin = models.CharField(max_length=12, blank=True, default="", db_default="", db_index=True)
    category = models.CharField(max_length=12, blank=True, default="", db_default="")
    solution = models.TextField(blank=True, default="", db_default="")  # nima hal qildi (AI xodim javobidan yozadi)
    label_conf = models.PositiveSmallIntegerField(default=0, db_default=0)
    labeled_by = models.CharField(max_length=6, blank=True, default="", db_default="")  # rule / ai / staff
    train = models.BooleanField(null=True, blank=True)  # o'qitish uchun yaroqlimi (AI baholaydi; None — baholanmagan)
    # bot javobini baholash: "" — baholanmagan; wrong — xato (xodim ⚠️ yoki 👎); check — tekshirish (👍);
    # ok — to'g'ri deb tasdiqlandi; fixed — to'g'ri javob yozildi (va guruhga yuborildi)
    review = models.CharField(max_length=6, blank=True, default="", db_default="", db_index=True)
    review_by = models.CharField(max_length=150, blank=True, default="", db_default="")
    review_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=300, blank=True, default="", db_default="")
    fixed_text = models.TextField(blank=True, default="", db_default="")
    fixed_by = models.CharField(max_length=150, blank=True, default="", db_default="")
    fixed_at = models.DateTimeField(null=True, blank=True)
    fixed_msg_id = models.BigIntegerField(null=True, blank=True)  # guruhga yuborilgan tuzatilgan javob
    answer_hidden = models.BooleanField(default=False, db_default=False)  # xato deb belgilangan javob guruhda yashirilgan
    # savol ochiq qolmasin: kim qabul qildi (reaksiya / javob / "jarayonda"), keyingi so'rov qachon, nechta eslatildi
    handler = models.ForeignKey(TgUser, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    accepted_at = models.DateTimeField(null=True, blank=True)
    next_ask_at = models.DateTimeField(null=True, blank=True, db_index=True)
    remind_count = models.PositiveSmallIntegerField(default=0, db_default=0)
    staff_msg_id = models.BigIntegerField(null=True, blank=True)  # xodimga "javob berildimi?" xabari
    # skrinshotdagi qizil xato yozuvi (eng muhim belgi); guruhga yuborilgan javob HTML'i va u qachon yig'ilgani
    alert_text = models.TextField(blank=True, default="", db_default="")
    reply_html = models.TextField(blank=True, default="", db_default="")
    collapsed_at = models.DateTimeField(null=True, blank=True)
    # teglar (savol turlari): ["promo", "1c", ...] — avtomatik; xodim qo'lda tahrirlasa — tags_locked
    tags = models.JSONField(default=list, blank=True, db_default=[])
    tags_locked = models.BooleanField(default=False, db_default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["bot", "chat_id", "message_id"], name="support_unique_message")]
        indexes = [models.Index(fields=["status", "created_at"])]


class HistoryJob(models.Model):
    """Guruh tarixini o'qib o'rganish vazifasi (bot jarayoni fonda bajaradi)."""

    QUEUED, RUNNING, DONE, FAILED, CANCELED = "queued", "running", "done", "failed", "canceled"
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="history_jobs")
    days = models.PositiveIntegerField(default=30)
    photos = models.BooleanField(default=True)
    # oraliq: shu sanadan (bo'lmasa — "days" kun oldin) shu sanagacha (bo'lmasa — hozirgacha)
    date_from = models.DateTimeField(null=True, blank=True)
    date_to = models.DateTimeField(null=True, blank=True)
    run_after = models.DateTimeField(null=True, blank=True)  # rejalashtirilgan boshlanish (yoki FloodWait'dan keyin davom)
    night_only = models.BooleanField(default=False, db_default=False)  # faqat tungi oynada (ish vaqtiga xalaqit bermaydi)
    cursor = models.BigIntegerField(null=True, blank=True)  # oxirgi o'rganilgan xabar — qayta ishga tushsa shu joydan
    status = models.CharField(max_length=8, default=QUEUED)
    progress = models.JSONField(default=dict, blank=True)
    error = models.CharField(max_length=500, blank=True)
    created_by = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class Media(models.Model):
    """Serverda saqlanadigan fayl: savoldagi rasm/video yoki javob biriktirmasi.

    Rasmlar uchun "vizual iz" (perceptual hash) hisoblanadi: agentlar yuboradigan skrinshotlar deyarli bir xil ekran
    bo'ladi (faqat foydalanuvchi ma'lumoti farq qiladi), shuning uchun yangi rasm o'rgatilgan namunalarga (label)
    eng yaqin qo'shni bo'yicha solishtiriladi — OCR'siz, bir zumda. O'rgatilgan va biriktirilgan fayllar o'chirilmaydi.
    """

    PHOTO, VIDEO, VIDEO_NOTE, ANIMATION, DOCUMENT = "photo", "video", "video_note", "animation", "document"
    KINDS = [(PHOTO, "Rasm"), (VIDEO, "Video"), (VIDEO_NOTE, "Dumaloq video"), (ANIMATION, "GIF"), (DOCUMENT, "Fayl")]
    kind = models.CharField(max_length=12, choices=KINDS, default=PHOTO)
    path = models.CharField(max_length=400, blank=True)
    name = models.CharField(max_length=200, blank=True)
    mime = models.CharField(max_length=100, blank=True)
    size = models.PositiveIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True, db_index=True)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    dhash = models.CharField(max_length=16, blank=True)
    dhash_mid = models.CharField(max_length=16, blank=True)
    ocr_text = models.TextField(blank=True)
    source = models.CharField(max_length=10, default="question")  # question / history / answer / seed
    message = models.ForeignKey(Message, null=True, blank=True, on_delete=models.SET_NULL, related_name="media")
    label = models.ForeignKey(Entry, null=True, blank=True, on_delete=models.SET_NULL, related_name="image_examples")
    label_auto = models.BooleanField(default=False)
    label_by = models.CharField(max_length=150, blank=True)
    # noto'g'ri yuborilgan / keraksiz rasm: tanilmaganlar ro'yxatida ko'rinmaydi va avtomatik o'rgatilmaydi (qaytarsa bo'ladi)
    ignored = models.BooleanField(default=False, db_default=False)
    tg_file_ids = models.JSONField(default=dict, blank=True)  # {bot_id: file_id} — qayta yuklamasdan yuborish
    # joy: asl nusxa o'rniga kichik eskiz (yoki umuman fayl yo'q) — vizual iz va OCR bazada, asli Telegram'da qoladi
    slim = models.BooleanField(default=False, db_default=False)
    full_size = models.PositiveIntegerField(default=0, db_default=0)  # asl fayl hajmi (eskizga almashtirilgunga qadar)
    screen = models.ForeignKey("ScreenType", null=True, blank=True, on_delete=models.SET_NULL, related_name="media")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["kind", "label"])]


class AIJob(models.Model):
    """Bot bo'yicha AI tahlili: bilim bazasini ko'rib chiqish yoki javobsiz savollardan yangi javob taklif qilish."""

    REVIEW_ENTRIES, REVIEW_UNANSWERED, DEDUPE, VARIANTS = "entries", "unanswered", "dedupe", "variants"
    LABELS = "labels"
    KINDS = [(REVIEW_ENTRIES, "Bilim bazasini ko'rib chiqish"), (REVIEW_UNANSWERED, "Javobsiz savollar tahlili"),
             (DEDUPE, "Takror savol-javoblarni tozalash"), (VARIANTS, "Javob variantlarini yozish"),
             (LABELS, "Savollarni belgilash (tizim, toifa, yechim)")]
    QUEUED, RUNNING, DONE, FAILED = "queued", "running", "done", "failed"
    kind = models.CharField(max_length=12, choices=KINDS)
    params = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=8, default=QUEUED)
    progress = models.JSONField(default=dict, blank=True)
    error = models.CharField(max_length=500, blank=True)
    created_by = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class Suggestion(models.Model):
    """AI taklifi. Xodim tasdiqlaguncha hech narsa o'zgarmaydi; tasdiqlansa — eski holat versiyaga yoziladi."""

    IMPROVE, QUESTIONS, MERGE, NEW, ARCHIVE, DEDUPE = "improve", "questions", "merge", "new", "archive", "dedupe"
    KINDS = [(IMPROVE, "Javobni yaxshilash"), (QUESTIONS, "Savol ko'rinishlari qo'shish"), (MERGE, "Takrorni birlashtirish"),
             (NEW, "Yangi yozuv"), (ARCHIVE, "Arxivlash"), (DEDUPE, "Takrorlar guruhini birlashtirish")]
    PENDING, APPROVED, REJECTED = "pending", "approved", "rejected"
    job = models.ForeignKey(AIJob, null=True, blank=True, on_delete=models.SET_NULL, related_name="suggestions")
    kind = models.CharField(max_length=10, choices=KINDS)
    entry = models.ForeignKey(Entry, null=True, blank=True, on_delete=models.CASCADE, related_name="suggestions")
    target = models.ForeignKey(Entry, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    payload = models.JSONField(default=dict, blank=True)  # title, answer, answer_ru, ask_first, questions
    reason = models.TextField(blank=True)
    question_ids = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=9, default=PENDING)
    decided_by = models.CharField(max_length=150, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class SupportTask(models.Model):
    """PRBC vazifasi (navbat). Bitta mavzuga bitta vazifa: savolga bog'lanadi; shu odamning shu mavzudagi takror
    savollari mavjud vazifaga bog'lanadi (yangisi yaratilmaydi). Savol beruvchilarga ko'rsatilmaydi."""

    QUEUED, SENT, FAILED, SKIPPED, REMINDED, DONE = "queued", "sent", "failed", "skipped", "reminded", "done"
    message = models.OneToOneField(Message, null=True, blank=True, on_delete=models.SET_NULL, related_name="task")
    entry = models.ForeignKey(Entry, null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks")
    assignee = models.CharField(max_length=64, blank=True)
    title = models.CharField(max_length=255, blank=True)
    text = models.TextField(blank=True)
    link = models.CharField(max_length=300, blank=True)
    media_ids = models.JSONField(default=list, blank=True)
    reason = models.CharField(max_length=200, blank=True)  # nega yaratildi: "entry" / "responsible:<nom>" / "test"
    status = models.CharField(max_length=8, default=QUEUED)
    attempts = models.PositiveSmallIntegerField(default=0)
    reply = models.TextField(blank=True)  # PRBC botining javobi (vazifa raqami/havolasi)
    post_id = models.BigIntegerField(null=True, blank=True)  # guruhga yozilgan /vazifa xabari (PRBC javobini bog'lash)
    error = models.CharField(max_length=500, blank=True)
    duplicates = models.JSONField(default=list, blank=True)  # shu mavzudagi keyingi savollar (Message id)
    created_by = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class Activity(models.Model):
    """Foydalanuvchining guruhdagi kunlik faolligi (har bir xabar): xodimlar ish grafigi va to'liq statistikasi uchun.
    Kun — Toshkent vaqti bilan; hours — 24 soat bo'yicha xabarlar soni."""

    user = models.ForeignKey(TgUser, on_delete=models.CASCADE, related_name="activity")
    group = models.ForeignKey(Group, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    date = models.DateField(db_index=True)
    count = models.PositiveIntegerField(default=0)
    first_at = models.DateTimeField()
    last_at = models.DateTimeField()
    hours = models.JSONField(default=list)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "group", "date"], name="support_activity_unique")]
        indexes = [models.Index(fields=["user", "date"])]


class StaffRating(models.Model):
    """Xodim javobiga baho (⭐ 1–5): savol egasi (Telegram) yoki admin (panel). Xodimda yig'ilib boradi."""

    question = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="ratings")
    staff = models.ForeignKey(TgUser, null=True, blank=True, on_delete=models.SET_NULL, related_name="ratings")
    staff_name = models.CharField(max_length=150, blank=True)
    stars = models.PositiveSmallIntegerField()
    source = models.CharField(max_length=8, default="asker")  # asker / panel
    by_user = models.ForeignKey(TgUser, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    by_name = models.CharField(max_length=150, blank=True)
    comment = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["question", "source", "by_name"], name="support_rating_unique")]


class Tag(models.Model):
    """Savol tegi (turi): nomi, kalit so'zlari (avtomatik qo'yish uchun), rangi."""

    key = models.SlugField(max_length=40, unique=True)
    title = models.CharField(max_length=80)
    keywords = models.JSONField(default=list, blank=True)
    color = models.CharField(max_length=16, blank=True, default="")
    order = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.title


class ScreenType(models.Model):
    """Umumiy rasm turi (ekran): "Yangi nuqta moderatsiyada", "Vizitlar", "Savat", "Kirish oynasi"... — o'xshash
    skrinshotlar avtomatik guruhlanadi (vizual iz bo'yicha). Savollar shu tur ichida jamlanadi; ekranning o'zi savolni
    hal qilsa — standart javob (entry) biriktiriladi. Namunalar (hashes) — tanish uchun, rasmlarning o'zi saqlanmaydi."""

    title = models.CharField(max_length=200)
    title_locked = models.BooleanField(default=False)  # admin nomlagan — qayta guruhlashda o'zgarmaydi
    tag = models.CharField(max_length=40, blank=True, default="")
    entry = models.ForeignKey(Entry, null=True, blank=True, on_delete=models.SET_NULL, related_name="screens")
    hashes = models.JSONField(default=list, blank=True)  # [["dhash", "dhash_mid"], ...] — vakillar
    count = models.PositiveIntegerField(default=0)
    hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-count", "id"]

    def __str__(self):
        return self.title


class MassNotice(models.Model):
    """AN76 (b), PM 15.12: ommaviy holat e'loni (1C dubl tozalash — 8 savol, 4 guruh; Guzel 14:54 da e'lon qilgan). Faol muddatda savol
    matni / skrinshotida kalit so'zlardan biri bo'lsa (tanlangan guruhlarda; bo'sh — hammasi) bot shu matnni beradi, vazifa ochilmaydi,
    hisoblagich (hits) yuradi. Xodimning uzun e'loni admin chatiga tugma bilan taklif qilinadi — tugma o'chiq qoralama ochadi."""

    title = models.CharField(max_length=200)
    keywords = models.JSONField(default=list, blank=True)  # so'z / ibora (fold bilan solishtiriladi), istalgani mos kelsa
    text = models.TextField()
    text_ru = models.TextField(blank=True, default="")
    groups = models.ManyToManyField(Group, blank=True, related_name="+")
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField()
    active = models.BooleanField(default=False)
    hits = models.PositiveIntegerField(default=0)
    source = models.ForeignKey(Message, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_by = models.CharField(max_length=150, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def live(self):
        now = timezone.now()
        return bool(self.active and self.starts_at <= now < self.ends_at)

