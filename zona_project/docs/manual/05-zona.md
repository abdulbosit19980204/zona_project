# Mas'uliyat platformasi (Zona)

> Kompaniya tuzilmasi va kim nimaga javobgarligi: bo'limlar, xodimlar, jarayonlar, matritsa, tasdiqlash, tahlil va
> "kimga murojaat qilish kerak" qidiruvi.

Bu modul Support bot va PRBC uchun **mas'ullar manbai**: bilim bazasidagi mas'ul, toifa mas'uli, guruh ijrochisi —
hammasi shu yerdagi xodim va jamoalardan olinadi.

## Asosiy bo'limlar

| Bo'lim | Nima uchun |
|---|---|
| **Umumiy ko'rinish** (`/zona`) | Platformaning umumiy ko'rinishi va ogohlantirishlar (panelning bosh sahifasi endi — bot tahlili) |
| **Tashkilot** | Bo'lim → jamoa → xodim tuzilmasi (xarita) |
| **Mas'uliyat xaritasi** | Xodim yoki jarayon tanlab, uning barcha aloqalarini ko'rish |
| **Bo'limlar, Xodimlar** | Ro'yxatlar; xodim kartasi (360°): vazifalari, vakolatlari, jarayonlari |
| **Kontaktlar** | Kompaniya kontaktlari (hudud kodi, Telegram) — PRBC bo'shaganlarni shu yerda belgilaydi |
| **Kim javob beradi** | Savol yozing — kimga murojaat qilish kerakligini topadi (lotin/kirill/rus, imlo xatolari) |
| **Shpargalka** | Tez-tez kerak bo'ladigan ma'lumotlar |
| **Mas'uliyatlar, Jarayonlar, Matritsa** | Har jarayonda kim egasi, bajaradi, tasdiqlaydi, nazorat qiladi, yordam beradi, zaxira |
| **Tasdiqlash** | O'zgarish takliflari (taklif → tasdiq) |
| **Tahlil, Yuklama, Bo'shliqlar, Hisobotlar** | Egasiz jarayonlar, mas'ulsiz vazifalar, kesishgan mas'uliyat, yuklama |
| **AI tahlillar, Audit** | AI so'rovlari tarixi va barcha o'zgarishlar jurnali |
| **Sozlamalar** | Foydalanuvchilar, rollar, AI provayderlar, til |

## Xodim va jamoa (mas'ul sifatida)

- **Xodim** (masalan, Saidabror, Xusniddin) — Telegram username'i bilan; PRBC'dagi shaxsga bog'lanadi.
- **PRBC kadri (HR2, 04.12).** Xodim oynasida (mavjud xodim, jamoa emas) **«PRBC kadri»** — ism, tabel, telefon yoki bo'lim
  bo'yicha qidirib kadrni tanlang. Bog'langanda **lavozim, telefon, email** kadrdan yoziladi va har kadrlar sinxronida
  (6 soatda) yangilanadi; qo'lda o'zgartirilgan maydon ustidan yozilmaydi (oynada «Qo'lda o'zgartirilgan» deb ko'rinadi).
  **Ism o'zgartirilmaydi** — yo'naltirish, javob matnlari va jamoa ro'yxatlari xodim ismiga tayanadi (PRBC'dagi F.I.Sh.
  kartada ko'rinadi). Huquq: Mas'uliyat platformasida **Tahrirlash** yoki undan yuqori.
- **Kadr ma'lumoti bir manbadan (HR3, 04.12).** Xodim kadrga bog'langan bo'lsa (qo'lda yoki avtomatik): **Xodim 360°** o'ng
  panelida «PRBC kadri» — F.I.Sh., lavozim, bo'lim, tabel, telefon, holat PRBC'dan (har sinxronda yangi); **Xodimlar** ro'yxatida
  lavozim PRBC'dagidan farq qilsa — «PRBC: lavozim · bo'lim» qatori. Kadr **ishdan bo'shagan** bo'lsa — hamma joyda qizil
  «Bo'shagan (sana)» belgisi, Xodim 360° da esa «mas'uliyatlari va vazifalarini boshqa xodimga o'tkazing» ogohlantirishi va egasi
  bo'lgan jarayonlar ro'yxati (bosilsa — xaritada ochiladi). Ko'rish — Mas'uliyat platformasida kamida **Ko'rish** darajasi.
- **Jamoa** (masalan, Pro-target, Supervayzerlar, IT support) — a'zolari (kontaktlar) bilan. Jamoa mas'ul bo'lsa,
  javobda a'zolar belgilanadi; vazifa ijrochisi a'zolardan PRBC'da topilgani.
- **Jamoa a'zosi (yakka xodim).** O'z kartochkasi bor xodim jamoa ishini ham bajarsa (masalan, Kamoliddin va Timur —
  «Dasturchilar jamoasi», Ulug'bek va Alisher bilan birga), xodim oynasida **«Jamoa a'zosi»** maydonida jamoani
  tanlang. Shunda: jamoa mas'ul bo'lgan savolda u ham belgilanadi; Support → Sozlamalarda jamoa ro'yxatida chiqadi;
  xodimlar hisobotida «Jamoa» ustunida jamoa nomi; **haftalik yuklamada** jamoa yuklamasidan teng ulush oladi
  (jamoa yuklamasi ÷ kontaktlar va a'zolar soni). Jamoaning o'z qatori o'zgarmaydi.
- **Asosiy operator (umumiy akkaunt).** Bir nechta odam ishlatadigan Telegram akkaunti (masalan @IT_StarGroup —
  «IT support (umumiy akkaunt)» jamoasida) uchun jamoa a'zolari ro'yxatida **«Asosiy operator»** tanlanadi
  (masalan, Xusniddin). Shunda bu akkauntdan yozilgan javoblar xodimlar hisobotida operator qatoriga qo'shiladi
  («@IT_StarGroup orqali» belgisi bilan), PRBC vazifasi ijrochisi ham operator bo'ladi. Operator tanlanmasa —
  umumiy akkaunt avvalgidek ijrochi hisoblanmaydi.
- Bo'limlar: IT xizmati, Dasturlash, Savdo, Savdo operatsiyalari.

## Mas'uliyat: kim uchun (agent yoki ofis)

Har mas'uliyat (savol turi) oynasida **«Kim uchun»** maydoni bor:

| Qiymat | Nima degani | Support bot |
|---|---|---|
| **Agentlar (ROP guruhlari)** — standart | Agent / supervayzer guruhlarda so'raydigan savol | Bot savolni shu mas'uliyatlar bo'yicha mas'ulga yo'naltiradi |
| **Ofis (ichki IT)** | Ofis xodimlarining ichki jarayoni (printer, tarmoq, server, dasturchilar) | Agent savoliga mas'ul bo'lib chiqmaydi |

«Kim javob beradi» qidiruvi va boshqa sahifalar ikkala turni ham ko'rsatadi. Dastlabki belgi (29.11): mas'uli Jahongir,
Abdulbosit yoki Dasturchilar jamoasi bo'lgan vazifalar — ofis, qolgani — agent. Noto'g'ri bo'lsa — vazifa oynasida
o'zgartiring. Agent guruhlarida uchramagan ofis vazifalari arxivlanmaydi — ular ichki IT ishi.

