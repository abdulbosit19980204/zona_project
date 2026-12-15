# Sozlamalar qo'llanmasi (skrinshotlar bilan)

> Qaysi sozlama qayerda, qanday o'zgartiriladi va nimaga ta'sir qiladi — har biri skrinshot bilan. Rasmni bossangiz,
> shu sahifada ko'rish oynasi ochiladi: g'ildirak yoki +/− — kattalashtirish, sudrash — siljitish, ikki marta bosish —
> 200% / moslash, ← → — bobdagi boshqa rasmlar, Esc yoki ✕ — yopish.

> Skrinshotlar **namunaviy ma'lumot** bilan olingan (sahifa ko'rinishi prod bilan bir xil; guruh, vazifa, ism-familiyalar
> misol uchun). Telefon raqamlari va parollar rasmlarda yashirilgan.

## Menyuda qayerda — bitta «Sozlamalar» markazi

Hamma sozlamalar **bitta sahifada**: chap menyu → **Sozlamalar** (`/settings`). Chapda bo'limlar to'rt guruhda,
telefonda — yuqorida suriladigan qator. Har bo'limning manzili bor (`/settings?s=<bo'lim>`) — havolani yuborsangiz,
o'sha bo'lim ochiladi. Oddiy foydalanuvchi faqat **Profil** va **Lug'at**ni ko'radi; qolganlari — administrator.

| Guruh | Bo'lim (`?s=`) | Nima sozlanadi |
|---|---|---|
| **Bot va guruhlar** | Botlar (`bots`) · Guruhlar (`groups`) · Javob berish (`answering`) · Rasmlar (`images`) · Guruh tarixi (`history`) · Vazifalar (`tasks`) · Xodimlar (`people`) · Umumiy (`general`) | Support bot — 1-bo'lim |
| **Ulanishlar** | AI va limitlar (`ai`) · PRBC ulanishi (`prbc`) · 1C ulanishi (`onec`) | bot AI javoblari va AI provayderlar (6-bo'lim); PRBC (2-bo'lim); 1C ([1C bobi](/docs/1c)) |
| **Qoidalar** | Avtomatik amallar (`actions`) · Mas'ullar (`owners`) · Ish vaqti (`hours`) | bot PRBC'da bajaradigan amallar ([PRBC bobi](/docs/prbc)); toifa egalari va zaxira; bot javob vaqti va PRBC vazifa muddati (SLA) |
| **Kirish va profil** | Foydalanuvchilar (`users`) · Profil (`profile`) · Lug'at (`dictionary`) | panel loginlari va rollar; o'z profilingiz |

**Eski manzillar ishlaydi** — mos bo'limga o'tkaziladi: `/support/settings?tab=…` → `/settings?s=…`,
`/prbc/settings` → `/settings?s=prbc`, `/onec` → `/settings?s=onec`, `/settings?tab=profile` → Profil.
**Yangi tochka ruxsatlari** (`/prbc/access`) — ish sahifasi bo'lib qoldi (PRBC vazifalar menyusida); undagi avtomatik
amallar kartasi Sozlamalar → **Avtomatik amallar**ga ko'chdi.

| Boshqa joyda qolganlar | Menyu yo'li |
|---|---|
| Vazifalarni kuzatish | Support bot → PRBC vazifalar → **Vazifalar nazorati** |
| Bilim bazasi (javoblar) | Support bot → Savollar → **Bilim bazasi** |
| Inventar katalogi va loginlar | IT inventarizatsiya → Sozlamalar → **Katalog**, **Loginlar va huquqlar** |

---

## 1. Support bot sozlamalari

Sozlamalar → **Bot va guruhlar** guruhi: Botlar, Guruhlar, Javob berish, Rasmlar, Guruh tarixi, Vazifalar, Xodimlar,
Umumiy. Kalitlar bosilishi bilan saqlanadi; raqam va matn maydonlari — pastdagi **Saqlash** paneli bilan.
**Ish vaqti** (bot javob vaqti hisobi) va **toifa mas'ullari** endi alohida bo'limlarda — Sozlamalar → Qoidalar →
**Ish vaqti** / **Mas'ullar**; bot AI javoblari (yoqish, kunlik limit, minimal ishonch) — Sozlamalar → **AI va limitlar**.

### 1.1 Botlar

![Botlar: nom, admin chat ID, rejim, token](img/sup-botlar.jpg)

- **+ Bot qo'shish** — yangi Telegram bot (token BotFather'dan).
- **Nom** va **Admin chat ID** — soya rejimidagi javob takliflari va ogohlantirishlar shu chatga boradi.
- **Rejim** — butun bot uchun: *Faqat yig'ish*, *Soya* (javob faqat admin chatiga), *Jonli* (guruhga javob), *O'chiq*.
- **Yangi token** — faqat o'zgartirish uchun; token shifrlangan saqlanadi va qayta ko'rsatilmaydi.
- **Shaxsiy chatdagi salom matni**, **Yoqilgan** kaliti.
- **Saqlash**, **Tekshirish** (token ishlayaptimi, bot barcha xabarlarni ko'radimi), **O'chirish**.

### 1.2 Guruhlar

**28.11 dan — ixcham jadval:** har guruh bitta qator — guruh (bot admini / oxirgi xabar), 7 kunlik savollar, rejim
(ro'yxat), «Tahlilga» va «PRBC vazifa» kalitlari, «Eski guruh → qaysi guruhga yo'naltiriladi». Qator oxiridagi ⌄ tugmasi
— yo'naltirish va havola tafsilotlari. (Quyidagi rasmlar avvalgi kartochka ko'rinishidan — mazmuni o'zgarmagan.)

![Guruhlar ro'yxati: har guruh — rejim, tahlil, PRBC vazifa, yo'naltirish](img/sup-guruhlar.jpg)

Har guruh kartasi:

![Guruh kartasi: Tahlilga qo'shish, PRBC vazifa, rejim, eski guruh, havola](img/sup-guruh-karta.jpg)

| Element | Nima qiladi |
|---|---|
| **Tahlilga qo'shish** | O'chirilsa — guruh savollari statistikaga kirmaydi (test guruhi uchun) |
| **PRBC vazifa** | O'chirilsa — guruh savollaridan vazifa ochilmaydi. **VAZIFALAR — o'chiq**, ROP guruhlari — yoqiq |
| **Rejim** (Bot rejimi / Faqat yig'ish / Soya / Jonli / O'chiq) | Shu guruh uchun alohida; "Bot rejimi" — botning umumiy rejimini oladi. "Hozir:" — amaldagi rejim |
| **Eski guruh — savollarni yo'naltirish** | Yangi guruhni tanlasangiz, bu guruh **eski** bo'ladi: bot javob bermaydi, odamni yangi guruhga yo'naltiradi |
| **Guruh havolasi** | Taklif havolasi (yo'naltirish xabarida yuboriladi). Bot admin bo'lsa o'zi oladi |
| **admin** belgisi | Bot guruhda admin — barcha xabarlarni ko'radi. Admin bo'lmasa — admin qiling |

Eski guruh shunday ko'rinadi (PRBC vazifa kaliti o'chiq va bloklangan):

![Eski guruh: yangi guruhga yo'naltirilmoqda](img/sup-eski-guruh.jpg)

Bir nechta eski guruhni birdan yo'naltirish — sahifa tepasidagi blok:

![Eski guruhlarni yangi guruhga yo'naltirish](img/sup-yonaltirish.jpg)

### 1.3 Javob berish

**28.11 dan — yig'iladigan bo'limlar:** Ish vaqti, Javob siyosati, Toifa bo'yicha mas'ul (ochiq), Guruhdagi javob,
«Hal bo'ldimi?», O'rganish, Aniqlik va tezlik (bosilsa ochiladi). Kalitlar va bo'limdagi raqamlar (maydondan
chiqqanda) darhol saqlanadi; qo'lda saqlanadiganlari o'zgarsa pastda bitta yopishqoq panel chiqadi: «N ta o'zgarish
saqlanmagan — Saqlash / Bekor». **Toifa bo'yicha mas'ul** qatorida — oxirgi 30 kunda shu toifada nechta savol bo'lgani
va kim haqiqatda javob bergani; tanlangan mas'ul ular orasida bo'lmasa — sariq ⚠ (mas'ulni tekshiring).

![Javob berish sozlamalari (to'liq)](img/sup-javob-berish.jpg)

Sahifa yuqoridan pastga (standart qiymatlar — [Support bot bobi](/docs/support-bot#barcha-sozlamalar-botlar-va-sozlamalar)):

1. **Ish vaqti** — boshlanishi/tugashi va ish kunlari: eslatmalar va "hal bo'ldimi?" so'rovlari faqat shu vaqtda.
2. **Bot chatda qaysi savollarga javob beradi** — *Faqat standart* / *Standart + bilim bazasi* / *Hammasi (AI ham)*.
3. **Guruhdagi javob** (chap ustun) — savol beruvchini / supervayzerni / mas'ulni belgilash, "qabul qilindi",
   👍/👎, "rahmat" → yopish, test eslatmasi, "⚠️ Xato javob" tugmasi, skrinshotlarni saqlash, **"hal bo'ldimi?"**
   (necha daqiqadan keyin), reaksiya — qabul qilindi, xodimdan so'rash, qayta so'rash, eslatmalar soni, javobni yig'ish,
   bitta suhbat oynasi. **«PRBC kartasi: keyingi qadam»** (AN48, standart — o'chiq): yoqilsa, «yangi nuqta ProTarget'da
   chiqmayapti» kartasida keyingi qadam yoziladi — nuqta marshrutda, lekin tashrif kuni bugun emas: kun nomi, «Подключения» va
   «Каталог → kod»; «Нет в маршруте»: PRBC'da «Добавить в мой маршрут». Pro-target va egasi matnni tasdiqlagach yoqing.
4. **Toifa bo'yicha mas'ul** (chap ustun pastida) — Klient, Aksiya, Tovar, Vizit, Marshrut, Zakaz, To'lov, Qoldiq,
   Kirish va boshqalar. **PRBC vazifa ijrochisi ham shundan aniqlanadi** (aksiya, to'lov, qoldiq → Saidabror;
   login → Xusniddin). Mas'ul — bitta xodim, jamoaning bitta a'zosi yoki **butun jamoa** (har jamoa ro'yxati boshida
   «Butun jamoa: Pro-target (Guzel, Eldar)»): butun jamoa tanlansa, javobda va vazifada uning barcha a'zolari
   belgilanadi. Jamoaga qo'shilgan yakka xodimlar (masalan, Dasturchilar — Kamoliddin, Timur) ham shu ro'yxatda.
   Har toifada ikkinchi ustun — **zaxira mas'ul** (aralash ishlar uchun, masalan aksiya): javobda asosiy bilan birga
   belgilanadi («Javob beradi: @asosiy · zaxira: @zaxira»). PRBC vazifasida kuzatuvchi bo'lishi — PRBC sozlamasidagi
   «zaxira mas'ulini ham kuzatuvchi qilish» kaliti bilan (standart o'chiq). Standart — zaxirasiz;
   asosiy tanlanmagan toifada zaxira tanlab bo'lmaydi.
5. **O'rganish** (o'ng ustun) — o'z-o'zini o'qitish, javoblarni har safar boshqacha yozish, oraliq xabar, xodim
   tuzatishi darhol qo'llanadigan daraja, xodim javoblaridan o'rganish, admin chatiga nomzodlar va soya javoblari.
6. **Aniqlik va tezlik** — AI asosiy javob beradi va chegarasi (95%), bazadan javob chegarasi (72%), takroriy rasmlar
   oynasi (90 s), ketma-ket xabarlar (12 s), qoida chegarasi (60%), bir vaqtda savollar (10), javob imzosi;
   **Semantik qidiruv (AI'siz)** kaliti (standart o'chiq) va chegarasi (tavsiya 94%) — [Support bot](/docs/support-bot), 4a.
7. **Teglar (savol turlari)** — tahlil uchun toifalar: nomi va kalit so'zlar (vergul bilan; regex uchun `re:`).

### 1.4 Rasmlar

**Javob mediasi** — bot javobiga biriktirilgan rasm, video va fayllar:

| Sozlama | Standart | Nima qiladi |
|---|---|---|
| Ko'rinishi | Fayl | Fayl — ixcham qator; Rasm / video — to'liq ko'rinish; Yuborilmaydi — faqat matn |
| Bitta javobda fayllar soni | 1 | Birinchisi javob matni bilan bitta xabarda, qolganlari bitta guruhda |
| Takror yubormaslik (soat) | 24 | Shu odam shu javobni yaqinda olgan bo'lsa — media qayta ketmaydi (0 — har safar) |

Bitta yozuv uchun: Bilim bazasi → yozuv → **Media**: ko'rinishni tanlang yoki faylni **Chernovik** ga o'tkazing (fayl yozuvda turadi,
guruhga yuborilmaydi). Javob matni 1024 belgidan uzun bo'lsa (masalan, jonli PRBC kartasi bilan) — Telegram chegarasi sababli
fayl alohida ketadi.

![Rasmlar: OCR, rasm turini tanish, saqlash muddati](img/sup-rasmlar.jpg)

OCR (rasmdagi yozuv), rasm turini namunalar bo'yicha tanish va chegarasi, avtomatik o'rgatish, asl rasm va eskizni
saqlash muddati.

### 1.5 Guruh tarixi

![Guruh tarixi: eski xabarlardan o'rganish](img/sup-tarix.jpg)

Telegram akkaunt orqali **faqat o'qish** rejimida guruhlarning eski savol-javoblari olinadi va bot ulardan o'rganadi.
Necha kunlik, rasmlar ham, tungi oyna.

### 1.6 PRBC vazifalari (Support tomoni)

![PRBC vazifalari: statistika, rejim, qoidalar, yaratilgan vazifalar](img/sup-vazifalar.jpg)

Vazifa rejimi — **PRBC API** bo'lishi kerak (tizim vazifani o'zi ochadi va kuzatadi):

![Vazifa rejimi: PRBC API](img/sup-vazifa-rejimi.jpg)

Qaysi savollarga vazifa (eski usul — mas'ul tanlangan bo'limda bo'lsa). Hozir "odamga uzatilgan har savolga vazifa"
yoqiq (PRBC sozlamalarida), shuning uchun bu bo'limlar qo'shimcha:

![Qaysi savollarga vazifa: bo'limlar, xodimlar, jamoa ijrochisi](img/sup-vazifa-qoidalari.jpg)

Pastda — **yaratilgan vazifalar** ro'yxati (navbatda / yaratildi / bajarildi / xato).

### 1.7 Xodimlar va Umumiy

![Xodimlar: Telegram foydalanuvchilar va xodimlar](img/sup-xodimlar.jpg)

**Xodimlar** — Telegram foydalanuvchilari kim (xodim yoki agent), xodimlar ro'yxati va bog'lanish.

**PRBC kadri (HR2, 04.12).** «Telegram foydalanuvchilar» jadvalida **«PRBC kadri»** ustuni: kontakt qaysi PRBC HR kadriga
bog'langani (bo'shagan bo'lsa — qizil «Bo'shagan»). **«tanlash»** — ism, tabel, telefon yoki bo'lim bo'yicha qidirib kadrni
tanlang: kontaktning haqiqiy ismi (F.I.Sh.), lavozimi, bo'limi va telefoni kadrdan yoziladi va har kadrlar sinxronida (6 soatda)
yangilanadi; qo'lda o'zgartirilgan maydon ustidan yozilmaydi. Kadr boshqa kontaktga bog'langan bo'lsa — ko'chirishni so'raydi.
Huquq: Support bot modulida **Tahrirlash** yoki undan yuqori.
**Xodimlar ro'yxati (HR3).** Mas'uliyat xodimi kadrga bog'langan bo'lsa — lavozimi PRBC'dagidan farq qilganda «PRBC: lavozim ·
bo'lim» qatori, kadr bo'shagan bo'lsa — qizil «Bo'shagan (sana)» belgisi.

![Umumiy sozlamalar](img/sup-umumiy.jpg)

**Umumiy** — **AI javoblari** (yoqish), kunlik AI so'rov limiti (200), AI minimal ishonch (70%) va **Telegram API**
(API ID va hash — guruh tarixini o'qish uchun; shifrlangan saqlanadi). AI provayder va kalitlari — Mas'uliyat
platformasi → Sozlamalar → AI (6-bo'lim).

**1 soat xodim ishi narxi (so'm)** — standart 0. Kiritilsa, bosh sahifadagi «Tejalgan xodim vaqti» so'mda ham
ko'rsatiladi (tejalgan soat × narx). 0 bo'lsa — faqat soat.

---

## 2. PRBC sozlamalari

Sozlamalar → Ulanishlar → **PRBC ulanishi** (`/settings?s=prbc`). Vazifa muddati (SLA), ish soatlari va kunlari —
Sozlamalar → Qoidalar → **Ish vaqti** (shu yerda bot ish vaqti ham).

![PRBC sozlamalari (to'liq sahifa)](img/prbc-sozlamalar.jpg)

### 2.1 Ulanish va asosiy sozlamalar

![Ulanish: telefon, parol, loyiha, ijrochilar, kuzatuvchilar, moslash, kalitlar](img/prbc-ulanish.jpg)

1. **PRBC telefon raqami va parol** — administratorning PRBC akkaunti (parol shifrlangan; o'zgartirmaslik uchun bo'sh
   qoldiring).
2. **Biz yaratadigan vazifalar loyihasi** — guruhga bog'lanmagan savollar uchun (hozir «STAR GROUP | IT Поддержка»).
3. **Standart ijrochilar (mas'ul)** — vazifa egasi aniqlanmasa shu odamlar mas'ul bo'ladi. «Ism bo'yicha qo'shish…»
   maydoniga ismning 2 ta harfini yozing va ro'yxatdan tanlang; ✕ — olib tashlash. «Saqlash»ni bosing.
4. **Kuzatuvchilar** — bot ochadigan har vazifaga. Standart — **faqat siz** (ulangan akkaunt, «siz» belgisi bilan).
   Boshqa odamni xuddi shunday ism bo'yicha qo'shasiz, ✕ bilan olib tashlaysiz; o'zingizni ✕ qilsangiz — «Meni ham
   kuzatuvchi qilish» o'chadi.
5. **Telegram → PRBC moslash** — `username=PRBC id`, vergul bilan (masalan, `stargroupsaid=51`). Umumiy
   `it_stargroup` akkaunti ijrochi bo'lmaydi.
6. **Kalitlar:** ulanish yoqilgan, bo'shaganni avtomatik belgilash, qurilmalar ro'yxati, meni kuzatuvchi qilish,
   toifaning zaxira mas'ulini ham kuzatuvchi qilish (standart o'chiq),
   bajarilganda savolni yopish, fayllarni yuklash, guruhga "ochildi" / "bajarildi" xabari, **mijoz holatini
   PRBC'dan tekshirish**, **panelga PRBC orqali kirish** (standart yoqiq), **yangi PRBC xodimiga akkaunt ochish**
   (standart yoqiq; o'chirsangiz — faqat bog'langan akkauntlar kiradi). Batafsil: PRBC bobi → «PRBC orqali kirish».
7. **Saqlash**, keyin **Ulanishni tekshirish** — qaysi PRBC manbalari ochiqligi ko'rsatiladi.

### 2.2 Vazifa nazorati (muddat)

![Vazifa nazorati: muddat, ustuvorlik, ish vaqti, kalitlar](img/prbc-muddat.jpg)

| Maydon | Hozir | Ta'siri |
|---|---|---|
| Hal qilish muddati | 10 daqiqa | Har vazifaga shu muddat qo'yiladi (ish vaqtida) |
| Ustuvorlik | Yuqori | PRBC'dagi priority |
| Ish boshlanishi / tugashi | 9 / 18 | Muddat faqat shu oraliqda hisoblanadi |
| Ish kunlari | Du–Sha | Yakshanbada kelgan savol muddati — dushanba 09:10 |
| Odamga uzatilgan har savolga vazifa | yoqiq | Bot javob bera olmagan har savol — vazifa |
| Savol holati vazifaga o'tadi | yoqiq | Javob yozildi → In Progress, hal bo'ldi → Done |
| Muddat o'tsa — ogohlantirish | yoqiq | PRBC'da izoh + "shoshilinch" |

O'zgartirgach **Saqlash** — keyingi vazifalardan amal qiladi.

### 2.3 Guruh → PRBC loyiha (vazifa, loyiha, ijrochi)

![Guruh jadvali: Vazifa kaliti, PRBC loyiha, Ijrochi](img/prbc-guruh-jadval.jpg)

Har qatorda:
- **Vazifa** — shu guruhdan vazifa ochiladimi (VAZIFALAR va eski guruhlar — o'chiq; eski guruh tagida
  "eski guruh → …" yozuvi).
- **PRBC loyiha** — vazifa qaysi loyihada ochiladi. Ko'k "taklif: …" — nomga qarab topilgan loyiha, bosilsa qo'yiladi;
  tepadagi **"Takliflarni qo'llash"** — hammasini birdan. **"Loyihalarni yangilash"** — PRBC'dan ro'yxatni qayta o'qish.
- **Ijrochi** — *Avto* (javob yozgan → mavzu mas'uli → toifa mas'uli → standart) yoki aniq xodim.

### 2.4 Mijoz holatini tekshirish

![Mijoz holatini tekshirish: STIR yoki 1C kodi](img/prbc-mijoz-tekshirish.jpg)

STIR, JShShIR yoki 1C kodini (UZ-…) yozib **Tekshirish** — bot guruhda aynan shu javobni beradi (UZ/RU almashtirish
mumkin).

---

## 3. Vazifalar nazorati

Support bot → PRBC vazifalar → **Vazifalar nazorati**.

![Vazifalar nazorati (to'liq)](img/prbc-nazorat.jpg)

- Tepada ko'rsatkichlar: ochiq, muddati o'tgan, 5 daqiqada tugaydi, bugun bajarildi, muddatida %, o'rtacha vaqt.
- Ro'yxatda har vazifa: taymer (yashil / sariq / qizil +kechikish), kod, savol, kimdan va qaysi guruhdan, ijrochi,
  holat va tugmalar:

![Ochiq vazifalar: taymer, holat, Boshlash / Bajarildi](img/prbc-nazorat-royxat.jpg)

| Tugma | Nima qiladi |
|---|---|
| **▶ Boshlash** | PRBC'da "In Progress" (izoh: kim boshladi) |
| **✓ Bajarildi** | PRBC'da "Done"; savol ham yopiladi |
| 💬 | Guruhdagi savolni Telegram'da ochish |
| ↗ | Vazifani PRBC'da ochish |

- Filtrlar: Hammasi / Muddati o'tgan / Yangi / Jarayonda, qidiruv, ijrochi.
- Pastda: **xodimlar bo'yicha** va **guruhlar bo'yicha** statistika (30 kun) va 1C xodimlari qisqacha.
- Vazifasiz ochiq savol bo'lsa — sariq ogohlantirish va **"Hammasiga vazifa ochish"**.

### Vazifalar va 1C xodimlari

![Vazifalar: tur va davr, holat kartalari, xodimlar va guruhlar jadvali, tanlangan vazifalar](img/prbc-vazifalar.jpg)

**Vazifalar** sahifasida jadvaldagi istalgan raqamni bosing — ro'yxat aynan shu xodim (yoki guruh) va shu holat bo'yicha
chiqadi. Masalan, xodimning "Kech bajarilgan" raqami:

![Xodim jadvalidagi raqam bosildi: faqat shu xodimning kech bajarilgan vazifalari](img/prbc-vazifalar-tanlov.jpg)

![1C xodimlari: ishlayapti, bo'shayapti, bo'shagan, bog'lanishlar](img/prbc-1c-xodimlar.jpg)

---

## 4. Bilim bazasi va tasdiqlash

![Bilim bazasi](img/sup-bilim-bazasi.jpg)

- **Yangi javob** — turi (savol-javob yoki standart holat), sarlavha, savol ko'rinishlari, shartlar, javob (uz/ru),
  mas'ul, "vazifa yaratiladi". Maydonlar ma'nosi — [Support bot bobi](/docs/support-bot#bilim-bazasi).
- Yozuvni ochib tahrirlang; har o'zgarish versiyada saqlanadi.

![Tasdiqlash navbati](img/sup-tasdiqlash.jpg)

**Tasdiqlash navbati** — bot yoki xodimlar taklif qilgan yangi javoblar va tahrirlar: ✅ tasdiqlash yoki ❌ rad etish.

---

## 5. IT inventarizatsiya

![Katalog: qurilma turlari, faol/nofaol, guruhni yoqish](img/inv-katalog.jpg)

**Katalog** — tur yonidagi kalit bilan yoqish/o'chirish, "Guruhni yoqish", filtr (Hammasi / Faol / Nofaol), turni
ochib tahrirlash.

![Loginlar va huquqlar](img/inv-loginlar.jpg)

**Loginlar va huquqlar** — filiallarga va direktorlarga login yaratish, loginlar fayli (Excel), parolni tiklash.

---

## 6. Panel foydalanuvchilari va AI

Sozlamalar → **Foydalanuvchilar** (`?s=users`), **AI va limitlar** (`?s=ai`), **Profil**, **Lug'at**.

![Foydalanuvchilar va rollar](img/zona-foydalanuvchilar.jpg)

**Foydalanuvchilar** — panelga kim kiradi va qaysi rol bilan (administrator / muharrir / kuzatuvchi / faqat
inventarizatsiya / faqat NSI / faqat AI sarfi).

**PRBC kadri (HR2, 04.12).** Foydalanuvchi oynasida «PRBC kadri» — ism, tabel, telefon yoki bo'lim bo'yicha qidirib PRBC HR'dagi kadrni
tanlang. Bog'langanda lavozim va telefon kadrdan olinadi va har kadrlar sinxronida (6 soatda) yangilanadi; lavozim yoki telefonni
qo'lda o'zgartirsangiz — o'sha maydon sinxron bilan ustidan yozilmaydi. Ro'yxatda har foydalanuvchining kadri yoki «bog'lanmagan»;
kadr bo'shagan, login esa faol bo'lsa — qizil **«Bo'shagan kadr — login faol»** belgisi (loginni o'chirish yoki tekshirish kerak).

**PRBC orqali kirgan yangi xodim (15.12).** Panelda akkaunti yo'q PRBC xodimi PRBC orqali birinchi kirganda unga yopiq akkaunt
ochiladi: login `prbc<id>`, izohda «PRBC orqali kirgan (sana)». Unga kerakli modullarni shu yerda bering. Agar u aslida mavjud
akkauntning egasi bo'lsa, o'sha akkauntda «PRBC kadri»ni tanlang. Yangi akkauntni esa o'chiring.

**Profil → PRBC akkaunti.** Har foydalanuvchi o'z PRBC akkauntini o'zi bog'laydi: Sozlamalar → Profil → «PRBC akkaunti» →
**Bog'lash** → telefon + parol yoki Telegram. Keyin kirish sahifasidagi PRBC / Telegram tablari shu akkauntga kiradi.

**Modullar va kirish darajasi** (foydalanuvchi oynasining pastida). Har modulga **alohida** daraja beriladi:
Mas'uliyat platformasi, Support bot, PRBC integratsiya, IT inventarizatsiya, NSI tozalash, QR Drive, AI sarfi.

| Daraja | Nima beradi |
|---|---|
| Ruxsat yo'q | Modul menyuda yo'q, sahifasi ochilmaydi, API «moduliga ruxsatingiz yo'q» (403). **AI sarfi bundan mustasno** — hammaga kamida «ko'rish» (faqat o'z qurilmalari) |
| Ko'rish | Faqat o'qiydi (savol berish, taklif yuborish kabi o'z amallari mumkin) |
| Tahrirlash | Ma'lumotni o'zgartiradi (tuzilma, javoblar, vazifalar va h.k.) |
| To'liq | Modul sozlamalari va boshqaruvi (masalan AI sarfida — hamma qurilma va akkauntlar, PRBC'da — boshqaruv amallari) |

**Belgilanmagan modul — yopiq.** Yangi foydalanuvchi hech qaysi modulsiz yaratiladi — kerakli modullarni belgilang. Ro'yxat jadvalida
har foydalanuvchining modullari va darajasi ko'rinadi («modul berilmagan» — qizil). **Administrator** roli — hamma modulda to'liq;
butun tizim sozlamalari (foydalanuvchilar, AI provayderlar, botlar) faqat administratorga ochiq — moduldagi «To'liq» buni bermaydi.
Inventarizatsiya va NSI ichida dostup berilganda (menejer / rahbar / filial xodimi; boshqaruvchi / tozalovchi / kuzatuvchi) shu modul
darajasi avtomatik yoziladi (boshqaruvchi — To'liq, rahbar / kuzatuvchi — Ko'rish). Modul darajasi — yuqori chegara: ichki dostup
undan oshmaydi. Boshqaruv markazida butunlay o'chirilgan modul hech kimga ochilmaydi. Hech qaysi modul berilmagan foydalanuvchi
kirganda «Sizga hali hech qaysi modul berilmagan» ko'radi.

![AI provayderlar](img/zona-ai.jpg)

**AI** — provayderlar va kalitlar (shifrlangan), qaysi vazifaga qaysi model.

Asosiy va zaxira model javob bermasa, bot avtomatik ravishda faol provayderlarning tejamkor modellarini sinaydi (Gemini:
flash-latest, flash-lite-latest, 2.5-flash; Claude: haiku, sonnet; OpenAI: gpt-5-mini). Xato bergan model zanjir oxiriga
suriladi: band (503) — 2 daqiqa, limit yoki balans tugagan — 30 daqiqa, provayderda yo'q («no longer available») —
24 soat. Shunda har savolda ishlamaydigan modelni kutib javob kechikmaydi. AI holati va xatolar — bosh sahifa va har
kungi 📊 AI hisoboti.

**Jonli javob muddati (AN10, 04.12 dan).** Guruhdagi savolga **butun AI zanjiri jami 8 soniya** — zaxira modellar va ichki
chaqiruvlar (masalan, supervayzer savolidagi ikkinchi AI) shu 8 s ichida; vaqt tugasa AI natijasi kutilmaydi, savol qoida /
standart bo'yicha **mas'ulga uzatiladi** (o'zgartirish: server muhitida `ZONA_AI_LIVE_TOTAL`, standart 8). Soya / tekshiruv
rejimida — avvalgidek 25 s (savolga jami 30 s). **Har bir modelga ko'pi bilan 8 soniya** (`ZONA_AI_LIVE_PER_CALL`) — birinchi
model tez xato bersa, qolgan vaqtda keyingi model sinaladi. Har savolning «Tezlik» ma'lumotida `d_ai_models` — har model urinishi
(model, ms, javob berdimi). **Matnli savol + rasm:** to'liq OCR rasm yuklangan zahoti fonda boshlanadi va ko'pi bilan **3 soniya** kutiladi; ulgurmasa
javob savol matni (va qizil xato yozuvi) bo'yicha, OCR javobdan keyin saqlanadi. Umuman kutmaslik bo'lmaydi: «Кушиб беринг
Навоий СР3» + moderatsiya ekrani kabi savolda javob faqat ekran matnidan. Faqat rasm (izohsiz) — avvalgidek OCR kutiladi. Vaqti tugagan modeldan keyin **boshqa model** sinaladi (bir model
bir nechta kalitda bo'lsa ham). Model (kalitdan qat'i nazar) **ketma-ket 2 marta** vaqtida javob bermasa — u
**20 daqiqa** barcha jarayonlarda (bot, panel, worker) zanjir oxirida. Umumiy muddat tugagach sinalmagan modellar AI
xatolari statistikasiga yozilmaydi (oldin soxta «Javob muddati tugadi» xatolari ko'payardi). 8 soniya — **haqiqiy devor soati**
(03.12 dan): model javobni bo'laklab yuborsa yoki kutubxona o'zi qayta ursa ham bitta urinish 8 s dan oshmaydi (jonli savolda Claude
kutubxonasi qayta urinmaydi; oldin 8 + 8 = 16 s bo'lardi).

---

## Qo'llanmaning o'zi

![Qo'llanma: boblar, qidiruv, mundarija](img/qollanma.jpg)

Chap menyu → **Qo'llanma**. Har o'zgarish bilan yangilanadi; [O'zgarishlar tarixi](/docs/ozgarishlar).
