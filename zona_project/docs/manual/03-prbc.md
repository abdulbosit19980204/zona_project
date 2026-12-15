# PRBC va vazifalar

> PRBC (prbc.uz) bilan integratsiya: savollardan vazifa ochish, ijrochi va loyiha qanday tanlanadi, muddat (SLA),
> holat sinxroni, vazifalar nazorati, 1C xodimlari sinxroni, mijoz holatini tekshirish va barcha sozlamalar.

Menyu: **Support bot → PRBC vazifalar** (Vazifalar nazorati, Vazifalar, 1C xodimlari, Jurnal) va
**Sozlamalar → PRBC ulanishi** (`/settings?s=prbc`; vazifa muddati — Sozlamalar → **Ish vaqti**, avtomatik amallar —
Sozlamalar → **Avtomatik amallar**). «PRBC sozlamalari» deyilgan joylar — shu bo'limlar.

Vazifa holati panelda interfeys tilida ko'rsatiladi: **Yangi**, **Jarayonda**, **Bajarildi**, **Bekor qilingan** (PRBC'dagi
asl nom — masalan «In Progress» — belgi ustida sichqoncha turganda ko'rinadi).

## Qanday ishlaydi

- Ulanish — administratorning **o'z PRBC akkaunti** (telefon + parol, shifrlangan). Tizim PRBC'da shu odam nomidan
  ishlaydi va uning huquqlari bilan cheklanadi.
- Hamma ish alohida jarayonda — **foydali-prbc** worker'ida (bot PRBC'ni kutmaydi):
  - savol navbati → PRBC vazifasi (har ~10 soniyada);
  - savol holati → vazifa holati, muddat nazorati (har 30 soniyada);
  - vazifalar holatini o'qish va hisobot (har 2 daqiqada; PRBC'da webhook yo'q);
  - 1C xodimlari sinxroni (sozlamadagi har N daqiqada).

## Qaysi savolga vazifa ochiladi

1. Bot javob bera olmagan (odamga uzatilgan) **har savolga** — "Odamga uzatilgan har savolga vazifa" yoqiq bo'lsa.
2. Bilim bazasida **"Vazifa yaratiladi"** belgilangan mavzu — bot javob bergan bo'lsa ham.
3. **Ochilmaydi:**
   - guruhda **PRBC vazifa** o'chiq bo'lsa — VAZIFALAR (test guruhi);
   - **eski** (yangi guruhga yo'naltirilgan) yoki nofaol guruhda;
   - salomlashuv, suhbat, aniqlashtirish yoki takror xabar bo'lsa.
4. **Bitta holat — bitta vazifa.** Holat = bitta agent + bitta obyekt (nuqta/klient kodi UZ-…, zakaz raqami, STIR,
   JShShIR) + bitta muammo. Shu odam 24 soat ichida **shu obyekt** haqida yana yozsa — yangi vazifa ochilmaydi, xabar
   mavjud vazifaga izoh bo'ladi; **boshqa obyekt** (masalan, 3 xil klientga aksiya) — har biri alohida vazifa.
   Mazmunsiz davom xabari («Тут тоже самое», «nma boldi») — oxirgi ochiq vazifaga izoh. Obyekt yozilmagan bo'lsa —
   shu standart holat yoki o'xshash matn bo'yicha (avvalgidek). Bitta xabarda bir nechta klient — hozircha bitta vazifa.
5. **Mas'ul topilmasa vazifa ochilmaydi** (ijrochisiz vazifa yo'q) — savol guruhda odam navbatida qoladi. Mas'ul topilgan,
   lekin uning Telegram'i yo'q (masalan, «Supervayzerlar» jamoasi) va standart ijrochi kiritilmagan bo'lsa ham — **API
   rejimida ham** vazifa ochilmaydi (PRBC «Standart ijrochilar» zaxirasiga tushib qolmaydi).
6. **Sarlavha** — savolning birinchi mazmunli matni: «Добрый день», «Кушиб беринг» bo'lsa savol egasining keyingi
   mazmunli xabari yoki skrinshotdagi asosiy xato; bo'lmasa tanilgan holat nomi.

> Qoida: **ROP guruhlaridan vazifa ochiladi, VAZIFALAR'dan — yo'q.** Yangi guruh qo'shilsa, standart holatda vazifa
> yoqiq bo'ladi — test guruhini o'chirib qo'ying (PRBC sozlamalari → Guruh → loyiha jadvali).

## Vazifa qanday ko'rinadi

- **Sarlavha:** savolning o'zi (salomlashuvsiz — «Assalamu alekum hammaga», «Ассаламу алэйкум», «Всем добрый день», «Salom aka» kabi barcha
  variantlar — va @username'siz, yolg'iz «@» ham qolmaydi) yoki tanilgan holat nomi; qavsda — hudud kodi («Urganch K3», «Samarqand SR4»,
  sarlavhada bo'lmasa), nuqta kodi (UZ-…), zakaz raqami, kimdan. Qisqa «urganch k3 korib bering» kabi matn sarlavha bo'lmasa ham hudud
  qavsda qoladi. Matnsiz rasmli savolda — vazifa nomi («Нет скидки»), bo'lmasa ekran turi yoki toifa nomi («Kirish / akkaunt»),
  bo'lmasa skrinshotdagi ekran nomi («Nuqta ma'lumoti ekrani», «Savat (zakaz) ekrani», «Aksiya tanlash ekrani») va qavsda nuqta kodi —
  «Skrinshot: <guruh>» faqat hech narsa topilmasa (AN79, 15.12).
- **Tavsif:** savol matni, kimdan va qaysi guruhdan, agent ma'lumotlari (kod, loyiha, hudud, supervayzer), guruhdagi
  xabar havolasi, bot javobi, savol egasining qo'shimchalari, **qaysi sababga ko'ra shu ijrochi tanlangani** va muddat.
- **Fayllar:** savoldagi rasm va fayllar vazifaga biriktiriladi; keyin yuborilganlari ham qo'shib boriladi.
- **Odamlar:** ijrochi (mas'ul) + kuzatuvchi — **faqat ulangan akkaunt egasi** (administrator). Sozlamada boshqa
  kuzatuvchi qo'shish mumkin; toifaning zaxira mas'uli kuzatuvchi bo'lishi alohida kalit bilan yoqiladi (standart o'chiq).
- **Takror vazifa bo'lmaydi.** PRBC vazifani yaratib, javobi bizga yetmasa (tarmoq uzildi, kutish vaqti tugadi) — bot
  keyingi urinishdan oldin PRBC'da shu sarlavhali, so'nggi 3 soatda yaratilgan va tavsifida shu savol havolasi bor
  vazifani qidiradi; topilsa — o'sha vazifa olinadi, yangisi ochilmaydi (avval 28.11 da TASK-3281 va TASK-3284 — bitta
  savolga ikkita). «Vazifasiz savollar»ni vazifaga qo'shishda (backfill) ham shu odamning shu holati bo'yicha vazifa
  bo'lsa — savol takror sifatida unga bog'lanadi.

## Ijrochi: vazifa kimga tegishli

Tartib (birinchi topilgani):

1. **Support qarori** — savol kelganda support boti tanlagan mas'ul (toifa mas'uli, mavzu mas'uli yoki agent
   @belgilagan xodim). Bu ijrochining asosiy manbasi: PRBC'da shu odam turadi.
2. Savolga **o'zi javob yozgan xodim** (pastdagi «javob nima» qoidasi bo'yicha).
3. Xodim **uzatgan ichki xodim** — masalan, IT SUPPORT «@StargroupSaid караб бер» deb yozgan bo'lsa, Saidabror.
4. **Mavzu mas'uli** (bilim bazasidagi yozuv mas'uli).
5. **Toifa mas'uli** — Support sozlamasidagi "toifa bo'yicha mas'ul": aksiya, to'lov, qoldiq → **Saidabror**;
   login → **Xusniddin**.
6. **Guruh ijrochisi** — PRBC sozlamalari → Guruh → loyiha jadvalida qo'lda tanlangan.
7. **Standart ijrochi** (sozlamada; hozir Xusniddin).

Vazifa tavsifida «👤 Ijrochi tanlandi: …» qatori qaysi qoida ishlaganini ko'rsatadi («support qarori: @…»,
«savolga javob yozgan: …», «xodim yo'naltirdi (…): …»).

**Xodim javobi nima hisoblanadi.** Ijrochi faqat **o'zi bajarayotgan** xodim bo'ladi: javob, «ko'ryapman», «готово»,
«tekshiring», agentdan ma'lumot so'rash, rasm. Quyidagilar javob **emas** — bu uzatish:
- boshqa xodimni @belgilash («@Guzel_Taipova», «@StargroupSaid караб бер», «@X можете помочь»);
- faqat ism bilan («Eldar», «шухрат», «eldar поможите»);
- rad etish yoki yo'naltirish («manga emas bu», «guruhga yozing», «не ко мне», «к саиду», «operatoringizga ayting»).

Savol egasini (agentni) matn bilan belgilash («@agent region kodingizni yozing») — oddiy javob. Faqat @belgidan
iborat xabar (kim belgilangan bo'lsa ham) — javob emas. Bir nechta uzatish bo'lsa — **oxirgisi** hisoblanadi.

**Tashqi jamoaga uzatilgan savol — vazifa ochilmaydi.** Xodim savolni Pro-target'ga uzatgan bo'lsa («@Guzel_Taipova»,
«Eldar») va ichki xodim o'zi javob yozmagan bo'lsa, navbatdagi vazifa PRBC'ga yuborilmaydi (holati «o'tkazib
yuborildi», sababi yoziladi). Keyin Pro-target savolni ichki xodimga qaytarsa («@StargroupSaid») — vazifa o'sha xodimga.

«Guruhda eng ko'p javob beradigan xodim» yo'li **yo'q** (2026-11-28): u toifa egasi qoidasini chetlab o'tib, savolni
mavzuga aloqasiz xodimga tushirardi. Ijrochi faqat yuqoridagi qoidalar bo'yicha.

