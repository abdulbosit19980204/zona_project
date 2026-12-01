# NSI tozalash
> Бух ↔ ДМС ma'lumotnomalarini tozalash: tovarlar, dubllar, birliklar, omborlar. Har bo'lim alohida xodimlarga ochiladi.

Manzil: chap menyu → **NSI tozalash** (`/nsi`). «Faqat NSI» loginlari boshqa sahifalarga kira olmaydi.

## 1. Javobgarlik ogohlantirishi
Baza tozalovi shu yerda belgilangan qarorlar bo'yicha amalga oshiriladi; keyingi xatolar uchun qarorni belgilagan xodim javobgar.
Birinchi kirishda xodim buni o'qib, rozilik beradi (kim, qachon, qaysi matn — saqlanadi). Roziliksiz qaror qabul qilinmaydi.
Ogohlantirish har ish ekranida va to'plam bilan saqlashda ko'rinib turadi.

## 2. Bo'limlar
| Guruh | Bo'lim | Qaror |
|---|---|---|
| Birlashtirilganlar (5-fayl) | Бух STAR, Бух SUPP | Har xil — ajratish / Dubl — to'g'ri / Bilmayman |
| Tovarlar | STAR ↔ ДМС, SUPP ↔ ДМС | Mos / Boshqa kod / DMS'da yo'q |
| Tovarlar | ДМС без пары | Бух kodi / Бух'da yaratish / Бух'da kerak emas (sababi bilan) |
| Dubllar | Бух STAR, Бух SUPP, ДМС Food, ДМС NonFood | Birlashtirish (asosiy karta) / Dubl emas |
| Birliklar | Пары единиц, Остаток в N раз | Koeffitsient / Qoldiq xatosi |
| Omborlar | Склады | STAR / SUPP / никуда, ombor va bo'linma |

- Filtrlar: Qilinmagan, Qilingan, Keyinroq, Qayta ko'rish, Hammasi; muammo turi, brend, qoldig'i bor, men qilganlar, qidiruv.
- Ko'rinish: **Karta** (birma-bir, keyingisi o'zi ochiladi) va **Ro'yxat** (belgilab, 500 tagacha to'plam bilan saqlash).
- Klaviatura: 1–4 — amallar, ← → — oldingi / keyingi. Telefonda tugmalar ekran pastida.
- Saqlangandan keyin «Bekor qilish» chiqadi; keyin ham **Tarix** bo'limidan qaytarish mumkin.

- **Izohlar:** har tugma ostida nima qilishi yozilgan; «i» belgisi va **Yo'riqnoma** — to'liq tushuntirish va Excel'ga nima yozilishi. Har amal birinchi marta
  bosilganda so'raladi («boshqa so'ramang» ni belgilash mumkin). Nomlari juda farqli (60% dan past) kartalarni birlashtirishda — har safar so'raladi.

## 3. Dublni birlashtirish
Bir xil tovar bitta ekranda chiqadi: STAR va SUPP da «Товар ДМС (код)», Food va NonFood da «Артикул бух.» bo'yicha (4-fayldagi guruhlar aynan o'zi).
Guruhdagi kartalar «Tovarlar» ro'yxatida takrorlanmaydi; 4-faylda yo'q, lekin 2-faylda bir xil DMS tovariga bog'langan kartalar ham bitta guruh bo'lib chiqadi.
Guruh turi bo'yicha filtr: nomlar bir xil / yaqin / farqli, birliklar har xil. «шт», «шт.», «туба=1 шт.» — bitta birlik deb olinadi.
Guruhdan chiqarilgan karta tovarlar ro'yxatiga alohida qaytadi.

Asosiy kartani tanlang; boshqa tovar bo'lsa «Guruhdan chiqarish»; yetishmasa «Karta qo'shish». Birlik har xil va qoldiq bor bo'lsa koeffitsient
so'raladi. Guruh saqlangach, shu kartalarning «Дубль в Бух» tovar qatorlari avtomatik «Mos» bo'ladi; bekor qilinsa — qayta ochiladi.

## 3a. Birlashtirilganlar (5-fayl)
Bazada dubl deb birlashtirilgan, lekin har xil tovar bo'lishi mumkin juftliklar; riski yuqorilari birinchi. «Bilmayman» yozuvni «Keyinroq» ga o'tkazadi.
Shu kartalar dubl guruhida ham bo'lsa, guruhda ogohlantirish chiqadi; ikki bo'limdagi qaror zid bo'lsa, tizim saqlamaydi va qaysi biri to'sayotganini aytadi.

## 4. Import va eksport
- Asl fayl: har bo'limdagi «Excel» tugmasi yoki Import / Eksport. Hamma bo'limiga ruxsati bor xodim aynan yuklangan faylni, boshqalar faqat o'z varaqlarini oladi.
- Import (boshqaruvchi): 4 ta fayl formati (.xlsx, 12 MB gacha) → tekshirish hisoboti → «Yozish». Qayta importda qarorlar saqlanadi; manbasi o'zgargan
  qaror «Qayta ko'rish» ga tushadi (qoldiq va sana o'zgarishi hisoblanmaydi). Bitta bo'lim eksporti yuklansa — faqat qarorlari olinadi.
- Eksport: asl fayl ko'rinishida, ✎ ustunlari to'ldirilgan, «Журнал» varag'i bilan. Xodim faqat o'z bo'limlari varaqlarini oladi.
- DMS kodi Food va NonFood'da bir xil bo'lishi mumkin — «Boshqa kod» da nom ham saqlanadi va izoh ustuniga yoziladi.
- 1C ga hech narsa yozilmaydi.

## 5. Dostup
NSI → **Dostup** (boshqaruvchi yoki platforma administratori): yangi login yoki mavjud login, daraja (Boshqaruvchi / Tozalovchi / Kuzatuvchi) va bo'limlar.
Vaqtinchalik parol bir marta ko'rsatiladi va saqlanmaydi; unutilsa — «Yangi parol».

## 6. Jonli rejim va muammolar
- Boshqa xodim qarori darhol ko'rinadi; kim qaysi yozuvni ochgani yoziladi. Bir vaqtda saqlansa, ikkinchisiga «boshqa xodim o'zgartirdi» chiqadi.
- «Aloqa yo'q» — internet uzilgan; ulangach ma'lumot o'zi yangilanadi. Saqlanmagan qaror haqida xabar chiqadi — qayta bosing.
- Fayllar: baza yonidagi `nsi-files` papkasi (`ZONA_NSI_FILES`).
