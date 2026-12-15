# Server va texnik

> Server, servislar, fayllar joylashuvi, zaxira, yangilash (deploy) tartibi, xavfsizlik qoidalari va kod tuzilishi.

## Arxitektura

```
Brauzer ──► nginx (HTTPS) ──► Next.js panel (pm2 foydali-frontend, 3020)
                         └──► /api/* ──► Django + DRF + Channels (foydali-backend, 8020) ──► SQLite
Telegram ◄──► foydali-support-bot (Support bot)        PRBC (prbc.uz) ◄──► foydali-prbc (worker)
```

| Qism | Texnologiya |
|---|---|
| Panel | Next.js 16, React 19, TypeScript, Tailwind, shadcn/ui, TanStack Query, next-intl (uz/ru/en) |
| Backend | Django 6, DRF, SimpleJWT, Channels (WebSocket), SQLite |
| AI | Anthropic Claude (asosiy), Gemini (zaxira); OCR — rasm matni |

## Servislar (foydali.xisobchim.uz)

| Servis | Vazifasi |
|---|---|
| `foydali-backend` | API va WebSocket (5 ta worker, Redis orqali) |
| `foydali-redis` | Redis — faqat unix socket (`/run/foydali-redis/redis.sock`, TCP yo'q), diskka yozmaydi: WebSocket xabarlari va umumiy kesh |
| `foydali-frontend` (pm2) | Panel |
| `foydali-support-bot` | Telegram support boti |
| `foydali-prbc` | PRBC worker: vazifalar, holat sinxroni, 1C xodimlari |
| `foydali-qrdrive-api / worker / bot` | QR Drive |
| `foydali-control` | Servislar markazi (`/control/`) — ishga tushirish, to'xtatish, loglar |
| `foydali-backup.timer` | Har kuni 03:30 zaxira, 14 kun saqlanadi |
| `foydali-close-review.timer` | Yakshanba 03:45 (zaxiradan keyin): `support_close_review --older-than 7` — 7 kundan eski review navbatini yopadi; rad etilgan id'lar `/var/lib/foydali/backups/review_rejected_ids_YYYYMMDD.txt`. Natija: `journalctl -u foydali-close-review` |

Servis to'xtasa — panel chap pastidagi **Servislar markazi**dan qayta ishga tushiriladi.

**Panel tezligi.** Bitta backend jarayoni so'rovlarni amalda navbat bilan hisoblaydi (Django'ning sinxron view'lari):
sahifa 10 ta so'rov yuborsa, kutish ≈ ularning yig'indisi, bitta og'ir so'rov (AI, rasm guruhlash) esa qolganlarini
kutdiradi. Shuning uchun `foydali-backend` **bir nechta worker** bilan ishlaydi (2026-11-28 dan 5 ta). Worker'lar
o'rtasida WebSocket xabarlari va kesh (login urinishlari, tarjima qulfi, rasm guruhlari) `foydali-redis` orqali
bo'lishiladi. Sozlash — `/etc/foydali/foydali.env`:
- `ZONA_REDIS_URL=unix:///run/foydali-redis/redis.sock` — Redis manzili; bo'sh bo'lsa — Redis ishlatilmaydi va **har doim 1 worker**;
- `ZONA_WEB_WORKERS=5` — worker soni (1–8). Har worker ~120–200 MB xotira oladi (5 ta — ~0,9 GB).

O'zgartirgandan keyin: `systemctl restart foydali-backend`. Orqaga qaytarish (muammo bo'lsa): `ZONA_WEB_WORKERS=1` →
restart — avvalgi holat (deploy bu qiymatni qayta yozmaydi). Redis to'xtasa sayt ishlayveradi: kesh «bo'sh» deb
hisoblanadi, jonli yangilanishlar to'xtaydi (sahifa yangilansa ma'lumot to'g'ri), servis o'zi qayta turadi.
Har API baribir tez bo'lishi kerak: ro'yxatlarda har qator uchun alohida so'rov (N+1) bo'lmasin — testi bor
(`support.tests.ApiTests.test_messages_list_query_count_does_not_grow_with_rows`).

O'lchov (2026-11-28, prod, nginx orqali, review/inbox sahifasining 10 ta parallel so'rovi, 20 marta):