Muammo bo'lsa: vazifa noto'g'ri odamga tushgan bo'lsa, tavsifdagi «Ijrochi tanlandi» qatoriga qarang. «support
qarori» bo'lsa — Support sozlamalaridagi toifa mas'ulini yoki bilim bazasidagi yozuv mas'ulini tuzating.
«savolga javob yozgan» bo'lsa — o'sha xodim javobi uzatish edimi, tekshiring; uzatish bo'lsa, matnni
dasturchiga yuboring (qoidaga qo'shiladi).

- Umumiy **IT SUPPORT** akkaunti (@IT_StarGroup) o'zi ijrochi bo'lmaydi: «Asosiy operator» belgilangan bo'lsa
  (hozir — Xusniddin), undan yozilgan javob uchun ijrochi — operator.
- **Tashqi jamoa (Pro-target — Guzel, Eldar; daraja EXT) ga PRBC vazifa ochilmaydi.** Savolning asosiy mas'uli
  (toifa mas'uli yoki bilim bazasidagi mas'ul) tashqi jamoa bo'lsa, vazifa umuman ochilmaydi — boshqa xodimga ham
  «tushirilmaydi». Agent so'rovni tashqi jamoa xodimiga @ bilan yozsa («… korib bering @anarbekoov») — ham vazifa yo'q (AN36).
  Bot javobidan keyin agent davom yozib, savol odamga o'tsa — vazifa **asl savolning** yozuvi / toifa egasi bo'yicha (davom matnidan
  taxmin qilingan «birinchi liniya» emas; jonli kartada 1C tomoni kamchiligi bo'lsa — 1C tomoni egasi, Saidabror). Bitta agentning
  keyingi xabari ochiq vazifaga takror bo'lib faqat **o'sha toifa oilasidan** qo'shiladi (yetkazish marshruti moderatsiya vazifasiga
  qo'shilmaydi; yetkazish marshruti va zakaz oynasi — bitta oila: o'sha zakazning keyingi skrini yangi vazifa emas, AN46). Skrindagi
  «Способ оплаты» «To'lov» toifasini bermaydi — to'lov toifasi faqat savol matnidan. Tashqi jamoa a'zosi javob yozgan bo'lsa ham ijrochi, kuzatuvchi yoki zaxira sifatida PRBC'ga
  qo'shilmaydi; savol guruhda ular tomonidan hal qilinadi. **Istisno:** toifa egasi Pro-target bo'lsa-yu, tanilgan
  yozuvning mas'uli yoki bot javobida nomi aytilgan xodim ichki xodim bo'lsa — vazifa o'sha xodimga ochiladi
  (masalan, «client» toifasidagi PRBC «Данные контрагента не получены» — Xusniddin).
- Standart ijrochiga tushgan vazifaga boshqa xodim o'zi javob yozsa (yoki uni ichki xodimga uzatsa), vazifa
  avtomatik o'sha xodimga o'tadi (PRBC'da «Ijrochi almashtirildi — …» izohi). Faqat @belgilash yoki «manga emas» —
  ijrochini almashtirmaydi. Qo'lda o'zgartirilgan ijrochiga tegilmaydi.
- Telegram → PRBC moslash: xodim PRBC'dagi shaxsga bog'langan bo'lsa (1C xodimlari), sozlamadagi qo'lda moslash
  yoki zona xodimi ismi PRBC'da yagona bo'lsa. **Jamoa kontakti** (masalan «Dasturchilar jamoasi» — @Alisher_1c_prog) ham
  kontakt ismi (ism + familiya) PRBC'da yagona bo'lsa topiladi (AN52); tashqi jamoa (Pro-target) kontaktlari — yo'q. Ikki odam
  mos kelsa — taxmin qilinmaydi, vazifa mavzu mas'uliga tushadi va ertalabki hisobotda «PRBC'da bog'lanmagan ijrochi» qatorida
  ko'rinadi — PRBC sozlamasida qo'lda moslang.
- Savol o'z vazifasiga takror bo'lib yozilmaydi (qayta ochilgan savol o'z vazifasini topardi — ST228 / 29769, AN52).

## Loyiha: har guruh o'z loyihasiga

PRBC sozlamalari → **Guruh → loyiha** jadvali. Hozirgi bog'lanish:

| Guruh | PRBC loyiha |
|---|---|
| HEINZ ROP / LOREAL ROP / J&J-JOHNSON ROP / BIC-SILVER-СХЗ ROP / MDLZ ROP | o'z nomidagi ROP loyihasi |
| COSMOPROF-EVELIN ROP | COSMOPROF ROP |
| HEINZ, LOREAL, MDLZ, EVELIN REGION | o'z REGION loyihasi |
| Heinz .Vitana Pro target филиалы | HEINZ REGION |
| BIC, Silver, СХЗ - Protarget | BIC-SILVER-СХЗ ROP |
| Bic Sxz Silver Добавление Точек, Мерчендайзери, MR MDLZ TASHKENT, 1C ДОБАВЛЕНИЯ Т.Т | o'z loyihalari |
| Запуск новой базы MDLZ va bog'lanmaganlar | standart: **STAR GROUP \| IT Поддержка** |

PRBC guruh loyihasiga ruxsat bermasa — vazifa standart loyihada ochiladi.

> **Vazifa ochilmaydigan guruhlar (hozir):** VAZIFALAR (test guruhi, kalit o'chiq) va eski — yangi guruhga
> yo'naltirilgan guruhlar: BIC, Silver, СХЗ - Protarget; Bic Sxz Silver Добавление Точек; HEINZ REGION;
> Heinz .Vitana Pro target филиалы; LOREAL REGION. Jadvalda ular "eski guruh → …" deb belgilangan.

## Muddat (SLA)

- Har vazifaga: **boshlanish**, **muddat**, **taxminiy vaqt** va **ustuvorlik** (standart "High") qo'yiladi.
- Me'yor — **10 daqiqa**, faqat ish vaqtida (**Du–Sha 09:00–18:00**, Toshkent). Ish vaqtidan keyin kelgan savolning
  muddati — keyingi ish kuni 09:10. Kun oxirida boshlangani ertasiga davom etadi.
- Muddat o'tsa — PRBC'da bitta izoh ("⏰ Muddat o'tdi…") va ustuvorlik **shoshilinch** bo'ladi.
- **Test guruh** (Support → Guruhlar, «Test guruh»; masalan VAZIFALAR) savollaridan vazifa **«[TEST] …»** sarlavhasi bilan, muddatsiz ochiladi: «muddat o'tdi» eslatmasi va eskalatsiya yo'q, nazorat paneli raqamlariga va «vazifasiz savollar» ga kirmaydi.

## Holat sinxroni

| Guruhdagi voqea | PRBC vazifasi |
|---|---|
| Ichki xodim savolga mazmunli javob yozdi / reaksiya bilan qabul qildi / "jarayonda" bosdi (bot javobi, ichki xodimni @ bilan ko'rsatgan uzatish va tashqi jamoa (Pro-target) xabari / reaksiyasi — hisoblanmaydi) | **In Progress** (+ izoh) |
| Savol **hal bo'ldi** (savol egasi, xodim yoki panel) | **Done** (+ izoh "savol hal bo'ldi — kim, qachon") |
| Vazifa yopilgandan keyin savol egasi "hal bo'lmadi" dedi | qayta **In Progress**, yangi muddat |
| PRBC'da xodim **Done** qildi va guruhda mazmunli javob yozgan yoki PRBC'da izoh qoldirgan | savol "hal bo'ldi", guruhga hisobot (kim, qancha vaqtda, izohlar) va "hal bo'ldimi?" tugmalari yopiladi |
| PRBC'da **Done**, lekin ijrochi faqat «?», @belgi, «+» yozgan yoki umuman yozmagan | savol egasidan **«✅ TASK-… bajarildi deb belgilandi. … hal bo'ldimi?»** (tugmalar bilan) |
| Paneldan admin vazifani «bajarildi» qildi | savol "hal bo'ldi" (admin qarori — so'ralmaydi) |
| Ichki xodimning oxirgi javobi faqat tashqi jamoa a'zosini ko'rsatdi (`@Guzel_Taipova`) va 15 daqiqada ichki javob yo'q — AN62 (d) | **Done** (+ izoh «↪ Yo'naltirildi: Pro-target»); savol **ochiq**, «hal bo'ldi» emas, guruhga «bajarildi» yozilmaydi; Done'dan keyin yo'naltirilsa — «hal bo'ldimi?» kutish ham savolni yopmaydi |

PRBC "Done"ni rad etsa (masalan, Definition of Done bajarilmagan) — sababi Vazifalar nazoratida ⚠ bilan ko'rinadi.

### «Done» ≠ hal bo'ldi (2026-11-30)
Ijrochi vazifani PRBC'da yopgani hali muammo hal bo'lganini anglatmaydi (28633: guruhga faqat «?» yozib Done qilingan,
haqiqiy tuzatish keyin bo'lgan). Shuning uchun:
- **Dalil bor** — savol darhol "hal bo'ldi": xodimning Done'gacha guruhdagi **mazmunli javobi** (savol emas, kamida bir-ikki
  so'z; «Uni iloji yo'q», «manga emas», «нельзя» kabi rad / yo'naltirish — dalil emas; **yopiq savolga** — «…bormi?», «…mi?»,
  «есть ли / можно ли / будет ли» — bir so'zli «Bor», «Yo'q», «Ha», «Да», «Нет» ham mazmunli; «ok», «+», «👍» — yo'q) yoki PRBC'dagi **inson izohi**
  (bizning avtomatik izohlarimiz — ⏳ 📎 ⏰ 🔄 🤖 👤 🔁 — hisoblanmaydi); paneldan admin «bajarildi» qilsa — ham.
- **Dalil yo'q** — bot savol egasidan guruhda «hal bo'ldimi?» deb so'raydi (ish vaqtida, 09:00–20:00, dam kuni emas;
  xodimga «bajarildimi?» eslatmasi yuborilmaydi). Javob: **✅ Ha / «rahmat»** — hal bo'ldi (takror savollar ham);
  **❌ Yo'q / «ishlamadi»** — vazifa qayta ochiladi.
- **Javob bo'lmasa** — **4 soatdan** keyin "hal bo'ldi" (*«savol egasi 4 soatda javob bermadi»*), so'rov xabari «⌛ Javob
  bo'lmadi — vazifa bajarilgan deb yopildi» ga aylanadi. So'rashning imkoni 24 soatda chiqmasa (guruh jonli emas va h.k.) —
  ham yopiladi.
- Xodimning o'z savoli, **test guruh** savollari — avvalgidek darhol "hal bo'ldi".

Muammo bo'lsa: savol "hal bo'ldi" bo'lmay qolgan bo'lsa — PRBC vazifa kartasida (sync → await) so'rov vaqti va natijasi
(yes / timeout / stop) ko'rinadi; prbc_worker ishlab turganini tekshiring (Vazifalar nazorati → worker).

### Guruhdan agent ochgan PRBC vazifalari (AN39)
- Agent guruhda PRBC botining o'z buyrug'i bilan vazifa ochsa (masalan J&J: «подключить акцию @StargroupSaid»), vazifa PRBC'da
  **ijrochisiz** qoladi. Tizim bunday vazifalarni (PRBC'dagi «telegram_source» — guruh va xabar havolasi bizning guruhimizdan) har
  2 daqiqada **faqat o'qiydi**: PRBC → Vazifalar sahifasida «Guruhdan (agent ochgan)» filtri bilan ko'rinadi, o'sha savolga bog'lanadi
  (o'sha xabar, bo'lmasa o'sha guruh / mavzudagi ±5 daqiqadagi savol). Bog'langan savolga bot o'zi ikkinchi vazifa ochmaydi.
  Guruhga bog'langan PRBC loyihasidagi vazifalar ham ko'riladi — loyiha nomi guruh nomidan farq qilsa ham (masalan
  «COSMOPROF-EVELIN ROP» guruhi → «COSMOPROF ROP» loyihasi).
- **Ijrochini bot qo'yadi (AN39, 15.12).** Yangi (2 soatdan yosh), ijrochisiz guruh vazifasi **bir marta** ko'rib chiqiladi:
  - matnda ichki xodim **@ bilan** ko'rsatilgan bo'lsa — ijrochi o'sha xodim («… @StargroupSaid» → Saidabror);
  - aks holda sarlavha / tavsif toifasi bo'yicha — **toifa mas'uli** (aksiya → Saidabror; PRBC → Sozlamalar / bot sozlamalaridagi
    «toifa mas'ullari»). PRBC'ga izoh: «👤 Ijrochi: … — sabab (bot, AN39)»;
  - bir muallif **10 daqiqa ichida** bir xil / o'xshash sarlavhali vazifa ochsa — keyingisi **bekor qilinadi** (izoh: «🔁 Takror:
    asosiy vazifa TASK-…»), asosiysiga «🔁 Takror vazifa …» izohi yoziladi;
  - toifa mas'uli **Pro-target** (lokatsiya, vizit va h.k.) bo'lsa — ijrochi qo'yilmaydi, vazifa hisobotda alohida;
  - toifa aniqlanmasa (masalan «Кушилмаяпти») — tegilmaydi, egasi o'zi qo'yadi. 2 soatdan eski vazifalarga tegilmaydi.
- Ertalabki hisobotda ikki ro'yxat: **«Ijrochisiz PRBC vazifalari (guruhdan): N — TASK-…»** (ijrochini egasi qo'yadi) va
  **«Pro-target uchun (guruh vazifalari, ijrochi qo'yilmaydi): N — TASK-…»**. Bekor qilingan takrorlar ro'yxatga kirmaydi.
- Muammo bo'lsa: ijrochi noto'g'ri qo'yilgan bo'lsa — PRBC'da o'zgartiring (bot qayta qo'ymaydi); toifa mas'uli noto'g'ri bo'lsa —
  sozlamalardagi toifa mas'ulini tuzating.

### Vazifasiz ichki ish bo'lmasin (AN9)
- **Bajarilgan vazifaga yangi shikoyat** — shu agent shu mavzuda yana yozsa va savol vazifaga takror sifatida tushsa, vazifa
  yopilganidan keyin kelgan (yoki takrorida «hal bo'lmadi» bosilgan) bo'lsa — PRBC vazifasi **qayta ochiladi** (In Progress,
  yangi muddat, izoh «🔁 Yana: … — Vazifa qayta ochildi», keyin rasm va matn ham). Bunday vazifani asosiy savolning **oldingi**
  «hal bo'ldi»si yopmaydi: keyin kelgan takror savollarning hammasi hal bo'lsa yoki PRBC'da odam Done qilsa yopiladi; oldingi
  xodim javobi / izohi yangi shikoyatga dalil emas. Test guruh vazifasi qayta ochilmaydi. PRBC'da **bekor qilingan** vazifaga takror
  ulanmaydi — yangi vazifa ochiladi. Bot vazifani qayta ochganda bizdagi vazifa yozuvi ham «yuborildi» holatiga qaytadi (15.12).
  Istisno (AN76 a): bot aksiya bo'yicha xodim javobini qayta bergan takror vazifani qayta ochmaydi — faqat agent «hal bo'lmadi» bossa.
- **Vazifa bajarilganda** muallifning shu guruhda, shu mavzuda keyin yozgan javobsiz savollari (o'z vazifasi yo'q) ham takror
  sifatida qo'shiladi va vazifa bilan birga yopiladi yoki savol egasidan «hal bo'ldimi?» so'raladi (AN67 d: 30464 → TASK-3924).
- **Ijrochi jamoa kontakti bo'lsa** (masalan @IT_StarGroup emas, «@Alisher_1c_prog» — jamoa a'zosi kontakti), PRBC'dagi ijrochi
  shu kontaktning PRBC akkaunti bo'yicha ham taniladi (15.12, TASK-3434).
- **PRBC'da odam qayta ochgan vazifa (AN56).** Oxirgi 3 kunda yopilgan vazifalar PRBC'dan qayta o'qiladi (har biri soatiga ko'pi
  bilan bir marta). PRBC'da qayta ochilgan bo'lsa (masalan, takror shikoyatdan keyin ijrochi In Progress qilgan) — botda ham ochiq:
  vazifa yozuvi «yuborildi» holatiga qaytadi («PRBC'da qayta ochildi …»), hisobot tozalanadi, ertalabki hisobot va «ochiq / muddati
  o'tgan» ro'yxatlarida ko'rinadi. Bot uni qayta ochilishdan **oldingi** «hal bo'ldi» bilan yopmaydi — faqat keyingi «hal bo'ldi»
  yoki PRBC'dagi Done bilan. Qayta ochilib bajarilganda hisobot qaytadan yoziladi; birinchi Done'ni bot yopgan bo'lsa (savol egasi
  «hal bo'ldi» degan — guruhga yozilmagan), guruhga bir marta «✅ Bajarildi» yuboriladi.
- **PRBC'da ijrochi almashtirilsa (AN56).** Ochiq vazifaning asosiy ijrochisi PRBC'da qo'lda o'zgartirilsa — bot yozuvidagi ijrochi
  ham yangilanadi (xodimning Telegram'i: xodim kartasi, kontakt yoki PRBC sozlamasidagi qo'lda moslash). Umumiy akkaunt
  (@IT_StarGroup) shu xodimga moslangan bo'lsa — o'zgarmaydi. Telegram'i topilmasa — eskisi qoladi.
- **Kim yopdi (AN56).** Bot PRBC'ga egasining akkaunti bilan kiradi, shuning uchun bot yopgan vazifalar PRBC tarixida «egasi
  yopdi» bo'lib ko'rinadi. Panelda ular **«bot (savol hal bo'ldi)»**, «bot (xodim guruhda javob berdi)» yoki «bot (yo'naltirildi)»
  deb yoziladi. Ijrochilar jadvalida **«Boshqa yopgan»** ustuni — bot yoki boshqa odam yopgan vazifalar (sichqoncha bilan: bot /
  boshqa odam soni); **«O'rtacha vaqt»** va «Kech bajarilgan» faqat ijrochining o'zi yopgan vazifalardan.
- **Xodim ichki xodimni @ bilan ko'rsatsa** («Kilent ma'lumotlari bilan @StargroupSaid ga yozing») va savolda vazifa bo'lmasa —
  o'sha xodimga vazifa ochiladi (tashqi jamoa — Pro-target, Guzel — ko'rsatilsa vazifa yo'q). Savol «hal bo'ldi» bo'lgan bo'lsa —
  qayta ochiladi (admin paneldan yopgani — yo'q); e'tiborsiz qoldirilgan savolga va «@X rahmat» ga vazifa ochilmaydi. Vazifasi bor
  savol avtomatik (30 daqiqa) yopilmaydi. Chaqirilgan xodim 30 daqiqa ichida yozmasa-yu, ishni boshqa ichki xodim olsa (aniqlashtirsa
  yoki javob bersa) — bot ochgan vazifaning PRBC'dagi ijrochisi o'sha xodimga o'tadi (izoh bilan, bir marta; AN47).
- **Agent «❌ hal bo'lmadi» bossa**, savolda vazifa yo'q bo'lsa — savolni qabul qilgan ichki xodim (IT support akkaunti — uning
  operatori) yoki toifa egasiga vazifa (toifa egasi tashqi jamoa bo'lsa — yo'q).
- **Xodim javob berib yopgan savol (AN35)** — bot javob bergan yoki Pro-target toifali bo'lsa ham, ichki xodimning ish javobidan keyin
  hisob vazifasi (Done) ochiladi, ijrochi — ishni qilgan xodim (batafsil — «Support bot» bobida).
  Hisob vazifasining Done holati savolni «hal bo'ldi» qilmaydi — savol egasidan «hal bo'ldimi?» so'raladi; «hal bo'lmadi» — vazifa qayta ochiladi (AN75).
- **Jonli kartada 1C tomoni kamchiligi** («Нет кода в СоответствиеТиповТРТ_Протаргет», «(сторона 1С)») — ish Pro-target'niki
  emas: javobdagi «Проверит Pro-target» o'rniga 1C tomoni mas'uli (Sozlamalar → toifa egalari, «onec_side»; standart —
  «Narx» toifasi egasi, Saidabror); agent «chiqmadi / не появилось» desa — unga vazifa.
  **Istisno — moderatsiyani kutish (AN72 (a), 15.12):** javob moderatsiya kabi tashqi jamoa ishi bo'lgan, vazifa ochmaydigan yozuvdan bo'lsa (masalan, «Yangi nuqta moderatsiyaga yuborildi», mas'ul Pro-target) va agent javobdan keyin **60 daqiqa ichida** «hali ko'rinmadi» deb yozsa («Хали куринмади», «ещё не появилась», «не видно») — kartada «ProTarget: Qisman … (1C tomoni)» bo'lsa ham vazifa ochilmaydi (moderatsiya 1 soatgacha davom etadi). 60 daqiqadan keyin yoki boshqa mazmundagi davom xabarida (masalan, hudud nomi) — yuqoridagidek.
  Belgi faqat **bot kartasidagi 1C izohi** (qavs ichida «(1C tomoni)» / «(сторона 1С)» yoki 1C ichki matni); standart javobning
  shartli jumlasi («…1C tomonini Saidabror tekshiradi») 1C tomoni belgisi emas (AN49, 04.12).
- **Pro-target standarti — vazifa yo'q (AN49, 04.12).** Yetkazish / zakaz savoliga mos kelgan standartning mas'uli Pro-target (EXT)
  bo'lsa va agent matnida 1C tomoni dalili bo'lmasa (zakaz raqami + 1C holati, masalan «Заказ №393942 в 1С отменен»; yoki kartada
  1C izohi) — mas'ul Pro-target, PRBC vazifasi ochilmaydi (bot javobi bilan yopiladi; «hal bo'lmadi» — avvalgi qoida). Dalil bo'lsa —
  toifa egasi (Saidabror), avvalgidek. Misol: 29347 «доставленые заказы отображаются собран но не доставлен» — endi vazifasiz.
- Ertalabki hisobotda **«Vazifasiz ichki ish: N»** — odamga uzatilgan / «hal bo'lmadi», vazifa yo'q, mas'uli ichki xodim (havola bilan);
  shuningdek **xodim javob berib yopgan, lekin vazifasi yo'q** savollar (mas'ul — javob bergan xodim, IT support — operatori; agent @ bilan
  chaqirgan ichki xodim). Boshqa vazifaga takror bo'lib qo'shilgan savol (o'sha agentning ochiq vazifasi) — ro'yxatda yo'q, ishi o'sha
  vazifada. Shu ro'yxat 0 bo'lishi kerak.
  **AN54 (15.12):** toifasiz, mas'ulsiz va 30 daqiqada xodim javobi bo'lmagan uzatilgan savol ham ro'yxatda — **«mas'ulsiz»** deb;
  Операторы guruhidagi qoralama (bot guruhga yozmagan) 30 daqiqada javobsiz qolsa — toifa egasi nomi bilan; mas'ul topilmagan yoki
  Pro-target toifali savolga ichki xodim ish javobini yozgan bo'lsa (masalan «tekshirib koring») — o'sha xodim nomi bilan.
  **AN51:** ish Pro-target'da bo'lgan savollar ro'yxatga kirmaydi — ichki xodim faqat tashqi jamoa xodimini @ bilan ko'rsatgan
  bo'lsa («@Guzel_Taipova», boshqa matnsiz) yoki savolni tashqi jamoa xodimi yopgan bo'lsa («xodim: Guzel Taipova»). Bunda agentning
  «@StargroupSaid» / «@IT_StarGroup» chaqiruvi ijrochi hisoblanmaydi. Ichki xodim ish javobi bo'lsa — avvalgidek o'sha xodim.
- **Bir agentning bir xil PRBC akkaunt holati (AN54 (h)).** PRBC tekshiruvi vazifasi ochilganda shu agentning shu guruhdagi oxirgi 48
  soatdagi vazifasiz, hal bo'lmagan PRBC tekshiruvi savollari shu vazifaga takror bo'lib qo'shiladi (vazifa bajarilganda ular ham yopiladi).
  Hozirgi ochiq savollarga orqaga avtomatik vazifa ochilmaydi — faqat yangi voqealarda.

### Takroriy mijoz (🔁)
Vazifa matniga, agar shu **mijoz kodi** (UZ-…, «Уз00034771», «00069341») bo'yicha oxirgi **7 kunda** oldin ham savol bo'lgan
bo'lsa, qator qo'shiladi: **«🔁 takroriy, oldingisi: UZ-… — 27.11 11:14 «…», TASK-…»** — ijrochi oldingi yechimni ko'rsin.
Agent kodni keyinroq (qo'shimcha xabarda) yozsa — PRBC vazifasiga xuddi shunday izoh qo'shiladi (bir kod — bir marta).

## Vazifalar nazorati (sahifa)

- **Ko'rsatkichlar:** ochiq, muddati o'tgan, 5 daqiqada tugaydi, bugun bajarildi, muddatida bajarilgan % (7 kun),
  o'rtacha hal qilish vaqti.
- **Vazifasiz ochiq savollar** ogohlantirishi va **"Hammasiga vazifa ochish"** tugmasi (oxirgi 7 kun).
- **Ochiq vazifalar** muddat bo'yicha: har birida jonli taymer — yashil (vaqt bor), sariq (3 daqiqadan kam), qizil
  (+kechikish). Filtrlar: hammasi / muddati o'tgan / yangi / jarayonda; qidiruv; ijrochi bo'yicha.
  Tugmalar: **▶ Boshlash**, **✓ Bajarildi** (PRBC'da ham o'zgaradi), guruhdagi savol, PRBC'da ochish.
- **Bajarilganlar** — bugun va kecha, qancha vaqtda hal bo'lgani bilan ("avtomatik" — savol guruhda hal bo'lgani uchun).
- **Xodimlar bo'yicha** va **guruhlar bo'yicha** (30 kun): ochiq, muddati o'tgan, bajarilgan, jami, o'rtacha vaqt.
  Xodim qatorini bossangiz, ro'yxat shu xodim bo'yicha filtrlanadi.
- **1C xodimlari** qisqacha: jami, ishlayapti, bo'shayapti, bo'shagan, bog'lanmagan.

Sahifa har 15 soniyada yangilanadi; menyudagi raqam — ochiq vazifalar soni.

## Vazifalar (sahifa)

- **Tur:** Biz yaratgan / Ishdan bo'shash / Yangi xodim / Hammasi; **davr:** 7, 30, 90 kun yoki hammasi. Statistika ham,
  ro'yxat ham shu tanlov bo'yicha (bir xil sonlar).
- **Tepadagi kartalar:** Jami, Bajarilgan, Ochiq, Muddati o'tgan, Kech bajarilgan, Bekor qilingan — bossangiz, ro'yxat shu
  holat bo'yicha.
- **Xodimlar bo'yicha jadval:** har raqam bosiladi. Masalan, xodim qatoridagi "Muddati o'tgan 14" — aynan uning 14 ta
  muddati o'tgan vazifasi; "Bajarildi" — bajarganlari; "Kech bajarilgan" — muddatdan keyin yopilganlari. Ismni bossangiz —
  xodimning barcha vazifalari. Tanlangan katak ko'k bilan belgilanadi.
- **Guruhlar bo'yicha jadval** — xuddi shunday, guruh bo'yicha.
- **Ro'yxat:** sarlavhada nima tanlangani ("Said Abror · Muddati o'tgan · 3 ta vazifa"), holat tugmalari soni bilan va
  "Tanlovni tozalash". Har vazifa kartasida: rangli chiziq (qizil — muddati o'tgan, ko'k — ochiq, yashil — bajarilgan,
  sariq — kech bajarilgan, kulrang — bekor), ijrochi, savol egasi va guruh, loyiha, **qancha qoldi / qancha kechikdi** yoki
  **qancha vaqtda bajarildi**; PRBC'da ochish va guruhdagi savol tugmalari. Kartani bossangiz — tafsilot (izohlar,
  chek-list, sarflangan vaqt, tarix).
- O'ngda — paneldan **yangi vazifa** yaratish.

## 1C xodimlari

- **Kadrlar to'liq PRBC HR'dan (HR1, 04.12).** PRBC HR'dagi barcha kadrlar (1C jismoniy shaxslari, 04.12 da 983 ta) **har 6 soatda**
  faqat o'qib olinadi: F.I.Sh., lavozim, bo'lim, korxona, telefon, tabel raqami, ishga kirgan / bo'shagan sana, holat, PRBC xodim va
  foydalanuvchi id'lari. Mavjud yozuv bilan moslash: PRBC HR id → PRBC xodim id → PRBC foydalanuvchi id → tabel raqami → ism + telefon;
  dublikat yaratilmaydi. Qo'lda bog'langan bog'lanishlar va qo'lda kiritilgan agent kodiga tegilmaydi; JShShIR saqlanmaydi; PRBC'ga
  hech narsa yozilmaydi. Darhol yangilash — PRBC → Xodimlar (yoki Sozlamalar) sahifasining tepasidagi **«Kadrlarni yangilash»**.
- PRBC HR modulidagi 1C vazifalari (loyiha 15): "Yangi xodim: …" va "Ishdan bo'shash: …" — tizim shulardan xodimlar
  ro'yxatini yuritadi.
- Xodim faqat **aniq signal** bilan bo'shagan deb belgilanadi (bo'shash vazifasi yoki HR'da nofaol) — ro'yxatda
  yo'qligi uchun emas.
- Bo'shaganda: kontaktlar sahifasidagi o'rni bo'shatiladi (tarix saqlanadi, qaytarsa bo'ladi), inventardagi xodim
  nofaol qilinadi, bo'shash vazifasiga undagi qurilmalar ro'yxati izoh bo'lib yoziladi.
- Har shaxsni zona kontakti, xodim, inventar xodimi va Telegram foydalanuvchisiga bog'lash mumkin; agent kodi
  ("Toshkent K1") qo'lda tuzatiladi.
- **Dublikat kadrlarni birlashtirish (HR4, 04.12).** PRBC → Xodimlar, qatordagi ⑂ tugmasi (faqat administrator): qoladigan kadr —
  shu qator; dublikatni qidirib tanlang. Oldindan ko'rsatiladi: qaysi bog'lanishlar (kontakt o'rni, Mas'uliyat a'zosi, inventar
  xodimi, Telegram), PRBC id'lari, bo'sh maydonlar (tabel, telefon, agent kodi…) va boshqa yozuvlardagi havolalar (o'zgarishlar
  tarixi, PRBC vazifalari, panel foydalanuvchilari, AI sarfi) ko'chadi. «Birlashtirish» — bitta tranzaksiya; o'chirilgan kadrning
  to'liq nusxasi tarixda («merged» yozuvi). Ikkala kadrda bir turdagi turli bog'lanish yoki turli PRBC id bo'lsa — birlashtirilmaydi
  (avval ortiqchasini uzing). Prod'dagi 397 ↔ 436, 404 ↔ 443 juftlari — egasi ko'rib tasdiqlagach.
- **Kadrga bog'lash har joyda (HR2, 04.12).** Panel foydalanuvchisi (Sozlamalar → Foydalanuvchilar), Mas'uliyat a'zosi (xodim
  oynasi), inventar xodimi (xodim oynasi) va support kontakti (Support → Sozlamalar → Xodimlar) — **«PRBC kadri»** qidiruvidan
  tanlanadi. Maydonlar kadrdan yoziladi va har kadrlar sinxronidan keyin yangilanadi; foydalanuvchi qo'lda o'zgartirgan maydon
  (joriy qiymat biz oxirgi yozgandan farq qiladi) ustidan yozilmaydi; PRBC'dagi bo'sh qiymat mavjudini o'chirmaydi. Shu yo'l bilan
  bog'langan kadr «qo'lda bog'langan» hisoblanadi (avtomatik moslash o'zgartirmaydi); bog'lash / uzish / ko'chirish — Xodimlar
  tarixida. Avtomatik (ism / telefon bo'yicha) bog'langan eski yozuvlarning maydonlari o'zgartirilmaydi — kadrni tanlab tasdiqlang.

## Mijoz holati (jonli tekshiruv)

- Savol yoki skrinshotda **STIR / JShShIR / 1C kodi** bo'lsa, bot PRBC → Integratsiyalar → Savdo nuqtalari'dan mijoz
  arizasini o'qiydi (faqat o'qish, 8 soniya kutadi, 2 daqiqa kesh) va karta qo'shadi.
- Kartada: ariza holati, 1C kodlari, **Marshrut**, **ProTarget**, **Bo'linma** holati (1C izohi bilan), 1C rad etgan
  bo'lsa — sababi tushunarli tilda va **nima qilish kerak**; "mavjud nuqtalarni marshrutga qo'shish" so'rovi holati.
- Telefon, aloqa shaxsi, koordinata guruhga chiqmaydi.
- **1C'ning hozirgi javobi.** Ariza «1C da yaratildi» yoki «1C da allaqachon bor» bo'lsa va 1C natijasi (marshrut,
  ProTarget, bo'linma) 1 soatdan eski bo'lsa, bot kartadan oldin 1C'dan nuqtaning hozirgi holatini qayta so'raydi
  (PRBC `refresh-outcome` — faqat o'qish; har ariza soatiga bir marta). Kartada «1C natijasi olingan: …» — shu vaqt.
  PRBC rad etsa (30 soniya ichida takror, 1C javob bermadi) — oxirgi saqlangan holat ko'rsatiladi.
- **Karta faqat mijoz / ariza holati savoliga beriladi.** Savol matni boshqa ish haqida bo'lsa — lokatsiya/vizit, aksiya,
  zakaz, to'lov, dostavka, qoldiq, tovar, login, hisobot yoki ma'lumotni o'zgartirish («изменить локацию», «nomini
  o'zgartiring») — kod skrinshotda bo'lsa ham karta berilmaydi va PRBC so'ralmaydi: savol shu mavzuning standart javobi
  yoki mas'uliga ketadi. Faqat savol matni hisoblanadi (TT kartasi skrinshotida «Активный визит» doim bor). Matnsiz
  skrinshotda karta avvalgidek beriladi.
- **PRBC ariza ekrani skrinshoti — karta har doim birinchi.** Skrinshotda PRBC «Заявка на точку» ekrani bo'lsa
  («1c DMS nonfood · #3862 · Создана в 1С», «Отправлена в 1С», «Отклонена», «На проверке») — ekranda UZ-kod / STIR
  ko'rinmasa ham bot ariza **raqami (#3862)** bo'yicha jonli holatni o'qiydi va matn boshqa mavzuda bo'lsa ham
  («добавила клиента, но не выходит в визиты») javob shu karta bo'ladi (28643 da AI umumiy javob bergan edi).
- Holatlar ma'nosi (PRBC qo'llanmasi 12-bob):

| Ustun | Qiymat | Ma'nosi |
|---|---|---|
| Holat | Qoralama / Tekshiruv kutilmoqda / 1C navbatida / Qayta urinish | yo'lda; kutish yoki yuborish kerak |
| Holat | 1C da yaratildi / 1C da allaqachon bor | tayyor / mavjud nuqta ishlatildi |
| Holat | 1C rad etdi | sababi kartada (ko'pincha bo'linma vakilga tegishli emas) |
| Marshrut | Marshrutda / Kunlarsiz / Hujjat faol emas / Marshrutda yo'q / Boshqa agentda | agent nuqtani ko'radimi |
| ProTarget | Yuborildi / **Qisman** / Xato | "Qisman" — odatiy (1C tomonidagi tur moslamasi); ko'rinmasa 5–10 daq, qo'lda 1 soatgacha |
| Bo'linma | To'g'ri / Boshqa bo'linma / Xato | |

- PRBC sozlamalarida kalit bilan o'chiriladi; **"Mijoz holatini tekshirish"** oynasida STIR yozib bot javobini oldindan
  ko'rish mumkin.

### «Arizam qachon o'tadi?» — kodsiz: agentning o'z arizalari

- Agent ariza holatini so'rasa («tochkam moderatsiyada, qachon o'tadi», «Ожидает проверки», «когда одобрят заявку»),
  lekin UZ-kod / STIR yozmagan bo'lsa — bot savol beruvchining PRBC'dagi **so'nggi 14 kunda yaratgan arizalarini** (3
  tagacha) o'qiydi (`outlet-requests/?created_by=` — faqat o'qish) va yuqoridagi karta bilan javob beradi: holat, 1C,
  marshrut, ProTarget, bo'linma va nima qilish kerak.
