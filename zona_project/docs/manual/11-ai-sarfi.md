# AI sarfi
> Claude akkauntlari va qurilmalarning token sarfi: qurilma, akkaunt va xodim bo'yicha. Faqat Claude Code sarfi qurilma bo'yicha ko'rinadi.

Panel: chap menyu → **AI sarfi** (faqat administrator). Telegram xabarlari va tashqi API — keyingi bosqichda.

## Ma'lumot qayerdan keladi
- **Claude Code telemetriyasi (OpenTelemetry)** — qurilmadagi Claude Code o'zi yuboradi: `POST /api/aiusage/otlp/v1/metrics`
  (`OTEL_EXPORTER_OTLP_PROTOCOL=http/json`). Metrikalar: `claude_code.token.usage`, `claude_code.cost.usage`, `claude_code.active_time.total`.
  Standart — delta; cumulative kelsa ham to'g'ri hisoblanadi.
- **Lokal log agenti** — `~/.claude/projects/**/*.jsonl` dagi `message.usage` sonlari, soatlik jami: `POST /api/aiusage/ingest`
  (qayta yuborilsa ustidan yoziladi, ikki marta qo'shilmaydi). Bir soat uchun ikkalasi kelsa — hisobotda telemetriya ustun.
- claude.ai chat, telefon ilovasi qurilma bo'yicha ko'rinmaydi.

## Qurilmani ulash (Windows va Mac)
AI sarfi → **Qurilmani ulash** → xodimni (va inventardagi kompyuterini) tanlang → kod va buyruq chiqadi. Buyruqni o'sha kompyuterda ishga tushiring:
- Windows (PowerShell): `& ([scriptblock]::Create((irm https://<domen>/api/aiusage/install.ps1))) -Code XXXX-XXXX`
- Mac (Terminal): `curl -fsSL https://<domen>/api/aiusage/install.sh | bash -s -- XXXX-XXXX`

Buyruq: qurilmani ro'yxatdan o'tkazadi, oxirgi 30 kunlik sarfni darhol yuboradi, har 15 daqiqada yuborishni yoqadi (Windows — vazifalar
rejasi, Mac — launchd) va Claude Code telemetriyasini yoqadi (`~/.claude/settings.json`, eskisi `settings.json.bak-aiusage`). Administrator
huquqi va Python kerak emas. Token: Windows — DPAPI bilan shifrlangan fayl, Mac — Keychain; Claude Code sarlavhani `otelHeadersHelper`
orqali oladi. Holat: Windows `agent.ps1 -Status`, Mac `osascript -l JavaScript agent.js status`. Olib tashlash: Windows `agent.ps1 -Uninstall`,
Mac `curl -fsSL https://<domen>/api/aiusage/install.sh | bash -s -- uninstall`.

Panelda: kunlik sarf (model bo'yicha, $ / yangi token / kesh / so'rov), hafta kuni × soat xaritasi, qurilmalar solishtiruvi, akkaunt tarifi
va haftalik limit foizi (taxminiy: Pro 23.6, Team Standard 25.1, Max 94.6, Team Premium 107, Ultra 203 mln yangi token / hafta).

## Ro'yxatdan o'tish (API)
Administrator kod yaratadi (`POST /api/aiusage/enroll-codes/`, 8 belgi, 24 soat, bir marta) → qurilma `POST /api/aiusage/enroll`
bilan qurilma tokenini oladi. Token serverda faqat HMAC xeshi bilan saqlanadi; seriya raqami bo'yicha inventardagi qurilmaga
o'zi bog'lanadi. Qurilmani bekor qilish — token darhol ishlamay qoladi, sarf tarixi saqlanadi.

## Maxfiylik
Prompt, javob, fayl mazmuni, OAuth token qabul qilinmaydi va saqlanmaydi — faqat sonlar, model nomi va akkaunt identifikatorlari.
Kelajakdagi yoki 7 kundan eski soatlar rad etiladi (bir martalik o'tmish yuborish — 30 kungacha).

## Narx
API narxidagi qiymat model narxlari jadvali bo'yicha (1M token uchun: input, output, kesh yozish 5 daqiqa / 1 soat, kesh o'qish).
«Yangi token» = input + output + kesh yozish; kesh o'qish alohida ko'rsatiladi. Raqamlar taxminiy.

## Modulni o'chirish
Boshqaruv markazi → Modullar → «AI sarfi». O'chirilganda qurilmalar yuborgani 503 bilan qaytadi (agent navbatda saqlab turadi).