| | so'rov p50 / p95 | sahifa (10 parallel) p50 / p95 |
|---|---|---|
| 1 worker | 869 / 2527 ms | 2322 / 3893 ms |
| 3 worker | 434 / 1644 ms | 1056 / 2512 ms |
| **5 worker** (hozirgi) | 314 / 1125 ms | 782 / 1297 ms |

Nega 3 yetmadi: uvicorn worker'i band bo'lsa ham yangi ulanishni qabul qiladi — so'rovlar worker'larga tasodifiy
taqsimlanadi, og'ir so'rovlar (`entries`, `category-stats`, `messages`) bitta worker'ga tushib qolishi mumkin. Qayta o'lchash:
brauzerda (DevTools → Network, sahifani 20 marta ochib) yoki serverda shu 10 ta API'ni parallel so'rab (p95) —
natijani shu jadvalga yozing. Sekinlashsa: avval N+1 (har qatorga so'rov), keyin worker soni.

## Modullarni o'chirish-yoqish
Boshqaruv markazi (`/control/`) → **Modullar**: Support bot, PRBC integratsiya, NSI tozalash, IT inventarizatsiya, QR Drive, AI sarfi.
- O'chirilganda: menyuda ko'rinmaydi, API'si 503 «moduli vaqtincha o'chirilgan» qaytaradi, servislari to'xtaydi va nazoratchi ularni
  qayta ishga tushirmaydi. Ma'lumot o'chirilmaydi — yoqilganda hammasi joyida, servislar o'zi ishga tushadi.
- Login, sozlamalar, foydalanuvchilar, qo'llanma va Mas'uliyat platformasi — asosiy qism, o'chirilmaydi.
- Holat: `/var/lib/foydali/modules.json` (markaz yozadi, sayt o'qiydi; `ZONA_MODULES_FILE`). Fayl yo'q yoki buzilgan — hamma modul yoqilgan.
- Har o'zgarish markazdagi «O'zgarishlar tarixi» va «Hodisalar»da: kim (IP) va qachon.

## Domenlar

Panel ikkita manzilda ochiladi — bitta tizim, bitta baza, login va parollar bir xil:

| Manzil | Vazifasi |
|---|---|
| `https://foydali.xisobchim.uz` | Asosiy. Bot xabarlaridagi havolalar, QR Drive havolalari, Excel'dagi imzo havolalari shu domen bilan yasaladi (`ZONA_FRONTEND_URL`, `QRDRIVE_PUBLIC_BASE_URL`) |
| `https://foydali.stargroup.uz` | Qo'shimcha (2026-12-01 dan). Hamma bo'lim, jonli yangilanish va havolalar shu yerda ham ishlaydi |

- **Yangi domenda bir marta qayta kirish kerak** — seans brauzerda domen bo'yicha alohida saqlanadi. Bu xato emas.
- Panelning o'zida nusxalanadigan havolalar (imzo havolasi, filial logini) — sahifa qaysi domenda ochilgan bo'lsa, o'sha domen
  bilan; ikkalasi ham ishlaydi.
- Sozlash: `foydali-setup.sh` → `EXTRA_DOMAINS`. Har qo'shimcha domenga alohida nginx fayli
  (`/etc/nginx/sites-available/foydali-<domen>`) va alohida Let's Encrypt sertifikati; asosiy domen va boshqa saytlar fayllariga
  tegilmaydi. `DJANGO_ALLOWED_HOSTS` (WebSocket'ning Origin tekshiruvi ham shundan), `DJANGO_CSRF_TRUSTED_ORIGINS`,
  `ZONA_CORS_ORIGINS` ga domen o'zi qo'shiladi.
- Sertifikat `certbot.timer` bilan avtomatik yangilanadi. Tekshirish: `certbot renew --dry-run --cert-name foydali.stargroup.uz`.
  Muddati va sayt holati — **Servislar markazi** → «Saytlar va SSL».
- Muammo bo'lsa: «Bad Request (400)» — domen `DJANGO_ALLOWED_HOSTS` da yo'q; «Jonli» yonmasa — o'sha ro'yxat; sertifikat xatosi —
  `certbot certificates`, keyin `nginx -t && systemctl reload nginx`.

## Fayllar

- Kod: `/root/zona_project/zona_project` (servislar `foydali` foydalanuvchisi nomidan ishlaydi).
- Sozlamalar va kalitlar: `/etc/foydali/` (`foydali.env` va boshqalar) — **hech qachon repo'ga yozilmaydi**.
- Baza: `/var/lib/foydali/db.sqlite3`; zaxiralar: `/var/lib/foydali/backups/`.
- Qo'llanma: `docs/manual/*.md` (shu hujjat).

## Yangilash (deploy) tartibi

1. Lokal: testlar (`manage.py test prbc inventory zona support`), `tsc`, `eslint`, `makemigrations --check`.
2. Commit → push (`main`).
3. Serverda **bazaning zaxirasi** (`sqlite3 .backup`) + `integrity_check` = ok.
4. `foydali-setup.sh` (git pull, paketlar, migratsiya, frontend yig'ish, servislarni qayta ishga tushirish).
5. Tekshiruv: sahifalar 200, servislar active, xatolar yo'q, **bio-lab.uz** ishlayapti.
   Panel (pm2 `foydali-frontend`) `pm2 restart` bilan ko'tarilmasa yoki 30 s ichida 3020-portda javob bermasa — setup
   faqat shu jarayonni o'chirib, qayta yaratadi (boshqa pm2 jarayonlariga tegilmaydi). Sayt 502 bersa, API esa ishlasa —
   `pm2 ls` da `foydali-frontend` holatini va `pm2 logs foydali-frontend` ni ko'ring; qo'lda: `pm2 restart foydali-frontend`.
6. **Semantik qidiruv modeli** (bir marta): `manage.py support_semantic --download` (~120 MB,
   `/var/lib/foydali/models/`), keyin `--build` (indeks), `--query "matn"` (sinov), `--tune` (chegara × farq:
   qamrov, aniqlik va «standarti yo'q savol»ga xato javob ulushi; oxirida tavsiya), `--eval 94` (AI'siz qamrov semantik
   bilan va usiz; savolning o'zi indeksda bo'lsa hisobga olinmaydi). Paketlar: `pip install .[semantic]` (onnxruntime,
   tokenizers, numpy — torch kerak emas). Model 2 ta CPU oqimida ishlaydi (bio-lab bilan bir server).
   O'lchov (2026-11-28): indeks 2125 qator — 35 s (keyin keshdan), savol ~45 ms (eng ko'pi 75 ms); xotira — model
   yuklangan jarayonga ~+450 MB (shundan tokenizer ~280 MB); serverda bo'sh xotira ~7.9 GB.
7. **Bot sinovi:** `manage.py support_smoke` — 3 ta asosiy savol (AI'siz, hech narsa yuborilmaydi): «lokatsiya uzoq
   deyapti» → geolokatsiya standarti, «aktiv vizit bor» → «User already has an active visit», «Assalomu alaykum» →
   javob yo'q. Biri o'tmasa — buyruq xato bilan tugaydi (chiqish kodi 1). Kengaytirilgan: `--standards 15` — eng ko'p
   ishlatiladigan 15 standart × 5 ta haqiqiy agent iborasi (Claude standartga qo'shgan savollar, bot o'shanda topa
   olmagan matnlar) AI'siz topiladimi; topilmaganlari ro'yxat bilan.

### Telegram so'rovlari sekin / uzilsa
Support-bot har bir Telegram so'rovi 2 soniyadan uzoq davom etsa yoki uzilsa, jurnalga yozadi: `tg sendMessage sekin: 5120 ms (urinish 1)`,
`tg getUpdates: The read operation timed out — 13004 ms (urinish 1 / 1)`. Tekshirish: `journalctl -u foydali-support-bot | grep "tg "`.
Uzatish xabari 5 s timeout bilan 2 marta urinadi. getUpdates uzilishi (long-poll) — bot keyingi so'rovda davom etadi; davriy bo'lsa
(har ~9–10 daqiqa) — server tarmog'i / Telegram tomoni, jurnaldagi vaqtlar bilan tahlil qilinadi.
**04.12 dan (AN40):** getUpdates HTTP chegarasi long-poll (8 s) **+ 20 s** (oldin + 5 s — uzilishlar aynan 13 s da edi). Telegram javobi
long-poll'dan 2 s dan kech kelsa — `tg getUpdates kech: 15230 ms (long-poll 8 s)`: javob kechikkan (Telegram / tarmoq sekin);
`tg getUpdates: The read operation timed out — 28… ms` — ulanish osilgan. Ikkalasining soni — tarmoq tahlili uchun.
**09.12 dan (AN40 (2)) — Telegram va PRBC faqat IPv4 orqali.** O'lchov (09.12, 1 soat, har 15 s): server IPv6 ulanishi har 9–13 daqiqada
api.telegram.org va prbc.uz ga bir vaqtda uziladi, IPv4 — xato 0; bot jurnalidagi har «getUpdates timed out / kech» shu uzilishlardan
10–20 s keyin edi. Shuning uchun backend, support-bot va PRBC worker shu ikki host uchun faqat IPv4 manzilini ishlatadi (tizimning
`/etc/gai.conf` i o'zgartirilmaydi — server umumiy). Sozlama: serverdagi `ZONA_IPV4_HOSTS` (vergul bilan; standart
`api.telegram.org,prbc.uz`; bo'sh — o'chiq, avvalgidek).
**15.12 dan (AN40 (3), (4)) — qisqa muddatlar.** getUpdates HTTP chegarasi endi **8 + 4 = 12 s** (+ 20 s faqat IPv6 sababini topish
uchun edi): osilgan so'rov 12 s da uziladi va darhol yangisi ochiladi, yangilanishlar yo'qolmaydi. Guruhga javob (oraliq xabarni javobga
aylantirish yoki yangi xabar) — **5 s × 2 urinish** (oldin 12 s × 2–3); ikkala yangi xabar urinishi tarmoqda uzilsa — javob yo'qolmasin
deb yana bir urinish 12 s bilan (jurnalda `send: 2 qisqa urinish uzildi — oxirgi urinish 12 s`). Oraliq «ko'ryapman…» xabari 5 s,
animatsiya kadri 5 s; javob yo'ldagi kadrni ko'pi bilan 2 s kutadi (kech yetgan kadr javobni bosib ketsa — 3 s va 12 s dan keyin qayta
yoziladi). Savol o'lchovida (`timing`): `send_tries` — javob nechta Telegram urinishida yetdi; `acc` — javobdan oldingi PRBC / 1C
tekshiruvlari (nuqta ruxsatlari, arizalar, marshrut, zakaz, qoldiq, aksiya) — oldin `send` ichida edi, endi `send` faqat javobni
yuborish. Panel: Support → Tezlik → «Tekshiruvlar (PRBC / 1C)». Diqqat: yangi xabar 5 s da javob bermay qayta yuborilsa, Telegram
birinchisini ham qabul qilgan bo'lishi mumkin — kamdan-kam ikki marta ko'rinadi (tahrirda bunday bo'lmaydi).

### Rasm yuklash, OCR va AI muddatlari (AN59, AN53 — 15.12)
- **Rasm yuklash** (getFile + fayl) jonli savolda jami: aniq matnli savolda **8 s** (javob matndan ham chiqadi), izohsiz yoki faqat
  alomatli («ishlamayapti») savolda **20 s** (oldin 8 s × 4 + 10 s × 3 gacha). 8 s da yuklanmasa — javob matn bo'yicha, jurnalda
  `savol 30385: rasm 8 s da yuklanmadi — javob matn bo'yicha (getFile … ms, yuklash … ms)`, savol xatosi «Fayl olinmadi: muddat tugadi».
- **OCR** izohsiz rasmda ko'pi bilan **10 s** kutiladi, agar ekran tanilgan bo'lsa yoki matn + qizil yozuv bo'lsa; ulgurmasa — javob
  shular bo'yicha, OCR javobdan keyin tugaydi (tahlil uchun), jurnalda `OCR 10 s da tugamadi`. Hech narsa bo'lmasa (tanilmagan rasm,
  matnsiz) — OCR avvalgidek kutiladi (aks holda savol bo'sh qoladi).
- **Nima sekin** (savolning `timing` maydoni): `m_begin` — oraliq xabar, `m_file` — getFile, `m_dl` — fayl yuklash, `m_tries` — urinishlar,
  `m_late` — muddat o'tdi, `m_match` — ekranni tanish (hammasi «media» ichida); `ocr_late` — OCR kutilmadi; `d_ai_run` — AI modeli
  (muddat shu qismga), `d_ai_ex` — xodim javoblari namunalari; `d_ai − d_ai_run` — so'rovni tayyorlash.

### Savol nega javobsiz qoldi (AN71 (c), 15.12)
Bot har savolni ishlagach jurnalga natijasini yozadi: `savol 30445: stage=- status=escalated javob=yo'q 1309 ms`. Tekshirish:
`journalctl -u foydali-support-bot | grep "savol 30445"`. Savol qayta ishlansa (masalan qo'shimcha rasm bilan), birinchi ishlov
o'lchovi savolning `timing.first` maydonida saqlanadi — oldin ustidan yozilardi (30445 da 16:12 dagi 10 daqiqalik jimlik sababi shu
sabab aniqlanmadi: AI javobi 16:12:36 da 3,1 s da kelgan, xato yo'q).

### «database is locked» (baza band)
Bazaga bir vaqtda faqat bitta yozuv bo'ladi (SQLite, WAL; kutish 20 s). Kimdir uzoq yozuv qilsa (masalan, deploydan keyin katta
ma'lumot skripti — 01.12 20:00:49, NSI), boshqa xizmatlar 20 s kutib «database is locked» beradi. Bot holatini yozish (oxirgi
xabar raqami, «oxirgi ulanish», xato matni) endi 3 marta, 2 s oraliq bilan qayta urinadi, bo'lmasa jurnalga ogohlantirish yozadi va
xabarlarni qabul qilish to'xtamaydi. Og'ir ma'lumot skriptlari ish vaqtidan tashqari va kichik bo'laklarda (har bo'lak alohida
tranzaksiya) yurgizilsin.

## Qat'iy qoidalar

- Tizim ishlab turibdi — **to'xtalish bo'lmasin**, xodimlar ma'lumoti o'zgarmasin.
- Migratsiyalar faqat **qo'shuvchi** (ustun/jadval qo'shish); server bazasi qayta yaratilmaydi, ma'lumot o'chirilmaydi.
- Har ma'lumot o'zgarishi va deploydan oldin zaxira.
- Kalitlar va parollar faqat env/shifrlangan holda; loglarga va fayllarga yozilmaydi.
- Shu serverdagi **bio-lab.uz** (portlar 3000, 8010) ga tegilmaydi.
- Shaxsiy ma'lumot tashqi xizmatlarga yuborilmaydi; Telegram'ga faqat bot yozadi.
- **Har o'zgarishda shu qo'llanma ham yangilanadi** (tegishli bob + O'zgarishlar tarixi).

## Kod tuzilishi (asosiy)

| Joy | Nima |
|---|---|
| `backend/support/` | Support bot: `engine.py` (javob tanlash), `runner.py` (Telegram oqimi), `tasks.py` (vazifa qarori), `resolution.py` (hal bo'ldimi), `ocr.py`, `vision.py` |
| `backend/prbc/` | PRBC: `client.py` (API), `tasks.py` (vazifa yaratish, kuzatish), `control.py` (SLA, holat sinxroni, ijrochi tanlash), `outlets.py` (mijoz holati), `people.py` (1C xodimlari), `management/commands/prbc_worker.py` |
| `backend/config/asgi.py` | ASGI ilova; kirish jurnalida (uvicorn / gunicorn access va error) so'rov manzilidagi `token=` qiymati `***` bilan yashiriladi |
| `deploy/foydali/foydali.nginx.conf` | nginx sayti; `foydali.access.log` formati `foydali_masked` — so'rov va referer'dagi `token=` / `access_token=` `***` (serverda sertifikatli fayl setup bilan qayta yozilmaydi — o'zgarish qo'lda kiritiladi, zaxira `/root/foydali.nginx.bak-*`). «>>> sayt» … «<<< sayt» orasi qo'shimcha domenlarga har deployda o'zi yoziladi |
| `backend/support/recheck.py` | Xodimga ketgan savolni hozirgi dvigatelda AI'siz qayta yurgizish (haftalik L1 o'lchovi, qoralama nomzodlari) — vaqt chegarasi bilan |
| `backend/onec/` | 1C (DMS) ulanishi — faqat o'qish: `models.py` (FOOD/NONFOOD, shifrlangan parol), `client.py` (`tapi`, ruxsat ro'yxati; yozadigan so'rovlar bloklangan; 8 s / 180 s), `views.py` (`/api/onec/`, faqat admin) |
| `backend/inventory/` | Inventarizatsiya: `views.py`, `io.py` (Excel), `acks.py` (tasdiqnoma), `catalog_extra.py` |
| `backend/zona/` | Platforma: modellar, qidiruv, AI, `docs.py` (qo'llanma API) |
| `frontend/src/components/` | `support/`, `views/prbc*.tsx`, `inventory/`, `docs/` |
| `frontend/src/lib/nav.ts` | Chap menyu |