- Shart: savol beruvchi PRBC'ga bog'langan (1C xodimlari → Telegram, yoki qo'lda moslash). 28.11 da shunday
  savollarning ~57% i bog'langan agentlardan. Bog'lanmagan, arizasi yo'q yoki PRBC javob bermasa — oddiy javob.
- PRBC akkaunti / profil tasdig'i haqidagi savol («hisobim tasdiq kutilmoqda») bu emas — u «Yangi tochka ruxsatlari»
  bo'limida. Savolda kod bo'lsa — kod bo'yicha karta (yuqorida).

**ProTarget moderatsiya skrinshotida (AN18):** «Торговая точка … отправлена на модерацию / moderatsiyaga yuborildi» ekranida karta faqat
**skrinshotdagi nuqta** agentning 14 kunlik arizalaridan biriga mos kelsa (kirill / lotin farqsiz, ≥ 75% so'z) va faqat o'sha nuqta
bo'yicha beriladi; mos kelmasa — oddiy moderatsiya javobi. Savol belgisi **matndan**; skrinshotdan — faqat PRBC ekrani («Ожидает
проверки», «Заявка № …»). 1C ichki izohi agentga qisqa («nuqta turi 1C'da to'liq belgilanmagan (1C tomoni)»), to'liq matn — PRBC
vazifasida. Aynan shu karta shu kun ichida (≤ 3 soat) 10 daqiqadan tez qayta — qisqa holat; 10 daqiqadan keyin yoki 3-marta — mas'ulga
(AN37); kechagi yoki 3 soatdan eski karta, holat o'zgargan bo'lsa — to'liq karta.

### «Agentda 19 nuqta o'rniga 4», «marshrut tugagan» — 1C marshrut muddati

- Savol matnida marshrut va muammo bo'lsa («marshrutda nuqtalar kam chiqyapti», «маршрут не отображается», «marshrut
  muddati tugadimi»), bot savol beruvchining 1C'dagi **marshrut hujjatini** PRBC orqali o'qiydi (`employee-mappings` →
  1C xodimi, `route-periods` — 1C'dan jonli, ~1 soniya, faqat o'qish) va yozadi: hujjat raqami, muddati, nuqtalar soni,
  holati — 🟢 amalda (necha kun qoldi) / ⚠️ 3 kunda tugaydi / ❗ muddati tugagan.
