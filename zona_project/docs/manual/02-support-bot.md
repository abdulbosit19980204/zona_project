# Support bot

> Telegram guruhlaridagi savollarga avtomatik javob: savol qanday tushuniladi, bilim bazasi, guruh sozlamalari,
> "hal bo'ldimi?" oqimi va barcha sozlamalar.

## Menyu bo'limlari

| Bo'lim | Nima uchun |
|---|---|
| **Guruh savollari** | Barcha savollar: bot javobi, kim javob berdi, holati (javob berildi / odamga uzatildi / hal bo'ldi). Raqam — javob kutayotgan savollar. Tepada **holat paneli** (7 kun; «Tahlil» bilan bir xil doira — faqat jonli savollar, tahlilga qo'shilgan guruhlar, takror va «savol emas» siz): bot hal qilgan ulush — maqsad 80% chizig'i va o'tgan haftaga nisbatan o'zgarish; odamga uzatilganlar va kimga (toifa egasi bo'yicha; bosilsa ro'yxat shu filtrga o'tadi); xato / 👎 javoblar (→ Bot javoblari); tasdiq kutayotgan nomzodlar (→ Tasdiqlash navbati). Filtr **«Javob kutmoqda»** (shuningdek «Xodim kutmoqda», «Qoralama») — holat paneli bilan **bir xil doira**: oxirgi 7 kun, jonli savollar, test guruh (VAZIFALAR) va «hal bo'ldi» savollarsiz; ro'yxatdagi son va qavsdagi son bir xil. Eski / test savollarni ko'rish — «Hammasi» yoki kengaytirilgan filtr. Ro'yxat **100 tadan** yuklanadi (har 15 s yangilanadi); pastdagi **«Yana yuklash (+100)»** — keyingi 100 ta. Qidiruv qatori yuklangan savollar ichidan qidiradi; eskiroq savol uchun — kengaytirilgan filtr (server bo'yicha qidiradi). Havola bilan ochilgan savol (`/support?q=…`) ro'yxatda bo'lmasa ham ochiladi |
| **Tasdiqlash navbati** | Bilim bazasiga yangi javob nomzodlari va tahrirlar — tasdiqlanmaguncha bot ularni ishlatmaydi. Filtrlar bitta qatorda (qidiruv, Claude belgisi, sahifalar). Mas'ul — matn, «o'zgartirish» bosilsa ro'yxat. **Klaviatura:** ↓/↑ (J/K) — keyingi/oldingi karta, A — tasdiqlash, R — rad etish, S — standartga qo'shish, E — tahrirlash |
| **Bilim bazasi** | Barcha javoblar (oddiy savol-javob va standart holatlar/shablonlar) |
| **Rasm turlari** | Skrinshot turlarini o'rgatish (masalan, ProTarget xato oynalari) |
| **Tahlil** | Savollar statistikasi: guruhlar, toifalar, javob tezligi, bot ulushi. Xodimlar jadvalida umumiy akkaunt (@IT_StarGroup) javoblari asosiy operatoriga (Xusniddin) yoziladi; bot javoblari xodim hisobiga kirmaydi |
| **Konstruktor** | Savollarni turli kesimda o'rganish |
| **PRBC vazifalar** | Vazifalar nazorati, vazifalar, 1C xodimlari, jurnal — [PRBC qo'llanmasi](/docs/prbc) |
| **Sozlamalar** (`/settings`) | Botlar, guruhlar, AI, PRBC, 1C, avtomatik amallar, mas'ullar, ish vaqti — bitta markaz |

## Savol qanday javob oladi (zinapoya)

Bot eng arzon va eng aniq bosqichdan boshlaydi:

1. **Shablon (standart holat)** — shartlar (kalit so'z yoki regex) matnda yoki rasm yozuvida topilsa. Javob bazadagi
   matn bilan **aynan** yuboriladi — AI qayta yozmaydi.
2. **Rasm turi** — skrinshot o'rgatilgan namunaga o'xshasa (rasm xeshi). Ekrandagi matn boshqa holatni aytsa — matn
   ustun (masalan, "Tasdiq kutilmoqda" "Request was throttled" bilan adashmaydi).
3. **Qizil xato yozuvi** — skrinshotdagi qizil matn eng aniq belgi; javob shu bo'yicha.
4. **Bilim bazasidan o'xshash savol** — savol ko'rinishlari bilan o'xshashlik chegarasidan (standart 72%) yuqori bo'lsa.
   O'xshashlik savolning **yadrosi** bo'yicha ham hisoblanadi: boshidagi salom, @murojaat, havola, UZ-kod, mijoz nomi,
   hudud/pozivnoy (Sr4, K3), shahar nomi (Nukus, Samarqand, Andijon…) va iltimos so'zlari («куриб беринг»,
   «пожалуйста») hisobga olinmaydi. Masalan, «Ассаламу аликум Нукус Sr1 Подключения чикмаяпди» — «подключения
   чикмаяпди» bo'yicha qidiriladi.
4a. **Semantik qidiruv (AI'siz, yoqilgan bo'lsa)** — so'zlari mos kelmasa ham **ma'nosi** eng yaqin tasdiqlangan javob:
   serverning o'zidagi kichik ko'p tilli model (o'zbek lotin/kirill, rus), AI va internetga bog'liq emas. Indeks —
   yozuvlarning sarlavhasi, savol ko'rinishlari va agent «hal bo'ldi» degan bot javoblarining savollari. Javob
   beriladi faqat ikkala shart bajarilsa: o'xshashlik sozlamadagi chegaradan (tavsiya **94%**) yuqori **va** eng yaqin
   yozuv ikkinchisidan aniq ajralib turadi (farq ≥ 0.02 — ikki standart orasida ikkilanilsa, javob yo'q, odamga
   o'tadi). Javob — bazadagi matn, aynan. Tezligi: savolga ~45 ms.
5. **AI** — bilim bazasidagi eng yaqin javoblar, xodimlarning o'xshash savollarga bergan javoblari va mas'ullar
   ro'yxatiga tayanib javob tuzadi. Ishonchi past bo'lsa — javob bermaydi.
   **AI javobining yorlig'i** (savolning «Turi», tahlil, mas'ul va vazifa shundan) — AI javobi aynan qaysi yozuvdan
   tuzilgan bo'lsa, o'sha. Bot javob matnini AI'ga berilgan yozuvlar javoblari bilan solishtiradi: javob so'zlarining
   kamida 70% i bir yozuvda bo'lsa — yorliq o'sha yozuv («Bu savolni X hal qiladi — batafsil yozing» kabi umumiy
   uzatish javobi hech bir yozuvga bog'lanmaydi). O'xshash savol qidiruvi topgan yozuv AI javobiga mos kelmasa
   (masalan, javob aksiya haqida, topilgani esa PRBC «Данные контрагента не получены»), yorliq u bo'lmaydi.
   Hech biriga mos kelmasa — yorliqsiz AI javobi.
6. **Odamga uzatish** — hech biri ishonchli bo'lmasa: "qabul qilindi", mas'ul @ bilan belgilanadi va
   [PRBC vazifasi](/docs/prbc) ochiladi.

Qo'shimcha:
- **Mijoz holati (PRBC):** savol yoki skrinshotda STIR (9 raqam), JShShIR (14 raqam) yoki 1C kodi (UZ-…) bo'lsa,
  bot PRBC'dan mijoz arizasining jonli holatini o'qib javob boshiga qo'shadi. Batafsil — [PRBC](/docs/prbc#mijoz-holati-jonli-tekshiruv).
- **Yangi tochka qo'sha olmayapman:** bot xodimning PRBC ruxsatlarini (faol hisob, rol, guruh bo'limi,
  «Integratsiyalar» ruxsati, 1C pozivnoy) tekshiradi, pozivnoyni xodimdan to'liq yozguncha so'raydi. Standart holatda
  faqat aniqlab javobda yozadi; panelda ruxsat berilgan amallarni o'zi bajaradi va nima qilganini yozadi.
  Batafsil — [PRBC → Yangi tochka ruxsatlari](/docs/prbc).
- **«Этот номер привязан к другой учётной записи PRBC» (raqam band):** bot ikki akkauntni (1C dagi eski va Telegram
  orqali ochilgan yangi) topadi, xavfsizlik shartlarini tekshiradi; panelda ruxsat berilgan bo'lsa xodimdan raqamini
  bot shaxsiy chatida tugma orqali so'raydi va 1C xodimini yangi akkauntga ko'chiradi. Standart holatda faqat aniqlab
  mutaxassisga yozadi. Batafsil — [PRBC → Raqam boshqa akkauntga bog'langan](/docs/prbc).
- **Aksiya / skidka so'rovi** («skidka yoqib bering», «13% скидка не выходит», «акция кушилмаяпти»): bot kerakli
  ma'lumot bormi tekshiradi — **nuqta** (UZ-kod / STIR yoki do'kon skrinshoti), **qaysi aksiya** (nomi, turi yoki foizi:
  «Strong 13%», «Элит», «Max Fun 26+4»; tur kirillcha va qo'shimcha bilan ham taniladi — «соответствующую стронгу», «элита», «лояльный», «вип», «премиум» → Strong / Elit / Loyal / VIP / Premium, «qaysi aksiya» qayta so'ralmaydi), **hudud va pozivnoy** («Samarqand SR4»; agent kartasida hudud bo'lsa —
  so'ralmaydi) va «chiqmayapti» so'rovida **tovar** (nomi yoki zakaz skrinshoti).
  - Og'zaki imlo ham aksiya deb taniladi (17.12): «sikidka», «skitka», «сикидка», «скитка», «скидга». Avval «Zakaz ursak sikidka
    bermayapdi» kabi savol «Zakaz» toifasiga tushib, aksiya kartasi chiqmas edi.
  - «iwlamayapti» (w = ш) ham «ishlamayapti» kabi «chiqmayapti» so'rovi deb tushuniladi (17.12).
  - Yetishmasa — bitta xabarda **faqat yetishmayotganini** so'raydi (bir marta). Agent javob yozgach savol qayta ishlanadi.
  - To'liq bo'lsa (yoki so'ralgandan keyin) — «🎁 Aksiya so'rovi — 1C'da tekshiriladi: nuqta …, aksiya …, hudud …» deb
    yozadi, toifa mas'uli (Saidabror) belgilanadi va unga shu ma'lumot bilan PRBC vazifa ochiladi (vazifa tavsifida
    «Bot javobi» qatori).
  - Kartadagi maydonlar (15.12, AN77): **aksiya** — «200+43» / «200 +43», «14,95%» (butun foiz, «95%» emas), tur (Strong, Elit…);
    avval savol matnidan, bo'lmasa skrinshotdan. **Tovar** — brend lug'ati bo'yicha («альпин гольд» → Alpen Gold, «ЮБИЛЕЙНОЕ» →
    Юбилейное, Milka, Oreo, Barni, Picnic, TUC), «на / na» predlogisiz. **Hudud** — agent yozganidek to'liq («Янгиюль К2»,
    «Наманган К-2»). «Юбилейное» — brend, aksiya turi emas.
  - Aksiya shartlari, ro'yxati, yangi aksiya taklifi, «ikki aksiya birga ishlamaydi» kabi aniq standart javobi bor
    savollar — avvalgidek standart bilan.
  - Yoqish/o'chirish: Sozlamalar → **Avval so'raladigan ma'lumot** (shu tugma). Panelda bosqich — «Aksiya tekshiruvi».
  - 1C tekshiruvi (javob ostida «1C tekshiruvi:»): TT 1C'da yopilganmi, TT turi (FOOD; aksiya turiga mos kelmasa —
    aytiladi), aksiya tovari omborda bormi. Aksiya shartlarining o'zi (limit, ro'yxat, muddat) 1C dasturchisining
    `promo-check` so'rovidan keyin — shungacha «1C'da to'g'ri» deyilmaydi. Batafsil — [1C ulanishi](/docs/1c).
- **Ma'lumot ekrani:** skrinshot "Торговая точка … отправлена на модерацию!" bo'lsa, ostidagi "Qo'shib bering, Navoiy
  SRZ" / "Tasdiqlab bering" kabi iltimos alohida savol hisoblanmaydi. Bot xodimga uzatmaydi, **moderatsiya standart
  javobini** beradi: nuqtani Pro-target tasdiqlaydi va u o'zi qo'shiladi. Matn bilim bazasidagi boshqa savolga aniq mos
  kelsa (masalan, "perechisleniya qo'shib bering"), shu javob beriladi. Qaysi yozuv ma'lumot ekrani hisoblanadi —
  bilim bazasida **Avto yopish (daqiqa)** 0 dan katta bo'lganlari (moderatsiya yozuvida 30).
  Rasm faqat tashqi ko'rinishi bo'yicha moderatsiya ekraniga o'xshasa-yu, ekrandagi matn to'liq o'qilgan (15 so'zdan ko'p) va
  unda «на модерацию» yo'q bo'lsa (masalan, «Итог» / «Заказы» / «Визиты» ekrani), moderatsiya javobi berilmaydi (17.12). Avval
  shunday 6 ta noto'g'ri javob bo'lgan, ular 30 daqiqadan keyin o'zi «hal bo'ldi» deb yopilgan edi.
- **OCR imlosi:** Tesseract ruscha qisqa so'zni ba'zan lotin harflari bilan o'qiydi ("Ha" — "На" o'rniga). Kirillcha so'z
  yonidagi bunday so'z avtomatik kirillchaga aylantiriladi.
