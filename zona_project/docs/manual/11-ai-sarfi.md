# AI sarfi
> Claude akkauntlari va qurilmalarning token sarfi: qurilma, akkaunt va xodim bo'yicha. Faqat Claude Code sarfi qurilma bo'yicha ko'rinadi.

Holat: server qismi tayyor (2-bosqich). Qurilma agenti va panel sahifalari — keyingi bosqichlarda.

## Ma'lumot qayerdan keladi
- **Claude Code telemetriyasi (OpenTelemetry)** — qurilmadagi Claude Code o'zi yuboradi: `POST /api/aiusage/otlp/v1/metrics`
  (`OTEL_EXPORTER_OTLP_PROTOCOL=http/json`). Metrikalar: `claude_code.token.usage`, `claude_code.cost.usage`, `claude_code.active_time.total`.
  Standart — delta; cumulative kelsa ham to'g'ri hisoblanadi.
- **Lokal log agenti** — `~/.claude/projects/**/*.jsonl` dagi `message.usage` sonlari, soatlik jami: `POST /api/aiusage/ingest`
  (qayta yuborilsa ustidan yoziladi, ikki marta qo'shilmaydi). Bir soat uchun ikkalasi kelsa — hisobotda telemetriya ustun.
- claude.ai chat, telefon ilovasi qurilma bo'yicha ko'rinmaydi.

## Ro'yxatdan o'tish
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