- Nima qilish kerak: tugagan bo'lsa — supervayzer PRBC → «Marshrut muddatlari» da uzaytiradi, keyin sinxronizatsiya;
  amalda bo'lsa — sinxronizatsiya va «Podklyucheniya» dagi nuqtalarni faollashtirish, tashrif kunini supervayzer
  tekshiradi. Bot marshrutni o'zi **uzaytirmaydi** — faqat «Marshrut muddatini uzaytirish» amali yoqilgan bo'lsa va
  supervayzer tasdiqlasa (pastda).
- **Uzaytirish (supervayzer tasdig'i bilan).** Sozlamalar → Avtomatik amallar → «Agent marshruti» —
  faqat **O'chiq / Tasdiq bilan**, standart O'chiq, yoqish — egasi. Yoqilgan bo'lsa va hujjat muddati tugagan hamda 1C
  uzaytirishga ruxsat bersa (`extendable`): yangi tugash sanasi = **min(eski tugash + shu davr uzunligi, eng kech ruxsat
  etilgan sana)** (masalan 01.11–15.11 davri → 30.11, eng kechi 25.11 bo'lsa → 25.11). Agentga: «🕐 Supervayzer tasdiqlasa
  bot uzaytiradi: 15.11.2026 → 25.11.2026 (№…)». Tasdiq kartasini **agentning supervayzeri** oladi (kontaktlardagi rahbar,
  botga /start yozgan bo'lsa; bo'lmasa — admin chati): oldin → keyin sana va hujjat, ✅ Bajarish / ✖ Rad. ✅ — bot PRBC'da
  uzaytirishni boshlaydi (1C'da bir necha daqiqada yangilanadi), agentga «✅ Muddat uzaytirildi», jurnalga oldin → keyin.
  Tugmani faqat karta kelgan chat (supervayzer yoki admin chati) yoki xodim bosa oladi. 24 soatda bosilmasa — bekor.
- Shart: savol beruvchi PRBC'da 1C xodimiga bog'langan (PRBC → Integratsiyalar → xodimlar moslamasi). Bog'lanmagan yoki
  PRBC javob bermasa — oddiy javob. Faqat savol matni hisoblanadi (skrinshotda «Маршрут» so'zi doim bor).

### «Этот ИНН уже есть в 1С» — mijoz 1C'da allaqachon bor

- Agent PRBC'da «Этот ИНН/ПИНФЛ уже есть в 1C как контрагент» (yoki «1C da allaqachon bor») xabarini yuborsa, bot shu
  **STIR / JShShIR** bo'yicha 1C'dagi kontragent va uning nuqtalarini PRBC orqali o'qiydi (`existing-outlets/lookup` —
  faqat o'qish; 1C'da hech narsa o'zgarmaydi) va javob boshiga qo'yadi:
  - har bir 1C bazasi (food, nonfood) bo'yicha kontragent nomi (faol emas bo'lsa — ❗);
  - nuqtalar (5 tagacha): **kod (UZ-…), nomi, hudud, TT turi, faol / ❗ yopiq**;
  - kimning marshrutida va qaysi kunlari («0.01 Владимир Ким (Du, Chor)») yoki «hech kimning marshrutida emas»;
  - marshrutga qo'shish arizasi ko'rib chiqilayotgan bo'lsa — shu haqida;
  - «👉 Yangi ariza ochmang: kerakli nuqtani kodi bo'yicha marshrutingizga qo'shing».
  Ostida — bilim bazasidagi «klient 1C'da allaqachon bor» standarti.
- STIR / JShShIR yozilmagan va skrinshotda ko'rinmasa — bot bir marta so'raydi («STIR (9 raqam) yoki JShShIR (14 raqam)ini
  yozing»), javob kelgach kartani beradi.
- Agent yozgan STIR bo'yicha 1C'da hech narsa topilmasa — «topilmadi, raqamni tekshiring». Raqam faqat skrinshotdan
  o'qilgan va topilmasa — karta berilmaydi (rasm matni xato o'qilgan bo'lishi mumkin), standart javob qoladi.
- Koordinata va telefon javobga chiqmaydi. PRBC'da 1C bazasining «mavjud nuqtalar» kaliti o'chiq bo'lsa yoki PRBC javob
  bermasa (8 soniya) — karta yo'q, bot oddiy javob beradi. Natija 10 daqiqa keshda.

### «Dublikat ariza», «ikki marta zayavka» — PRBC'dagi takror arizalar

Savolda «dublikat», «ikki marta zayavka», «такая заявка уже есть» bo'lsa, bot mijozning STIR / JShShIR'i bo'yicha PRBC'dagi
arizalarni o'qiydi (`GET /integrations/outlet-requests/duplicates/`, har yoqilgan 1C bazasi, faqat o'qiydi): ariza №,
nuqta nomi, holati (Qoralama / Tekshiruv kutilmoqda / …), sanasi, 1C kodi va nega takror (STIR bir xil, joylashuvi juda yaqin, nomi o'xshash…) — «Yangi ariza ochmang, mavjudini
kuzating». STIR yozilmagan bo'lsa — bir marta so'raydi. Raqam faqat skrinshotda bo'lsa va ariza topilmasa — javob bermaydi
(OCR xato o'qigan bo'lishi mumkin). «Dublikat zakaz» — bu boshqa holat (zakaz ikki marta tushgan), bu yerga kirmaydi.

### «Tuman / viloyat tanlab bo'lmayapti» — lokatsiya bo'yicha aniqlash

«Tumanni tanlab bo'lmayapti», «район не выбирается», «viloyat ro'yxatda yo'q», «адрес не определяется» — bot agent
yuborgan Telegram lokatsiyasi (yoki matndagi koordinata) bo'yicha PRBC manzil aniqlagichidan viloyat va tumanni oladi
(`POST /integrations/addressing/resolve/`, hech narsa yozmaydi) va «arizada shu viloyat va tumanni tanlang» deydi;
chegaradagi nuqtada ogohlantiradi. Lokatsiya yo'q bo'lsa — bir marta so'raydi («📎 → Joylashuv», do'kon ichida), lokatsiya
kelgach javob beradi. «Manzil noto'g'ri, to'g'irlab bering» — bu ma'lumotni tuzatish so'rovi, bu yerga kirmaydi.

## Yangi tochka ruxsatlari (bot tekshiradi va ruxsat bilan tuzatadi)

Belgi: savdo vakili PRBC ilovasida **«Заявки на точки»**ni ochadi va «Заявок пока нет. Для вашей организации ещё не
включено ни одно подключение к 1С» yozuvini ko'radi, **«+» tugmasi yo'q**. Bu yozuv chalg'itadi: bazalar yoniq,
muammo xodimning sozlamalarida.

PRBC «+» tugmasini quyidagilar bajarilganda ko'rsatadi:

| # | Shart | PRBC'da qayerda | Bot |
|---|---|---|---|
| 1 | Hisob **faol** | Sozlamalar → Foydalanuvchilar | Faol emas — tegmaydi, mutaxassisga (HR qarori) |
| 2 | **Rol** (Employee) va **bo'lim** | xodim kartasi → Bo'lim va rollar | Rol yo'q — Employee. Bo'lim — **savol yozilgan guruhga mos bo'lim** (masalan «LOREAL ROP» guruhi → «LOREAL ROP» bo'limi); asosiy bo'limi bo'lmasa shu bo'lim asosiy bo'ladi, bor asosiy bo'lim o'zgarmaydi |
| 3 | **1C pozivnoy** kerakli bazada | Integratsiyalar → baza → Savdo vakillari | Pozivnoyni xodimdan so'raydi, 1C ro'yxatidan aniq topib biriktiradi. Baza — pozivnoy topilgan baza; ikkalasida bo'lsa — guruh / bo'lim (MDLZ, HEINZ → food; LOREAL, BIC, J&J, COSMOPROF → nonfood) yoki xodim yozgan «food» / «nonfood» |
| 4 | **«Integratsiyalar» ruxsati — Xodim** | Sozlamalar → Modullar → Integratsiyalar → Ruxsatlar | Ruxsat yo'q yoki Ko'ruvchi — Xodim (Ko'ruvchi yarata olmaydi) |

**Standart holat — faqat aniqlash.** Bot muammoni topadi va guruhdagi javobda har shartni yozadi: ✅ joyida,
❌ yetishmaydi («kerak: …, avtomatik o'zgartirish o'chiq — mutaxassis bajaradi»), ⚠️ ogohlantirish. Savol
mutaxassisga o'tadi (PRBC vazifasi ham ochiladi, unda bot topgani yoziladi). **PRBC'da hech narsa o'zgarmaydi.**

**Ruxsat berilgan amal — bot o'zi bajaradi.** Panelda qaysi amalni yoqsangiz, bot shu amalni o'zi qiladi va javobda
nima qilinganini batafsil yozadi (🔧), masalan:

```
🔎 PRBC «Yangi tochka» ruxsatlarini tekshirdim — ISMOILOV SHOHRUH:
✅ PRBC hisobi faol
✅ Rol: employee
🔧 Bo'lim: LOREAL ROP bo'limiga qo'shildi
🔧 «Integratsiyalar» ruxsati: yo'q → Xodim (berildi)
🔧 1C pozivnoy (savdo vakili): 2.1 Навои SR3 (food bazasi) biriktirildi

👉 PRBC ilovasini yopib qayta oching — «Заявки на точки»da baza tanlovi va «+» tugmasi chiqadi.
```

**Pozivnoyni so'rash.** Pozivnoy yo'q bo'lsa bot guruhda so'raydi: *«Pozivnoyingizni to'liq yozing — 1C dagi savdo
vakili nomi (masalan: 2.3 Карши К-3)»*. Xodim to'liq yozmasa (masalan faqat «sr1»), bot mos variantlarni ko'rsatib
qaytadan to'liq yozishni so'raydi; 1C ro'yxatida bo'lmasa — «topilmadi, aynan 1C dagidek yozing». Lotin yoki kirill,
«Qarshi K3» yoki «2.3 Карши К-3» — farqi yo'q. **3 marta** so'ralgandan keyin ham aniq bo'lmasa — mutaxassisga.
Boshqa xodimga biriktirilgan pozivnoyga bot tegmaydi.

**Qaysi savolda.** «yangi tochka qo'sha olmayapman», «new client qo'shish ishlamayapti», «не могу добавить новую
точку», «tochka qo'shish funksiyasi yo'q» yoki yuqoridagi skrinshot. Supervayzer boshqa xodim haqida yozib uni
**@username** bilan belgilasa — o'sha savdo vakili tekshiriladi. Ekran yozuvisiz savolda tugma shartlari joyida bo'lsa
(«tochka qo'shdim, ProTarget'da chiqmayapti») — bot odatdagidek javob beradi. Savolda STIR / 1C kodi bo'lsa — ariza
holati javob beradi.

### Avtomatik amallar (panel → Yangi tochka ruxsatlari)

Har amalning **3 rejimi** bor, standart — **o'chiq**. Yoqish va o'chirishni faqat egasi qiladi. Avval «Sinab ko'rish»
bilan tekshiring; birinchi yoqish har doim **«Tasdiq bilan»**.

| Rejim | Bot nima qiladi |
|---|---|
| **O'chiq** | Muammoni aniqlaydi, javobda nima kerakligini yozadi va savolni mas'ulga o'tkazadi (vazifa) — PRBC o'zgarmaydi |
| **Tasdiq bilan** | Amalni tayyorlaydi (oldin → keyin), mas'ul ✅ **Bajarish** ni bosgach bajaradi va agentga javob beradi |
| **Avtomatik** | Cheklovlar ruxsat bersa — o'zi bajaradi va javobda nima qilinganini yozadi |

**Cheklovlar** (har amal ostidagi «Cheklovlar»): soatiga va kuniga ko'pi bilan nechta (0 — cheksiz; bot jurnalidagi
muvaffaqiyatli amallar sanaladi), **faqat ish vaqtida** (PRBC → Nazorat sozlamasidagi ish kunlari va soatlari),
**guruhlar** (tanlanmasa — hamma guruhda). Cheklov ishlasa (limit tugadi, ish vaqtidan tashqari, boshqa guruh) — amal
shu safar o'chiq kabi: mas'ulga o'tadi; panelda amal ostida «hozir ishlamaydi: …» ko'rinadi. Har amal ostida — oxirgi
soat va kunda nechta bajarilgani.

**«Hammasini to'xtatish»** (bo'lim tepasida) — barcha amallar darhol o'chiq kabi ishlaydi, rejimlar saqlanadi;
«Qayta yoqish» — avvalgidek. Har rejim / cheklov o'zgarishi PRBC o'zgarishlar tarixiga yoziladi (kim, nima → nima).