- **Imlo:** "qóshb bómayapti", kirill/lotin, ruscha — bir xil tushuniladi (normalizatsiya va savol ko'rinishlari).
- **Albom va ketma-ket xabarlar** bitta savol sifatida olinadi (sozlamada soniya).
- **Takror savol** — shu odam shu savolni qisqa vaqtda qayta yuborsa, bot ikkinchi marta javob bermaydi.

**Javob bilan yuboriladigan fayllar.** Yozuv → «Media» → «Javob bilan yuboriladigan fayllar»: rasm, video yoki hujjat
(10 tagacha). Mavjud yozuvda fayl yuklanishi bilan saqlanadi (✕ — o'chiradi, u ham darhol saqlanadi). Katta video panelda
bir necha soniyada ochiladi («Yuklanmoqda…»).

**Javob tili.** Savol matni bo'yicha: lotin yoki o'zbek kirill (ў/қ/ғ/ҳ, yoki «-япти», «беринг», «керак», «бошка» kabi
so'zlar) — o'zbekcha; rus so'zlari ko'p bo'lsa — ruscha. Faqat skrinshot yoki 1–2 so'z bo'lsa — savol beruvchining oldingi
savollari tili, ular bo'lmasa — o'zbekcha.

## Bilim bazasi

Har yozuv — bitta mavzu.

| Maydon | Ma'nosi |
|---|---|
| **Turi** | *Savol-javob* (o'xshash savol bo'yicha) yoki *Standart holat / shablon* (shartlar bo'yicha, javob aynan yuboriladi) |
| **Sarlavha** | Mavzu nomi (vazifa sarlavhasida ham ishlatiladi) |
| **Savol ko'rinishlari** | Odamlar bu savolni qanday yozadi — qancha ko'p bo'lsa, shuncha yaxshi topadi |
| **Shartlar** | Shablon uchun: oddiy ibora, `a && b` (ikkalasi ham bo'lsin) yoki `re:regex` (masalan, `re:(?s)\A(?!.*отклонен).*добавлен\w* в маршрут`) |
| **Ajratib olinadigan maydonlar** | Regex nomli guruh bilan matndan qiymat olish (javobda `{nom}`) |
| **Javob (uz / ru)** | Savol tiliga qarab yuboriladi |
| **Mas'ul** | Mavzu egasi (xodim yoki jamoa). Javob topilmasa shu odam belgilanadi; vazifa ijrochisi ham shundan aniqlanadi |
| **Chatda javob** | Umumiy sozlama / har doim / faqat o'rganish |
| **Vazifa yaratiladi** | Bu turdagi savolga javob berilsa ham PRBC vazifasi ochiladi (odam harakati kerak bo'lgan holatlar) |
| **Vazifa ijrochisi** | Bo'sh bo'lsa — mas'ul |
| **Avval so'raladigan ma'lumot** | Javobdan oldin agentdan so'raladigan narsa (masalan, nuqta kodi). Har bandni alohida qatorga yozing: agent xabarida bir qismi bo'lsa (masalan, faqat telefon), bot faqat yetishmagan qatorlarni so'raydi («Rahmat! Yana quyidagilarni yuboring: …»); ikkitasi va undan ko'pi (yoki yagona band) yozilgan bo'lsa — umuman so'ramaydi. Taniladigan bandlar: telefon, ism-familiya, hudud / pozivnoy, STIR, TT kodi (UZ-…), zakaz raqami; lavozim, skrinshot kabi qatorlar doim qoladi |
| **Fayllar** | Javob bilan birga yuboriladigan rasm/video |

Holatlar: **yangi → ko'rib chiqilmoqda → tasdiqlangan**. Bot faqat tasdiqlangan yozuvlarni ishlatadi (soya rejimida
ko'rib chiqilayotganlarini ham sinaydi). Har o'zgarish versiyada saqlanadi.

> Mavjud javob matnlari foydalanuvchi so'ramaguncha o'zgartirilmaydi. Standart holatlarda AI "ijod qilmaydi" — javob
> bazadagi matnning o'zi.

## Guruh sozlamalari

Botlar va sozlamalar → **Guruhlar**. Har guruh uchun:

| Sozlama | Ma'nosi |
|---|---|
| **Rejim** | *Bot rejimi* (botnikini oladi), *O'chiq*, *Faqat yig'ish* (hech kimga yozmaydi), *Soya* (javob taklifi faqat admin chatiga), *Jonli* (guruhga javob) |
| **Tahlilga qo'shish** | O'chiq bo'lsa — guruh savollari statistikaga kirmaydi (masalan, VAZIFALAR — test guruhi) |
| **PRBC vazifa** | O'chiq bo'lsa — bu guruh savollaridan vazifa ochilmaydi (ROP guruhlari — yoqiq) |
| **Test guruh** (qatordagi ⌄ → «Test guruh») | Egasi botni real sinaydigan guruh (VAZIFALAR). Bot jonli rejimdagidek javob beradi va PRBC vazifa ochadi, lekin: savollar holat paneli, «Tahlil», xodim yuklamasi, baholash (`support_eval`), smoke va nazorat hisoblariga kirmaydi; xodim javoblari bilim bazasiga o'rganilmaydi; «hal bo'ldimi?» so'rovlari va eslatmalar yuborilmaydi. PRBC vazifa sarlavhasi **«[TEST] …»**, muddat (SLA), «muddat o'tdi» eslatmasi va eskalatsiyasiz. Ro'yxatda guruh nomi yonida **TEST** belgisi |
| **Guruh profili** | «Agentlar» (standart) yoki «1C operatorlari»: operatorlar guruhida Pro-target mas'ul emas, toifa mas'ullari va yozuvlar alohida, qisqa xabarlar bitta holatga yig'iladi, 15 daqiqada 3 xodim «ishlamayapti» desa — bitta ommaviy karta |
| **Eski guruhni yo'naltirish** | Eski guruhda bot savolga javob bermaydi, yozgan odamni yangi guruh havolasiga yo'naltiradi. Eski guruhdan **vazifa ochilmaydi** |

Bot guruhda **admin** bo'lishi kerak (yoki BotFather'da privacy o'chiq) — aks holda barcha xabarlarni ko'rmaydi.

**Eski guruhlar.** Bot guruhdan chiqarilsa (Telegram'da yoki shu yerda «Botni guruhdan chiqarish» — faqat admin) guruh
«Arxiv» bo'limiga o'tadi va ro'yxatda ko'rinmaydi. Savollar tarixi saqlanadi. Botni guruhga qayta qo'shsangiz — guruh o'zi
faollashadi.

## "Hal bo'ldimi?" oqimi (savol yopilishi)

- Savol egasi "rahmat", "готово", "ishladi" yozsa — bot 👍 qo'yadi va savol **hal bo'ldi**.
- "ishlamadi", "не помогло" — savol yana xodimga qaytadi.
- Xodim javob yozgandan keyin (standart 10 daqiqa) bot savol egasidan "hal bo'ldimi?" deb so'raydi (tugmalar).
- Savol egasi javob bermasa — javob bergan xodimdan so'raladi; "hal bo'lmadi / jarayonda" — vaqt o'tib qayta so'raladi
  va xodim eslatiladi (ko'pi bilan 3 marta), keyin admin chatiga.
- Xodim savolga istalgan reaksiya qo'ysa — savol qabul qilingan hisoblanadi.
- Savol holati PRBC vazifasiga avtomatik o'tadi (hal bo'ldi → Done) — [PRBC](/docs/prbc#holat-sinxroni).
- **Ochiq savol yo'q bo'lsa «rahmat»** («Спасибо. Следующим заказом проверим») — yangi savol ham, vazifa ham emas: shu odamning
  oxirgi sutkadagi savoliga qo'shiladi, bot AI javob yozmaydi.
- **Yopilgan savolga reply qilingan yangi muammo** — savol «hal bo'ldi» bo'lgan yoki 30 daqiqadan eski bo'lsa va reply'da mazmunli
  matn, yangi kod (UZ-…, zakaz, STIR) yoki rasm bo'lsa — bu **yangi savol** (avval jim qo'shilib ketardi). Botning o'zi so'ragan
  ma'lumotga javob va «Ҳал қилдик, раҳмат!» kabi yopuvchi gap — avvalgidek eski savolga qo'shiladi. Yopilgan savolda xodim javobiga yoki
  aniqlashtirishiga qisqa shikoyat yoki so'rov («Чикмаяпти», «не выходит», «Спасибо, удалите», «Rahmat, parol yuboring») — o'sha savol
  qayta ochiladi («hal bo'lmadi»). Ochiq klient / vizit savolida bot javobiga reply qilingan **boshqa ekran** (zakaz, yetkazish, to'lov,
  aksiya — tasdiqlangan yozuv tanisa) yoki rasm bilan shikoyat — **yangi savol** (AN17); ketma-ket rasmlar bitta savol; shu mavzudagi,
  so'ralgan yoki tanilmagan rasm — qo'shimcha. Ochiq savolda **bot javobiga** reply qilingan shikoyat («2 marta kiritdim, baribir bo'lmadi») — bot
  butun suhbat bilan bir marta qayta javob beradi, bo'lmasa mutaxassisga.
- **So'ralgan ma'lumot kelmasa (AN21)** — bot so'rovidan 10 daqiqa o'tsa (Sozlamalar → Jonli → «So'ralgan ma'lumot muddati»; ish vaqtidan
  tashqari — keyingi ish boshida) savol bor ma'lumot bilan mas'ulga va vazifaga o'tadi, qayta so'ralmaydi. Vaqtida javob kelsa — bitta vazifa.
- **E'lon / ma'lumot xabari (M12)** — kadr almashuvi, «довожу до вашего сведения», «ishdan ketdi», «o'rniga … tayinlandi»: savol emas, bot
  jim; xabar bazada qoladi, ertalabki nazoratda «E'lon deb olindi: N» (havolalar). So'rov, muammo, «?», @xodim, login / dostup, agent yoki
  nuqta kodi, ish mavzusi (zakaz, narx, aksiya, qoldiq, hisobot) bo'lsa — savol.
- **AI bajarilmagan ishni tasdiqlamaydi (M12)** — o'tgan zamondagi bajarilgan fe'l («dostup berildi», «скидка включена», «изменения
  внесены») bilan javob yuborilmaydi, savol mas'ulga (vazifa bilan). Holat izohi («привязана к другому агенту», «moderatsiyaga
  yuborildi», «если добавлен…») — mumkin. Bunday javob kerak bo'lsa — uni tasdiqlangan yozuvga yozing.
- **Xodim guruhda o'zi javob bergan, vazifasi yo'q savol (AN17).** Bot ma'lumot so'ragan savolga mas'ul ichki xodim (yoki IT support) javob
  bersa, yoki **toifasi ham, yozuvi ham yo'q** savolga istalgan ichki xodim reply qilib javob bersa — hisob uchun vazifa ochilib, Done
  bo'ladi. Ijrochi — javobni o'zi yozgan ichki xodim (AN73: Saidabror «☑️» — Saidabrorga); toifasiz savolga **umumiy IT support akkaunti** javob bersa — uni aniqlashtirgan xodim, bo'lmasa IT support operatori. Va'da («Hozir tekshiraman», «5-10 минут») —
  vazifa ochiq qoladi. AI ishonmagan, lekin qoralamasi tasdiqlangan yozuvdan bo'lgan savol — darhol shu yozuv mas'uliga (vazifa bilan).
  **Hisob vazifasi yopilishi savolni «hal bo'ldi» qilmaydi (AN75, 15.12).** Xodim javobi («chiqib qayta kirib tekshirib ko'ring») — yechim emas, sinab ko'rish ko'rsatmasi bo'lishi mumkin. Shuning uchun hisob vazifasi Done bo'lsa ham savol ochiq qoladi va odatdagidek savol egasidan «hal bo'ldimi?» so'raladi (Sozlamalar → «Hal bo'ldimi?» so'rash, standart 10 daqiqa). Agent «hal bo'lmadi» desa — vazifa PRBC'da qayta ochiladi; «hal bo'ldi» desa — savol yopiladi.
- **Bot javob bergan savolni xodim yopsa ham — vazifa (AN35).** Bot javob bergan yoki tashqi jamoaga (Pro-target) uzatilgan savolga ichki
  xodim (Saidabror, Xusniddin) yoki IT support akkaunti reply qilib ish javobini yozsa («✅✅✅ chiqib qayta kiring», «Проверьте», «☑️»,
  «Готово», mazmunli izoh) va vazifa yo'q bo'lsa — hisob uchun vazifa ochilib, Done bo'ladi. **Ijrochi — ishni qilgan xodim** (toifa egasi
  emas); IT support akkauntida — uning operatori (Xusniddin). Aniqlashtirish («Toliq yozing», «ism familya?»), faqat salom, «ok», «+»,
  «👍», «rahmat», tashqi jamoa javobi — vazifa emas; «hal bo'ldi» dan keyingi xushmuomala gap ham. Agent bot javobidan keyin ichki
  xodimni @ bilan chaqirsa («@ganiyevxusniddin») — o'sha xodimga ochiq vazifa (tashqi jamoa — yo'q).
  **Yo'naltirish ish emas (AN41):** «Обратитесь к супервайзеру», «manga tegishli emas», «… murojaat qiling», «… ga yozing», «не по
  адресу», «buxgalteriyaga berish kerak» — yo'naltirgan xodimga vazifa ochilmaydi; matnda ichki xodim @ bilan ko'rsatilsa («… @StargroupSaid
  ga yozing») — o'sha xodimga ochiq vazifa. PRBC'da **bog'lanmagan** xodim (@stargroupUlugbek, @Alisher_1c_prog — kontakt bor, lekin
  operatori / xodim kartasi yo'q) javob bersa — vazifa Xusniddinga yoki toifa egasiga tushirilmaydi; ertalabki hisobotda «PRBC'da
  bog'lanmagan ijrochi» qatorida («… savolga javob (vazifasiz)»). Egasi ularni PRBC'da bog'lagach — avvalgidek. «Nima muommo» (so'roq),
  «Yaxshi, ishlaringizga omad», «Понятно» — ham ish emas; «Hozir tekshiraman» — ish (va'da, vazifa ochiq qoladi).
  **Tugma bilan yopilgan savol (AN44):** ichki xodim «✅ Javob berildi» bossa va savolda vazifa yo'q bo'lsa — hisob uchun Done vazifa
  (ijrochi — bosgan xodim, IT support akkaunti — operatori); «⏳ Jarayonda» — ochiq vazifa. Tashqi jamoa bossa — vazifa yo'q. Agent erta
  «Спасибо» yozib savol yopilgandan keyin xodim yozgan ish javobi («Marshrutga qo'shing!») ham ish: o'sha agentning shu oiladagi ochiq
  vazifasiga takror, bo'lmasa — Done vazifa. Kech «Raxmat», «ok» — avvalgidek ish emas.
- **Xodim javobiga reply** («Уже заказ пробит, накладные вышли») — o'sha suhbat davomi; «?», «hali bo'lmadi» yoki yangi kod bo'lsa —
  yangi savol yoki odatdagi davom.
- **Ertasi kun ham — o'sha savol (AN42).** Savol egasi **3 kun ichida** savol zanjiridagi xodim xabariga yoki bot javobiga reply qilib
  «нету», «нет ответа», «не исправлен», «как исправить», «hal bo'lmadi», «hali ham», «javob yo'q» desa — yangi savol ochilmaydi va bot qayta ma'lumot so'ramaydi: xabar o'sha savolga qo'shiladi, savol qayta ochiladi
  («hal bo'lmadi», odam navbatida), vazifasi Done bo'lsa — qayta ochiladi, guruhda mas'ulga «⏰» eslatma. Boshqa nuqta / zakaz kodi,
  «другой клиент / boshqa nuqta», rasm, boshqa agent yoki 3 kundan eski — avvalgidek yangi savol. Hali ochiq, yangi savolga reply —
  avvalgi qoida (bot qayta javob beradi yoki mas'ulga).
- **Boshqa odam ham qayta murojaat qila oladi (16.12).** Supervayzer yoki boshqa agent savol zanjiridagi xabarga reply qilib yozadi:
  savolning o'zi, uning qo'shimchasi, xodim javobi yoki bot xabari (vazifa / eslatma xabari ham). Masalan: «До сих пор не решили
  проблему», «Кто-то может это решить? Вопрос висит с утра», «Shu savol javobsiz qoldi, hal qiberila» yoki «Проверьте со своей
  стороны». Bu yangi savol emas. Bot «savolingiz aniq emas» deb so'ramaydi va shikoyat matni sarlavhali yangi vazifa ochmaydi.
  Xabar o'sha savolga qo'shiladi: vazifasi ochiq bo'lsa — vazifaga, Done bo'lsa — qayta ochiladi, vazifa yo'q bo'lsa — mas'ulga.
  Guruhda «⏰» eslatma chiqadi. Quyidagi holatlarda xabar avvalgidek alohida savol bo'ladi:
  - matnda yangi UZ-kod, zakaz yoki STIR bor;
  - rasm yuborilgan;
  - boshqa agent «у меня / menda» deb o'z muammosini yozgan;
  - savol 3 kundan eski.
- Ertalabki nazorat hisobotida: «Yopiq savolga qo'shilgan, javobsiz xabarlar: N» (havolalar bilan).

## Kunlik jonli audit (M7)

Har kuni **18:00** dan keyin bot **kechagi 18:00 dan bugungi 18:00 gacha** bo'lgan **hamma bot javobini** (keyin xodim javob bergan
bo'lsa ham; faqat uzatish matni bo'lsa — «faqat uzatildi» belgisi bilan) bitta faylga yozadi — `/var/lib/foydali/eval/javoblar_YYYYMMDD.md`
(savol matni, rasm matni, bot javobi, xodimning keyingi gapi, guruh havolasi). **Shubhalilari tepada:** xodim bot javobidan
keyin mazmunli boshqa gap yozgan; agent o'sha savolni qaytargan (shu standart bilan 24 soatda yana savol, «hal bo'lmadi» yoki
javobdan keyin yana muammo); 👎 / «tekshirish»; AI javobi bazadagi yozuvga mos emas (so'zlarning 40% dan kami mos yoki
yozuvsiz AI javobi). Admin chatiga: «🔎 Kunlik audit — bugun N bot javobi, shubhali M (sabablar)», eng shubhali 3 tasi
havolasi va fayl yo'li. Qo'lda: `manage.py support_daily_audit [--day 2026-11-30] [--send]`. Faqat o'qiydi, AI chaqirmaydi.

## Qoida farqi tekshiruvi (M10)

Marshrut (agent o'zi PRBC'da, bo'lmasa supervayzer 1C orqali), parol (guruhda yozilmaydi — shaxsiy xabarda) va moderatsiya
muddati (avtomatik 5–10 daqiqa, qo'lda 1 soatgacha) — AI bilim paketi (`bot_skill.md`), kod matnlari va **tasdiqlangan**
yozuvlarning uz / ru javoblarida bir xil bo'lishi tekshiriladi. Qo'lda: `manage.py support_rule_check` (faqat o'qiydi; zid
qator bo'lsa ro'yxati va xato kodi). Tekshiruv band bo'yicha — ikki qatorga bo'lingan gap ham; manbalar: `bot_skill.md`,
marshrut matnlari, AI ko'rsatmasi (`AI_SYSTEM`), PRBC kartasidagi ProTarget holatlari va tasdiqlangan yozuvlar. Muddat kun / yarim soat /
min / дақиқа ko'rinishida ham, parolda «shu yerga», «в этот чат» ham ushlanadi; «5–10 daqiqa, 30 daqiqadan keyin ham chiqmasa yozing» —
zid emas. Deploydan keyingi smoke: **repo** farqi — sinov o'tmaydi; **bazadagi** farq — ogohlantirish va admin chatiga xabar (24 soatda
bir marta), deploy to'xtamaydi.
Yozuvni tahrirlaganda shu qoidaga zid matn yozilgan bo'lsa — yozuvni to'g'rilang yoki qoida o'zgargan bo'lsa kodni yangilang.

## O'z-o'zini o'qitish

- Bot xodimlarning javoblaridan o'rganadi: e'tirozsiz javoblardagi savol ko'rinishlari bazaga qo'shiladi, xodim
  tuzatishi AI orqali javobga kiritiladi (daraja sozlamada). Hammasi versiyada qoladi.
- **Qaysi xodim javobidan yozuv (nomzod) yaratilmaydi (AN38).** Yo'naltirish («это не ко мне», «Обратитесь к супервайзеру»,
  «Supervayzeringizga murojaat qiling»), aniqlashtirish va ma'lumot so'rash («Toliq yozing», «Видео запишите…», «anydesk yuboring»),
  savolga savol bilan javob, aniq holatda bajarilgan ish («Ikkalasini alohida ajratip berdim», «yangi login yuborildi», «✅✅✅ chiqib
  qayta kiring»), faqat salom. Nomzod sarlavhasi salomsiz, @username'siz va «Screenshot (…)» fayl nomisiz; mazmunsiz bo'lsa
  (izohsiz skrin, ekranda 1–2 so'z — «Ваш доступ») — yozuv yo'q. Nomzod mas'uli — **javob bergan ichki xodim** (IT support akkaunti —
  operatori; tashqi jamoa xodimi — o'z jamoasi), toifa egasi emas; keyin o'xshash savolga tashqi jamoa javob bersa ham mas'ul
  almashmaydi. Xodimga yozilgan gap («@anarbekoov Почему…»), «Не знаю, это вопрос к …», «К Саиду тогда», «?» siz so'roq gap
  («Почему…», «Nima muommo»; so'roqdan keyin ko'rsatma bo'lsa — «Nima muammo, app ni oching» — javob), «Operatorizdan so'rang»,
  shu holat bayoni («Это не аптека», «У вас не правильно механика», «Видео нет», «Ей логин и пароль изменили», «Sizga qr code jo'natdim»)
  — ham yozuv emas; «Marshrutga qo'shing!» kabi qisqa ko'rsatma — nomzod. Sarlavha faqat UZ-kod bo'lsa — keyingi mazmunli qator olinadi.
  Birinchi gapida bajarildi belgisi yoki shu holat fe'li bor javob («Она добавлена. …», «✅✅ …») uzun bo'lsa ham, ichida odamning
  F.I.Sh. bor javob esa umuman nomzod bo'lmaydi (bilim bazasiga shaxs ma'lumoti tushmaydi). **Avto-tasdiq** (ishonchli xodim) yo'q: javob bergan PRBC'da bog'lanmagan bo'lsa yoki
  javobda summa / hujjat raqami / UZ-kod bo'lsa — nomzod navbatga tushadi.
- **Xodim javobimi yoki aniqlashtirishmi.** «Код тт дайте», «TT kodini bering», «Фото магазина скиньте», «?» bilan tugagan
  matn — aniqlashtirish (javob sifatida o'rganilmaydi). «?» siz **ko'rsatma yoki izoh** — «переподключите этот код»,
  «код у каждого филиала должен быть разный», «оба кода в подключениях, не перепутайте», «нельзя внутри магазина
  фотографировать», «Supervayzerizga yozing! Tushuntiradi…» — «код» / «фото» so'zi bo'lsa ham **xodim javobi** (o'rganiladi,
  savol xodim yopgan deb sanaladi). Ko'rsatma bilan birga ma'lumot so'ralsa («Переподключите и скиньте скрин») — aniqlashtirish.
- **Shaxsiy ma'lumot yozuvi o'rganilmaydi:** xodim so'ragan F.I.Sh. / telefon («Lapasova Oygul Xayrullo qizi Д4 агент
  +998…») — savol ham, bilim nomzodi ham emas (muammo / so'rov so'zi bo'lmasa). Ochiq vazifasi bo'lsa — unga qo'shimcha.
- **Bir odamga bir xil javob takrorlanmaydi (M8).** Agent 24 soat ichida xuddi shu standart javobni (masalan, «moderatsiyaga
  yuborildi») bir marta olgan bo'lsa — ikkinchi marta bot to'liq matn o'rniga **qisqa holat** yozadi («ℹ️ Bu — yuqoridagi
  holatning o'zi (09:12 dagi javob): … Yana takrorlansa — mas'ulga uzataman»; jonli karta bo'lsa — karta); **uchinchi marta**
  standart takrorlanmaydi — savol mas'ulga uzatiladi (28628 → 28652 → 28675). Faqat **xuddi shu nuqta** (skrinshotdagi nom /
  UZ-kod) yoki shikoyat so'zi («yana», «nega ko'p», «опять») bo'lsa: kuniga 3 ta nuqta qo'shgan agentning har bir yangi nuqtasi
  oddiy standart javob oladi.
  **Qachon «qisqa holat» (AN37):** faqat **shu kun ichida va 3 soatdan yangi** javobga (kechagi javobga bog'lanmaydi — yangi to'liq javob)
  va agent **10 daqiqadan tez** qayta yuborganda. 10 daqiqadan keyin yana yozsa yoki oldingi javob o'zi «qisqa holat» bo'lsa — bu
  «hal bo'lmadi»: savol mas'ulga uzatiladi (vazifa bilan), ikkinchi «o'sha holat» bo'lmaydi; «qisqa holat» ga agentning keyingi
  xabari ham AI qayta javobisiz mas'ulga ketadi.
- **Bir ish — bitta savol (AN19).** Ochiq savoldan keyin 30 daqiqada shu guruhda savol egasining **supervayzeri** shu ish haqida yozsa (o'z
  kodi, boshqa toifasi, «у меня / menda» bo'lmasa; savol / so'rov belgisi yoki @xodim bilan) yoki xabarda savol egasining **ismi-familiyasi** bo'lsa («Нигора Абдулаева … ктото зашел») — o'sha savolga
  qo'shimcha va PRBC vazifasiga izoh. Botning shu savol bo'yicha istalgan xabariga (uzatish, «hal bo'ldimi?», 👎 dan keyingi) boshqa odam
  izoh yozsa («До этого у него всё работало») — qo'shimcha; savol, muammo, so'rov yoki yangi kod bo'lsa — alohida savol.
- **Javob kutayotgan agent eslatmasi (M9).** Odamga uzatilgan, hal bo'lmagan savolga agent «Ответьте пожалуйста … до сих пор»,
  «жду», «kutyapman», «javob bering» deb yozsa — bot guruhda mas'ulni belgilab eslatadi («⏰ @… — agent javob kutyapti: savol
  45 daqiqa oldin yozilgan»), bir savolga 30 daqiqada bir marta. Test guruhda — yo'q.
- **Javob tili:** «Ассалому алайкум» kabi o'zbekcha kirill salom — o'zbekcha (agentning oldingi savollari ruscha bo'lsa ham).
- **Bazada yo'q xato — ijrochi to'qilmaydi (AN15).** AI javobi bilim bazasidagi yozuvga tayanmagan, savol toifasi aniqlanmagan va
  javobda xodim ismi yoki «1C / Pro-target hal qiladi» bo'lsa — bu javob yuborilmaydi: bot aniqlovchi savol beradi (nima bo'lyapti,
  skrinshot, nuqta / zakaz) va savol mas'ulga o'tadi (28727). To'siladi: ichki xodim yoki Pro-target a'zosining ismi (lotin /
  kirill), @belgi, «1C / PRBC / Pro-target hal qiladi», «1C … bilan bog'liq / связано с 1С» — davom xabaridagi AI javobida ham (28731).
  Matnli savolda ham avval bir marta aniqlashtiriladi; keyin ham noma'lum bo'lsa mas'ul — «Boshqa» toifasi egasi (Sozlamalar; bo'sh
  bo'lsa umumiy IT support akkaunti operatori) va unga vazifa. **Toifa aniq bo'lsa ham:** yozuvga tayanmagan AI javobida toifa
  egasidan boshqa odam ismi / @belgisi bo'lsa — «mas'ul xodim» («ответственный сотрудник») ga almashadi; toifa egasi, qoida mas'uli va
  AI ko'rgan mos yozuvdagi ism qoladi. Kunlik auditda «bazada yo'q ism» belgisi.
- **Qaysi ibora o'rganilmaydi:** faqat salom («Ассалому алейкум»), 3 so'zdan kam («Нукус к3», «Можете проверить»),
  @belgi bilan boshlanib mazmunsiz («@Guzel_Taipova», «@StargroupSaid bir ko'rib berasizmi») yoki faqat umumiy iltimos
  («Можете проверить пожалуйста срочно»). Bunday ibora yozuvga qo'shilsa, bot boshqa holatlarga ham shu javobni berardi.
  Qisqa, lekin muhim iboralar («skidka chiqmayapti») standartga qo'lda yoziladi. Yozuvda birinchi 20 ta ko'rinish
  (asosiy iboralar) o'rganish bilan o'chmaydi, 60 tadan oshsa eng eski o'rganilgani chiqadi.
- Javob ostidagi **"⚠️ Xato javob"** tugmasi (xodimlar uchun) — noto'g'ri javob guruhda yashiriladi va tasdiqlash
  navbatiga tushadi.
- **«Qabul qilindi / javob beradi: @X» ostidagi ⚠️ — «uzatish / mas'ul noto'g'ri» (AN55).** Bot javob bermagan savolda
  (mutaxassisga uzatilgan, eslatma) ⚠️ bosilsa — bu bot javobi xatosi emas, noto'g'ri mas'ul yoki yo'naltirish: «qabul qilindi»
  xabari yashirilmaydi, admin chatiga «⚠️ Uzatish / mas'ul noto'g'ri» kartasi boradi, savolda izoh «uzatish / eslatma noto'g'ri».
  Panelning **«Xato / 👎 javoblar»** soniga faqat bot javobi bor savollar kiradi; javobsiz savoldagi belgilar shu kartada alohida —
  «uzatish / eslatma noto'g'ri: N (foizga kirmaydi)». Panel «Bot hal qildi» soni bosh sahifa bilan bir formula: yuborilmagan
  qoralama va «xato» belgilangan javob kirmaydi.
- Rasm turlari xodim javobi va ishonchli moslikdan avtomatik o'rgatiladi. **Avtomatik o'rgatilmaydi**, agar ekrandagi
  matn yozuvga zid bo'lsa (masalan, ekranda «отклонена», yozuv esa rad etish haqida emas) yoki rasm shu yozuvga qo'lda
  qo'yilgan namunalardan juda uzoq (masofa 14 dan katta) va ekran matni yozuvga mos kelmasa (vizitlar kalendari,
  do'kon kartasi, bo'sh ekran «vizitni boshlab bo'lmayapti»ga yozilmaydi). Admin panelda qo'lda o'rgatish («O'rgatish»)
  — har doim qo'llanadi.
- **Faqat salom — savol emas.** «Assalam aleykum», «Ассаламу алейкум», «Всем доброе утро», «Добрый день, коллеги»
  (imlo xatolari bilan ham) bot uchun savol emas: javob berilmaydi, mutaxassisga uzatilmaydi, bilim bazasidan javob
  tanlanmaydi. Salomdan keyin savol yozilsa («Assalom aleykum, aksiya chiqmayapti») — odatdagidek javob beriladi.
- **Nimadan o'rganmaydi (filtr).** Savol: salomlashuv va mazmunsiz xabarlar — «Assalomu alaykum», «Нукус к3» (faqat
  hudud/kod), «Тут тоже самое», «@Guzel_Taipova», «Почему так ?» (mijoz nomi, kod, @murojaat olib tashlangach
  kamida 2 ta mazmunli so'z qolishi kerak). Javob: aniq holatga yozilgan qisqa «bajarildi» («Готово», «отвязала,
  переподключите», «Tuzatildi ✅» — 60 belgigacha) va botning «Bu so'rovni … bajaradi» uzatish matni. Bular review
  navbatiga tushmaydi va standartga qo'shilganda ham savol ko'rinishi bo'lmaydi. Rasmli savolda ekranning o'zi
  o'rganiladi (izoh «bu nima» bo'lsa ham). Paneldan qo'lda qo'shilgan yozuvlarga filtr qo'llanmaydi.
- **Aniqlikni o'lchash (`support_eval`).** Server buyrug'i: oxirgi 30 kunda xodim javob bergan savollarga bot HOZIR
  nima javob berardi (hech kimga yuborilmaydi) — va AI-hakam uni xodimning haqiqiy javobi bilan solishtiradi:
  to'g'ri / qisman / xato; bot uzatgan savollarda mas'ul to'g'riligi. Baholanayotgan savolning o'z javobi AI'ga
  namuna sifatida berilmaydi. Natija: `/var/lib/foydali/eval/eval_YYYYMMDD_HHMM.md` (xulosa, xato va qisman javoblar
  jadvali) va `.json`. Maqsad: yuborilgan javoblarning ≥90% i to'g'ri, qamrov ≥80%. Buyruq:
  `manage.py support_eval --days 30 --limit 200` — **AI'siz** (bilim bazasi/shablon qamrovi va mas'ul to'g'riligi);
  `--with-ai` (bot AI javobi) va `--judge` (AI-hakam) — **jonli bot bilan umumiy AI limitidan sarflaydi**: faqat pullik
  provayder bilan va kichik `--limit 50` bilan. (27.11 da bepul Gemini kunlik limiti shu buyruq tufayli tugagan.)
  **Ikki raqam (PM qoidasi, 29.11):** «**hammasi**» — har savol alohida; «**mustaqil savollar**» — suhbat qoidasi bo'yicha
  ochiq savolning davomi bo'lgan xabar — jonli botdagidek: bot so'roviga yoki xodimning aniqlashtirishiga **reply**, o'z savoliga reply («hali ham shunday»), yoki suhbat oynasi ichidagi keyingi xabar; boshqa odamning savoliga reply — mustaqil — o'z ildiz savoli bilan **bitta holat**
  sifatida baholanadi (matnlari birlashtiriladi), son — holatlar soni; davom xabarlari jim chiqarilmaydi, hisobotda
  alohida ro'yxat. **Bloklar** (jonli botdagi aksiya / 1C / PRBC tekshiruvlari: PRBC ariza holati, «1C'da allaqachon bor»,
  agent arizalari, marshrut, takror ariza, tuman, zakaz holati, qoldiq, aksiya so'rovi) ham o'lchanadi: bot o'zi hal
  qildi deb faqat **aniq karta** (1C/PRBC fakti; kartadagi UZ-kod / STIR / zakaz raqami savolda — matnda yoki skrinshotda — ham bo'lishi kerak) yoki **to'g'ri so'rash** (yetishmagan ma'lumot) hisoblanadi; xodim javobi rad bo'lsa («не тот случай», «это не то», «boshqa holat») — blok qamrovga kirmaydi; «karta +
  mas'ulga uzatish» (zakaz bekor, qoldiq 0, aksiya) va vazifa bilan uzatish — qamrovga emas, faqat «mas'ul to'g'ri» ga.
  1C/PRBC'ga faqat o'qish, natija 1 soat keshda. `--judge` bo'lsa blok javobi ham baholanadi — xodim javobiga zid
  («xato») bo'lsa qamrovdan chiqadi; hakamsiz — hisobotdagi «Bloklar» jadvalini PM ko'rib chiqadi.
  **Panelda:** /support holat paneli, «Bot hal qildi» kartasi ostida — «Baholash: hammasi X% · mustaqil Y%» (oxirgi
  baholash fayli bo'yicha).
- **AI ishlamay qolsa:** oxirgi 15 daqiqada support AI so'rovlarining so'nggi 8 tasi xato bo'lsa, ikkinchi darajali AI
  (suhbat ajratish) chaqirilmaydi — xabar kutmaydi; bot bilim bazasi/shablon bilan javob beradi, qolganini uzatadi.
  Sabab ko'pincha — limit tugagan yoki balans yo'q: Sozlamalar → AI da provayderni tekshiring.
- **Review navbatini yopish — faqat server buyrug'i bilan** (interfeysdan ommaviy amal qilmang: har amal ro'yxatni
  rasmlar bilan qayta yuklaydi va prod sekinlashadi). `manage.py support_close_review --dry-run` — sonlar va
  namunalar; keyin baza zaxirasi va `--dry-run` siz: mavzusi standartga mos «Standartga mos» yozuvlar standartga
  qo'shiladi, qolgan new/review rad etiladi (o'chirilmaydi, id'lar `/tmp/review_rejected_ids.txt` da). Haftalik —
  avtomatik: har yakshanba 03:45 (kunlik zaxiradan keyin) `--older-than 7` ishga tushadi (`foydali-close-review.timer`);
  faqat qo'shish: `--only-same`. Qaytarish: `Entry.objects.filter(pk__in=ids).update(status="new")`.

## Barcha sozlamalar (Sozlamalar → Bot va guruhlar)

### Javob berish
| Sozlama | Standart | Izoh |
|---|---|---|
| Bot chatda javob beradigan savollar | hammasi | *hammasi* / *faqat bazadagi* / *faqat standart holatlar* |
| AI javoblari yoqilgan | yoqiq | AI kunlik limiti (200) va minimal ishonch (70%) bilan |
| AI asosiy javob beradi | yoqiq | Bazadan moslik 95% dan past bo'lsa javobni AI tuzadi |
| Bazadan javob: o'xshashlik chegarasi | 72% | |
| Qoida bo'yicha javob: ishonch chegarasi | 60% | |
| Javob imzosi | 🤖 Avto-javob | |
| Javob tagida test eslatmasi | yoqiq | "avto-javob, test rejimi, fikringiz muhim" |
| Javoblarni har safar biroz boshqacha yozish | — | Standart holatlarga ta'sir qilmaydi |
| Sekin javobda oraliq xabar | — | "ko'ryapman…" |
| Javobni yig'ish | 3 daqiqa | O'qilgach, javob bir qatorga yig'iladi |
| Ommaviy holat: oyna / nechta savoldan | 60 daqiqa / 3 | Bir guruhda bir standart bo'yicha shuncha savol — bitta vazifa, qisqa javob (AN57). 0 — o'chiq |
| Ommaviy holat: aksiya javobi (soat) | 24 | Bir guruhda bir aksiya («200+43», «14,95%» + brend) bo'yicha xodim javobi shuncha soat keyingi savollarga beriladi, yangi vazifa yo'q (AN76 a). 0 — o'chiq |
| Toifa bo'yicha mas'ul | aksiya, to'lov, qoldiq → Saidabror; login → Xusniddin | Butun tizimda ustun; vazifa ijrochisi ham shundan. Xodim, jamoa a'zosi yoki butun jamoa (masalan Pro-target — Guzel va Eldar) tanlanadi. Har toifaga **zaxira mas'ul** ham qo'yiladi (javobda birga belgilanadi; PRBC'da kuzatuvchi — faqat PRBC sozlamasida yoqilsa). **Istisno:** toifa mas'uli tashqi jamoa (Pro-target) bo'lsa-yu, savol tanilgan yozuvning mas'uli yoki bot javobida nomi aytilgan xodim ichki xodim bo'lsa (masalan, «client» → Pro-target, lekin PRBC «Данные контрагента не получены» — Xusniddin), mas'ul o'sha ichki xodim. Tashqi jamoa a'zosi mas'ul bo'lsa ham, bot javobida shaxsiy ismi emas, **jamoa nomi** («решает Pro-target»; Telegram belgilash o'sha odamga boradi) |
| Toifa qanday aniqlanadi | — | Savol matnidagi so'zlar bo'yicha. Avval **PRBC: yangi nuqta** tekshiriladi: PRBC orqali yangi nuqta qo'shish («Заявки на точки», «ИНН уже есть в 1С», «magazin dabavit qilolmayapman», «новая точка не добавляется») — bu IT support (Xusniddin) ishi; matnda ProTarget podklyucheniyesi/moderatsiya/vizit bo'lsa — bu toifa emas. «✅ Торговая точка создана в 1С» (muvaffaqiyat ekrani) ham bu toifa emas — nuqta qo'shilgan, bot PRBC jonli holatini aytadi, keyingi qadam ProTarget. Keyin: «ТТ», «точка», «tochka», «klient», «подключение» → Klient; «доступ», «dostup», «ruxsat», «позывной», «pozivnoy», «parol», «login» → Kirish; «aksiya» → Aksiya; «narx», «цены», «прайс» → **Narx** (1C tomoni — Saidabror; «Сделайте синхрон» deyilgan bo'lsa ham Sinxronlash emas; skrinshotdagi «Цена» — savatcha, narx savoli hisoblanmaydi); «программа секин», «не работает приложение», «ilova ishlamayapti» (so'zlar qaysi tartibda bo'lsa ham) → Sinxronlash (Pro-target). **1C dastur xatosi** («Отчет об ошибке», «Ошибка при вызове метода», «Документ.….Форма.…») va **yangi agentga ruxsat** («новый агент + номер / доступ» → Kirish) — boshqa so'zlardan oldin. Birinchi mos kelgan toifa olinadi (Aksiya, To'lov, Dostavka, Narx, Zakaz, Klient… tartibida). **Tungi AI belgilash** (muammo, yechim, ilova) toifani faqat mas'ul o'zgarmasa yoki qoida toifa topmagan bo'lsa almashtiradi — aks holda qoida toifasi qoladi; xodim paneldan qo'ygan toifa har doim ustun |

### Jonli rejim
| Sozlama | Izoh |
|---|---|
| Javob topilmasa «qabul qilindi» | Guruhga yoziladi |
| Mas'ulni @ bilan belgilash / savol beruvchini belgilash / supervayzerni belgilash | |
| 👍/👎 tugmalari, «⚠️ Xato javob» tugmasi | |
| Kerakli ma'lumot yo'q bo'lsa avval so'rash | yoqiq — mazmunsiz xabar / noma'lum skrinshotga aniqlovchi savol ham shu sozlama bilan |
| Xodim reaksiyasi — savol qabul qilindi | |

### Rasm va OCR
| Sozlama | Standart |
|---|---|
| Rasmdagi matnni o'qish (OCR) | yoqiq |
| Rasm turini namunalar bo'yicha tanish / chegarasi | yoqiq / 10 |
| Rasmni avtomatik o'rgatish | yoqiq |
| Asl rasmni saqlash / eskiz | 3 kun |
| Bot javoblari skrinshotlari | 90 kun |
| O'rgatilmagan savol rasmlari fayli (iz va OCR qoladi) | 30 kun (0 — doim) |

**Ekran turiga standart javob.** Support → Rasm turlari'da ekran turiga (masalan «Вы не в активной зоне», «Новая
торговая точка») standart javob biriktirilsa, bu turdagi har rasm — o'rgatilgan namunaga aynan mos kelmasa ham — shu
javobni oladi. Bunday moslik «aniq» hisoblanmaydi: bot avval ekrandagi matnni o'qiydi va matn boshqa holatni aytsa,
matn bo'yicha javob beradi. Faqat ekranning o'zi muammoni aniq aytadigan turlarga biriktiring (umumiy fon ekranlar —
«Визиты» kalendari, «Оформление заказа» — biriktirilmaydi, ularda savollar turlicha). 29.11 dan: «Новая торговая
точка» → moderatsiya, «Вы не в активной зоне» → nuqtadan uzoqda, «Попробовать снова» → serverga ulanib bo'lmadi,
«пересекающиеся акции» → ikki aksiya birga ishlamaydi.

**Rasm o'xshashligidan ekrandagi matn ustun.** Rasm tanish ekran turiga o'xshasa ham, ekrandagi matn boshqa holatni aytsa —
javob matn bo'yicha. Xususan, ekranda «отклонен(а)» / «rad etildi» yozilgan bo'lsa va tanilgan javob rad etish haqida
bo'lmasa (masalan «moderatsiyada, kuting»), rasm javobi berilmaydi.

**Rasmlar qanday saqlanadi.** Aynan shu rasm (fayl) avval kelgan bo'lsa — vizual iz, OCR matni va qizil xato qatori
qayta hisoblanmaydi (oldingisidan olinadi, savolga javob tezroq). Yangi rasm tanish ekran turiga tushsa va shu turda
6 ta namuna fayli allaqachon bo'lsa — fayl serverga yozilmaydi («slim»): iz, OCR va Telegram'dagi fayl havolasi qoladi.
Noyob va yangi ekranlar o'qitish uchun to'liq saqlanadi. Eski rasmlar fonda eskizga almashadi yoki fayli o'chadi (yuqoridagi
muddatlar). Bunday rasm kerak bo'lganda **asli bot orqali Telegram'dan** olinadi (serverga yozilmaydi):
- bot OCR va qizil xato yozuvini aslidan o'qiydi (eskizdan emas); albomdagi har rasm — o'z fayli bilan;
- PRBC vazifasiga, admin xabariga va javob biriktirmasiga — asli; Telegram'da ham bo'lmasa — eskiz;
- panelda ro'yxatda kichik eskiz (bir marta yasaladi va keshlanadi), bosilsa — asli; Telegram'dan olib bo'lmaydigan
  (albom bo'lagi, eski) rasm uchun «Telegram» havolasi;
- o'rganishda (namunalar matni) fayli o'chgan rasmlarning bazadagi OCR matni ham ishlatiladi.

Muammo bo'lsa: rasm panelda «Telegram» deb chiqsa — asli faqat guruhda; OCR bo'sh bo'lsa — botning loglarida
«Fayl olinmadi» (Telegram fayli eskirgan) bo'ladi. **Panelda** rasmlar faqat ekranda ko'ringanda yuklanadi va ro'yxatda kichik eskiz (≈10 KB)
ko'rsatiladi; asl nusxa faqat rasm bosilganda olinadi; ro'yxat yangilanganda rasmlar qayta yuklanmaydi (kesh).

### Savol yopilishi
| Sozlama | Standart |
|---|---|
| "Hal bo'ldimi?" so'rash | yoqiq, 10 daqiqadan keyin |
| "Rahmat" — 👍 va yopish | yoqiq |
| Javob bergan xodimdan so'rash | sozlamada (daqiqa) |
| Qayta so'rash va eslatish | 120 daqiqa, ko'pi bilan 3 marta |
| Ish vaqti (eslatmalar uchun) | 09:00–19:00, Du–Ju |

### Xabarlarni birlashtirish
| Sozlama | Standart |
|---|---|
| Bir xodimning ketma-ket rasmlari bitta savol | 90 soniya |
| Bir muallifning ketma-ket xabarlari | 12 soniya |
| Bitta suhbat oynasi | 15 daqiqa |
| Bir vaqtda qayta ishlanadigan savollar | 10 |

**Boshqa odamning rasmi (AN71, 15.12).** Agent botning **boshqa odam savoliga** yozgan javobiga (yoki uning qo'shimchasiga) reply qilib rasm
yuborsa — u o'sha savolga qo'shilmaydi, alohida savol bo'ladi (masalan, moderatsiya skrinshoti — o'z xabarnomasi). PRBC vazifasiga
«📎 Savol egasidan qo'shimcha» faqat savol muallifining xabarlaridan tushadi. Savol matni aniq boshqa mavzuni aytsa (masalan «не выходит
акция …»), keyin kelgan moderatsiya ekrani uni «ma'lumot xabari» deb yopmaydi.
**Ochiq savol haqida qayta so'rash (AN67, AN60, 15.12).** Agent «Мою проблему когда решите?», «Жавоб берилмади», «ответа нет», «qachon hal
bo'ladi», «Мани саволим нима булди?», «Что с моим вопросом?» deb yozsa (yoki xabar faqat «Нима килиш керак?» / «Что делать?» dan
iborat bo'lsa — 17.12) va uning shu guruhda 48 soat ichida ochiq (uzatilgan, «hal bo'lmadi» yoki «xato» belgilangan) savoli bo'lsa — bu yangi
savol emas: xabar o'sha savolga qo'shiladi (PRBC vazifasiga izoh bo'lib tushadi), mas'ulga bitta eslatma ketadi, vazifa yo'q bo'lsa —
ochiladi (EXT emas), «tushunarsiz» so'rovi yuborilmaydi. «Hal bo'lmadi» bosilganidan keyin 30 daqiqa ichida o'sha mavzuda (umumiy so'z
yoki toifa) qayta yozish ham shunday. Uzatilgan savol egasining keyingi **ma'lumot / chaqiriq** xabari («Aloo», ism va telefon, faqat
`@xodim`) ham — ertasi kuni bo'lsa ham (48 soatgacha) — o'sha savolga qo'shiladi (AN54 (d)); agent `@ichki xodim` yozsa — unga vazifa.
**Yetkazish marshruti xatosi (AN60, 15.12).** Ekranda «Не найдены активные маршруты доставки» yoki uning inglizcha ko'rinishi
(«Delivery routes were found only on warehouses … Check warehouse mapping») bo'lsa — bot yetkazish marshruti standartini beradi (mas'ul
Saidabror, vazifa), «Ошибка при отправке заказа» yoki «Заказ остался в Корзине» ni emas; toifa — yetkazish.
«Заказ остался в Корзине» standarti faqat savolda yoki ekranda savat / sinxronlash belgisi («Корзина», «Синхронизировать»)
bo'lsa beriladi (AN60 (2)). Shu agentning 24 soat ichidagi xuddi shu ekranli savoli — avvalgi ochiq savolga takror, vazifa bitta (AN60 (3)).
**«Ошибка 95: обратитесь к вашему администратору» (AN62, 15.12).** ProTarget ekranida «Ошибка NN: обратитесь к вашему администратору» yoki
«Локация ТТ не имеет покрытия ни одного склада» bo'lsa — nuqta lokatsiyasi hech bir omborga bog'lanmagan (1C tomoni). Bot 174 «Buyurtma
yuborishda texnik xato» ni bermaydi va aniqlovchi savol so'ramaydi (ekranda Код ТТ va Локация bor): savol **yetkazish** toifasiga, mas'ul —
shu toifa egasi (Sozlamalar → toifa egalari; hozir Saidabror), vazifa ochiladi. Bilim bazasida triggerida «покрытия … склада» yoki
«ошибка 95» bo'lgan standart qo'shilsa — bot o'sha standart javobni beradi. Matn faqat «zakaz yuborilmayapti» kabi alomat bo'lsa, bot
skrinshot matnini o'qib (ko'pi bilan 3 s) keyin javob beradi. **Bir guruhda 10 daqiqa ichida bir nechta agentda xuddi shu xato** —
bitta vazifa, keyingilari takror: PRBC vazifasiga «🔁 Xuddi shu xato — endi N agentda (kim, qaysi guruh)» izohi tushadi.
**PRBC mini-ilova yuklanmadi (AN63, 15.12).** Ekranda «Не удалось загрузить PRBC» yoki «net::ERR_…» (masalan ERR_QUIC_PROTOCOL_ERROR, ERR_CONNECTION_RESET) bo'lsa — bu server / ofis tizimi muammosi emas: «Server ishlamayapti» yozuvi berilmaydi, savol **kirish** toifasi egasiga (Xusniddin) uzatiladi va unga vazifa ochiladi. Matn faqat «Bot ishlamayabdi», «не работает» kabi umumiy alomat bo'lsa, bot avval skrinshot matnini o'qiydi (ko'pi bilan 3 s). «1C server ishlamayapti» (matn) — avvalgidek server yozuvi.
**PRBC ochilmadi — bitta hodisa (AN74, 15.12).** Skrinshotda «Не удалось загрузить PRBC» yoki «net::ERR_CONNECTION_RESET» bo'lsa va **30 daqiqa** ichida xuddi shu ekran boshqa agentdan (boshqa guruhdan ham) kelsa — yangi vazifa ochilmaydi: savol birinchi ochiq vazifaga takror bo'lib qo'shiladi (PRBC izohi «🔁 … endi N agentda»). Birinchi savol «hal bo'ldi» bo'lgan yoki 30 daqiqa o'tgan bo'lsa — yangi vazifa. Shu ekran uchun standart javob (vazifasiz) — mas'ul (Xusniddin) matnni tasdiqlagach bilim bazasiga qo'shiladi.
**Ochiq vazifa bor muammo qayta yozilsa (AN57, 15.12).** Agent vazifa ochadigan standart bo'yicha yana yozsa (masalan, «Код точки» so'ralgan holat) va shu guruhda uning 24 soat ichidagi xuddi shu muammosi bo'yicha vazifa hali ochiq bo'lsa (ikkinchi va keyingi marta) — bot ko'rsatmani qayta yozmaydi: qisqa «Bu muammo TASK-… vazifasida — {mas'ul} ko'rmoqda» deydi, yangi vazifa ochilmaydi, savol o'sha vazifaga takror bo'lib qo'shiladi (PRBC izohi). Boshqa nuqta kodi aytilgan bo'lsa — bu boshqa muammo, odatdagidek. Bot nuqta kodini so'ragan bo'lsa, agentning keyingi faqat koddan iborat xabari («Код: UZ-…», 24 soatgacha) — yangi savol emas, o'sha savolga javob. Bot yozuvi «bajarildi» bo'lib qolgan, lekin PRBC vazifasi hali ochiq bo'lsa — yozuv «yuborildi» holatiga qaytariladi.
**Ommaviy holat (AN57, 15.12).** Bitta guruhda bir standart (vazifa ochadigan) bo'yicha **60 daqiqa** ichida **3 ta** va undan ko'p savol kelsa (turli agentlardan ham) — bu ommaviy holat: keyingi savollarga yangi vazifa ochilmaydi (birinchisiga takror), bot qisqa «ommaviy holat, mas'ul tekshirmoqda» deb javob beradi; mas'ul Telegram'da faqat chegaraga yetganda bir marta belgilanadi. Sozlamalar → Bot va guruhlar → «Ommaviy holat: oyna (daqiqa)» (standart 60) va «Ommaviy holat: nechta savoldan» (standart 3, **0 — o'chiq**). Birinchi vazifa yopilgan bo'lsa — keyingi savol odatdagidek yangi vazifa oladi.

