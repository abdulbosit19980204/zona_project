# Umumiy ko'rinish

> Foydali paneli nimalardan iborat, qaysi modul nima qiladi va qo'llanmadan qanday foydalanish kerak.

**Foydali** (foydali.xisobchim.uz, xuddi shu sayt — foydali.stargroup.uz) — StarGroup IT bo'limining yagona paneli. U bir nechta mustaqil moduldan iborat va
chap menyuda har biri alohida bo'lim bo'lib ko'rinadi.

**Bosh sahifa — butun tizim tahlili** (`/`, menyuda Support bot → «Bosh sahifa»): kirgandan keyin birinchi ochiladigan
sahifa. Davr tanlanadi (standart — bugun), har raqam oldingi teng davr bilan solishtiriladi: bot o'zi hal qilgan savollar,
tejalgan xodim vaqti, tezlik, ochiq savollar, grafiklar, «+» va «−», kamchiliklar va butun tizim (PRBC, 1C tekshiruvlari,
inventarizatsiya, AI sarfi). Batafsil — [Support bot → Bosh sahifa](/docs/support-bot). Mas'uliyat platformasining umumiy
ko'rinishi `/zona` da.

## Modullar

| Modul | Nima qiladi | Kim ishlatadi | Qo'llanma |
|---|---|---|---|
| **Support bot** | Telegram guruhlaridagi agent va supervayzerlar savollariga avtomatik javob beradi, bilim bazasini yuritadi, javob topilmasa xodimga uzatadi | IT support, administrator | [Support bot](/docs/support-bot) |
| **PRBC vazifalar** (Support bot ichida) | Savollardan PRBC'da vazifa ochadi, muddat va holatini nazorat qiladi, 1C xodimlarini sinxronlaydi, mijoz holatini PRBC'dan tekshiradi | IT rahbari, administrator | [PRBC va vazifalar](/docs/prbc) |
| **IT inventarizatsiya** | Filiallardagi IT qurilmalarini xodimlar telefondan kiritadi; boshqaruvchi nazorat qiladi, eksport qiladi | Filial xodimlari, direktorlar, IT | [IT inventarizatsiya](/docs/inventarizatsiya) |
| **Mas'uliyat platformasi (Zona)** | Kompaniya tuzilmasi: bo'limlar, xodimlar, jarayonlar, kim nimaga javobgar; savolga kim javob berishini topish | Rahbarlar, IT | [Mas'uliyat platformasi](/docs/zona) |
| **QR Drive** | Fayllarni QR orqali almashish xizmati (alohida servis) | IT | — |
| **Qo'llanma** | Shu hujjat — butun tizimning yo'riqnomasi | Hamma | — |

## Menyu tuzilmasi

Har modul chap menyusi bir xil tartibda: **Asosiy → Boshqaruv / Savollar → Tahlil → Sozlamalar**; har sahifa ko'pi bilan
2 bosishda ochiladi, bir sahifa menyuda ikki marta uchramaydi.

| Modul | Guruhlar |
|---|---|
| Support bot | **Asosiy** (Bosh sahifa) · **Savollar** (Guruh savollari, Tasdiqlash navbati, Bilim bazasi, Rasm turlari) · **Tahlil** (Tahlil, Konstruktor) · **PRBC vazifalar** (Nazorat, Vazifalar, 1C xodimlari, Yangi tochka ruxsatlari, Jurnal) · **Sozlamalar** |
| Mas'uliyat platformasi | **Asosiy** · **Boshqaruv** · **Tahlil** (shu jumladan AI tarixi va Audit) · **Sozlamalar** |
| QR Drive | **Asosiy** (Umumiy ko'rinish) · **Boshqaruv** (Fayllar, Xodimlar, So'rovlar) · **Tahlil** (Tahlil, Xatolar, Audit, Tizim) · **Sozlamalar** |
| IT inventarizatsiya | **Asosiy** (Umumiy ko'rinish, Telefon rejimi) · **Boshqaruv** (Qurilmalar, Xodimlar, Filiallar, Import/eksport) · **Tahlil** (Tarix) · **Sozlamalar** (Loginlar, Katalog) |

Har sahifa tepasida bir xil sarlavha: nom, bir qatorli tavsif va o'ngda amallar (filtr, davr, yangilash). Bo'limlar
orasida — faqat chap menyu orqali (sahifa ichida takroriy yorliqlar qatori yo'q).
Hamma joyda bir xil: sana «dd.mm HH:MM», sonlar «12 345»; **yashil** — joyida, **sariq** — ogohlantirish, **qizil** —
xato yoki muddati o'tgan.

**Sozlamalar** — bitta joy: menyudagi «Sozlamalar» hamma sozlamalarni (bot, AI, PRBC, 1C, avtomatik amallar,
mas'ullar, ish vaqti, foydalanuvchilar) bitta sahifada ochadi — [Sozlamalar qo'llanmasi](/docs/sozlamalar).

## Asosiy oqim: savoldan yechimgacha

1. Agent Telegram guruhida savol yozadi (matn, skrinshot yoki ikkalasi).
2. **Support bot** savolni tushunadi: matn, rasm turi, rasmdagi yozuv (OCR), qizil xato yozuvi.
3. Javob bilim bazasida bo'lsa — darhol javob beradi (standart holat aynan bazadagi matn bilan).
4. Savolda mijozning STIR, JShShIR yoki 1C kodi bo'lsa — PRBC'dan mijoz arizasining **jonli holatini** o'qib qo'shadi.
5. Javob topilmasa — savol xodimga uzatiladi va **PRBC vazifasi** ochiladi (kimga tegishli bo'lsa — o'shanga,
   o'z guruhining loyihasida, 10 daqiqalik muddat bilan).
6. Xodim javob yozsa — vazifa «In Progress», savol hal bo'lsa — «Done». Hammasi avtomatik.
7. **Vazifalar nazorati** sahifasida rahbar ochiq vazifalarni, muddati o'tganlarni va xodimlar statistikasini ko'radi.

## Telefonda ishlash

Ekran eni 768 px dan kichik bo'lsa (telefon), chap menyu yashiriladi: yuqori chap burchakdagi **☰** tugmasi menyuni
chapdan ochadi, bo'lim tanlanganda menyu o'zi yopiladi. Yuqori panel ixchamlashadi (qidiruv va til — faqat belgi,
kompaniya tanlovi yashirin). Support sahifalari 375 px enida gorizontal surilmaydi: sarlavha tugmalari va filtrlar
keyingi qatorga o'raladi; uzun holat qatori (Tasdiqlangan / Ko'rib chiqilmoqda / …) o'z qatorida suriladi.

## Kirish va huquqlar

- Panelga kirish (kirish sahifasidagi uchta tab):
  - **PRBC** — prbc.uz'dagi telefon (yoki login) va parol. Parol bizda saqlanmaydi, uni PRBC'ning o'zi tekshiradi.
  - **Telegram** — QR kodni telefon kamerasi bilan skanerlang yoki «Telegram'da ochish»ni bosing. @prbc_bot ochiladi,
    u yerda «Tasdiqlash»ni bosasiz va panel o'zi ochiladi (5 daqiqa ichida).
  - **Panel logini** — panelning o'z login-paroli (administrator, inventarizatsiya filial loginlari).
- PRBC orqali faqat PRBC'da ro'yxatdan o'tgan va faol xodim kiradi. Batafsil: PRBC bobi → «PRBC orqali kirish».
- Rollar: **ko'ruvchi**, **muharrir**, **administrator**.
- PRBC bo'limlari, Support sozlamalari va inventar boshqaruvi faqat **administrator**ga ko'rinadi.
- Inventarizatsiya alohida loginlarga ega (filial xodimi, direktor — faqat ko'rish, boshqaruvchi).

## Qo'llanmadan foydalanish

- Chap menyu → **Qo'llanma**. Har bob alohida; yuqoridagi qidiruv barcha boblardan so'z qidiradi.
- O'ng tomonda bob mundarijasi bor (katta ekranda).
- Qayerda nima sozlanishi skrinshotlar bilan — [Sozlamalar qo'llanmasi](/docs/sozlamalar). Rasmni bossangiz, shu
  sahifada kattalashtirib ko'rish oynasi ochiladi.
- Qo'llanma kod bilan birga yangilanadi: tizimga har o'zgarish kiritilganda tegishli bob ham yangilanadi va
  [O'zgarishlar tarixi](/docs/ozgarishlar)ga yoziladi. Fayllar: `docs/manual/*.md`.

## Muhim qoidalar (har doim)

> Tizim ishlab turibdi — xodimlar ma'lumot kiritmoqda. Har deploy va ma'lumot o'zgarishidan oldin bazaning zaxirasi
> olinadi, migratsiyalar faqat **qo'shuvchi** (hech narsa o'chirilmaydi), server bazalari hech qachon qayta
> yaratilmaydi. Shu serverdagi **bio-lab.uz** saytiga tegilmaydi.