#### «Tasdiq bilan» qanday ishlaydi

1. Agent savol yozadi (masalan, «PRBC'da vazifalar ko'rinmayapti»). Bot tekshiradi va amal kerakligini aniqlaydi —
   agentga javobda «kerak: A'zo (mas'ul tasdiqlasa bot bajaradi)», savol odatdagidek mas'ulga o'tadi (PRBC vazifa).
2. Bot **tasdiq kartasini** yuboradi — admin chatiga va mas'ulning o'ziga (toifa mas'uli yoki yozuv mas'uli; botga
   /start yozgan bo'lsa): kim so'radi, guruh, savolga havola, amallar, bot tekshiruvi (hozir → kerak) va tugmalar
   **✅ Bajarish** / **✖ Rad**. PRBC vazifasiga ham izoh qo'shiladi.
3. **✅ Bajarish** — bot amalni bajaradi (jurnalga oldin → keyin bilan yoziladi, qaytariladigan amallarda «Ortga
   qaytarish» bor) va agentga guruhda javob beradi; karta «✅ Bajarildi — tasdiqladi: …» ga o'zgaradi, PRBC vazifasiga izoh.
4. **✖ Rad** — hech narsa o'zgarmaydi, savol xodimda qoladi (karta «✖ Rad etildi»).
5. **24 soatda** hech kim bosmasa — so'rov bekor bo'ladi (karta «⌛ Muddati o'tdi»), savol xodimda.

Tugmani faqat xodim (yoki admin chatida) bosa oladi. Bosish paytida rejim o'zgargan bo'lsa (masalan «O'chiq») yoki
cheklov ishlasa («Hammasini to'xtatish», limit, ish vaqti) — amal bajarilmaydi, kartada sababi yoziladi. Barcha
so'rovlar holati — shu sahifada «Tasdiq bilan — so'rovlar» jadvalida (kutilmoqda / bajarildi / rad etildi / muddati o'tdi).

| Amal | Nima qiladi | Ortga qaytariladimi |
|---|---|---|
| «Integratsiyalar» ruxsati — Xodim | Ruxsati yo'q / Ko'ruvchi savdo vakiliga Xodim. Admin va tekshiruvchiga tegilmaydi | ha |
| Employee roli | Roli yo'q xodimga Employee (butun tashkilot bo'yicha) | ha |
| Guruh bo'limi | Savol yozilgan guruhga mos bo'limga qo'shadi; asosiy bo'lim bo'lmasa — asosiy | ha (asosiy belgisi — qo'lda) |
| 1C pozivnoy biriktirish | Xodim yozgan pozivnoyni aniq topib biriktiradi | ha |
| 1C ma'lumotnomalarini yangilash | Pozivnoy topilmasa — ma'lumotnomani bir marta yangilab qayta qidiradi (soatiga 1 marta) | yo'q (zararsiz) |
| Telegram ma'lumotini yangilash | Savol bergan xodimning Telegram username'i PRBC'dagidan farq qilsa — PRBC'dagi nusxani Telegram'dan qayta o'qitadi (faqat ism, username, rasm) | yo'q (zararsiz) |
| «Vazifalar» moduli — A'zo | «PRBC'da vazifalar ko'rinmayapti / ochilmayapti» — ruxsati yo'q xodimga A'zo | ha |
| «Chat» moduli — A'zo | «PRBC chat ochilmayapti» — ruxsati yo'q xodimga A'zo | ha |
| Arizani 1C ga qayta yuborish | «1C rad etdi» + sababi baza band / javob bermadi — arizani qayta yuboradi. Ma'lumot xatosida yubormaydi | yo'q |
| Mavjud nuqtani marshrutga qayta qo'shish | «Marshrutimga qo'shish» 1C da xato bergan + sababi baza band / javob bermadi — so'rovni qayta navbatga qo'yadi | yo'q |
| Marshrut muddatini uzaytirish | «Agent marshruti» guruhi (faqat O'chiq / Tasdiq bilan): muddati tugagan, uzaytiriladigan 1C marshrut hujjati — supervayzer ✅ bosgach uzaytiradi (yuqoridagi «1C marshrut muddati» bo'limi) | yo'q |
| Geoteg — Pro-target'ga to'liq paket | «Pro-target» guruhi (faqat O'chiq / Avtomatik): geoteg savolida 4 bandni yig'adi va guruhda paket yuboradi — batafsil: [Support bot → Pro-target paketi](/docs/support-bot) | — (PRBC o'zgarmaydi) |
| Moderatsiya — Pro-target'ga eslatma | «Pro-target» guruhi: agent «hali tasdiqlanmadi» desa — guruhda paket; 1 ish soatida hal bo'lmasa — eslatma | — (PRBC o'zgarmaydi) |

**Modul savollari** («PRBC'da vazifalar ko'rinmayapti», «Задачи не открываются» + skrinshotda PRBC, «PRBC chat
ochilmayapti») — bot faqat savolda yoki skrinshotda **PRBC** bo'lsa aralashadi (ProTarget ilovasida ham «Задачи»
bor). Ruxsati bor bo'lsa — aralashmaydi; menejer / admin darajasiga tegilmaydi.

**Hisobni tasdiqlash** (pending) — bot tegmaydi: xodim PRBC'ga bog'langan guruhga qo'shilganda PRBC uni o'zi
tasdiqlaydi.

### Tarix va ortga qaytarish

Har tekshiruv va o'zgarish **jurnal**ga yoziladi: vaqt, manba (bot / nazorat / panel), xodim, kim so'radi (savol egasi va
guruhi), oldingi va keyingi holat
(masalan «Integratsiyalar: yo'q → employee», pozivnoyning bazasi va 1C id'si, bo'lim yozuvi id'si). Ertaga ma'lumot
o'zgarsa yoki xato bo'lsa — jurnaldagi **«Ortga qaytarish»** shu o'zgarishni PRBC'da bekor qiladi (ruxsat avvalgi
darajaga, rol va bo'lim olib tashlanadi, pozivnoy ro'yxatdan chiqariladi — boshqa qatorlar tekshirilib saqlanadi).
Qaytarish ham jurnalga yoziladi, kim qaytargani bilan.

**Xavfsizlik.** Hech narsa o'chirilmaydi va pasaytirilmaydi. Pozivnoylar ro'yxati har gal PRBC'dan yangidan
o'qiladi, bitta qator qo'shiladi, saqlangach qolganlari o'zgarmagani tekshiriladi; farq bo'lsa — avvalgi ro'yxat
qaytariladi. `food_copy` (test baza) ishlatilmaydi.

### Panel: Support bot → Yangi tochka ruxsatlari (`/prbc/access`)

| Qism | Nima |
|---|---|
| Bot savolda tekshiradi | yoqiq — o'chirilsa bot bu savollarga odatdagidek javob beradi |
| Avtomatik amallar | har amal uchun rejim (O'chiq / Tasdiq bilan / Avtomatik), cheklovlar, bajarilgan soni, nima qilishi va qaysi API; «Hammasini to'xtatish» |
| Sinab ko'rish | xodimni tanlang, savol turi (yangi tochka / PRBC vazifalar / PRBC chat), savol va guruhni yozing — bot javobi aynan qanday bo'lardi va qaysi amallarni bajarardi; PRBC o'zgarmaydi |
| Nazorat | har 60 daqiqada barcha faol savdo vakillari — **faqat hisobot** (o'zgarish faqat xodim savol berganda) |
| Kamchiligi bor xodimlar | nima yetishmaydi, shart bo'yicha filtr |
| Guruh → PRBC bo'limi | qaysi guruh qaysi bo'limga mos (guruh bo'limi amali shu bo'yicha) |
| Jurnal | har tekshiruv va o'zgarish, «Ortga qaytarish» tugmasi |

## Raqam boshqa akkauntga bog'langan (Telegram bog'lash)

**Belgi.** Xodim PRBC botida (yoki ilovadagi «Complete your profile» ekranida) «📱 Поделиться номером» ni bosadi va
oladi: *«⚠️ Этот номер привязан к другой учётной записи PRBC. Обратитесь к администратору.»* / *«This number belongs
to another PRBC account»* — va shu skrinshot yoki matnni support guruhiga yozadi.

**Sabab.** Xodim 1C ga kiritilgach PRBC Kadrlar moduli unga akkaunt ochadi (**A**: login `hr_…`, belgisi 1C,
«Kutilmoqda», Telegram bog'lanmagan, Kirish telefoni — 1C dagi raqam). Xodim keyin PRBC botiga o'zi kirsa — PRBC
yangi bo'sh akkaunt ochadi (**B**: login `tg_<telegram id>`). B ga raqam yozilmoqchi bo'lganda u A da band bo'ladi.

**Bot nima qiladi.**
1. Savolni taniydi (rus / ingliz / o'zbek matn yoki skrinshot). Bu savol «yangi tochka» savolidan oldin tekshiriladi.
2. B ni savol bergan xodimning Telegram ID si bo'yicha, A ni raqam (bo'lmasa F.I.Sh.) bo'yicha topadi, A ga
   bog'langan 1C xodimini `/hr/persons/` dan oladi. Skrinshotni boshqa odam (ROP, supervayzer) yuborgan bo'lsa —
   raqam bo'yicha A topilgach, B shu xodim ismli Telegram'li akkaunt sifatida topiladi (so'ragan odamniki emas).
   **Ikkala akkaunt topilmasa va skrinshotda raqam yo'q bo'lsa** — bot taxmin qilmaydi: xodimning telefon raqami va
   F.I.Sh.ni so'raydi (bir marta); javob savolga qo'shilib, qayta tekshiriladi. Avtomatik amallar o'chiq bo'lsa ham —
   aniq natija (nima topildi, nima qilish kerak) javobda, savol mutaxassisga (vazifa bilan).
3. Xavfsizlik shartlarini tekshiradi — **hammasi** bajarilsagina o'zgartiradi:

| # | Shart | Bajarilmasa |
|---|---|---|
| G1 | Raqam — xodimning o'zi (bot shaxsiy chatida «📱 Raqamni yuborish» tugmasi orqali o'z kontaktini yuborgan) | qayta so'raydi (3 martagacha), keyin mutaxassisga |
| G2 | A da Telegram bog'lanmagan | mutaxassisga |
| G3 | A — 1C dan kelgan va «Kutilmoqda» (ishlatilmagan) | mutaxassisga |
| G4 | A ga bog'langan 1C xodimi ishlaydi (bo'shatilmagan) | mutaxassisga — raqam boshqa odamga o'tgan bo'lishi mumkin |
| G5 | B bo'sh: 1C ga bog'lanmagan, 30 kundan yangi, faqat Employee roli | mutaxassisga |
| G6 | Raqam bo'yicha faqat bitta akkaunt | mutaxassisga |
| G7 | A va B dagi ism bir odamniki (sozlamada o'chirsa bo'ladi) | mutaxassisga |

4. Amallar yoqilgan bo'lsa (pastda), tartib bilan bajaradi va har qadamdan keyin PRBC'dan qayta o'qib tekshiradi:
   1C xodimini A dan uzish → A dagi Kirish telefonini **bo'shatish** (raqam buzilmaydi, eski qiymat jurnalda) → 1C
   xodimini B ga bog'lash → (ixtiyoriy) B ga raqamni yozish → (ixtiyoriy) bo'sh A ni bloklash. Biror qadam xato
   bersa — qilinganlari teskari tartibda qaytariladi, yarim holat qolmaydi, savol mutaxassisga o'tadi.
5. Javob guruhda (va bot shaxsiy chatida): «Akkauntingiz 1C ma'lumotlaringiz bilan bog'landi ✅ PRBC ilovasini to'liq
   yopib qayta oching» va nima qilingani. B ga raqam yozish o'chiq bo'lsa — «PRBC botida «📱 Поделиться номером» ni
   qayta bosing».

**Standart holat.** Hamma amallar **o'chiq**: bot A/B ni topadi, G2–G7 natijasini va admin nima qilishi kerakligini
yozadi, savol mutaxassisga o'tadi (kartochkada F.I.Sh., Telegram ID, raqam, A va B havolalari). Raqam so'ralmaydi —
xodimni ortiqcha bezovta qilmaslik uchun raqam faqat uchala asosiy amal yoqilganda so'raladi.

**Raqam qanday olinadi.** Guruhdagi javobda «📱 Raqamni yuborish» tugmasi bor — u bot shaxsiy chatini ochadi, u yerda
Telegram'ning «raqamni yuborish» tugmasi chiqadi (raqam Telegram'dan o'zi olinadi). Boshqa odamning kontakti
(forward) qabul qilinmaydi. Skrinshotdagi raqam faqat qidirish uchun — tasdiqlangan hisoblanmaydi.

### Amallar (panel → Yangi tochka ruxsatlari → «Raqam boshqa PRBC akkauntiga bog'langan»)

| Amal | Nima qiladi | Ortga qaytarish |
|---|---|---|
| 1C xodimini eski akkauntdan uzish | `/staff` dagi «Bog'lanishni uzish» | qayta bog'lanadi |
| Eski akkauntdagi raqamni bo'shatish | Kirish telefoni tozalanadi | eski raqam qaytariladi |
| 1C xodimini yangi akkauntga bog'lash | 1C ma'lumotlari B ga o'tadi | uziladi |
| Yangi akkauntga raqamni yozish (ixtiyoriy) | tasdiqlangan raqam B ga | eski qiymat |
| Bo'sh eski akkauntni bloklash (ixtiyoriy) | A bloklanadi (o'chirilmaydi) | qayta yoqiladi |

Asosiy uchta amal **birga** yoqilgandagina bot o'zgartiradi (bittasi o'chiq bo'lsa — faqat aniqlaydi). Ortga
qaytarishni teskari tartibda bajaring: avval «yangi akkauntga bog'lash», keyin «raqam», keyin «uzish».

**Sozlamalar:** «Bot shu savolni tekshiradi» (standart yoqiq — o'chirilsa odatdagi javob), «Ism tekshiruvi qat'iy (G7)»
(standart yoqiq).

**Panelda:** *Bitta odamni tekshirish* (F.I.Sh. / telefon / PRBC id → A, B va G2–G7), *Sinov rejimi* (Telegram ID yoki
F.I.Sh. + raqam → bot javobi va amallar, PRBC o'zgarmaydi), *Nazorat* — bir xil F.I.Sh. li «1C, Kutilmoqda,
Telegramsiz» va «tg_, 1C siz» akkauntlar ro'yxati (har nazoratda, faqat hisobot).

**Admin qo'lda (bot to'xtasa):** `prbc.uz/staff` → xodim → «Bog'lanishni uzish» (A dan) → `settings?tab=users` da A
ning Kirish telefonini tozalash → 1C xodimini B akkauntga bog'lash → xodim botda raqamni qayta yuboradi. Raqamni
«yarmini o'chirib» buzmang.

**Tekshirilmagan.** Amallar real PRBC'da hali sinalmagan (endpointlar prbc.uz sahifasi va API sxemasidan olingan).
Birinchi marta yoqishdan oldin «Sinov rejimi» da bitta xodimni tekshiring va jurnalni kuzating; ayniqsa PRBC Kirish
telefonini bo'sh qiymatga o'zgartirishga ruxsat beradimi — bermasa bot hammasini qaytaradi va mutaxassisga o'tadi.

## PRBC orqali kirish (panelga)

Panelga (foydali.stargroup.uz, foydali.xisobchim.uz) PRBC akkaunti bilan kirish mumkin. Kirish sahifasida tablar:

| Tab | Qanday |
|---|---|
| **PRBC** | prbc.uz'ga qaysi telefon (yoki login) va parol bilan kirsangiz, shu. Parolni PRBC'ning o'zi tekshiradi, bizda saqlanmaydi |
| **Telegram** | QR kodni telefon kamerasi bilan skanerlang yoki «Telegram'da ochish»ni bosing. @prbc_bot ochiladi, «Tasdiqlash»ni bosing. Tasdiq 5 daqiqa kutiladi, keyin «Qayta boshlash» |
| **Panel logini** | Panelning o'z login-paroli (administrator, filial inventarizatsiya loginlari) — avvalgidek |

PRBC'da Google kabi «OAuth» yo'naltirish xizmati yo'q. Shu ikki usul (parol va Telegram tasdig'i) PRBC beradigan hamma kirish usullari.

**Kim kira oladi.** Faqat PRBC'da ro'yxatdan o'tgan va **faol** xodim. Quyidagi hollarda kirish rad etiladi:
- PRBC akkaunti o'chirilgan yoki onboarding tugamagan (PRBC sababi ko'rsatiladi);
- PRBC kadrlarida «bo'shagan» deb belgilangan;
- panel akkaunti o'chirilgan.

**Qaysi panel akkauntiga kiradi** (tartib bilan):
1. PRBC kadri bog'langan akkaunt. Bog'lashning ikki yo'li bor:
   - administrator: Foydalanuvchilar → «PRBC kadri»;
   - foydalanuvchining o'zi: Sozlamalar → **Profil** → «PRBC akkaunti» → **Bog'lash** (telefon + parol yoki Telegram).
2. Bog'lanmagan akkaunt, agar telefon (yagona) **va** ism-familiya PRBC'dagiga mos kelsa. Shu akkaunt avtomatik bog'lanadi.
3. Telefon yoki ism mos, ikkinchisi mos emas — kirish to'xtaydi: «Avval panel login-parolingiz bilan kirib, Profil → PRBC
   akkauntini bog'lang». Shu tufayli bir odamga ikkinchi akkaunt ochilmaydi.
4. Panelda umuman yo'q PRBC xodimiga **yopiq akkaunt** ochiladi (login `prbc<id>`, parolsiz). Hech qaysi modul ochiq emas
   («Sizga hali hech qaysi modul berilmagan»), modullarni administrator Foydalanuvchilar sahifasida beradi.

**Xavfsizlik.** Telegram usulida QR'dagi kod boshqa odamga kirish bermaydi: tasdiqni faqat shu brauzer oladi. Bitta IP
manzildan parol 8 marta noto'g'ri terilsa, 15 daqiqaga bloklanadi. PRBC tekshiruvidan keyin PRBC sessiyasi darhol yopiladi,
bizda PRBC tokeni qolmaydi.

## Sozlamalar

PRBC sozlamalari sahifasi:

| Sozlama | Hozir | Izoh |
|---|---|---|
| Telefon, parol, manzil | administrator akkaunti | Parol shifrlangan; "Ulanishni tekshirish" — qaysi manbalar ochiq |
| Sinxronlash (daqiqa) | 30 | 1C xodimlari |
| Standart loyiha | 36 «STAR GROUP \| IT Поддержка» | Guruhga bog'lanmagan savollar |
| Standart ijrochilar | Xusniddin | Oxirgi zaxira; ism bo'yicha qo'shiladi, ✕ — olib tashlash |
| Kuzatuvchilar | faqat siz (ulangan akkaunt) | Qo'shimcha odam — ism bo'yicha; Kamoliddin aka 11.12 dan olib tashlangan |
| Zaxira mas'ulni kuzatuvchi qilish | o'chiq | Yoqilsa — Support'dagi toifa zaxira mas'uli ham kuzatuvchi |
| Telegram → PRBC moslash | `it_stargroup=167, stargroupsaid=51, jo6777=48, timurdoskabilov=49, ganiyevxusniddin=167` | |
| Bo'shaganni avtomatik belgilash, qurilmalar ro'yxati | yoqiq | |
| PRBC'da bajarildi — savol hal bo'ldi | yoqiq | |
| Guruhga "vazifa ochildi" / "bajarildi" javobi | o'chiq / yoqiq | |
| Savol fayllarini biriktirish | yoqiq | |
| Mijoz holatini PRBC'dan tekshirish | yoqiq | |
| **Vazifa nazorati:** muddat, ustuvorlik, ish soatlari va kunlari | 10 daq, High, 09–18, Du–Sha | |
| Odamga uzatilgan har savolga vazifa | yoqiq | Support sozlamasi bilan bir xil |
| Savol holati vazifaga o'tadi | yoqiq | |
| Muddat o'tsa — ogohlantirish | yoqiq | |
| **Panelga PRBC orqali kirish** | yoqiq | Kirish sahifasida PRBC (telefon + parol) va Telegram tablari |
| **Yangi PRBC xodimiga akkaunt ochish** | yoqiq | Panelda yo'q xodimga yopiq akkaunt; o'chiq bo'lsa, faqat bog'langanlar kiradi |
| **Guruh → loyiha** jadvali | har guruh | Vazifa (yoqiq/o'chiq), loyiha, ijrochi (avto yoki tanlangan); eski guruhlar belgilangan |

## Muammolar

| Belgi | Sabab va yechim |
|---|---|
| PRBC orqali kirishda «PRBC akkaunti hali faollashtirilmagan» | Xodim PRBC'da onboarding'dan o'tmagan (tashkilot/lavozim berilmagan). PRBC administratori faollashtiradi |
| «Panelda sizga o'xshash akkaunt bor, lekin u PRBC'ga bog'lanmagan» | Panel login-paroli bilan kirib, Profil → PRBC akkaunti → Bog'lash. Yoki administrator Foydalanuvchilar → «PRBC kadri»ni tanlaydi |
| PRBC orqali kirgan xodim bo'sh sahifa ko'radi | Unga yangi yopiq akkaunt ochilgan. Administrator Foydalanuvchilar'da modul beradi yoki xodimning PRBC kadrini mavjud akkauntiga bog'laydi |
| «Bu PRBC akkaunti boshqa panel foydalanuvchisiga bog'langan» | Bitta PRBC akkaunti bitta panel akkauntiga. Administrator eski akkauntdagi «PRBC kadri»ni olib tashlaydi |
| "Worker ishlamayapti" | `foydali-prbc` servisi to'xtagan — Servislar markazidan qayta ishga tushiring |
| Vazifa ochilmadi | Guruhda vazifa o'chiq / eski guruh / savol aniq emas; Vazifalar nazoratida "vazifasiz savollar" bo'lsa — "Hammasiga vazifa ochish" |
| Ijrochi noto'g'ri | Toifa mas'ulini (Support sozlamasi) yoki guruh ijrochisini (jadval) to'g'rilang |
| Status o'zgarmadi | PRBC rad etgan bo'lishi mumkin — nazoratda ⚠ sababi |
| Bot «yangi tochka» savoliga tekshiruv yozmadi | Panelda kalit o'chiq / PRBC javob bermadi (bot odatdagidek javob beradi) / xodimning Telegram'i PRBC'ga bog'lanmagan — bot «foydalanuvchi topilmadi» deb mutaxassisga uzatadi |
| «Raqam boshqa akkauntga bog'langan» — bot hal qilmadi | Javobda ❌ bo'lgan shart (G1–G7) sababi; amallar o'chiq bo'lsa — admin qo'lda (yuqoridagi bo'lim). Jurnalda xato bo'lsa — o'zgarishlar avtomatik qaytarilgan |
| Pozivnoy biriktirilmadi | Jurnalda sababi: boshqa xodimda (supervayzer bilan aniqlang), 1C ro'yxatida yo'q (Integratsiyalar → «Ma'lumotnomalarni yangilash», bo'lmasa 1C mas'uli) |
| PRBC "Request was throttled" | PRBC so'rovlarni vaqtincha cheklagan — tizim keyingi aylanishda qayta uradi |

## «Account is disabled» — akkaunt to'xtatilgan

Xodim PRBC botiga kira olmay «Sign-in failed · Account is disabled» ni ko'rsa va support guruhiga yozsa, bot (faqat o'qish):

1. Akkauntni topadi: skrinshot/matndagi raqam → so'ragan odamning Telegram'i (o'zi to'xtatilgan bo'lsa) → F.I.Sh.
   Hech biri bo'lmasa — bir marta raqam va F.I.Sh. so'raydi.
2. Yozadi: F.I.Sh., Telegram, bo'lim, holat, **qachondan** to'xtatilgan, **sabab** (PRBC `blocks`: administrator qo'lda,
   1C'da bo'shatilgan, guruhdan chiqqan, uzoq kirilmagan, takror akkaunt), akkaunt ochilgan sana.
3. 1C xodimi (Kadrlar) qaysi akkauntga bog'langanini tekshiradi: boshqa **faol** akkauntga bog'langan bo'lsa — «o'sha
   akkaunt (Telegram @…) bilan kiring»; 1C'da bo'shatilgan bo'lsa — «Kadrlar bo'limiga».
4. PRBC'da hech narsa o'zgartirilmaydi — qayta yoqish IT mutaxassisi qarori (vazifa ochiladi). Jurnal: `disabled_check`.