**Ommaviy holat — aksiya bo'yicha (AN76 a, 15.12).** Kalit — standart emas, **guruh + aksiya**: «200+43» / «14,95%» naqshi va brend
(Alpen Gold…), matndan yoki skrinshotdan. Shu guruhda shu aksiya bo'yicha savolga xodim **mazmunli javob** bergan bo'lsa (faqat @chaqiruv,
«???», «rahmat» yoki savol bilan tugagan aniqlashtirish emas) — keyingi savollarga bot o'sha javobni beradi: «ℹ️ Bu aksiya (200+43 ·
Alpen Gold) bo'yicha Saidabror 12:18 da javob berdi: «Limit tugagan». Savolingiz TASK-… ga qo'shildi.» Yangi vazifa ochilmaydi —
savol birinchi vazifaga takror; bajarilgan vazifa shu sabab qayta ochilmaydi (agent «❌ hal bo'lmadi» bossa — ochiladi). Xodim javobi
hali yo'q bo'lsa va shu aksiya bo'yicha 3 ta savol bo'lsa — «ommaviy holat, mas'ul tekshirmoqda». Javob qancha amal qiladi —
Sozlamalar → Bot va guruhlar → **«Ommaviy holat: aksiya javobi (soat)»**, standart **24**, **0 — o'chiq**. Javob eskirgan bo'lsa
(limit qo'shilgan) — xodim guruhda yangi javob yozadi, keyingi savollarga o'sha beriladi; yoki sozlamani 0 qiling.

**Ommaviy holat e'loni (AN76 b, 15.12).** Bir vaqtda ko'p guruhda bir xil muammo bo'lsa (masalan, 1C'da dubl nuqtalar tozalangani —
15.12 da 4 guruhda 8 savol), Sozlamalar → **Javob berish** → **«Ommaviy holat e'lonlari»** da e'lon qo'shing: nomi, **kalit so'zlar**
(vergul bilan; istalgani savol matnida yoki skrinshotda bo'lsa mos keladi — «programmada yoq», «не видно», «старое название»), **bot
javobi** (o'zbekcha, ixtiyoriy ruscha), **guruhlar** (tanlanmasa — hammasi), **tugash vaqti** va «Yoqilgan». Muddat ichida mos savolga
bot e'lon matnini beradi, **PRBC vazifa ochilmaydi**, savol odamga uzatilmaydi, e'lon kartasida «N ta savolga berildi» hisoblagichi
yuradi. Muddat tugagach e'lon o'z-o'zidan ishlamay qoladi. Xodim guruhda uzun e'lon yozsa («Уважаемые …», 300+ belgi) — admin chatiga
«📣 Xodim e'loni … Ommaviy holat qilib qo'yilsinmi?» kartasi keladi; tugma panelda **o'chiq qoralama** ochadi (matn, o'sha guruh,
24 soat, taxminiy kalit so'zlar) — kalit so'z va matnni tekshirib (mas'ul tasdig'idan keyin) yoqing. Noto'g'ri savollarga tushsa —
kalit so'zni aniqroq qiling yoki e'lonni o'chiring.

**Yopilgan vazifadan keyin qayta murojaat (AN67 d, 15.12).** Agentning shu guruhdagi vazifasi **48 soat** ichida bajarilgan va u shu
mavzuda (nuqta kodi, umumiy so'z — «К4 Фаргона Офис», yoki bir toifa oilasi) yana yozsa — bot umumiy ko'rsatma bermaydi: «🔁 TASK-…
qayta ochildi — mas'ul … (@…). Yangi xabaringiz vazifaga qo'shildi». Savol o'sha vazifaga takror bo'ladi, PRBC vazifasi qayta ochiladi
(izoh, yangi muddat, rasm). Vazifa **ochiq** bo'lsa va oldingi savol 2 soat ichida bo'lsa (AN54 i) — «Bu muammo TASK-… vazifasida»,
ikkinchi vazifa ochilmaydi (ST348 / ST354). Toifa oilalari: to'lov / yetkazish / zakaz; PRBC yangi nuqta / kirish; klient / vizit /
marshrut. Vazifa bajarilganda muallifning shu mavzuda keyin yozgan javobsiz savollari ham vazifa bilan birga yopiladi yoki «hal
bo'ldimi?» so'raladi (30464).
Javobdagi «mas'ul» — **vazifa ijrochisi** (masalan, Xusniddin yoki Saidabror), yangi savolga mos kelgan standart yozuvning mas'uli
emas (16.12). ProTarget'ning «Новая торговая точка … отправлена на модерацию» skrinshoti zakaz emas, **yangi nuqta (klient)** toifasi —
kechagi zakaz vazifasiga bog'lanmaydi.

**Aniqlashtirishdan keyingi qisqa ma'lumot (AN54 i, 15.12).** Xodim guruhda aniqlashtirib so'ragandan («Можете дать инн…») keyin
**15 daqiqa** ichida kelgan qisqa xabar (INN / kod / telefon + nom, 6 so'zgacha, savol emas — «311730201 Fast muno») yangi savol
emas: muallifning ochiq savoliga (bo'lmasa aniqlashtirilgan savolga) qo'shimcha bo'ladi, vazifasi bo'lsa — PRBC izohi.

**Javobsiz qolgan savol (AN78, 15.12).** Odamga uzatilgan, mas'ul belgilanmagan, vazifasiz va xodim javobisiz savol **30 ish
daqiqasidan** keyin (bir marta): toifa bo'sh bo'lsa — matndan qayta aniqlanadi; toifa egasi ichki xodim — unga PRBC vazifa
(`orphan-owner:`); egasi tashqi jamoa (Pro-target) — vazifa yo'q, guruhda o'sha mas'ul @ bilan bir marta eslatiladi va admin chatiga
«⏰ Javobsiz 30+ daq.» kartasi; toifa ham, egasi ham yo'q — navbatchiga (IT support operatori, Xusniddin) vazifa `orphan:`. Test guruh,
boshqa vazifaga takror bo'lgan savol — tegilmaydi. 15.12 18:00 dan oldingi savollarga qo'llanmaydi.
**PRBC «Заполните профиль» ekrani (AN69, 15.12).** Ekranda «Заполните профиль» va «Выполнено N из M» bo'lsa — agent PRBC profilini (telefon, e-mail) to'ldirmagan. Bilim bazasida triggerida «Заполните профиль» bo'lgan standart bo'lsa — bot o'sha javobni beradi, vazifa ochilmaydi; agent «to'ldirdim, baribir chiqmadi» desa — mas'ulga (Xusniddin) vazifa. Standart hali yo'q bo'lsa — avvalgidek. «Не могу добавить новую точку» kabi umumiy matn rasm bilan kelsa, bot avval skrinshot matnini o'qiydi.
**Zakazni o'chirish so'rovi (AN65, 15.12).** «Заказ удалите», «zakazni bekor qiling», «заказни учириб беринг» — bu qoldiq savoli emas: bot 1C qoldig'ini yozmaydi, AI javobi ham «hal qilindi» deb yuborilmaydi — savol mas'ulga o'tadi. «Tovar qoldig'i qancha?» — avvalgidek qoldiq javobi. Alohida standart matni mas'ul tasdiqlagach qo'shiladi.

**Nuqtani o'chirish so'rovi rasm bilan (AN58, 15.12).** Izohda «удалите», «удалит килиш керак», «o'chirib bering», «marshrutdan olib tashlang» bo'lsa va rasm (masalan, nuqta kartasi «Информация UZ-…») ilova qilingan — javob rasm o'xshashligidan olinmaydi (oldin 29995 ga aksiya standarti berilgan edi) va rasm boshqa javobning namunasi qilib o'rgatilmaydi. «Nuqtani o'chirish» standarti (mas'ul — supervayzer) tasdiqlanib bazaga kiritilguncha savol odamga uzatiladi, PRBC vazifasi ochilmaydi. «Tochka o'chirildi», «заказ удалился» kabi shikoyatlar — so'rov emas, avvalgidek. Zakaz — AN65 yo'li.

**Takror savolga alohida vazifa yo'q (AN58 (c)).** Bot savolni boshqa vazifaning takrori deb qo'shgan bo'lsa (masalan 30000 → TASK-3764), keyin xodim kimnidir @ bilan belgilasa ham yangi vazifa ochilmaydi — belgi mavjud vazifaga izoh bo'lib tushadi (👤 …).
**Aksiya / to'lov yozuvi faqat rasm bo'yicha tanlanmaydi (AN68).** Rasm o'xshashligi «Klientga aksiya qo'shish» kabi aksiya / to'lov yozuviga
olib borsa-yu, savol matnida ham, ekran matnida ham bu mavzu yo'q bo'lsa (masalan, «Визиты» ro'yxati, matnsiz) — bu yozuv olinmaydi,
bot «nima kerak?» deb so'raydi, vazifa ochilmaydi.

**Bitta savol = bitta holat.** Holat — bitta agent + bitta obyekt (klient/nuqta kodi UZ-…, zakaz raqami, STIR) + bitta
muammo. Ochiq suhbat davomida yangi xabar: mazmunsiz («rasm», lokatsiya, «нету его») yoki «hali ham / до сих пор» —
davom (salom bilan boshlansa ham); shu obyekt kodi — davom, boshqa kod — yangi savol; «yana bir savol» — yangi savol.
Salom bilan boshlangan xabar va izohli rasm: ochiq savolga juda o'xshash bo'lsa (o'sha so'rov yana bir rasm bilan qayta
yuborilgan) — AI'siz davom; «этой т.т. тоже», «boshqa klientga ham», «ещё одна точка» — AI'siz yangi savol (boshqa
nuqta). Qolgan noaniq holatda bot AI bilan qaror qiladi; AI ishlamasa — shu toifa (masalan ikkalasi ham skidka) yoki
o'xshash matn bo'lsa, yoki ochiq savol faqat rasm bo'lsa (izoh keyin yozilgan) — davom, aks holda yangi savol. Tarix
importida AI chaqirilmaydi.

**Bot saqlamagan xabarga reply (29.11).** Agent bot ko'rmagan / saqlamagan xabarga (o'z rasmi, xodimning yoki botning xabari) reply qilsa: reply qilingan xabar **o'ziniki** bo'lsa — uning ochiq savoli (3 soatgacha) davomi; muallif bot, xodim yoki noma'lum bo'lsa — ochiq savoli **30 daqiqa** ichida bo'lsa davomi; **boshqa agentning** xabariga reply — alohida savol. Yangi xabarda ochiq savolda yo'q identifikator (boshqa UZ-kod, STIR, zakaz raqami, tovar kodi) bo'lsa — yangi holat; agentda bir nechta ochiq savol bo'lsa — aynan o'sha identifikatorli savolga qo'shiladi.

**Aksiya savolida PRBC kartasi (AN31, 02.12).** Aksiya / skidka savolida nuqtaning PRBC kartasi (STIR, savdo vakili, ariza, marshrut,
ProTarget holati) agentga yozilmaydi — u faqat vazifa matniga («PRBC kartasi» bandi) tushadi. Agentga qisqa: «🏪 «nuqta nomi» · UZ-…»,
«Saidabror tekshiradi» va aksiya nomi / foizi yozilmagan bo'lsa — shuni so'raydi. Yangi nuqta (PRBC ariza) va klient savollarida karta
avvalgidek agentga to'liq beriladi.

**Bot so'ragan skrinshot (AN30, 02.12).** Bot javobida skrinshot / rasm / фото so'ralgan bo'lsa va savol egasi **30 daqiqa ichida**,
o'sha guruh va o'sha mavzuda (forum topic) izohsiz yoki qisqa izohli (6 so'zgacha, «?» siz) rasm yuborsa — bu **o'sha savolning qo'shimchasi**:
yangi savol ham, yangi vazifa ham ochilmaydi. Vazifa bor bo'lsa — rasm vazifaga fayl bo'lib, skrin matni «📎 Savol egasidan qo'shimcha»
izohi bo'lib tushadi (guruhga bot qayta yozmaydi); vazifa yo'q va savolga bot javob bergan bo'lsa — bot skrin bilan bir marta qayta javob beradi
(bera olmasa — mutaxassisga). Bot rasm so'ramagan bo'lsa ham, skrinshot matni o'sha **toifa oilasida** bo'lsa (PRBC yangi nuqta ↔ kirish /
dostup; klient / vizit / marshrut) va ochiq savol matnli bo'lsa — xuddi shunday qo'shimcha (rasmli savoldan keyingi yangi ekran —
avvalgidek: o'sha ekran qayta yuborilsa «☝️ javobi yuqorida», boshqa ekran — alohida javob). Skrinda **boshqa obyekt** (boshqa UZ-kod, zakaz raqami), boshqa toifa,
o'qib bo'lmaydigan rasm, albom, boshqa mavzu, savol yopilgan («hal bo'ldi») yoki 30 daqiqadan o'tgan bo'lsa — avvalgidek **yangi savol**.
Matnsiz rasmli savolning vazifa sarlavhasi hech qachon «Rasmli savol» bo'lmaydi: nomlangan ekran turi → toifa nomi («Kirish / akkaunt») →
ekrandagi qizil xato qatori → «Skrinshot: guruh nomi», oxirida kimdan.

**Kechagi Done vazifaga shikoyat (AN32, 02.12).** Shu guruhda oxirgi **3 kunda** PRBC'da Done bo'lgan vazifa savolining egasi, uning
supervayzeri yoki matnda savol egasining ismi-familiyasini (kamida 2 so'z) yozgan odam «не исправлен», «tuzatilmagan», «hal bo'lmadi»,
«всё ещё», «hali ham» desa — bu yangi savol emas: o'sha vazifaning takrori. Bot guruhga «🔁 Bu TASK-… vazifasi bo'yicha — vazifa qayta
ochiladi, … ko'radi» deb yozadi, vazifa PRBC'da qayta ochiladi («🔁 Yana: …» izohi, yangi muddat) va ijrochi vazifaniki qoladi (toifa
mas'uli — masalan Pro-target — emas). Matnda boshqa UZ-kod / zakaz bo'lsa yoki vazifa 3 kundan eski bo'lsa — avvalgidek yangi savol.
«так не решился», «так и не», «всё ещё не», «xaliyam» ham shikoyat belgisi (AN45, 29196). «Не могу зайти / войти в программу», «kira
olmayapman», «dasturga kirolmayapman» — toifa «Kirish» (Xusniddin), matnda «магазин / do'kon» bo'lsa ham.

**Bitta xabarda bir nechta mijoz.** Agent bitta xabarda bir nechta mijozni yozsa (masalan, «skidka yoqib bering: UZ-…, UZ-…, UZ-…»), har mijoz — alohida holat: bot javobida «📋 Xabarda 3 ta mijoz: … — har biri alohida tekshiriladi», PRBC vazifasi bitta (bir mas'ul, bir muammo), tavsifida har mijoz alohida band (☐) — ijrochi har birini bajarib belgilaydi; sarlavhada «3 ta mijoz». Keyin shu mijozlardan biri haqida yozilsa — o'sha vazifaga izoh; ko'p mijozli xabar bitta mijozli eski vazifaga qo'shilmaydi. Faqat savol **matnidagi** kodlar sanaladi (UZ-kod, STIR, JShShIR): skrinshotdagi ro'yxat («Заявки на точки») so'rov emas.

**Sinov (0e):** `python manage.py support_case_eval` — PM belgilagan 58 suhbat / 278 xabar (`/var/lib/foydali/eval/
suhbat_toplam.json`) bo'yicha botning hozirgi qoidalari (AI'siz) va prod bazadagi haqiqiy guruhlanish; natija
`/var/lib/foydali/eval/case_eval_*.md`. Maqsad — to'g'ri guruhlangan xabarlar ≥90%. Bazaga hech narsa yozilmaydi.

### PRBC vazifalari (Support tomoni)
| Sozlama | Izoh |
|---|---|
| PRBC vazifalari yoqilgan, rejim | Rejim **api** — vazifani tizim o'zi PRBC API orqali ochadi |
| Odamga uzatilgan har bir savolga vazifa | Yoqiq — bot javob bera olmagan har savol vazifa bo'ladi ; shuningdek toifa mas'uli bajaradigan so'rov (bot uzatgan yoki ko'rsatma bergan, savol qayta ochilgan) ham vazifa — bot to'liq hal qilgan standart javobdan tashqari. Pro-target'ga vazifa ochilmaydi. Guruh jadvalidagi «Vazifa ochiladi» o'chiq guruhdan vazifa yo'q |
| Vazifa yaratiladigan bo'limlar / xodimlar | Eski usul (mas'ul shu bo'limda bo'lsa) — hozir "har savolga" yoqiq |

**PRBC jonli tekshiruvi odamga uzatsa (AN54, 15.12).** Karta «raqam boshqa akkauntga bog'langan … avtomatik bog'lab bo'lmaydi … IT
mutaxassisi ko'rib chiqadi» bilan tugasa — savol toifasi **login**, mas'ul — kirish toifasi egasi (Sozlamalar → toifa egalari; hozir
Xusniddin), u javobda belgilanadi va unga **darhol vazifa** ochiladi (sabab `prbc-check:…`, kartadagi topilgan akkaunt ma'lumoti matnda).
**Ichki xodim @ bilan chaqirilsa (AN62, 15.12).** Savolda agent ichki xodimni ko'rsatgan bo'lsa (`@StargroupSaid …`) — toifa egasi tashqi
jamoa (Pro-target) bo'lsa ham vazifa o'sha xodimga (`mention:…`). Faqat tashqi jamoa xodimi ko'rsatilgan bo'lsa — vazifa yo'q (avvalgidek).
**Ish tashqi jamoaga yo'naltirilsa (AN62 (d), 15.12).** Ichki xodimning savolga oxirgi xabari faqat tashqi jamoa a'zosini ko'rsatsa
(`@Guzel_Taipova`, `@anarbekoov`) va 15 daqiqa ichida ichki xodim o'zi javob yozmasa — ochiq PRBC vazifasi «↪ Yo'naltirildi: Pro-target — kim, qachon» izohi bilan yopiladi, guruhga
«bajarildi» yozilmaydi, savol **ochiq** qoladi (mas'ul — tashqi jamoa, «hal bo'ldi» emas). Vazifa oldinroq Done bo'lgan bo'lsa ham,
keyin yo'naltirilsa — «hal bo'ldimi?» kutish savolni muddat bilan yopmaydi. Tashqi jamoaning o'z javoblari («rasm yuboring») buni
o'zgartirmaydi; ichki xodim keyin o'zi mazmunli javob yozsa — odatdagi yo'l. «Lokatsiya noto'g'ri / o'zgartirib bering» (nuqta kartasi
bilan ham) — toifa **vizit** (Pro-target).
**Qabul qilgan xodim (AN66).** Xodim savolni qabul qilgan (handler), savol egasi esa «hal bo'ldi» bosgan bo'lsa — ishni shu ichki xodim
qilgan hisoblanadi («vazifasiz ichki ish» hisobotida va hisob vazifasida u).
**Ichki xodim agentga aniqlovchi savol bersa (AN54 (g), 15.12).** Bot javob bera olmay uzatgan, toifasi Pro-target (tashqi jamoa) bo'lgan savolga ichki
xodim (masalan Saidabror) «агент код?», «qaysi tochka?» kabi aniqlovchi javob yozsa — u savolni **qabul qilgan** hisoblanadi: savolda
mas'ul bo'lib belgilanadi va unga **vazifa** ochiladi (sabab `picked:…`). Tashqi jamoa xodimining aniqlovchi savoli, savol allaqachon
vazifali, «hal bo'ldi» yoki bot o'zi javob bergan bo'lsa — vazifa ochilmaydi (u holda vazifa xodimning yakuniy javobida); ichki toifa egasi bor yoki toifasiz savolda — avvalgidek (toifa egasiga / xodimning yakuniy javobida).
**Aniqlashtirilgan, lekin 30 daqiqada hal bo'lmagan savol (AN50, 15.12).** Ichki xodim (tashqi jamoa emas) savolga aniqlovchi savol yozgan («qaysi baza?», «Код тт?», «Nima muammo») va **30 daqiqadan keyin** ham savol uzatilgan holatda, yopilmagan va vazifasiz bo'lsa — bot daqiqalik tekshiruvda oxirgi aniqlashtirgan xodimga vazifa ochadi (sabab `clarified:<ism>`; umumiy IT support akkauntida — uning operatori). Savolning vazifasi allaqachon bo'lsa — yangi vazifa yo'q, xodim xabari PRBC vazifasiga izoh bo'lib tushadi. Tashqi jamoa (Pro-target) aniqlashtirgan, agent «rahmat» / 👍 bilan yopgan, xodim faqat yo'naltirgan («супервайзерга мурожаат қилинг») yoki test guruh bo'lsa — vazifa ochilmaydi. 15.12 13:15 dan oldingi aniqlashtirishlarga orqaga vazifa ochilmaydi.

Qolgan vazifa sozlamalari — [PRBC sozlamalari](/docs/prbc#sozlamalar).

### Tarix (eski xabarlardan o'rganish)
Telegram akkaunt orqali **faqat o'qish** rejimida guruh tarixi olinadi (API ID/hash). Necha kunlik (30), rasmlarni ham
o'qish, bitta guruhdan ko'pi bilan (5000), tungi oyna (22:00–07:00).

## AI limitlari — admin chatiga xabar

Bot AI provayderlarining (Claude, OpenAI, Gemini) holatini kuzatadi va **admin chatiga** yozadi. Provayderlar qolgan
balansni API orqali bermaydi — holat ularning xato javoblaridan va so'rovlar jurnalidan (Panel → AI so'rovlar jurnali)
aniqlanadi.

| Xabar | Qachon |
|---|---|
| 🔴 **balans tugagan** | oxirgi 30 daqiqada kamida 3 ta so'rov «credit balance is too low» / «no credits» bilan qaytgan va bitta ham muvaffaqiyatli yo'q — qayerda to'ldirish yoziladi |
| 🟠 **limit tugagan (429)** | xuddi shunday, «exceeded your current quota» / 429 (Gemini bepul tarifi ertasi kuni tiklanadi) |
| 🟠 **model topilmadi** | sozlamadagi model provayderda yo'q — modelni almashtirish kerak |
| 🟢 **yana ishlayapti** | shu provayderdan yana muvaffaqiyatli javob kelganda |
| ⚠️ **Support boti hozir AI'siz ishlayapti** | asosiy va zaxira provayder ikkalasi ham ishlamayapti (bot faqat bilim bazasidan javob beradi) |
| 🟡 / 🟠 / 🔴 **AI kunlik limiti** | ichki limit («AI: kunlik so'rov limiti», support so'rovlari, oxirgi 24 soat) 50%, 80%, 95%, 100% ga yetganda — ishlatilgan / limit / qolgan |
| 📊 **AI hisobot** | har kuni 09:00 dan keyin bir marta: har provayder — so'rovlar (✅/❌), tokenlar, oy boshidan tokenlar, oxirgi muvaffaqiyatli javob, holati; ichki limit |

Har xabar holat o'zgarganda **bir marta** keladi (takrorlanmaydi). Vaqtinchalik xatolar (503 «high demand», vaqt tugadi)
xabar bermaydi. Admin chati — bot sozlamalaridagi «Admin chat ID». Serverda qo'lda ko'rish: `manage.py support_ai_status`
(`--send` — admin chatiga ham).

## Pro-target paketi (geoteg va moderatsiya)

Pro-target — tashqi jamoa: ular uchun PRBC vazifa **ochilmaydi**, bot hammasini **shu guruhda** Pro-target a'zolari @belgisi
bilan yozadi. Yoqish: Sozlamalar → Avtomatik amallar → «Pro-target» guruhi (O'chiq / Avtomatik),
standart — O'chiq; limit, ish vaqti va guruhlar — shu yerda.

**Geoteg (nuqta joylashuvini o'zgartirish).** Bot standart javob o'rniga 4 bandni so'raydi: xato skrinshoti, savdo nuqtasi
(TT) kodi, geolokatsiya (do'kon ichida turib), do'konning jonli dumaloq videosi. Har yangi xabardan keyin faqat
yetishmaganini aytadi («✅ Qabul qilindi. Yana kerak: …»). Savol egasining **30 daqiqa ichidagi** rasm / video / lokatsiya /
TT kodi shu savolga qo'shiladi (yangi savol ochilmaydi; boshqa agentning xabari — qo'shilmaydi). 4 band to'liq bo'lganda
guruhda bitta **📦 paket** (TT kodi, lokatsiya havolasi, skrinshot, video) Pro-target @belgisi bilan. **4 ish soatida** hal
bo'lmasa — guruhda bitta ⏰ eslatma.

**Moderatsiya («nuqta moderatsiyaga yuborildi»).** Bot odatdagidek javob beradi (odatda 5–10 daqiqa). Agent «hali
tasdiqlanmadi» / «hali ham yo'q» desa — guruhda 📦 paket (nuqta, qancha kutgani, skrinshot) Pro-target @belgisi bilan;
**1 ish soatida** hal bo'lmasa — bitta ⏰ eslatma.

Ertalabki nazorat hisobotida — kecha yuborilgan paketlar soni va muddatida hal bo'lmaganlari (havola bilan).

## Haftalik standart taklifi — admin chatiga

Har **dushanba 08:00 dan keyin** bot oxirgi **28 kunda** (4 hafta) **odamga uzatilgan va xodim mazmunli javob bergan**
savollarni (test guruhlarsiz; bot **hozir** o'zi standart yoki jonli karta bilan javob beradiganlari, «Готово», «ko'raman»,
aniqlashtiruvchi savol kabi javoblar kirmaydi) mavzu bo'yicha guruhlaydi va admin chatiga yozadi: «📝 Haftalik standart taklifi: N ta qoralama — tasdiqlang
(havola)».

| Holat | Nima qilinadi | Qayerda tasdiqlanadi |
|---|---|---|
| Mavzuga yaqin **tasdiqlangan standart** bor | standartga yangi savol ko'rinishlari taklif qilinadi — «tasdiq kutayotgan tahrir»; tasdiqlanmaguncha bot eski ko'rinishlar bilan ishlaydi | /support/review → Navbat (belgi «Tahrir tasdiq kutmoqda») |
| Standart yo'q | yangi **qoralama** (holat «Ko'rib chiqilmoqda», muallif «haftalik taklif», mas'ul, manba savollar) | /support/review → navbat |
| Shunday qoralama avvaldan bor | unga yangi ko'rinishlar qo'shiladi, takror qoralama ochilmaydi | — |

Yangi qoralama faqat **kamida 2 xil odam** so'ragan mavzudan ochiladi (bir odamning yoki bir suhbatning takrori 1 ta
sanaladi; mavjud standart yoki qoralamaga ibora taklifi esa bitta savoldan ham). Bitta odam so'ragan mavzular —
**«Yakka mavzular»** ro'yxati: xabarda va hisobot faylida (qoralama ochilmaydi, PM o'zi qaraydi). Izohsiz rasm (faqat skrinshot matni), salom va «@kimdir ko'rib bering» kirmaydi.
Savol ko'rinishi — agent xabarining o'zi emas, **umumlashtirilgan ibora** (kamida 3 mazmunli so'z): salom, @murojaat, UZ-kod, raqam, pozivnoy
(«Sr4», «K3»), hudud va xodim ismi olib tashlanadi; asl xabarning o'zi bo'lsa — qo'shilmaydi (baholash natijasi
«sizib» ketmasin). Claude ulangan bo'lsa — AI ko'rinishlarni umumlashtiradi va javobni o'zbekcha + ruscha yozadi; AI'siz —
xodim javobi o'z tilida, ikkinchi til tasdiqlashda to'ldiriladi (qoralama izohida «ikkinchi til tarjimasini to'ldiring»).

Xabarning oxirida — **xodimga ketgan L1** haftasi: soni va L1 ichidagi ulushi («77 / 129 (60%)»), o'tgan hafta bilan
ulush bo'yicha farqi (▲ / ▼ p.p. — savollar soni haftadan haftaga o'zgaradi), sabablar va takliflar.
Har bir shunday savol **hozirgi bot bilan qayta tekshiriladi** (AI'siz, hech narsa yuborilmaydi): «77 tadan hozir javob
beradi N (standart, karta, aniqlovchi savol, mas'ulga uzatish), qoldi M». Taklif shunga qarab: hozir javob oladiganiga —
«hozir standart bilan javob beradi» va h.k.; faqat **hozir ham javobsizlarga** — «yangi standart kerak», «tekshiruv kerak
(PRBC / 1C)», «aniqlovchi savol / ma'lumot so'rash» yoki shu hafta ochilgan qoralama / ibora. Har savolga vaqt chegarasi
bor (25 s, jami 15 daqiqa) — sekin 1C butun hisobotni to'xtatmaydi; o'lchanmaganlari «?». Har savol bo'yicha to'liq ro'yxat (havola, sabab, **hozir**, taklif) va yakka mavzular — serverda
`eval/l1_hafta_YYYYMMDD.md` (PM tasdiqlaydi).
Haftalik maqsad — xodimga ketgan L1 kamaysin.

Qo'lda (serverda): `manage.py support_weekly_drafts --dry` — nima taklif qilinishini ko'rish (bazaga yozmaydi);
`--send` — yozish va admin chatiga xabar; `--days 14` — boshqa davr; `--no-ai` — AI'siz. Taklif bo'lmasa xabar
kelmaydi.

## Noma'lum skrinshot yoki mazmunsiz xabar — aniqlovchi savol

Bot javob topmagan va xabarda muammo mazmuni yo'q bo'lsa — izohsiz yoki «ko'rib bering» izohli rasm (ekran tanilmagan),
«Sr-7 ko'rib bering?», «@kimdir» — savol darhol xodimga ketmaydi. Bot **bir marta** so'raydi:

> Aniqlashtiring, iltimos: nima bo'lyapti (qaysi bo'lim, qanday xato), ekran rasmi, nuqta (UZ-kod) yoki zakaz raqami.
> Tugmani bosing yoki qisqa yozing.
> [🚶 Vizit] [🛒 Zakaz] [🏷 Aksiya / skidka] [📍 Nuqta qo'shish] [✍️ Boshqa]

Faqat **yetishmagani** so'raladi: rasm yuborilgan bo'lsa — «ekran rasmi» so'ralmaydi; xabarda UZ-kod, zakaz raqami yoki
STIR bo'lsa — «nuqta / zakaz raqami» so'ralmaydi. Rasm tanilsa (ekran turi bazada bor) — avval o'sha standart javob,
aniqlovchi savol berilmaydi.

- Tugma bosilsa — mavzu savolga qo'shiladi («Vizitni boshlab bo'lmayapti») va savol odatdagi yo'ldan qayta ishlanadi:
  standart bo'lsa — javob, bo'lmasa — xodimga. Tugmani faqat savol egasi (yoki xodim) bosa oladi.
- «✍️ Boshqa» — bot qisqa yozishni so'raydi; agent yozsa (reply yoki ketma-ket xabar) — odatdagi yo'l.
- **10 daqiqada** javob bo'lmasa — savol odatdagidek xodimga uzatiladi.
- Matnli, mazmunli savolga (masalan, «Klient qo'shishda STIR xato chiqyapti») aniqlovchi savol berilmaydi.
- O'chirish: Sozlamalar → «Kerakli ma'lumot yo'q bo'lsa avval so'rash».

## Bosh sahifa — butun tizim tahlili

Panelning bosh sahifasi (`/`) — butun tizim bir joyda: bot qancha savolni o'zi hal qildi, xodim vaqtini qancha tejadi,
qayerda kamchilik bor va qaysi tomonga ketyapti. Raqamlar holat paneli, Tahlil va PRBC nazorati bilan bir xil ta'rifda
(test guruh va tarix importi chiqarilgan). Har daqiqada yangilanadi (sahifa kutmaydi: oxirgi hisob darhol ko'rsatiladi, yangisi
fonda tayyorlanadi — davr qatorida «HH:MM holatiga · yangilanmoqda», «holatlar» yonida o'z vaqti; kesh 24 soat, «bugun» va «7 kun» ish vaqtida
har 5 daqiqada fonda isitiladi); telefonda (375 px) bitta ustun, grafiklar to'liq kenglikda.

**Davr.** Yuqori o'ngda: Bugun (standart) · Kecha · 7 kun · 30 kun · Bu oy · O'tgan oy · Ixtiyoriy (dan — gacha). Tanlov
manzilda saqlanadi (`/?from=YYYY-MM-DD&to=YYYY-MM-DD`) — sahifa yangilanganda ham, havolani yuborsangiz ham o'sha davr
ochiladi; oxirgi tanlov brauzerda eslab qolinadi. Har raqam yonida **oldingi teng davr** bilan farq: ▲/▼, son va %.
Yashil — yaxshi tomonga, qizil — yomon tomonga, kulrang — betaraf (masalan, savollar soni). 1 kun tanlansa — grafiklar
soatlik, aks holda kunlik.

| Bo'lim | Nima ko'rsatadi |
|---|---|
| **Biznesga foyda** (4 katta karta) | Bot o'zi hal qildi (soni, ulushi, baholash: hammasi / mustaqil) · Tejalgan xodim vaqti (soat; sozlamada «1 soat ish narxi» bo'lsa — so'mda ham) · Tezlik (bot va xodim mediani, «N marta tezroq») · Ochiq savollar va muddati o'tgan PRBC vazifalari (eng eskisi) |
| **Grafiklar** | Savollar (bot hal qildi / xodim / ochiq) · Bot ulushi va L1 avtomatik % (punktir — maqsad 80%) · AI so'rovlari (muvaffaqiyatli / xato; jami token va $) · PRBC vazifalari (ochildi / bajarildi / muddati o'tdi) va xato javoblar. Nuqta ustiga borsangiz — aniq son |
| **«+» va «−»** | oldingi davrga nisbatan eng katta o'zgarishlar (masalan «Bot ulushi 44% → 41% (−3 p.p.)», «AI so'rovlari xatosi 79% → 94%»); qator bosilsa — tegishli ro'yxat |
| **Kamchiliklar va rivojlantirish** | xodimga ketgan L1 sabablari (soni va ulushi); bot javob bera olmagan eng ko'p 5 mavzu («standart qo'shish» — bilim bazasida qidiruv); oxirgi 4 hafta bot ulushi va maqsadgacha qolgani; haftalik takliflar havolasi |
| **Butun tizim** | Support savollari · PRBC (bajarildi, ochildi, kech) · Jonli tekshiruvlar (PRBC / 1C) · Inventarizatsiya o'zgarishlari · QR Drive (alohida servis — o'z sahifasida) · AI sarfi ($, xato %, 1 hal qilingan savol narxi) |
| Pastda | Xodimlar yuklamasi, PRBC ijrochilari, xodimga ketgan L1 savollar, «Tasdiq bilan» so'rovlari, AI holati, ulanishlar |

### Ko'rsatkichlar ma'nosi (formulalar)

Har kartadagi **«?»** belgisi shu formulani ko'rsatadi.

| Ko'rsatkich | Formula |
|---|---|
| Bot o'zi hal qildi | bot javob bergan (andoza / bilim bazasi / qoida / AI / rasm / PRBC tekshiruvi) va xodimga uzatilmagan savollar ÷ jami jonli savollar (takror va «savol emas» chiqarilgan) |
| Mustaqil | oxirgi `support_eval`: bot javobi standart bilan mos kelgan savollar ulushi (xodim javobidan o'rganilmagan) |
| Tejalgan xodim vaqti | bot hal qilgan savollar × xodimning median javob vaqti (savol → birinchi xodim javobi, ish vaqti bo'yicha); davrda xodim javoblari 5 tadan kam bo'lsa — oxirgi 30 kun mediani. So'm = soat × «1 soat ish narxi» |
| Tezlik | bot mediani — Telegram'da yuborilgandan javob ketguncha (soniya); xodim mediani — daqiqa; «N marta tezroq» = xodim ÷ bot |
| Ochiq savollar | xodimga uzatilgan va «hal bo'ldi» deb belgilanmagan (oxirgi 30 kun); PRBC — muddati o'tgan ochiq vazifalar |
| L1 avtomatik | L1 savollardan bot o'zi hal qilganlari ulushi (L1 / L2 — pastdagi bo'lim) |
| Xato javoblar | bot javobiga 👎 / ⚠️ bosilgan yoki «hal bo'lmadi» deb javob berilgan savollar; bot javobi yo'q savoldagi ⚠️ («qabul qilindi» ostida) — kirmaydi, «uzatish / eslatma noto'g'ri» (AN55) |
| AI sarfi | provayder narxi (Sozlamalar → AI → limitlar: $ / 1M token) × davrdagi muvaffaqiyatli so'rovlar tokeni; 1 savol narxi = sarf ÷ bot hal qilgan savollar. Narx kiritilmagan provayder (bepul Gemini) — $0 |
| Jonli tekshiruvlar | PRBC (mijoz holati) va 1C (zakaz holati, qoldiq) tekshiruvi bilan yopilgan savollar |
| Inventarizatsiya | inventar jurnalidagi o'zgarishlar (qo'shish, tahrir, o'chirish, import, holat; kirishlarsiz) |

API: `GET /api/home/?from=YYYY-MM-DD&to=YYYY-MM-DD` (standart — bugun), natija 60 soniya keshlanadi; 30 kunlik davr
prod'da ~1 soniyada hisoblanadi. Bir bo'lim ma'lumoti olinmasa — o'rnida «Ma'lumot yo'q», qolganlari ko'rinadi.

## L1 va L2 — savol darajasi

Har savolga daraja beriladi (toifa, tanilgan yozuv va xodim javobi bo'yicha):

| Daraja | Nima | Belgisi |
|---|---|---|
| **L1** | ma'lumot yoki tekshiruv bilan yopiladi: tushuntirish, ko'rsatma, holatni aytish | qolgan hamma savollar |
| **L2** | xodim amali kerak: tizimda yoqish, qo'shish, o'zgartirish, bog'lash, tasdiqlash | xodim javobi amalni aytadi («qo'shdim», «отвязала», «готово»); savol amal so'raydi («skidka yoqib bering», «отвяжите номер»); tanilgan yozuvda «Vazifa yaratiladi» belgisi |

**Maqsad: L1 ning ≥90% i xodimsiz** (bot o'zi javob bergan va odamga uzatilmagan). /support bosh sahifasida, holat
panelidan pastda — «L1 (7 kun): bot o'zi X% (a/b) · maqsad 90% · xodimga ketgan L1: N — sabablar»; bosilsa ro'yxat
(har biri savolga havola). Ertalabki nazorat hisobotida ham (kecha bo'yicha).

**Savol emas — hisobga kirmaydi:** minnatdorchilik («Ishladi katta raxmat», «спасибо», «ok»), klaviatura qoldig'i («Tu SwiftKey»,
«Gboard» — AN43), xodimga @ bilan shaxsiy gap
(«@Said в какое время тебе удобно?») va xodim so'roviga javob (reply qilingan rasm + 1–3 so'z, masalan «Фасад магазина»).
Xabarda haqiqiy so'rov bo'lsa (muammo so'zi — «chiqmayapti», «не работает»; amal so'rovi; nuqta yoki agent kodi —
«Sr 1», «UZ-…»; «дайте доступ», «безнал очинг», «parolni yangilang», «проверьте») — u savol bo'lib qoladi, rahmat
yoki @belgi bilan boshlansa ham. «Следующим заказом проверим» (birinchi shaxs) — so'rov emas. Savol egasining «rahmat»i: ot yoki o'tgan
zamon bilan («parol keldi», «доступ открыли», «очилди», «решилось») — «hal bo'ldi»; har qanday buyruq fe'li bilan («текшириб беринг», «дайте», «добавьте», «yuboring», «tasdiqlang») yoki «qachon / когда / qanday / как» savoli — so'rov («sog' bo'ling», «ming rahmat», «извините» — minnatdorchilik). Salomdan keyin matn bo'lsa — matn bo'yicha. Chiqarilganlar soni L1 qatorida
alohida: «savol emas: N».

Xodimga ketgan L1 sababi:

| Sabab | Ma'nosi | Nima qilish kerak |
|---|---|---|
| **standart yo'q** | bilim bazasida mos tasdiqlangan javob yo'q (yoki ishonch past) | standart yozish / iborani qo'shish (haftalik taklif yordam beradi) |
| **tekshiruv yo'q** | aniq mijoz / zakaz (UZ-kod, STIR, zakaz raqami) holati so'ralgan, jonli tekshiruv natijasi yo'q | PRBC / 1C tekshiruvini ulash |
| **kontekst** | xabar mazmunsiz (izohsiz rasm, «@kimdir ko'rib bering») yoki bot so'ragan ma'lumot kelmadi | aniqlovchi savol (bot so'raydi) |
| **AI yo'q** | standart topilmadi va AI ishlamadi | AI sozlamalari / limit |

## Ertalabki nazorat hisoboti — admin chatiga

Har kuni **09:00 dan keyin**, 📊 AI hisobotidan keyin (u kechiksa — 10:00 da baribir) admin chatiga bir marta
🧭 **Nazorat hisoboti** keladi — egasi xodimlar ishini ko'rishi uchun qisqa, raqamli, havolali. Test guruhlar
(Sozlamalar → Guruhlar → «Test guruh»), guruh tarixidan o'rganilgan, takror va «savol emas» xabarlar hisobga kirmaydi
(/support holat paneli bilan bir xil doira).

| Bo'lim | Nima ko'rsatadi |
|---|---|
| **Savollar** | kecha (Toshkent kuni) kelgan savollar soni |
| **Bot hal qildi** | ikki raqam: **hammasi** — bot javob bergan va odamga uzatilmagan savollar ulushi (AN61, 15.12: guruhga **yuborilmagan qoralama** va **«xato» belgilangan** bot javobi kirmaydi — bosh sahifa kartasida va ertalabki hisobotda «ulushga kirmagan: yuborilmagan N, «xato» M» qatori); **mustaqil holatlar** — bitta agentning bitta muammosi: davom xabari (reply, suhbat oynasi) ildiz savoli bilan bitta; **bir odam, bir guruh, 30 daqiqa ichida, bir toifa oilasidagi** savollar (klient / vizit / marshrut — bitta oila; boshqalari — o'z toifasi; boshqa UZ-kod / zakaz / STIR bo'lmasa), **bir mijoz kodi + bir toifa** yoki **bir xil standart javob** 24 soat ichida takrorlansa — bitta holat (skrinshotdagi nuqta nomi boshqa va shikoyat so'zi yo'q bo'lsa — alohida); shu odamning 30 daqiqadagi keyingi savoli odamga ketsa — oldingi javob ham «bot hal qildi» emas; boshqa odamning savoli bitta holatga tushmaydi; «savol emas» (rahmat, xodimga gap) sanalmaydi. Holat bot hal qilgan — bot javob bergan, hech bir xabari odamga uzatilmagan, **PRBC vazifasi ochilmagan**, 👎 / «noto'g'ri» belgisi yo'q va **xodim holatga mazmunli javob yozmagan**. Bu son ertalabki hisobotda, /support holat panelida («Holatlar: bot K / N») va bosh sahifada («holatlar: bot K / N») **bir xil**; panel va bosh sahifada son fonda hisoblanadi (sahifa kutmaydi, ~2 daqiqada yangilanadi; birinchi ochilishda ko'rinmasligi mumkin) |
| **Odamga uzatildi** | soni va mas'ul bo'yicha: PRBC vazifa ijrochisi → qabul qilgan xodim → toifa mas'uli → yozuv mas'uli. Toifa mas'uli savol kelgan guruh profili bo'yicha: operatorlar guruhida — «Operatorlar mas'ullari», agentlar guruhida — umumiy. Bir odam bitta nom bilan chiqadi — xodim kartasidagi nom («Saidabror», «Xusniddin»): PRBC'dagi to'liq F.I.Sh. («Said Abror», «G'ANIYEV XUSNIDDIN …») shu nom boshqa vazifalarda qaysi xodimga tegishli ekanidan yoki vazifa ijrochisining Telegram'idan xodimga moslanadi, umumiy akkaunt («STAR GROUP | IT SUPPORT») — uning operatori nomi bilan; xodim kartasi topilmasa — PRBC'dagi nom |
| **L1** | L1 savollarning bot o'zi yopgan ulushi (maqsad 90%), xodimga ketgan L1 soni sabab bo'yicha va 5 tasi havola bilan (pastdagi «L1 va L2» bo'limi) |
| **24 soatdan ortiq ochiq** | odamga uzatilgan yoki «hal bo'lmadi / jarayonda», hali hal bo'lmagan savollar (oxirgi 14 kun): necha soat, guruh, mas'ul, mavzu; soat — Telegram'dagi xabarga havola. 10 tadan ko'p bo'lsa — qolgani soni |
| **PRBC vazifalari** | bot ochgan vazifalar: jami ochiq va muddati o'tgan, ijrochi bo'yicha (Saidabror, Xusniddin, Jahongir…) |

Qo'lda (serverda): `manage.py support_control_report` — kecha; `--date 2026-11-28` — boshqa kun; `--send` — admin
chatiga ham. Hisobot faqat o'qiydi, hech narsani o'zgartirmaydi. Kelmasa — bot ishlayotganini va «Admin chat ID»
to'ldirilganini tekshiring.

**Hisobot yasalmasa yoki yuborilmasa** (xato, baza band, Telegram javob bermadi) — kun «yuborildi» deb belgilanmaydi,
bot 5 daqiqadan keyin qayta urinadi; 3 urinishdan keyin ham bo'lmasa admin chatiga qisqa xabar keladi:
«⚠️ Nazorat hisoboti bugun yuborilmadi (3 urinish): xato nomi» — shunda serverda qo'lda yuboring:
`manage.py support_control_report --send` (xato qolsa — dasturchiga).

## AI so'rovi qanday tuziladi (tokenlarni tejash)

Bot AI'ga faqat bilim bazasi, shablon va o'xshash savol qidiruvi javob topa olmaganda murojaat qiladi. So'rov ikki
qismdan iborat:

| Qism | Ichida | Keshlanadimi |
|---|---|---|
| **O'zgarmas** (tizim ko'rsatmasi) | bot qoidalari, **bot bilim paketi** (`backend/support/data/bot_skill.md`: kim nima qiladi, tez javoblar, javob uslubi), mas'ullar ro'yxati | Ha — har savolda bir xil, Claude (prompt caching) va Gemini uni qayta o'qimaydi, arzonroq |
| **O'zgaruvchan** (savol) | shu savolga eng yaqin yozuvlar, toifa mas'uli, savol beruvchi, xodimlarning o'xshash javoblari, suhbat, savol, ekran matni | Yo'q |

Bilim paketini o'zgartirish — `bot_skill.md` faylini tahrirlab deploy qilish (tashqi jamoa a'zolarining shaxsiy ismi
yozilmaydi). Panel → AI so'rovlar jurnalida har so'rovning kirish tokenlari ichidan **keshdan o'qilgani** ham yoziladi —
tejash shundan ko'rinadi.

## Dam olish kunlari

Ish kunlari va soatlari — Sozlamalar → Ish vaqti (standart: dushanba–juma, 9:00–19:00). Ish kuni bo'lmagan kunda:

- bot o'zi javob bera olsa — odatdagidek javob beradi;
- javob topilmasa — savol egasiga: «Savolingiz qabul qilindi 🙌 Bugun mutaxassislar uchun dam olish kuni. Yechimni
  bazadan o'zim qidirdim, aniq javob topilmadi — dushanba kuni ertalab @mas'ul ga qayta eslataman, savol yo'qolmaydi.»;
- mutaxassislarga dam kuni eslatma yuborilmaydi; keyingi ish kuni 9:05 dan guruhda savolga reply bilan eslatiladi
  («🗓 … dam olish kunida tushgan va javob kutyapti»), keyin odatdagi eslatmalar.

