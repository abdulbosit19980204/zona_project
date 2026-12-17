# O'zgarishlar tarixi

> Tizimga kiritilgan o'zgarishlar — eng yangisi tepada. Har deploy bilan shu yerga yoziladi.

## 2026-12-17

- **«Мани саволим нима булди?», «Нима килиш керак?» — o'sha ochiq savolga.** Agent o'z savolining holatini so'rasa («Мани саволим нима
  булди?», «Что с моим вопросом?») yoki faqat «Нима килиш керак айтинглар?» / «Что делать?» deb yozsa, bot endi «savolingiz mazmuni
  ko'rinmayapti» deb so'ramaydi va shu matn sarlavhali yangi vazifa ochmaydi. Xabar agentning 48 soat ichidagi ochiq savoliga
  qo'shiladi, mas'ulga eslatma ketadi. 17.12 da 2 ta shunday holat bo'lgan (TASK-4051, TASK-4072).
- **Boshqa ekran moderatsiya deb javob olmaydi.** Skrinshot tashqi ko'rinishi bo'yicha «nuqta moderatsiyaga yuborildi» ekraniga
  o'xshab qolsa-yu, ekrandagi matnda moderatsiya so'zi bo'lmasa (masalan, buyurtma «Итог», «Заказы», «Визиты» ekrani), endi
  moderatsiya javobi berilmaydi. Oxirgi 60 kunda 6 ta shunday noto'g'ri javob bo'lgan (17.12 da 2 tasi — Urganch K3).
- **«iwlamayapti» — «ishlamayapti».** «Alpen gold skidka iwlamayapti namangan k3» kabi savolda endi aksiya kartasi (aksiya / tovar /
  hudud) chiqadi.
- **«sikidka», «skitka» — aksiya savoli.** Agentlar «skidka» ni ko'pincha «sikidka», «skitka», «сикидка», «скитка» deb yozadi. Bunday
  savol avval «Zakaz» toifasiga tushib qolardi (masalan, 17.12 «kursanda sikidka bormmi?» + «Zakaz ursak sikidka bermayapdi»), aksiya
  kartasi (aksiya / tovar / hudud) chiqmas edi. Endi bu shakllar ham aksiya deb taniladi. Oxirgi 60 kunda shunday 8 ta savol bo'lgan,
  3 tasi noto'g'ri toifaga tushgan.

## 2026-12-16

- **Boshqa odamning «hali hal bo'lmadi» xabari — o'sha savolga.** Supervayzer yoki boshqa agent savol zanjiridagi xabarga reply qilib
  «До сих пор не решили», «Кто-то может решить? Вопрос висит с утра», «javobsiz qoldi, hal qiberila» deb yozsa, bot endi «savolingiz
  aniq emas» deb so'ramaydi. Shikoyat matni sarlavhali yangi vazifa ham ochilmaydi. Xabar o'sha savolga va uning vazifasiga qo'shiladi
  (Done bo'lsa — qayta ochiladi), guruhda mas'ulga eslatma chiqadi. 16.12 da 4 ta shunday holat bo'lgan (TASK-4012, 4023, 4024, 4028).
- **Qayta murojaat javobi aniqlashtirildi.** «🔁 TASK-… qayta ochildi — mas'ul …» javobida endi vazifa ijrochisi yoziladi (avval yangi
  savolga mos standart yozuvning mas'uli — «Pro-target» chiqib qolgan edi). ProTarget'dagi yangi nuqta moderatsiyasi skrinshoti
  («… отправлена на модерацию») zakaz deb emas, yangi nuqta deb aniqlanadi va boshqa mavzudagi vazifaga bog'lanmaydi.
  «Акция чкмиябти» kabi imlo bilan yozilgan «aksiya chiqmayapti» ham aksiya so'rovi deb tanilib, kartasi tuziladi (30728 → Alpen Gold).

## 2026-12-15

- **Claude ilovasidan ma'lumot (AI sarfi, agent 1.5.0).** Agent desktop ilovaning o'zidan ham o'qiydi: ilova versiyasi va sozlamalari
  (Remote Control, rejalashtirilgan vazifalar, Cowork, connector'lar), har ilova sessiyasining sarlavhasi, modeli, turn soni,
  rejalashtirilgan vazifa nomi, xato / limit, ishlatilgan connector'lar va kompyuter boshqaruvi. Profilda yangi «Claude ilovasi» tabi:
  jami, model va rejalashtirilgan vazifa bo'yicha jadval, sessiyalar ro'yxati (token / $ — Claude Code logidan). Agent o'zi yangilanadi;
  faqat o'zgargan fayl o'qiladi. Prompt, javob va kalitlar yuborilmaydi; chat tokenlari kompyuterda yo'q (faqat foizda).
- **«AI sarfi» hammaga ochiq.** Har bir foydalanuvchi, shu jumladan PRBC orqali kirgan yangi akkaunt, «Mening AI sarfim»ni
  (o'z qurilmalari va sarfi) ko'radi. ««AI sarfi» moduliga ruxsatingiz yo'q» xatosi endi chiqmaydi. Hamma qurilmalar va
  akkauntlar faqat administratorda qoladi. Bu ochiqlik boshqa modullarga yoki umumiy API'larga ruxsat bermaydi.
- **Aksiya bo'yicha ommaviy holat (AN76 a).** Bir guruhda bir aksiya («200+43» / «14,95%» + brend) bo'yicha xodim javob bergan bo'lsa
  (MDLZ: Saidabror 12:18 «Limit tugagan»), keyingi savollarga bot o'sha javobni beradi, yangi vazifa ochilmaydi (birinchisiga takror),
  bajarilgan vazifa qayta ochilmaydi. Yangi sozlama: «Ommaviy holat: aksiya javobi (soat)», standart 24, 0 — o'chiq.
- **Ommaviy holat e'loni (AN76 b).** Panel → Sozlamalar → Javob berish → «Ommaviy holat e'lonlari»: kalit so'zlar + javob + guruhlar +
  tugash vaqti — muddat ichida mos savolga bot e'lon matnini beradi, vazifa ochilmaydi, hisoblagich yuradi. Xodimning uzun e'loni
  («Уважаемые …») admin chatiga «Ommaviy holat qilib qo'yilsinmi?» tugmasi bilan keladi — tugma o'chiq qoralama ochadi.
- **Aksiya kartasi to'g'ri ajratiladi (AN77).** «200+43 · Alpen Gold · Янгиюль К2», «14,95% · Юбилейное · Наманган К-2» (oldin
  «Акция: не указано · Товар: na alpin», «95% Yubiley»).
- **Javobsiz savol navbatchiga (AN78).** Mas'ulsiz, vazifasiz va javobsiz uzatilgan savol 30 ish daqiqasidan keyin: ichki egasi —
  vazifa; Pro-target — guruhda @ eslatma + admin kartasi (vazifasiz); egasi yo'q — navbatchi (Xusniddin) ga `orphan:` vazifa.
- **Yopilgan vazifadan keyin qayta murojaat (AN67 d) va ochiq vazifa takrori (AN54 i).** 48 soat ichida bajarilgan vazifa mavzusida
  yana yozilsa — ko'rsatma emas, «TASK-… qayta ochildi»; ochiq vazifa (2 soat) — ikkinchi vazifa yo'q. Xodim aniqlashtirgandan keyin
  15 daqiqa ichidagi qisqa ma'lumot (INN + nom) — yangi savol emas. Vazifa bajarilganda muallifning keyingi javobsiz savollari ham
  tasdiqqa olinadi.
- **PRBC vazifa sarlavhasi (AN79).** Matnsiz rasmda «Skrinshot: <guruh>» o'rniga vazifa nomi yoki ekran nomi + nuqta kodi.
- **Javob vaqtini o'lchash (PM 15.12).** «send» ichida Telegram tarmog'i (s_net), kutish (s_wait) va chaqiruvlar soni (s_calls)
  alohida yoziladi; rasmli javobni tahrirlash 15 s ichida (oldin cheksiz kutishi mumkin edi). Xodim javoblari namunalari keshi
  har xodim javobida to'liq qayta qurilmaydi (faqat yangilari qo'shiladi).
- **PRBC: bot qayta ochgan vazifa botda ham ochiq; jamoa kontakti ijrochi sifatida taniladi** (TASK-3816, TASK-3434).

- **Panelga PRBC orqali kirish.** Kirish sahifasida uchta tab bor:
  - **PRBC** — prbc.uz telefon (login) + parol;
  - **Telegram** — QR yoki «Telegram'da ochish» → @prbc_bot'da «Tasdiqlash»;
  - **Panel logini** — avvalgidek.

  Faqat PRBC'da faol xodim kiradi. U bog'langan panel akkauntiga kiradi (Profil → «PRBC akkaunti» → Bog'lash, yoki
  administrator «PRBC kadri»ni tanlaydi). Panelda yo'q xodimga yopiq akkaunt ochiladi, modullarni administrator beradi. Parol
  va PRBC tokeni bizda saqlanmaydi. PRBC sozlamalarida ikkita yangi kalit bor: «Panelga PRBC orqali kirish» va «Yangi PRBC
  xodimiga akkaunt ochish».

- **Deploy: panel ko'tarilmasa — o'zi qayta yaratiladi.** 15.12 16:28–16:42 da panel 502 berdi (pm2 eski jarayonni
  to'xtata olmadi, yangisi ishga tushmadi; API va bot ishlab turdi). Endi setup `foydali-frontend` ni qayta ishga tushirgach
  3020-portni tekshiradi; javob bo'lmasa faqat shu jarayonni o'chirib, qayta yaratadi.
- **Guruhdan agent ochgan PRBC vazifasiga ijrochini bot qo'yadi (AN39 d–g).** Matnda @ichki xodim bo'lsa — o'sha xodim, bo'lmasa
  toifa mas'uli (aksiya → Saidabror); bir muallifning 10 daqiqa ichidagi o'xshash vazifasi bekor qilinib, asosiysiga izoh
  yoziladi; Pro-target ishi (lokatsiya, vizit) — ijrochisiz, ertalabki hisobotda alohida «Pro-target uchun» ro'yxati. Guruhga
  bog'langan loyihadagi vazifalar (COSMOPROF ROP) ham endi ko'riladi.
- **Jamoa kontakti PRBC'da ism bo'yicha topiladi (AN52).** «@Alisher_1c_prog» ga ochiladigan vazifa endi Alisherning o'ziga
  (oldin — mavzu mas'uli Saidabror'ga); savol o'z vazifasiga takror bo'lib yozilmaydi.
- **«Vazifasiz ichki ish» — Pro-target qilgan ish kirmaydi (AN51).** Xodim faqat «@Guzel_Taipova» deb yo'naltirgan yoki savolni
  Pro-target xodimi yopgan bo'lsa, savol ichki xodimga yozilmaydi.
- **PRBC'da qayta ochilgan vazifa botda ham ochiq; ijrochi almashsa — botda ham; «kim yopdi» (AN56).** Bot yopgan vazifa endi
  «bot (savol hal bo'ldi)», egasining nomi emas; ijrochilar jadvalida «Boshqa yopgan» ustuni, o'rtacha vaqt — faqat ijrochi o'zi
  yopganlardan.
- **«Xato» faqat bot javobida (AN55).** «Qabul qilindi / javob beradi» ostidagi ⚠️ — «uzatish / mas'ul noto'g'ri», panel «Xato»
  soniga kirmaydi, kartada alohida ko'rinadi. Panel «Bot hal qildi» soni bosh sahifa bilan bir xil hisoblanadi.
- **Nuqtani o'chirish so'rovi rasm bilan — rasm bo'yicha javob emas (AN58).** Standart tasdiqlanguncha savol odamga, vazifasiz; takror
  savolga xodim belgisi yangi vazifa emas, mavjud vazifaga izoh.
- **Rasm yuklash va OCR muddatli (AN59, AN53).** Rasm 8 s (matnli savol) / 20 s ichida yuklanadi, izohsiz rasmda OCR ko'pi bilan 10 s —
  tanilgan ekran yoki qizil yozuv bo'lsa javob kutmaydi. Sekinlik sababi (yuklash, tanish, AI tayyorlovi) savol o'lchovida.
- **Javob Telegram'ga tezroq yetadi (AN40 (3), (4)).** Javob yuborish 5 s × 2 urinish (oldin 12 s × 2–3), Telegram'dan xabar olish
  so'rovi 12 s da yangilanadi (oldin 28 s). Tezlik panelida PRBC / 1C tekshiruvlari vaqti alohida qator — «Yuborish» endi faqat Telegram.
- **Bot ulushi — faqat yuborilgan va «xato» bo'lmagan javoblar (AN61).** Yuborilmagan qoralama va «xato» belgilangan javob «bot hal qildi» ga kirmaydi; bosh sahifa va ertalabki hisobotda alohida qator.
- **PRBC «net::ERR…» xatosi — Xusniddinga, «server» emas (AN63).** Mini-ilova yuklanmagan ekran kirish toifasiga o'tadi.
- **Zakazni o'chirish so'roviga qoldiq javobi berilmaydi (AN65).** Savol mas'ulga o'tadi.
- **«Заполните профиль» ekrani — standart bo'yicha, vazifasiz (AN69).** Standart bazaga qo'shilgach ishlaydi.
- **«PRBC yuklanmadi» — bitta hodisa vazifasi (AN74).** «Не удалось загрузить PRBC / ERR_CONNECTION_RESET» 30 daqiqa ichida bir nechta agentda — bitta vazifa, keyingilari unga takror.
- **Moderatsiyani kutayotgan nuqtaga vazifa yo'q (AN72 (a)).** «Moderatsiyaga yuborildi» javobidan keyin 60 daqiqa ichida «hali ko'rinmadi» — kartada «(1C tomoni)» qisman belgisi bo'lsa ham Saidabrorga vazifa ochilmaydi.
- **Hisob vazifasi ijrochisi — javob bergan xodimning o'zi (AN73).** Toifasiz savolga Saidabror javob bersa, vazifa endi Xusniddinga emas, Saidabrorga; umumiy IT support akkaunti javobida — avvalgidek.
- **Hisob vazifasi yopilishi — «hal bo'ldi» emas (AN75).** Xodim guruhda javob bergani uchun yopilgan `answered:` vazifa savolni yopmaydi: savol egasidan «hal bo'ldimi?» so'raladi, «hal bo'lmadi» — vazifa qayta ochiladi.
- **Aniqlashtirilgan savol vazifasiz qolmaydi (AN50).** Ichki xodim aniqlashtirgan savol 30 daqiqadan keyin ham ochiq va vazifasiz bo'lsa — o'sha xodimga vazifa (`clarified:`). Tashqi jamoa aniqlashtirgan yoki agent yopgan bo'lsa — yo'q.
- **Ochiq vazifa bor muammo — qisqa javob, vazifa bitta (AN57).** Agentning 24 soat ichidagi xuddi shu muammosi vazifasi ochiq bo'lsa, bot ko'rsatmani qayta yozmaydi; faqat «Код: UZ-…» xabari so'ralgan kodga javob; PRBC'da ochiq vazifaning bot yozuvi «yuborildi»ga qaytadi.
- **Ommaviy holat (AN57).** Bir guruhda bir standart bo'yicha 60 daqiqada 3+ savol — bitta vazifa, qisqa «ommaviy holat» javobi. Sozlamalar → Bot va guruhlar: oyna va son (0 — o'chiq).
- **Support bot — begona rasm savolga yopishmaydi (AN71).** Boshqa agentning reply rasmi alohida savol; vazifaga faqat savol egasining
  qo'shimchasi; aksiya matnli savol moderatsiya ekrani bilan yopilmaydi.
- **Aksiya yozuvi faqat rasm o'xshashligi bilan tanlanmaydi (AN68).** «Визиты» ekrani matnsiz — aniqlovchi savol, Saidabrorga vazifa yo'q.
- **PRBC jonli tekshiruvi uzatgan savol — login, Xusniddin, darhol vazifa (AN54).**
- **«Когда решите?», «javob berilmadi» — ochiq savolga (AN67, AN60).** Yangi savol emas: o'sha savolga, mas'ulga eslatma, vazifa bo'lmasa —
  ochiladi; «hal bo'lmadi» dan keyin 30 daqiqada shu mavzuda qayta yozish ham.
- **@ichki xodim — Pro-target toifasida ham vazifa o'sha xodimga (AN62); qabul qilgan xodim — ijrochi (AN66).**
- **Inglizcha yetkazish marshruti xatosi — 2371 standarti (AN60).** «Delivery routes … warehouse mapping» ekrani endi to'g'ri taniladi.
- **Bot so'ragan ma'lumot muddati — jurnalda (AN64).** Muddati o'tgan har `ask` savoli bot jurnaliga yoziladi.
- **Uzatilgan savoldan keyingi «aloo», ism / telefon, @xodim — o'sha savolga (AN54).**
- **Ichki xodim Pro-target savoliga aniqlovchi savol bersa — unga vazifa (AN54).** Xodim savolni qabul qilgan hisoblanadi.
- **«Ошибка 95: обратитесь к вашему администратору» — Saidabrorga, bitta vazifa (AN62).** 174 berilmaydi; bir necha agentda
  10 daqiqa ichida shu xato — bitta vazifa, qolganlari takror («N agentda»).
- **Ish Pro-target'ga yo'naltirilsa — vazifa «yo'naltirildi» bilan yopiladi, savol ochiq (AN62).** «Lokatsiya noto'g'ri» — vizit.
- **«Vazifasiz ichki ish» to'liqroq (AN54).** Mas'ulsiz uzatilgan savol, 30 daqiqalik javobsiz qoralama va xodim javob bergan
  Pro-target toifali savol ham ko'rinadi; bir agentning bir xil PRBC akkaunt savollari — bitta vazifa.
- **«Заказ остался в Корзине» faqat savat belgisi bilan (AN60).** Bir agentning 24 soatdagi bir xil ekrani — bitta vazifa.
- **Har savol natijasi bot jurnalida (AN71).** Qayta ishlovda birinchi o'lchov saqlanadi.

## 2026-12-14

- **AI sarfi — 500 xatosi tuzatildi.** Desktop'dan faqat id bilan kelgan akkaunt keyin Claude Code'da korporativ email bilan kelganda server
  yiqilib, o'sha kompyuterning sarfi 13.12 dan rad etilardi (Ulug'bek); endi yozuvlar o'zi birlashadi, agent qolgan soatlarni qayta yuboradi.
- **AI sarfi — akkaunt qayerda ko'ringan.** Har akkauntda: qaysi kompyuter, egasi, manba (Claude Code / desktop / foiz / tarix / log), IP,
  birinchi va oxirgi marta; email'i noma'lum akkauntga emailni to'g'ridan-to'g'ri yozish mumkin.

## 2026-12-11

- **PRBC: bot vazifasida kuzatuvchi — faqat administrator.** Kamoliddin aka bot ochadigan vazifalarga endi kuzatuvchi
  qilinmaydi (mavjud sozlamadan olib tashlandi, o'zgarish PRBC jurnalida). Toifaning zaxira mas'uli ham standartda
  kuzatuvchi emas — PRBC → Sozlamalar'da alohida kalit bilan yoqiladi.
- **PRBC sozlamalari: mas'ul va kuzatuvchilarni ism bo'yicha boshqarish.** «Standart ijrochilar» va «Kuzatuvchilar»
  maydonlarida ID yozish o'rniga — odamlar ro'yxati: ism bo'yicha qidirib qo'shish, ✕ bilan olib tashlash; ulangan
  akkaunt egasi «siz» belgisi bilan ko'rinadi.

## 2026-12-09

- **Telegram va PRBC — IPv4 (AN40).** Server IPv6 ulanishi har 9–13 daqiqada uzilib, bot xabarlari 13–36 s kechikardi; endi bu ikki
  xizmat faqat IPv4 orqali. Qurilmalar jadvalida desktop ilovada kirilgan akkaunt ham ko'rinadi («Desktop: …»).
- **AI sarfi — faqat desktop ishlatadigan kompyuter va «Nimaga sarflanyapti» izohi (agent 1.4.1).** Claude Code'ga kirilmagan kompyuterda
  akkaunt desktop ilovasidan olinadi; email'i noma'lum («uuid:…») akkauntni kartada ro'yxatdagi yozuvga birlashtirish. «Nimaga sarflanyapti»
  kartasida har tur (oddiy suhbat, subagent, skill, MCP, plugin) nimani o'z ichiga olishi yozildi.
- **AI sarfi — xodim ishtirokisiz to'liq yig'ish (agent 1.4.0).** Claude desktop ilovasidagi sessiyalar (uzun yo'lli loglar — Windows'da
  o'qilmay qolardi) endi o'qiladi va aniq o'z akkauntiga yoziladi; desktop'ning haqiqiy haftalik / 5 soatlik foizi o'zi keladi; agent o'zini
  yangilaydi va oxirgi 30 kunni qayta o'qiydi.
- **AI sarfi — akkaunt almashish tarixi va statistika.** Qaysi qurilmada qachondan qachongacha qaysi akkaunt ishlatilgani (qaysi akkauntdan
  o'tilgani, shu davrdagi sarf), har akkaunt bo'yicha (ishlatganlar, qurilmalar, faol soatlar, almashishlar, sessiyalar, token, $, foiz) va
  umumiy statistika.

## 2026-12-04

- **Dublikat kadrlarni birlashtirish (HR4).** PRBC → Xodimlar: administrator dublikatni tanlaydi, nima ko'chishini oldindan ko'radi
  va bitta tranzaksiyada birlashtiradi (o'chirilgan kadr nusxasi tarixda).
- **Telegram getUpdates — 8 + 20 s (AN40).** Davriy 13 s uzilishlar sababi (kech javob yoki osilgan ulanish) farqlanishi uchun HTTP chegarasi
  kengaytirildi; kech javob jurnalga `tg getUpdates kech`.
- **Pro-target standartli yetkazish / zakaz savoli — ichki xodimga vazifa yo'q (AN49).** Mos kelgan standart mas'uli Pro-target
  va agentda 1C tomoni dalili (zakaz raqami + 1C holati / kartada 1C izohi) bo'lmasa — mas'ul Pro-target, vazifa ochilmaydi
  (29347). «1C tomoni» belgisi endi faqat bot kartasidagi izohdan, standart javob matnidan emas.
- **Jonli AI — butun zanjir jami 8 s (AN10 (2)).** Oldin har modelga 8 s, zanjir 25 s gacha cho'zilardi (29344: AI 25,4 s, javob
  63 s). Endi zaxira modellar bilan birga jami 8 s, vaqt tugasa — mas'ulga uzatiladi. Matnli savoldagi rasmning to'liq OCR'i rasm yuklangan
  zahoti fonda boshlanadi va ko'pi bilan 3 s kutiladi (29344 da 10,9 s edi). `timing.d_ai_models` — har model urinishi.
- **AI sarfi agenti 1.3.1 — o'z-o'zini tekshirish.** Agent loglarni o'qishdan oldin signal va holat yuboradi (Claude papkasi, akkaunt,
  log fayllar soni, oxirgi xato); qurilma qatorida sarf nega kelmayotgani yoziladi. Bitta buzuq log fayl qolganlarini to'xtatmaydi, katta
  loglar 10 daqiqalik bo'laklarda o'qiladi, o'zini yangilash endi loglardan oldin. `CLAUDE_CONFIG_DIR` hisobga olinadi.
- Mas'uliyat kirishi yo'q foydalanuvchi brauzeri jonli yangilanishga bekorga ulanmaydi.
- **Kadr ma'lumoti bir manbadan (HR3).** Xodim 360°: «PRBC kadri» bo'limi (lavozim, bo'lim, tabel, telefon, holat — PRBC'dan) va
  bo'shagan kadr uchun «mas'uliyatlarini o'tkazing» ro'yxati; Mas'uliyat Xodimlar, Support → Xodimlar va inventar ro'yxatida PRBC
  lavozimi va qizil «Bo'shagan (sana)» belgisi. Lavozim PRBC'da o'zgarsa — keyingi kadrlar sinxronidan keyin hamma sahifada yangi.
- **PRBC kadri — a'zo, inventar xodimi, support kontakti (HR2, 2-qism).** Mas'uliyat xodimi oynasida, inventar xodimi oynasida va
  Support → Sozlamalar → Xodimlar jadvalida «PRBC kadri» tanlovi: lavozim / bo'lim / telefon (inventar va kontaktda F.I.Sh. ham, a'zoda
  email) kadrdan va har sinxronda yangilanadi; qo'lda o'zgartirilgani saqlanadi; a'zo ismi o'zgartirilmaydi. Huquq — modul darajasi.
- **Foydalanuvchi — PRBC kadri (HR2).** Sozlamalar → Foydalanuvchilar: har login PRBC kadriga bog'lanadi (qidiruv), lavozim / telefon
  kadrdan va sinxron bilan yangilanadi (qo'lda o'zgartirilgani saqlanadi); bo'shagan kadrga bog'langan faol login — ogohlantirish.
- **Kadrlar to'liq PRBC HR'dan (HR1).** Barcha kadrlar (983 ta) har 6 soatda PRBC HR'dan olinadi — lavozim, bo'lim, korxona, telefon,
  tabel, sanalar, holat; PRBC → Xodimlar sahifasida «Kadrlarni yangilash» tugmasi. Qo'lda bog'langanlarga tegilmaydi, dublikat yo'q.
- **Modullarga kirish — har modulda alohida daraja.** Sozlamalar → Foydalanuvchilar: har modul (endi Mas'uliyat platformasi ham)
  uchun Ruxsat yo'q / Ko'rish / Tahrirlash / To'liq. Belgilanmagan modul yopiq (menyu, sahifa, API); amaldagi foydalanuvchilarga
  hozirgi kirishlari aniq yozildi. Moduldagi «To'liq» butun tizim sozlamalarini bermaydi.
- **AI sarfi — akkaunt zaxiralari.** Bir akkauntga asosiy egasi va zaxira xodimlar; kartada 30 kunda kim qancha ishlatgani.
- **AI sarfi — aniq model va to'liq sarf.** «unknown» model yo'q (telemetriyaning faol vaqti shu soat modeliga yoziladi); qisman
  telemetriya bo'lgan soatda to'liq jurnal yo'qolmaydi (ko'proq sarfni ko'rgan manba olinadi); hisoblangan foiz 100% dan oshmaydi.
- **AI sarfi — haftalik foiz aniqroq.** Hisoblangan foiz endi oxirgi haqiqiy foizdan davom etadi (faqat keyingi sarf qo'shiladi);
  claude.ai «usage by product» ulush sifatida olinadi (Claude Code qismi = umumiy × ulush); qo'lda kiritishda ulushlar; haqiqiy foiz
  eskirsa ogohlantirish.
- **AI sarfi — haqiqiy tariflar va NDS.** Tarif rejasida claude.com/pricing narxlari (Pro, Max, Ultra, Team, Enterprise), NDS bilan narx
  (standart 12%, o'zgartiriladi), tavsiya — eng arzon yetadigan tarif. Loyiha / vosita qatorlarida egasining ismi.
- **Foydalanuvchiga modullar.** Sozlamalar → Foydalanuvchilar: har foydalanuvchiga ruxsat etilgan modullarni belgilash (menyu va API).
- **AI sarfi — akkauntlar.** Akkauntni qo'lda ro'yxatga olish (Sinovda / Faol / Yopilgan, kimga berilgani); telefon va claude.ai chat
  qismi foizda alohida, limit faqat Claude Code qismidan kalibrlanadi.
- **AI sarfi — rahbariyat hisoboti.** `/ai/report`: davr bo'yicha xodimlar, akkauntlar (obuna qiymati), nimaga / loyiha / model,
  qurilmalar, 12 oylik trend; Excel va chop etish. Bloklangan qurilmalar tarixi profil, xodimlar ro'yxati va hisobotda saqlanadi.
- **AI sarfi — qurilma egasi va profil analitikasi.** Egasiz qurilmaga ega taklifi va bir bosishda biriktirish, istalgan xodimni tanlash;
  xodim profilida erkin analitika (soat / kun / hafta, qurilma / model / akkaunt / loyiha / vosita) va akkaunt kartasi: haqiqiy foiz,
  hafta sarfi va limit, qurilmalar bo'yicha taqsimot (jami = akkaunt sarfi). Eski agentga «agentni yangilang» belgisi.
- **AI sarfi — bir nechta akkaunt va xodim profili (agent 1.3.0).** Akkaunt almashtirib ishlatilsa har akkaunt sarfi alohida (har xabar
  o'z akkauntiga); haqiqiy haftalik foiz Claude Code keshidan (desktop / VS Code'da ham), tarif turi o'zi aniqlanadi. Xodim profili:
  ochiq sessiyalar (real vaqtda), sessiyalar tarixi, skill, plugin, MCP, rejalashtirilgan vazifalar, hook, loyihalar. Agent faqat
  o'zgargan bo'limlarni yuboradi.
- **AI sarfi — bitta kompyuter bitta yozuv, haqiqiy limit, erkin analitika.** Kompyuter qayta ulansa yangi qurilma qo'shilmaydi; boshqa
  xodim ulasa — «egasini almashtirasizmi?» taklifi. Eski dublikatlar birlashtirildi (sarf 3 baravar sanalgan edi — tuzatildi). Haftalik
  foiz endi faqat akkauntning haqiqiy foizidan (status satri yoki claude.ai dan qo'lda kiritish) — taxminiy jadval olib tashlandi.
  Analitika: istalgan davr, soat / kun / hafta / oy, model / qurilma / akkaunt / xodim / loyiha / vosita bo'yicha, oldingi davr bilan
  solishtirish. Qurilmalar jadvali qayta qilindi: 24 soat / 7 / 30 kun sarfi, 14 kunlik grafik, qidiruv va filtr.
- **AI sarfi — akkaunt limiti, loyihalar, tarif rejasi.** Har akkauntning haftalik va 5 soatlik foizi (Claude Code status satridan),
  yangilanish vaqti va «shu sur'atda qachon tugaydi»; loyihalar va «nimaga sarflanyapti» (suhbat / subagent / skill / MCP) bo'yicha token;
  administrator uchun «Tarif rejasi» — kimga qaysi tarif. Asosiy ko'rsatkich — token (pul emas). Sahifa tashkilot xaritasini kutmasdan
  darhol ochiladi, har 30 soniyada yangilanadi; uz / ru / en. Agent 1.2.0: har 5 daqiqada, o'zini yangilaydi; qayta o'rnatilganda eski
  qurilma yozuvi o'zi bekor bo'ladi va tarix ko'chadi.
- **AI sarfi — xodim o'zi ro'yxatdan o'tadi.** `/register`: ism, korporativ email (standart @stargroup.uz), Telegram username, parol.
  Ro'yxatdan o'tgan xodim «Faqat AI sarfi» rolini oladi: faqat **o'z qurilmalari** sarfini ko'radi va o'zi «Qurilmani ulash» qiladi
  (`/my-ai`); boshqa bo'limlar yopiq — administrator Sozlamalar → Foydalanuvchilar'da rolni o'zgartirsa ochiladi.
- **Inventarga avtomatik bog'lash olib tashlandi.** Qurilma endi xodimga (sayt foydalanuvchisiga) bog'lanadi.
- **Qaysi Claude akkaunti ishlatilyapti.** Agent har yuborishda hozir kirilgan akkauntni aytadi — qurilmalar jadvalida «Claude akkaunti»
  ustuni. Akkaunt almashsa, o'sha soat ikki marta sanalmaydi. Agent 1.1.0.
- **AI sarfi — qurilmani ulash va panel.** Saytda «Qurilmani ulash»: bitta buyruq (Windows PowerShell yoki Mac Terminal) qurilmani ro'yxatdan o'tkazadi va darhol 30 kunlik sarfni yuboradi, keyin har 15 daqiqada; Claude Code telemetriyasi ham yoqiladi. Panel: kunlik grafik, soatlar xaritasi, qurilmalar solishtiruvi, akkaunt limiti.

## 2026-12-03

- **Modullarni o'chirish-yoqish.** Boshqaruv markazida «Modullar» bo'limi: modul o'chirilsa menyudan yo'qoladi, API'si «o'chirilgan» deb javob beradi,
  servislari to'xtaydi; ma'lumot saqlanadi. Batafsil — «Texnik» bobi.
- **AI sarfi — server qismi.** Qurilmani ro'yxatdan o'tkazish kodi, Claude Code telemetriyasini va lokal log yig'indilarini qabul qilish, akkauntlar, qurilmalar, yig'ma va grafik ma'lumoti (panel va agent — keyingi bosqich). «AI sarfi» bobi.
- **@ bilan chaqirilgan xodim yozmasa — ijrochi ishni olganga o'tadi (AN47).** 30 daqiqa ichida boshqa ichki xodim ishni olsa, bot
  ochgan PRBC vazifasi o'shanga o'tkaziladi (eski vazifalarga tegilmaydi).
- **PRBC kartasida keyingi qadam (AN48)** — tashrif kuni / «Добавить в мой маршрут»; Support → Sozlamalar → Javob berish → «PRBC kartasi:
  keyingi qadam» (standart o'chiq, matn tasdiqlangach yoqiladi).
- **«Так не решился» — Done vazifa qayta ochiladi; «не могу зайти» — Kirish (AN45).** O'sha zakaz oynasining keyingi skrini ikkinchi
  vazifa bo'lmaydi; skrindagi «Способ оплаты» to'lov toifasini bermaydi (AN46).
- **Bilim nomzodlari (AN38, PM 18:50).** «Она добавлена. …», «✅✅ …» bilan boshlangan va F.I.Sh. bor javob — nomzod emas; avto-tasdiq
  to'sig'i 5+ xonali raqamni (katalog kodi, INN) ham taniydi.
- **Uzatish xabari tez (AN10).** «Mutaxassis ko'rib chiqadi» xabari oraliq (progress) xabarni tahrirlamasdan, darhol yuboriladi (5 s ×
  2 urinish) — oldin tarmoq osilganda 33 s gacha cho'zilardi. Sekin (2 s dan uzun) yoki uzilgan Telegram so'rovlari server jurnaliga
  yoziladi (`tg sendMessage sekin: … ms`).
- **Tugma bilan yopilgan ish ham vazifa (AN44).** «✅ Javob berildi» (Saidabror, Xusniddin, IT support) — hisob uchun Done vazifa,
  «⏳ Jarayonda» — ochiq vazifa; agent erta «Спасибо» degandan keyingi xodim ko'rsatmasi ham ish. Pro-target tugmasi — vazifa yo'q.
- **Jonli AI — haqiqiy 8 s (AN10).** Bitta modelga urinish 8 soniyadan oshmaydi (oldin Claude kutubxonasi qayta urib 16 s gacha cho'zardi).
- **Bilim nomzodlari — shu holat bayoni ham emas (AN38, PM 16:35).** «Operatorizdan so'rang», «Это не аптека», «У вас не правильно
  механика», «Видео нет», «Ей логин и пароль изменили», «Sizga qr code jo'natdim» — yozuv yaratilmaydi; «Marshrutga qo'shing!» — nomzod.
  «Nima muammo … app ni oching» — xodim ishi (ko'rsatma bor).
- **Bilim nomzodlari yanada toza (AN38, PM 12:35).** Xodimga yozilgan gap, «Не знаю, это вопрос к …», «К Саиду тогда», «?» siz so'roq
  gap — yozuv emas; nomzod mas'ulini keyingi tashqi jamoa javobi almashtirmaydi (#2496); bog'lanmagan xodim yoki summa / hujjat raqamli
  javob avto-tasdiqlanmaydi (#2499). «Nima muommo», «Yaxshi, ishlaringizga omad» — xodim ishi hisoblanmaydi (AN41).
- **Klaviatura qoldig'i savol emas; «Технические работы» — Pro-target (AN43).** «Tu SwiftKey», «Gboard» kabi xabarga bot jim (AI
  chaqirilmaydi, odamga uzatilmaydi). ProTarget'ning «Ведутся технические работы» ekrani — toifa «Sinxronizatsiya» (Pro-target), tarmoq
  (Jahongir) emas; tungi AI belgisi buni o'zgartirmaydi. Haqiqiy internet / VPN savollari — avvalgidek Jahongir. Standart javob —
  egasining tasdig'idan keyin. Ichki: AI kuzatuvi kesh kaliti bo'shliqsiz (CacheKeyWarning yo'q).
- **Guruhdan agent ochgan PRBC vazifalari ko'rinadi (AN39).** J&J agenti PRBC botining /vazifa buyrug'i bilan ochgan, ijrochisiz
  vazifalar (TASK-3465, 3476, 3478) faqat o'qib olinadi: PRBC → Vazifalar «Guruhdan (agent ochgan)» filtri, savolga bog'lanadi (bot ikkinchi
  vazifa ochmaydi), ertalabki hisobotda «Ijrochisiz PRBC vazifalari (guruhdan)». Ijrochini egasi qo'yadi — PRBC'ga yozilmaydi.
- **Ertasi kungi reply — o'sha savol (AN42).** Supervayzer xodim xabariga ertasi kun «Ответа нету… как это исправлять» deb reply qilsa
  (29029 ← 28856) — yangi savol va AI qayta so'rovi emas: o'sha savol qayta ochiladi, guruhda mas'ulga eslatma; vazifa bo'lsa — qayta
  ochiladi. 3 kun ichida, o'sha obyekt bo'yicha.
- **Yo'naltirish — ish emas (AN41).** «Обратитесь к супервайзеру», «manga tegishli emas», «… murojaat qiling» kabi javob uchun
  yo'naltirgan xodimga Done vazifa ochilmaydi va «Vazifasiz ichki ish» ga kirmaydi; «… @StargroupSaid ga yozing» — Saidabrorga vazifa.
  PRBC'da bog'lanmagan xodim (@stargroupUlugbek) javobi — vazifa Xusniddinga tushirilmaydi, hisobotda «bog'lanmagan ijrochi» qatorida.
- **Bilim bazasiga suhbat bo'laklari tushmaydi (AN38).** Yo'naltirish, aniqlashtirish, savolga savol, aniq holatdagi bajarilgan ish,
  salomdan yozuv yaratilmaydi; sarlavha salom / @ / «Screenshot (…)» siz; nomzod mas'uli — javob bergan ichki xodim. 02.12 dagi 16 ta
  manbadan yangi qoida bilan 3 tasi qoladi (#2483, #2486, #2490); mavjud yozuvlarga tegilmadi — qarorni PM / egasi qiladi.
- **Xodim yopgan har bir ish — vazifa (AN35).** Bot javob bergan yoki Pro-target toifali savolni Saidabror, Xusniddin yoki IT support
  akkaunti yopsa («✅✅✅ chiqib qayta kiring», «Проверьте», «☑️») — hisob uchun Done vazifa, ijrochi — ishni qilgan xodim (IT support
  akkauntida — operator). «Toliq yozing» — aniqlashtirish, vazifa emas. Agent bot javobidan keyin «@ganiyevxusniddin» deb chaqirsa — o'sha
  xodimga vazifa. «Hal bo'lmadi» da IT support akkaunti qabul qilgan savol — operatoriga. Ertalabki hisobotdagi «Vazifasiz ichki ish»
  xodim yopgan, lekin vazifasiz savollarni ham ko'rsatadi.
- **Pro-target ishi boshqa xodimga tushmaydi (AN36).** Bot javobidan keyin agent davom yozib, savol odamga o'tganda vazifa asl savolning
  egasi bo'yicha: moderatsiya (Pro-target) — vazifa yo'q, kartada 1C tomoni kamchiligi — Saidabror (oldin davom matnidan «birinchi
  liniya» — Xusniddin olinardi: TASK-3461, 3473). «@anarbekoov» kabi tashqi jamoaga yozilgan so'rov — vazifa yo'q. Yetkazish marshruti
  savoli moderatsiya vazifasiga takror bo'lib qo'shilmaydi.
- **«Bu — yuqoridagi holatning o'zi» aniqroq (AN37).** Faqat shu kun ichida, 3 soatdan yangi javobga va 10 daqiqadan tez qayta
  yuborishda; 10 daqiqadan keyin takror yoki «o'sha holat» dan keyin yana yozish — mas'ulga (vazifa bilan).

## 2026-12-02

- **Vazifa sarlavhasida hudud kodi saqlanadi.** «urganch k3 korib bering» kabi qisqa matn sarlavha bo'lmasa (keyingi xabar olinadi) ham
  hudud qavsda qoladi: «… (Urganch K3, Sabirova Xolida)». «Asalomu aleykum hammaga», «Всем добрый день» — «hammaga / всем» ham olinadi;
  yolg'iz «@» va qisqa «@ab» sarlavhada qolmaydi.

- **Vazifa sarlavhasida salom va @ yo'q.** «Assalamu alekum», «Ассаламу алэйкум», «Asalomu alekum», «Salom aka» kabi barcha variantlar va
  @username sarlavhadan olib tashlanadi (TASK 117 da qolib ketgan edi); «Salomatlik» kabi so'zlar buzilmaydi.

- **Nazorat hisobotida bir odam — bitta nom.** «Said Abror» (PRBC) va «Saidabror» endi bitta qator: PRBC'dagi to'liq F.I.Sh. va umumiy
  akkaunt («STAR GROUP | IT SUPPORT») xodim kartasidagi nom bilan («Saidabror», «Xusniddin»).
- **Baza band bo'lsa bot to'xtamaydi (AN34).** Bot holatini yozish qayta urinadi; «database is locked» bo'lsa jurnalga ogohlantirish, xabar
  qabul qilish davom etadi. 01.12 20:01 dagi qulf sababi — deploydan keyin boshqa sessiyaning uzun ma'lumot skripti («Server va texnik»).

- **Aksiya savolida PRBC kartasi faqat vazifada (AN31).** Agentga qisqa: nuqta nomi va kodi, «Saidabror tekshiradi», kerak bo'lsa aksiya nomi
  so'raladi; STIR, savdo vakili, ariza / marshrut holati — Saidabrorning vazifasida.
- **Kechagi Done vazifaga shikoyat — o'sha vazifa qayta ochiladi (AN32).** Savol egasi, supervayzeri yoki agentning ismini yozgan odam 3 kun ichida
  «тт не исправлены», «hal bo'lmadi», «всё ещё» desa — yangi savol va Pro-target'ga yo'naltirish emas: vazifa (masalan TASK-3403) qayta ochiladi,
  ijrochi o'sha.

- **Bot so'ragan skrinshot — o'sha savolga (AN30).** Bot «…и скриншот» deb so'rasa va agent 30 daqiqada o'sha mavzuda rasm yuborsa — yangi savol
  va ikkinchi vazifa ochilmaydi: rasm mavjud vazifaga fayl va «📎 Savol egasidan qo'shimcha» izohi bo'lib tushadi. Bot so'ramagan bo'lsa ham
  skrin o'sha toifa oilasida bo'lsa (PRBC yangi nuqta ↔ kirish / dostup) — xuddi shunday. Skrinda boshqa UZ-kod yoki zakaz — avvalgidek yangi
  savol. Rasmli savol vazifasining sarlavhasi endi «Rasmli savol» emas — ekran yoki toifa nomi.
- **Yopiq savolga «Bor» — javob (AN33).** «…bormi?», «…mumkinmi?», «есть ли …» savoliga xodimning bir so'zli «Bor», «Yo'q», «Да», «Нет»
  javobi endi mazmunli: hisob vazifasi ochilib Done bo'ladi, holat va audit ham ko'radi. «ok», «+», «👍» — avvalgidek hisoblanmaydi.

- **Ertalabki nazorat hisoboti yana keladi.** 02.12 da hisobot yuborilmagan edi: guruh profili (operatorlar) qo'shilganda mas'ulni
  topish qismida xato qolgan — uzatilgan, toifali savol bo'lsa hisobot yiqilardi. Tuzatildi: mas'ul savol guruhi profili bo'yicha
  (operatorlar guruhida — operator mas'uli). Endi hisobot yiqilsa yoki yuborilmasa bot 5 daqiqadan keyin qayta urinadi, 3 urinishdan
  keyin admin chatiga «⚠️ Nazorat hisoboti bugun yuborilmadi» keladi. 02.12 ning hisoboti qo'lda yuborildi.

## 2026-12-01

- **Ikkinchi manzil: foydali.stargroup.uz.** Panel shu domenda ham ochiladi (foydali.xisobchim.uz o'zgarishsiz ishlaydi). Login va parol bir xil,
  yangi manzilda bir marta qayta kirish kerak. Bot va QR havolalari hozircha xisobchim.uz bilan yasaladi. «Server va texnik» → «Domenlar».
- **NSI: 5-fayl — «Birlashtirilganlar».** Xato birlashtirilgan bo'lishi mumkin juftliklarni tekshirish (STAR va SUPP alohida), dubl guruhlari bilan zidlik nazorati;
  har bo'limdan asl Excel fayl yuklab olinadi.
- **NSI: har funksiyaning izohi.** Tugma ostida qisqa izoh, «i» belgilari, har bo'limda «Yo'riqnoma»; amal birinchi bosilganda nima bo'lishi tushuntirilib so'raladi.
- **NSI: bir xil tovar bitta bo'lib chiqadi.** Dubl guruhidagi kartalar «Tovarlar» da takrorlanmaydi (STAR 8 323 → 6 665, SUPP 4 961 → 4 122), menyuda fayllar ajratildi
  (Dubllar birinchi), guruhda o'xshashlik foizi va artikul ko'rinadi.
- **Guruh profili: agentlar / 1C operatorlari (O1).** Sozlamalar → Guruhlar'da guruh nomi ostida. Operatorlar guruhida Pro-target hech qachon
  mas'ul emas; toifa mas'ullari alohida (Sozlamalar → Mas'ullar → «Operatorlar guruhi mas'ullari»); yozuvda «Qaysi guruhlarda» (hamma /
  agentlar / operatorlar). Agentlar guruhlarida hech narsa o'zgarmaydi.
- **Operatorlar guruhi: bitta holat (O3) va ommaviy nosozlik (O4).** «FOOD», «+», filial nomi, AnyDesk raqami, izohsiz rasm — oldingi
  murojaatga qo'shimcha; boshqa filialning «+» / «bizda ham» xabari — o'sha nosozlikka. 15 daqiqada 3 xodim «1C ishlamayapti» desa — bitta
  karta («Internet / tarmoq» mas'uli va zaxirasi) va bitta vazifa, har biriga alohida javob emas.
- **Parol saqlanmaydi (O5).** Guruh xabari va skrinshotdagi «Parol: …» qiymati bazaga yozilishdan oldin «•••» bo'ladi; AI va o'rganishga
  berilmaydi. «Parol ishlamayapti» kabi savollar o'zgarmaydi.
- **Va'da — yechim emas (O2).** PRBC'da Done bo'lsa ham xodim guruhda faqat «ok tekshirib ko'ramiz» degan bo'lsa — savol yopilmaydi,
  agentdan so'raladi. «Хал бумади бу», «бўлмади» (kirill) — «hal bo'lmadi», botning «Bajarildi» xabariga reply bo'lsa ham. «0 daqiqa
  kechikdi» yozilmaydi.
- **E'longa xodim javobi (M12 d)** — ichki xodim e'longa mazmunli javob yozsa, e'lon savolga aylanadi va vazifa ochiladi. Formulali xabarda
  1C, dastur, nakladnoy, vipiska, bank, hujjat, ekran, filial so'zi bo'lsa — savol. E'lon albomining keyingi rasmi alohida savol emas.
  AI «yoqib berdi», «готово», «доступ дан», «hammasi tayyor» ham deya olmaydi.
- **Yangi modul: NSI tozalash (`/nsi`).** Бух ↔ ДМС tovarlari, dubllari, birliklari va omborlarini solishtirish: 10 ta alohida bo'lim, har biriga alohida dostup
  («Faqat NSI» roli), javobgarlik ogohlantirishi, to'plam bilan saqlash va bekor qilish, jonli yangilanish, tarix, analitika, 4 ta Excel faylning importi va
  asl ko'rinishda eksporti, telefon ko'rinishi. 1C ga yozmaydi. Yo'riqnoma: «NSI tozalash» bobi.
- **Xodim @ bilan ko'rsatgan odamning o'zi ijrochi (AN24).** «@Alisher_1c_prog» — jamoaning birinchi a'zosi emas, aynan u. Tanlangan ijrochi
  PRBC'da bog'lanmagan bo'lsa — vazifada «⚠️ @x PRBC'da bog'lanmagan», nazorat hisobotida ro'yxati; SupportTask ijrochisi haqiqiy ijrochi
  bilan bir xil. Shu odamning 30 daqiqadagi ikkinchi skrinshoti (vazifasi kerak bo'lmasa) — birinchi vazifaga izoh va fayl.
- **«Тушунмадим?» yangi vazifa ochmaydi (AN27).** Yopilgan savoldan keyin 2 soatda qisqa «tushunmadim / qanday / qaerdan» — o'sha savol va
  vazifasi qayta ochiladi; ochiq savolning qisqa takrori («+новая не выходит» → «Новая чихмаяпти») — qo'shimcha. Davom javobi birinchi
  yozuvni ko'rib yoziladi; «Ish boshlandi»da tashqi jamoa ismi, sarlavhada pochta / brauzer matni yo'q.
- **Salom + hudud bo'lagi (AN28)** — «Ассалому алайкум. Самарканд к33.» 60 soniya kutiladi va shu odamning keyingi xabariga qo'shiladi.
- **Bot so'ragan ma'lumotga muddat (AN21).** Bot aksiya nomi, STIR, zakaz raqami va h.k. so'rasa va agent javob bermasa — 10 daqiqadan keyin
  (sozlama «So'ralgan ma'lumot muddati», ish vaqtidan tashqari — keyingi ish boshida) savol bor ma'lumot bilan mas'ulga o'tadi: vazifada
  nima so'ralgani va nima yetishmagani yoziladi. Tashqi jamoa mas'ul bo'lsa — vazifasiz uzatish. 30 daqiqadan eski, javobsiz so'rovlar
  nazorat hisobotida «Vazifasiz ichki ish»da. Sozlama «Aksiya yoqish: nuqta + tovar yetadi» (standart o'chiq).
- **Mavzu tugmasidan keyin ma'lumot so'raladi (AN22).** «Aksiya / skidka» tugmasidan keyin nuqta / aksiya / tovar bir marta so'raladi; hammasi
  bo'sh karta chiqmaydi va bo'sh vazifa ochilmaydi. «Maxfan», «макс фан» — Max Fun; «Alpengol maxfan?» — aksiya bormi degan savol.
- **Skrinshotdan soxta STIR olinmaydi (AN25)** — kalendar, klaviatura, summa, tovar kodi; «aptekaga» — tovar emas.
- **O'zbekcha kirill — o'zbekcha javob (AN26)** — «кушиб беринг», «шуни куриб берила», «йокиб беринг». Faqat ot («Скидка», «Локация») yozilgan
  xabarda agentning oldingi xabarlari tili olinadi.
- **👍 — xato emas (AN23).** Agent 👍 bosgan javob endi «bot hal qilmagan», «Xato», shikoyat va kunlik audit hisobiga tushmaydi; panelda
  alohida «👍 tekshirilmagan: N». 👍 holatni o'zi «hal qildi» qilmaydi: vazifa, xodim javobi, 👎 va qayta shikoyat («Yana shuqa bo'lyapti»)
  qoidalari kuchda. Faqat «salom + hudud» xabari («Ассалому алайкум. Самарканд к33.») savol hisoblanmaydi.
- **Nazorat hisobotida «Da'vo sabab uzatildi: N» (M12 c)** — AI «bajarildi» degani uchun yuborilmagan javoblar soni va havolalari.
- **E'lon — savol emas (M12).** Kadr almashuvi yoki ma'lumot xabariga («довожу до вашего сведения», «сообщаем, что…», «ishdan ketdi»,
  «вместо него приступает») bot javob bermaydi va savol ochmaydi. Xabarda so'rov, muammo («завис», «пустой», «hali ham turibdi»), «?»,
  @xodim, login / dostup, agent / nuqta kodi yoki ish mavzusi (zakaz, narx, aksiya, qoldiq, hisobot) bo'lsa — odatdagi savol. E'lon
  bazada qoladi va ertalabki nazorat hisobotida soni, havolasi bilan ko'rinadi — xato bo'lsa, xodim javob beradi.
- **Bot bajarilmagan ishni tasdiqlamaydi (M12).** AI javobida o'tgan zamondagi har qanday bajarilgan fe'l («tasdiqlandi», «dostup
  berildi», «tozaladik», «скидка включена», «доступ предоставлен», «мы исправили»; «подтверждена или отклонена» kabi tanlov — yo'q) bo'lsa — javob yuborilmaydi, savol mas'ulga o'tadi (egasi topilmasa — IT support operatori).
  Tasdiqlangan yozuv matni, agentning o'zi aytgan holat va qo'shtirnoqdagi ekran matni — mumkin.
- **Toifasiz savol ham vazifasiz qolmaydi (AN17 d).** Toifasi ham, yozuvi ham yo'q savolga («Новая чихмаяпти») ichki xodim yoki IT support
  guruhda reply qilib mazmunli javob bersa — hisob uchun vazifa ochilib, javob izohi bilan Done. Egasi — savolni aniqlashtirgan ichki
  xodim, bo'lmasa IT support operatori. Tashqi jamoa, test guruh, aniqlashtirish, «ok», hal bo'lgan savol — yo'q.
- **AI qoralamasi yozuvga tayansa — egasi bog'lanadi (AN17 d).** AI javobga ishonmasa (javob yuborilmaydi), lekin qoralamasi tasdiqlangan
  yozuvdan bo'lsa — savolga o'sha yozuv, toifa va mas'ul yoziladi, vazifa darhol mas'ulga (avval egasiz uzatilardi).
- **Va'da aniqroq ajratiladi (AN17 b).** «to'g'rilab qo'yaman», «tekshiryapman», «keyinroq», «5-10 минут» — va'da; «Сейчас проверьте»,
  «Hozir tekshirib ko'ring», «qo'shib qo'ydim», agentga yo'riqnoma — javob. Kirill o'zbekcha AI javobida ism o'rniga «масъул ходим».
- **Va'da — bajarilgan emas (AN17 b).** Bot ma'lumot so'ragan savolga xodim «Hozir tekshiraman», «сейчас посмотрю», «qo'yaman, kuting»
  desa — vazifa ochiladi va **ochiq** qoladi («javob berdi, natijasi kutilmoqda» izohi); Done — keyingi mazmunli javob yoki «hal bo'ldi»da.
- **Supervayzerning o'z ishi yutilmaydi (AN19 a).** Boshqa toifa (vizit ≠ klient ham), «У меня тоже…», «Rahmat», «Ok», e'lon — agentining
  savoliga qo'shilmaydi va uni qayta ochmaydi; ism bo'yicha — ikkita turli ism so'zi kerak.
- **Restartdan keyingi birinchi savol kutmaydi (AN10).** Semantik model bot ishga tushganda fonda isitiladi; tayyor bo'lguncha savol
  semantikasiz javob oladi. **AN18:** nom solishtiruvida «o'g'li / qizi» hisobga olinmaydi.
- **Bir ishni supervayzer yozsa — bitta holat (AN19).** 30 daqiqa ichida savol egasining supervayzeri (o'sha ish haqida) yoki matnda savol
  egasining ismi-familiyasi bor xabar — alohida savol emas, o'sha savolga qo'shimcha (PRBC vazifasiga izoh bo'ladi). Botning shu savol
  bo'yicha **har qanday** xabariga boshqa odam izoh yozsa (muammo / so'rov / kod belgisi yo'q) — o'sha savolga qo'shimcha. Holatlar hisobi ham.
- **1C dastur xatosi (AN20).** «Отчет об ошибке», «Ошибка при вызове метода», «Документ….Форма…» skrinshoti — alohida toifa «1C dastur
  xatosi»: mas'ul Sozlamalar → Toifa mas'ullari'da (tanlanmaguncha — IT support operatori), skrinshotdagi «Товары» kabi so'zlardan toifa
  olinmaydi. Vazifa ijrochisidan boshqa ichki xodim @ bilan chaqirilib javob bersa — vazifaga «ijrochini almashtiring» izohi. Yozuvga
  tayanmagan AI javobida faqat skrinshotdan olingan toifa egasining ismi yozilmaydi.
- **Vazifasiz ish qolmasin (AN17).** Ochiq savolda botning javobiga reply qilingan **boshqa mavzudagi skrinshot** (moderatsiya javobiga
  «не найдены активные маршруты доставки») — yangi savol: standart, mas'ul va vazifa odatdagidek; ketma-ket 3 rasm — bitta savol; muallif
  boshqa odam bo'lsa ham. Bot javobiga rasm bilan «не выходит …» — yangi savol. Bot ma'lumot so'ragan savolga ichki mas'ul (yoki IT support)
  o'zi javob bersa — vazifa ochilib, javob izohi bilan Done. «Vazifasiz ichki ish»da avto-yopilgan, ichida «@xodim» bor, javobsiz savol ham.
- **Javob tezligi (AN10).** Skrinshotdagi qizil yozuvni o'qish javobni 5 soniyadan ortiq to'smaydi. 429 (kvota) bergan AI kaliti hamma
  jarayonlarda chetda: 30 daqiqa → 1 → 2 → 4 soat (muvaffaqiyatdan keyin qaytadan). Oxirgi 24 soatda p90 > 5 s model jonli javobda tezlaridan
  keyin sinaladi (Claude — sozlamadagi tartibda). Savol vaqtida bosqichlar alohida: `d_faq`, `d_sem`, `d_ai`, `d_prbc`, `d_rule`.
- **AI javobidagi ism (AN15):** savoldagi / skrinshotdagi yoki «market, savdo, ЯТТ…» yonidagi ism — nuqta nomi, tegilmaydi; ruscha kelishik
  va «mas'ul xodim aka» tuzatildi. **AN18:** skrinshotdagi nuqta nomi xato o'qilsa ham (≥ 75% so'z mos, 1 harf farq) topiladi.
- **Begona nuqtalar kartasi chiqmaydi (AN18).** ProTarget «отправлена на модерацию / moderatsiyaga yuborildi» skrinshotiga PRBC kartasi faqat
  skrinshotdagi nuqta agentning o'z arizasiga mos kelsa va faqat o'sha nuqta bo'yicha beriladi; mos kelmasa — oddiy moderatsiya javobi.
  Karta savoli endi savol matnidan (skrinshotdan — faqat PRBC ekrani: «Ожидает проверки», ariza raqami). 1C ichki izohi agentga qisqa,
  to'liq matni — vazifada. Aynan shu karta 24 soatda qayta so'ralsa — qisqa holat, 3-marta — mas'ulga.
- **AI javobidagi ism toifa egasiga zid bo'lsa (AN15).** Bazadagi yozuvga tayanmagan AI javobida toifa egasidan boshqa odam aytilsa
  («Saidabror hal qiladi» — klient savoli Pro-target'niki), ism «mas'ul xodim» ga almashadi; ism AI ko'rgan mos yozuvda bo'lsa — qoladi.
  Bot javobiga reply qilingan «baribir bo'lmadi» — qayta javob beriladi (avval jim qo'shimcha edi). «Новый агент + номер / доступ» — Kirish.
- **Yopilgan savolda xodimga reply (AN2).** «Спасибо, удалите», «Rahmat, parol yuboring» — savol qayta ochiladi yoki yangi savol bo'ladi;
  «поняла как добавить», «получилось как вы сказали» — minnatdorchilik; «qo'shib bersangiz» — so'rov.
- **Qoida tekshiruvi (M10):** «сутки», «в течение дня», «bir kun», «ikki soat», «Пароль напишите здесь», «СВ … через PRBC» ham ushlanadi.
- **Bosh sahifa: vaqt va tezlik (AN14).** Davr qatorida «HH:MM holatiga» va fonda yangilanayotgan bo'lsa «yangilanmoqda»; «holatlar»
  yonida o'z vaqti. Kesh 24 soat (eskisi darhol ko'rinadi), «bugun» va «7 kun» ish vaqtida (boshlanishidan 1 soat oldin — tugaguncha)
  har 5 daqiqada fonda isitiladi — ertalab birinchi ochgan ham kutmaydi.
- **Bazada yo'q xato (AN15).** Davom xabaridagi AI javobi ham tekshiriladi (28731); Pro-target a'zosining ismi («Guzel», «Гузель»),
  @belgi va «1C … bilan bog'liq» ham to'siladi. Matnli savolda ham avval bir marta aniqlashtiriladi, keyin birinchi liniya
  (IT support operatori) belgilanadi va vazifa ochiladi. «промо» (kirill) savol matnida — aksiya (28648).
- **«Rahmat» + har qanday so'rov (AN2).** «Спасибо, добавьте …», «Rahmat, … tasdiqlang», «когда привезут», «qanday qo'shaman» —
  savol yopilmaydi; «sog' bo'ling», «ming rahmat», «извините» — minnatdorchilik. Yopilgan savolda xodim aniqlashtirishiga
  «Чикмаяпти», «не выходит» — savol qayta ochiladi.
- **Qoida tekshiruvi kengaydi (M10).** Band bo'yicha (ikki qatorga bo'lingan gap ham), AI ko'rsatmasi va PRBC / ProTarget kartasi matnlari
  ham; kun / yarim soat / min / kirill yozuvlar, «shu yerga», «в этот чат». Bazadagi farq deployni to'xtatmaydi — ogohlantirish va admin
  chatiga xabar; repo farqi — xato.
- **Mayda:** mustaqil holatlar — eng yaqin savolgacha mutlaq oraliq, nuqta nomi kirill / lotin farqsiz (AN11); «xato» dan qaytarilgan
  mediali javobga fayl ham qaytadi, eski xabar o'chmasa ikkita «♻️» qolmaydi (M11); smoke semantik indeksni oldin yuklaydi.
- **Tungi AI belgilash mas'ulni almashtirmaydi (AN16).** AI savolga qoidadan boshqa toifa bersa va shu toifaning mas'uli boshqa odam
  bo'lsa — qoida toifasi qoladi (ProTarget moderatsiyasi «PRBC: yangi nuqta» bo'lib, Pro-target o'rniga Xusniddin'ga o'tardi). AI uchun
  toifalar ta'rifi yozildi. «Vazifasiz ichki ish»da va «hal bo'lmadi» vazifasida jonli kartadagi 1C tomoni kamchiligi toifadan oldin
  ko'riladi (Saidabror). Eski belgilarni ko'rish / tuzatish: `manage.py support_label_fix --since … [--ai prbc_outlet] [--apply]`.

## 2026-11-30

- **Bitta qoida ikki joyda farq qilmasin (M10).** Marshrut, parol va moderatsiya muddati — AI bilim paketi, kod matnlari va tasdiqlangan
  yozuvlar bir xil qoidaga tekshiriladi: `manage.py support_rule_check` va smoke farq bo'lsa xato beradi. **M11:** «xato» deb yashirilgan
  mediali javobda fayl qolmaydi — xabar o'chirilib, o'rniga qisqa matnli xabar yuboriladi.
- **Mustaqil holat va AI zanjiri (PM 21:40).** Turli nuqtalarning bir xil ekrani — alohida holatlar (nuqta nomi solishtiriladi); 30 daqiqada
  odamga ketgan keyingi savoldan oldingi javob bot hisobiga kirmaydi (AN11). AI'da vaqti tugagan modeldan keyin boshqa model sinaladi va
  ketma-ket kechikish kalit bo'yicha emas, model bo'yicha sanaladi (AN10).
- **Qayta ochilgan vazifa noto'g'ri yopilmaydi (AN9, PM 21:40).** Takror shikoyat bilan qayta ochilgan PRBC vazifasini asosiy savolning
  oldingi «hal bo'ldi»si yopib, yangi shikoyatni ham «bajarildi» qilardi — endi yo'q. Xodim @ bilan ko'rsatgan savol yopiq bo'lsa qayta
  ochiladi, vazifasi bor savol avto-yopilmaydi. «Ish boshlandi» — uzatish («@StargroupSaid …») va Pro-target xabari / reaksiyasi bilan
  qo'yilmaydi (AN12). Avto-yopish: xodimning har qanday xabari yoki shu oiladagi (klient / vizit / marshrut) keyingi savol bo'lsa — yo'q (AN13).
- **PM 20:02 qaytarishlari (2-qism).** Yopilgan savolga xodim javobiga reply qilingan shikoyat («Чикмаяпти») — savol qayta ochiladi va
  «hal bo'lmadi» bo'ladi (eslatma, «Javob kutmoqda»); «Надо поменять …» + rasm — yangi savol; «Хозир текшираман» — qo'shimcha.
  **M8:** takror javob qoidasi faqat xuddi shu nuqta yoki shikoyatda (boshqa nuqtaning moderatsiyasi — oddiy standart).
  **M7:** auditga xodim keyin javob bergan bot javoblari ham kiradi; oyna — kechagi 18:00 dan bugungi 18:00 gacha.
- **Rahmat aniqroq (AN2 a, PM 20:02).** «Rahmat parol keldi», «Спасибо, доступ открыли», «Маршрут очилди рахмат», «Все решилось спасибо» —
  «hal bo'ldi» (ot va o'tgan zamon); «Рахмат, текшириб беринг», «Спасибо, дайте доступ», «Nma boldi» — so'rov (buyruq fe'li / muammo).
  Boshqa agentning xodim aniqlashtirishiga minnatdorchiligi — qo'shimcha, yangi savol emas. **YaTT (M9):** «тадбиркорлиги ўзгарибди», «сменил ЯТТ»
  — to'lov toifasi (Saidabror); nuqta nomidagi yalang'och «ЯТТ / YaTT» — toifa emas.
- **Javob mediasi bitta xabarda.** Matn va fayl endi bitta xabar (avval alohida ketardi); fayl tayyor bo'lmasa matn darhol, media shu
  xabarga qo'shiladi. Standart ko'rinish — fayl. Sozlamalar → Rasmlar → «Javob mediasi»: fayl / rasm / yuborilmaydi, fayllar soni,
  takror yubormaslik. Yozuvda (Media yorlig'i) — alohida ko'rinish va har faylga «Yuboriladi / Chernovik».
- **Mustaqil holat aniqroq (AN11).** Vazifa ochilgan / 👎 holat — bot hal qilmagan; bir odamning 30 daqiqadagi bir toifali savollari,
  bir mijoz + bir toifa yoki bir xil standart 24 soatda — bitta holat; boshqa odamning savoli bitta holatga tushmaydi (30.11: 30 holat / bot 9).
  **AN15:** bazada yo'q xatoga AI xodim ismi yoki «1C hal qiladi» deb to'qisa — javob o'rniga aniqlovchi savol va mas'ulga.
  **Bosh sahifa tezligi (AN14):** javob 60 s yangi hisoblanadi, eskirgani darhol ko'rsatilib fonda yangilanadi (oldin kesh tugaganda 4 s kutilardi).
- **«In Progress» faqat xodim ishlaganda (AN12).** Bot javobi yoki faqat @belgi PRBC vazifasini «Ish boshlandi» qilmaydi — ichki
  xodimning mazmunli javobi, reaksiya bilan qabul qilish yoki «⏳ Jarayonda». Vazifa sarlavhasidan «Salom aleykum» to'liq olinadi.
  **Avto-yopish shikoyatni yopmaydi (AN13):** ma'lumot xabariga 👎 / «noto'g'ri», xodim javobi yoki shu agentning 2 soat ichida shu
  mavzudagi keyingi savoli bo'lsa — 30 daqiqadan keyin «hal bo'ldi» qo'yilmaydi.
- **Vazifasiz ichki ish (AN9).** Bajarilgan vazifaga yangi shikoyat — vazifa qayta ochiladi; xodim ichki xodimni @ bilan ko'rsatsa
  yoki agent «hal bo'lmadi» bossa va vazifa yo'q bo'lsa — ichki mas'ulga vazifa (Pro-target'ga yo'q); kartada 1C tomoni kamchiligi
  bo'lsa mas'ul — Saidabror (sozlamada «onec_side»), «Проверит Pro-target» chiqmaydi; ertalabki hisobotda «Vazifasiz ichki ish».
- **AI jonli javob muddati (AN10).** Har modelga ko'pi bilan 8 s (25 s ichida kamida 3 model sinaladi), ketma-ket 2 marta
  javob bermagan model 20 daqiqa barcha jarayonlarda zanjir oxirida, muddat tugagach sinalmagan modellar xato deb yozilmaydi,
  bitta savolga AI jami 30 s (13:03–16:03 da 1-model 25 s osilib, 8 ta savol AI'siz qolgan edi).
- **PM 16:45 qaytarishlari.** Zakaz-status hodisasi faqat skrinshotdagi bildirishnomalar ekrani bilan ochilmaydi (ekranda kamida 2 ta
  «Статус заказа изменен… отменен / отклонен» va matnda zakaz / ommaviy belgi kerak; standart topilsa — karta qo'yilmaydi); davom xabari
  faqat status haqida bo'lsa hodisaga qo'shiladi (xato, boshqa toifa — oddiy yo'l), alohida savol emas; «hamma zakazlarni bekor qiling»,
  «клиент отказался» — hodisa emas. Xodim aniqlashtirishiga javob (kod, rasm, «Sr-N») — savol ochiq bo'lsa doim qo'shimcha, yangi savol
  bo'lmasa ham yo'qolmaydi; boshqa agentning savolidagi aniqlashtirishga reply — o'z savoli. Xodim javobiga reply: muammo belgisi bo'lsa
  savol qayta ochiladi («Чикмаяпти», «не выходит»), yopilgan savolda — yangi savol; «Рахмат, текшириб беринг» kabi — «hal bo'ldi» emas.
  «ProTarget ilovasida … Saidabror tekshiradi» — ilova nomi jamoa emas; «Напишите … (Хусниддин)» — Xusniddin. nginx kirish jurnalida token yashiriladi.
  «Спасибо, дайте доступ», «Рахмат, безнал очинг», «@Said parolni yangilang» — «savol emas» deb chiqarilmaydi (so'rov bor).
  **Tezlik (AN14):** «Holatlar» soni panel va bosh sahifada fonda hisoblanib keshdan beriladi — /api/support/stats/ kutmaydi (son ~2 daqiqada yangilanadi).
- **Kunlik jonli audit (M7).** Har kuni 18:00 da kunning hamma bot javobi faylga (shubhalilari tepada) va admin chatiga
  «bugun N javob, shubhali M». **Takror javob (M8):** bir odamga shu standart 2-marta — qisqa holat, 3-marta — mas'ulga.
  **M9:** «тадбиркорлиги ўзгарибди» — Saidabror toifasi; javob kutayotgan agentning «Ответьте… до сих пор» xabari — mas'ulga
  eslatma (30 daqiqada bir). PRBC kartasida JShShIR qisqartirilgan («4130…0035»).
- **PM kuzatuvlari (30.11 14:15).** Ism / telefon yozuvi o'rganilmaydi (#2448 rad etildi); skrinshotdan olingan nuqta nomida OCR axlati
  («| © Торговая точка …») tozalanadi; «Ассалому алайкум» ga aniqlovchi so'rov o'zbekcha; haftalik taklif xabarida mavjud
  qoralamaga qo'shilgan mavzu «yangi qoralama» deb sanalmaydi.
- **Mustaqil holatlar — bitta qoida (AN6).** Bir agentning 30 daqiqadagi klient / vizit / marshrut savollari (boshqa kod bo'lmasa)
  — bitta holat; xodim mazmunli javob yozgan holat «bot hal qildi» emas; «savol emas» sanalmaydi. Ertalabki hisobot, /support
  holat paneli («Holatlar: bot K / N») va bosh sahifa — bir xil son.
- **Noto'g'ri javoblar tuzatildi (egasi 16:10).** (1) «Supervayzer PRBC orqali qo'shadi» — AI bilim paketidan (bot_skill.md) olib
  tashlandi, AI javobidagi bunday qator kod bilan to'g'ri qoidaga almashtiriladi: agent o'zi PRBC'da, bo'lmasa supervayzer 1C orqali.
  (2) ProTarget yuklanish ekrani («PRO TARGET», matnsiz) endi «ilova yuklanmayapti» javobini oladi — moderatorlar ta'rifini emas.
  (3) Aksiya / to'lov savoliga o'xshashlik faqat umumiy so'zlardan bo'lsa boshqa mavzu javobi berilmaydi. (4) Mavzuga aloqasiz ibora («Yana shuqa
  bolib qolyapti») yozuvga o'rganilmaydi.
- **PRBC «Done» ≠ hal bo'ldi (AN3).** Ijrochi guruhda mazmunli javob yozmagan va PRBC'da izoh qoldirmagan bo'lsa, Done'dan keyin
  savol darhol yopilmaydi — bot savol egasidan «hal bo'ldimi?» deb so'raydi; javob bo'lmasa 4 soatdan keyin yopiladi. Paneldan
  admin yopsa — darhol. Vazifa matnida **«🔁 takroriy, oldingisi: …»** — shu mijoz kodi bo'yicha 7 kunda oldin ham savol bo'lgan bo'lsa.
- **Xodim ko'rsatmasi — javob (AN4).** «переподключите», «нельзя», «должен», «не перепутайте» kabi «?» siz ko'rsatma / izoh
  «код» yoki «фото» so'zi bo'lsa ham aniqlashtirish deb olinmaydi — xodim javobi sifatida o'rganiladi (7 kunda 7 ta shunday xabar).
  «Код тт дайте», «Фото магазина скиньте» — aniqlashtirish bo'lib qoladi.
- **PRBC ariza skrinshoti — jonli karta (AN7).** «1c DMS · #3862 · Создана в 1С» ekrani bo'lsa, matn boshqa mavzuda bo'lsa ham
  bot ariza raqami bo'yicha PRBC holatini beradi. AI javobida tizim nomi (PRBC / 1C / ProTarget) bazadagidan o'zgartirilmaydi.
- **«Javob kutmoqda» soni va ro'yxati bir xil (AN8).** /support ro'yxati endi kartadagi doirada: 7 kun, test guruhsiz, «hal bo'ldi»
  savollarsiz (oldin kartada 32, ro'yxatda 100 — test va yopilgan savollar ham chiqardi).
- **Ijrochisiz vazifa API rejimida ham ochilmaydi (AN5).** Mas'ulning Telegram'i bo'lmasa (Supervayzerlar) — savol odam navbatida
  qoladi, PRBC zaxira ijrochisiga tushmaydi.
- **Zakaz-status hodisasi aniqroq (M5a qayta).** 26.11 dagi asl 8 xabar bo'yicha: 3 xil odam yozsa hodisa (xabar emas, odam
  sanaladi), «уведомления о смене статуса» va skrinshotdagi «Статус заказа изменен» ham hodisa, davom xabarlari unga ulanadi,
  buyruq va klient bekor qilgani — hodisa emas. **«Savol emas» (M3 qayta):** so'rov belgisi («посмотрите», «подскажите»,
  aksiya, marshrut, nuqta…) rahmatdan oldin; «javob» faqat xodim / bot so'roviga reply bo'lsa (forum mavzusiga emas).
  **Xavfsizlik:** WebSocket qatorlaridagi token ham yashiriladi (uvicorn.error).
- **Yopilgan savolga reply — yangi muammo yutilmaydi (AN1).** «Hal bo'ldi» yoki 30 daqiqadan eski savolning bot javobiga reply
  qilingan mazmunli matn / yangi kod / rasm — yangi savol (28561 «рассрочка причисление» 40 soat javobsiz qolgan edi). «Рассрочка»,
  «причисление» — to'lov toifasi. Ertalabki hisobotda «Yopiq savolga qo'shilgan, javobsiz xabarlar».
- **Rahmat va xodimga javob — savol ham, vazifa ham emas (AN2).** Ochiq savol yo'q bo'lsa «rahmat» oxirgi savolga qo'shiladi (AI'siz);
  xodim javobiga reply — o'sha suhbat. Javob matnida «через Saidabror или команду Pro-target» kabi ikkala tomon aytilsa yoki ism
  «X tekshiradi» shaklida bo'lmasa — ichki xodimga vazifa ochilmaydi (Pro-target'da qoladi).
- **Yetishmayotgan mavzular (M5).** Ommaviy «zakazlar отменен» — bitta hodisa: bot raqam so'ramaydi, 3-xabarda admin chatiga
  bitta ogohlantirish, keyingilariga «ma'lum, tekshirilyapti». Bilim bazasiga (PM tasdig'idan keyin ishlaydi): beznal, nuqtalar
  yo'qolishi, sekinlik / internet, yakshanba vizit, kirim bo'lgan tovar ko'rinmasligi, geoteg so'rovi — 20 ta yangi ibora mavjud
  standartlarga (tasdiq kutmoqda); 3 ta yangi qoralama — «Zakazlar ommaviy «отменен»», «ProTarget'ga login va parol bilan kira
  olmayapman», «Supervayzer: marshrutni tuzatishni o'rgatish (video)» (Tasdiqlash navbatida).
- **«Savol emas» L1 hisobidan chiqdi (M3).** Rahmat / «ishladi», xodimga @ bilan shaxsiy gap, xodim so'roviga javob
  (reply qilingan rasm + qisqa izoh) — L1 / L2 ga kirmaydi; L1 qatorida «savol emas: N». Haqiqiy so'rov bo'lsa chiqarilmaydi.
- **Aniqlovchi savol aniqroq (M4).** Bot faqat yetishmaganini so'raydi: nima bo'lyapti; rasm yo'q bo'lsa — ekran rasmi;
  kod yo'q bo'lsa — nuqta yoki zakaz raqami. Javob kutish 15 → **10 daqiqa**, keyin xodimga.
- **Haftalik L1 o'lchovi — «hozir ham javobsiz» (NAVBAT 11, M1).** Xodimga ketgan har L1 savol hozirgi bot bilan AI'siz
  qayta tekshiriladi: xabarda «77 tadan hozir javob beradi N, qoldi M»; «yangi standart kerak» faqat hozir ham javobsizlarga.
  30.11 haftasi (79 ta): hozir standart 29, jonli karta 7, aniqlovchi savol 14, mas'ulga uzatish 3 — **javobsiz 26**.
- **Haftalik qoralama (M2).** Oyna 7 → 28 kun; qoralama — kamida 2 xil odam so'ragan mavzudan (bir odamning takrori 1 ta);
  hozir standart / karta bilan javob oladiganlar nomzod emas; yakka mavzular — alohida ro'yxat.
- **Mayda (M6).** Rasm turlari «+1 571», Tahlil kunlar o'qi «30.11.2026», AI jurnali «3 021 ms», PRBC bajarilganlar «66,4 soat»
  (120 daqiqadan ko'p bo'lsa — soat). Xavfsizlik: server jurnalida WebSocket tokeni endi yashiriladi («token=***»).
- **Sonlar va birliklar hamma joyda bir xil (U4, U5 — PM 06:45).** Support sahifalaridagi barcha sonlar («8 686 ta rasm»,
  «1 293», filtr yorliqlaridagi sonlar), Tahlil → «Rasmlar va zonalar», AI sarfi grafigi sanalari («18.11.2026»), kasrlar vergul
  bilan («49,5 soat», «3,4 GB»). PRBC nazoratida qolgan vaqt «2:29 soat» (avval «h»). PRBC «Guruhlar bo'yicha» jadvalida test
  guruhi (VAZIFALAR) endi yo'q; «Xodimlar bo'yicha» izohi — ishga olish / bo'shatish vazifalari ham kirishi aytildi.
- **PM tekshiruvidan keyingi tuzatishlar (U3, U4, U5, U1).** Yuqoridagi yo'l (breadcrumb) endi qidiruv maydoni ostiga
  kirmaydi — joy yetmasa qidiruv torayadi. Qo'llanma sahifasi ham yagona sarlavhada. Sanalar hamma joyda «dd.mm.yyyy»
  (bosh sahifadagi davr, Tahlil sanasi), sonlar «8 686», «55,2 MB». Birliklar o'zbekcha: «8 daq», «+0,7 soat» (avval
  «min», «h»). QR Drive menyusida «Boshqaruv» guruhi (Fayllar, Xodimlar, So'rovlar).
- **«Bot hal qildi» hamma joyda bir xil.** Support holat paneli (Guruh savollari tepasida) endi bosh sahifa va Tahlil kabi
  sanaydi: bot javob bergan, lekin keyin xodimga uzatilgan savol «bot hal qildi»ga kirmaydi. PRBC nazoratida test guruhi
  ([TEST]) vazifalari ro'yxatga ham kirmaydi — «Ochiq» soni ro'yxat bilan teng.
- **KPI kartalar bir xil (U4).** Support sahifalaridagi (Tahlil, Rasm turlari, Xodimlar, Tezlik, Ish yuklamasi va h.k.)
  ko'rsatkich kartalari endi PRBC, Mas'uliyat platformasi va bosh sahifadagi bilan bir xil: ikon va nom, katta raqam
  (yashil / sariq / qizil — ma'nosi bo'yicha), ostida izoh; uzun nom ikki qatorga o'raladi (kesilmaydi).
  PRBC → Vazifalar va 1C xodimlari sahifalaridagi filtrlar bilim bazasi naqshida: avval qidiruv, keyin segmentlar (tur, davr,
  holat).
  Jadvallar hamma joyda bir xil: kulrang sarlavha qatori, kichik kulrang ustun nomlari, bir xil qator balandligi va chekkalar
  (Support jadvallari bilan teng).
- **Telefon va qorong'i rejim tekshiruvi (U6).** 12 asosiy sahifa 375 px (yorug' va qorong'i) va 1440 px (qorong'i) da
  tekshirildi: gorizontal surilish va kesilgan matn yo'q. Tuzatildi: Rasm turlari sahifasida telefonda o'ng ustundagi
  kartalar kesilardi (umumiy tuzatish — ustunsiz grid endi ekran enidan chiqmaydi); Inventarizatsiya sarlavhasi telefonda
  «Qurilma qo'shish» tugmasi ostida qolardi — endi yagona sarlavha (tugmalar keyingi qatorga o'tadi). Ma'lumot
  yuklanmasa — alohida qizil «xato» holati va «Qayta urinish» tugmasi (bo'sh holatdan farqli).
- **Yagona formatlar va ranglar (U4).** Sana va vaqt hamma joyda «dd.mm HH:MM» (joriy yil; boshqa yil — «dd.mm.yyyy
  HH:MM»), sana — «dd.mm.yyyy», sonlar — «12 345». Rang ma'nosi hamma modulda bir xil: **yashil** — joyida / bajarildi,
  **sariq** — ogohlantirish / ta'mirda, **qizil** — xato / muddati o'tgan / buzilgan. Inventarizatsiya sahifalaridagi
  alohida ranglar umumiy mavzu ranglariga o'tkazildi — qorong'i rejimda ham bir xil o'qiladi.
- **Til (U5).** PRBC vazifalari holati endi interfeys tilida: «Yangi / Jarayonda / Bajarildi / Bekor qilingan» (avval
  PRBC'dagi inglizcha «New / In Progress / Done» ko'rinardi). PRBC'dagi asl nom — belgining ustiga sichqonchani olib
  borsangiz ko'rinadi. Ruscha — faqat ru tilida.
- **Yagona sahifa sarlavhasi (U3).** Hamma modulda sarlavha bir xil: nom, bir qatorli tavsif (telefonda 2 qator, to'liq
  matn — sichqoncha ustida), o'ngda amallar. PRBC sahifalari tepasidagi yorliqlar qatori olib tashlandi — u chap menyuni
  takrorlardi (PRBC bo'limlari chap menyuda: Support bot → PRBC vazifalar). Support sahifalari ham shu sarlavhada (bot holati —
  o'ngda). Telefonda sahifa chetidan 16 px. Bosh sahifa javobi 60 soniya to'liq keshlanadi (birinchi ochilish tezroq).
- **AI: bir nechta kalit va yangi Gemini modellari.** Bosh sahifa va AI hisobotida kaliti bor HAMMA provayder ko'rinadi
  (limit yozilmagan yangi kalit ham — bugungi va oylik sarfi bilan). Kalitning kunlik kvotasi tugaganda haqiqiy sig'imi
  o'zi o'rganiladi va saqlanadi (`rpd_seen`). Zaxira modellar yangilandi: gemini-3-flash-preview, 3.5-flash-lite,
  3.1-flash-lite (0,7–1 s); 2.5 modellari yangi akkauntlarda yo'q, flash-latest juda sekin (54 s). Bir nechta akkaunt kalitini
  qo'shsangiz, har biri o'z bepul kvotasi bilan navbatma-navbat ishlatiladi.

- **Bitta «Sozlamalar» markazi (U2).** Avval 5 joyda bo'lgan sozlamalar (`/settings`, `/support/settings`, `/prbc/settings`,
  `/prbc/access` dagi avtomatik amallar, `/onec`) endi bitta sahifada — chap menyu → **Sozlamalar**: Bot va guruhlar ·
  Ulanishlar (AI va limitlar, PRBC, 1C) · Qoidalar (Avtomatik amallar, Mas'ullar, Ish vaqti) · Kirish va profil
  (Foydalanuvchilar, Profil, Lug'at). Eski manzillar mos bo'limga o'tkaziladi. Funksiya o'zgarmadi — faqat joylashuv.
  AI va limitlar → har kalit kartasida **Limitlar** oynasi (kunlik so'rov / token, oylik $, narx, model kvotalari, bloklash);
  saqlanganda tizim o'zi o'rgangan kunlik sig'im (`rpd_seen`) o'chmaydi.
- **Bosh sahifa — butun tizim tahlili (H).** Davr tanlash (Bugun standart, Kecha, 7 / 30 kun, bu / o'tgan oy, ixtiyoriy
  oraliq) — manzilda va brauzerda saqlanadi. Har raqam oldingi teng davr bilan solishtiriladi (▲/▼, yashil — yaxshi, qizil —
  yomon). Yangi bo'limlar: biznesga foyda (bot hal qilgan, tejalgan xodim vaqti — soat va so'm, «N marta tezroq», ochiq
  qolganlar), grafiklar, «+» va «−» ro'yxati, kamchiliklar (L1 sabablari, bot javob bera olmagan mavzular, 4 haftalik trend),
  butun tizim bloklari (Support, PRBC, jonli tekshiruvlar, inventarizatsiya, AI sarfi). Har raqamda «?» — formula.
  Yangi sozlama: Support → Umumiy → «1 soat xodim ishi narxi (so'm)» (standart 0 — faqat soat).
- **Menyu tartibga keltirildi (U1).** Har modul menyusi bir xil guruhlarda: Asosiy → Savollar / Boshqaruv → Tahlil →
  Sozlamalar. Support: «Bosh sahifa» alohida, savollar sahifalari «Savollar», tahlil va konstruktor «Tahlil», PRBC
  sahifalari «PRBC vazifalar», sozlamalar — bitta «Sozlamalar» bandi. Inventarizatsiyada telefon rejimi «Asosiy»ga,
  import/eksport «Boshqaruv»ga ko'chdi. Sahifalar va manzillar o'zgarmadi.
- **AI xatolari kamaydi.** Google o'chirgan `gemini-2.5-flash-lite` modeli zaxiradan olib tashlandi (29.11 AI hisobotida
  xatolarning katta qismi shu edi); ishlamaydigan model (provayderda yo'q — 24 soat, balans tugagan — 30 daqiqa) har
  savolda qayta sinalmaydi — javob tezroq.
- **AI limitlari — haqiqiy ma'lumotdan.** Har provayderga haqiqiy limitlar (Sozlamalar → AI, `limits`): Gemini bepul —
  o'lchangan kunlik kvota (gemini-2.5-flash ~20, flash-lite ~230 so'rov; tiklanish Tinch okeani yarim tuni = Toshkent 13:00),
  Claude — oylik $ byudjet narx bo'yicha tokenga aylantiriladi. Limitga yetgan model tiklanishgacha chaqirilmaydi (avval
  30 kunda 17 577 urinishdan faqat 1 552 tasi muvaffaqiyatli edi). Bosh sahifa va ertalabki AI hisobotida bugun/oy sarfi va
  % ko'rinadi; 50/80/95/100% da admin chatiga xabar.

- **Rasm turlari tez ochiladi.** Sahifa endi qismlarga bo'lingan: ochilganda faqat sonlar va «Turlar» (oldin hamma tablar
  birga — 650 KB, 4–5 soniya); «Yangi», «Rad etilgan» — tab ochilganda, «Javoblar» — 100 tadan («Yana»), qidiruv serverda.
- **Panel tezroq.** Support sahifalari holat panelini (savollar soni, menyu sanoqlari) endi bitta joydan, daqiqada bir yangilaydi
  (avval har komponent alohida, 30 soniyada); guruhlar ro'yxati 5 daqiqa saqlanadi; saqlashdan keyin rasm / video eskizlari
  qayta yuklanmaydi. Holat panelidagi «Baholash» endi eng so'nggi baholashni ko'rsatadi (avval eski tezkor o'lchov — 22%).
- **Bilim bazasi tez ochiladi.** Ro'yxat 30 tadan yuklanadi va pastga aylantirganda keyingilari o'zi keladi (avval
  hammasi — 347 yozuv, 637 KB — birdaniga, 6–40 soniya). Holat, tur, mas'ul, zona, tezkor belgilar, tartib va qidiruv
  serverda ishlaydi; qidiruv avvalgidek kirill/lotin va bitta harf xatosiga chidamli. Yozuv ochilganda to'liq ma'lumoti
  alohida yuklanadi.

- **Bosh sahifa — bot tahlili.** Panelga kirganda endi bot tahlili ochiladi: savollar va bot ulushi, L1, ochiq savollar,
  PRBC vazifalari xodim bo'yicha, xodimlar yuklamasi, «Tasdiq bilan» so'rovlari, AI holati va ulanishlar — bir sahifada,
  telefonda ham. Mas'uliyat platformasining umumiy ko'rinishi — `/zona`.
- **Marshrut muddatini uzaytirish — supervayzer tasdig'i bilan.** Muddati tugagan marshrut haqida so'ralsa va amal
  yoqilgan bo'lsa, bot yangi sanani hisoblaydi (eski muddat + davr uzunligi, 1C ruxsat bergan eng kech sanadan oshmaydi) va
  agentning supervayzeriga ✅ / ✖ kartasini yuboradi; ✅ — bot uzaytiradi. Standart o'chiq, avtomatik rejimi yo'q.
- **Pro-target paketi.** Geoteg savolida bot 4 bandni (skrinshot, TT kodi, lokatsiya, dumaloq video) yig'adi — faqat
  yetishmaganini so'raydi, agentning 30 daqiqa ichidagi xabarlari shu savolga qo'shiladi — va to'liq bo'lsa guruhda Pro-target
  @belgisi bilan paket yuboradi; 4 ish soatida hal bo'lmasa — eslatma. Moderatsiya «hali tasdiqlanmadi» bo'lsa — paket va
  1 ish soatidan keyin eslatma. Standart o'chiq (PRBC → Avtomatik amallar → Pro-target).
- **Eski guruhlar arxivi va botni webdan chiqarish.** Bot guruhdan chiqarilsa (Telegram'da yoki panelda) guruh avtomatik
  arxivga o'tadi: guruhlar ro'yxatida, tanlovlarda va «tahlilga qo'shilmagan guruhlar» matnida ko'rinmaydi; «Arxiv»
  bo'limida turadi (eski savollari statistikada qoladi). Admin uchun: Sozlamalar → Guruhlar → guruh tafsiloti →
  «Botni guruhdan chiqarish» (tasdiq bilan). Bot qayta qo'shilsa — guruh o'zi faollashadi.
- **Avtomatik amallar — 3 rejim.** PRBC → Yangi tochka ruxsatlari: har amal endi «O'chiq / Tasdiq bilan / Avtomatik»;
  soatlik va kunlik limit, faqat ish vaqtida, faqat tanlangan guruhlarda; bajarilgan soni ko'rinadi; «Hammasini
  to'xtatish» tugmasi. Jurnalda kim so'ragani (savol egasi va guruh). Avval yoqilgan amallar «Avtomatik» bo'lib qoldi.
- **«Tasdiq bilan» amallar.** Bu rejimda bot amalni tayyorlaydi va mas'ulga Telegram kartasini yuboradi (hozir → kerak,
  ✅ Bajarish / ✖ Rad); ✅ bosilsa — bot bajaradi va agentga javob beradi, ✖ — savol xodimda qoladi, 24 soatda javob
  bo'lmasa — bekor. PRBC vazifasiga ham izoh yoziladi.

## 2026-11-29

- **Haftalik L1 tahlili.** Dushanbadagi haftalik taklif xabarida endi xodimga ketgan L1 soni o'tgan hafta bilan
  solishtiriladi va har biriga taklif beriladi (yangi standart / ibora / tekshiruv / aniqlovchi savol); to'liq ro'yxat —
  `eval/l1_hafta_YYYYMMDD.md`.
- **Noma'lum skrinshotga — bitta aniqlovchi savol.** Izohsiz rasm yoki «ko'rib bering» kabi mazmunsiz xabar darhol
  xodimga ketmaydi: bot «Nima ishlamayapti?» deb so'raydi (tugmalar: vizit / zakaz / aksiya / nuqta qo'shish / boshqa),
  javob kelgach odatdagidek javob beradi yoki uzatadi; 15 daqiqada javob bo'lmasa — xodimga.
- **L1 / L2 o'lchovi.** Har savol L1 (ma'lumot / tekshiruv bilan yopiladi) yoki L2 (xodim amali kerak) deb belgilanadi.
  /support bosh sahifasida va ertalabki hisobotda: «L1: bot o'zi X%, maqsad 90%, xodimga ketgan L1: N» — har biri sababi
  bilan (standart yo'q / tekshiruv yo'q / kontekst / AI yo'q) va savolga havola.
- **Hisobot va haftalik taklif aniqroq.** Nazorat hisobotida «bot hal qildi» endi odamga uzatilganlarni sanamaydi.
  Haftalik taklifda yangi qoralama faqat kamida 2 savolli mavzudan, ibora kamida 3 mazmunli so'z bilan; izohsiz rasm
  va «ko'rib bering» kabi xabarlar kirmaydi.
- **Bot faqat yetishmagan ma'lumotni so'raydi.** Agent ma'lumotning bir qismini yozgan bo'lsa (masalan, faqat telefon),
  bot «avval so'raladigan ma'lumot» ro'yxatining hammasini emas, faqat yo'q bandlarini so'raydi: «Rahmat! Yana
  quyidagilarni yuboring: ism-familiya, hudud…».
- **Haftalik standart taklifi.** Har dushanba 08:00 dan keyin bot o'tgan hafta odamga uzatilgan va xodim javob bergan
  savollardan mavzu bo'yicha qoralama standartlar (uz + ru) yoki mavjud standartga yangi iboralar taklif qiladi va admin
  chatiga «N ta qoralama — tasdiqlang» deb yozadi. Iboralar umumlashtiriladi (mijoz kodi, ism, hudud olib tashlanadi).
  Qo'lda: `manage.py support_weekly_drafts --dry`.
- **Ertalabki nazorat hisoboti.** Har kuni 09:00 dan keyin (AI hisobotidan keyin) admin chatiga: kecha savollar, bot hal
  qildi (hammasi / mustaqil), odamga uzatilgani — mas'ul bo'yicha, 24 soatdan ortiq ochiq savollar (guruh, mas'ul,
  havola), PRBC vazifalari — ochiq / muddati o'tgan, ijrochi bo'yicha. Test guruhlar kirmaydi. Qo'lda:
  `manage.py support_control_report`.
- **Rasm namunalari tozalandi.** Avtomatik o'rgatilgan 55 ta aloqasiz rasm namunasi olib tashlandi (asosan «vizitni boshlab
  bo'lmayapti»ga yozilib qolgan vizitlar kalendari, do'kon kartasi, bo'sh ekranlar; rasmlar o'chirilmadi). Endi bot rasmni
  avtomatik o'rgatmaydi, agar ekran matni yozuvga zid bo'lsa yoki rasm qo'lda qo'yilgan namunalardan juda uzoq va matni
  yozuvga mos kelmasa.

- **Ma'lumot yozilgan bo'lsa — bot qayta so'ramaydi.** Standart javobda «avval so'raladigan ma'lumot» (ism, telefon, hudud,
  STIR, TT kodi, zakaz raqami) bo'lsa va agent shulardan kamida ikkitasini (bittasi so'ralsa — o'shani) xabarda yozgan
  bo'lsa, bot ro'yxatni qayta so'ramaydi: darhol javob beradi va mas'ulga vazifa ochadi.

- **Baholash aniqroq.** PRBC / 1C kartasi faqat undagi mijoz yoki zakaz kodi savolda ham bo'lsa, xodim «не тот случай» kabi rad etmagan bo'lsa bot hal qilgan deb hisoblanadi.
- **Aksiya turi kirillcha ham taniladi.** «Поставьте скидку соответствующую стронгу», «точка элит», «лояльный клиент» — bot aksiya turini (Strong, Elit, Loyal, VIP, Premium) taniydi va «qaysi aksiya?» deb qayta so'ramaydi.
- **Reply — savolning davomi.** Agent bot saqlamagan xabarga (o'z rasmi, xodim yoki bot xabari) reply qilsa va yangi mijoz / zakaz kodi yozmasa — xabar uning ochiq savoliga qo'shiladi (avval yangi savol ochilardi: «@Guzel_Taipova», «Nma qlshm kere»). Boshqa agentning xabariga reply — alohida savol.
- **O'rganish sifati.** Bot endi faqat salom, 3 so'zdan qisqa, «@kimdir ko'rib bering» kabi mazmunsiz xabarlarni bilim bazasiga savol ko'rinishi sifatida qo'shmaydi. Mavjud yozuvlardagi shunday iboralar ro'yxati PM'ga berildi.
- **Baholash ikki raqam bilan.** `support_eval` endi «hammasi» (har savol) va «mustaqil savollar» (davom xabari ildiz savoli bilan bitta holat) qamrovini beradi; aksiya / 1C / PRBC tekshiruvlari faqat aniq karta yoki to'g'ri so'rash bo'lsa hisobga olinadi. /support holat panelida oxirgi baholash: «Baholash: hammasi X% · mustaqil Y%».
- **Bilim bazasi: biriktirma darhol saqlanadi.** Mavjud yozuvga rasm/video yuklansa yoki o'chirilsa — «Saqlash»ni
  kutmasdan yoziladi (avval panel yopilsa fayl yo'qolardi). Video yuklanayotganda «Yuklanmoqda…» va hajmi ko'rinadi.
  Tasdiq kutayotgan tahrirdagi biriktirmalar ham tasdiqlanganda qo'llanadi.
- **Marshrutga qo'shish qoidasi (egasi).** Agent nuqtani o'z marshrutiga o'zi PRBC'da qo'shadi («Добавить в мой маршрут»);
  qo'sha olmasa — supervayzer 1C orqali qo'shadi. 5 ta standart javob (#2427, #109, #74, #2432, #67) va AI qoidasi
  shunga moslandi.

- **O'rganish asosiy savol ko'rinishlarini o'chirmaydi.** Yozuvda 60 tadan ko'p ko'rinish bo'lsa, avval eng eskisi
  o'chardi — #2372 (aksiya) «skidka chiqmayapti», «скидка не выходит» kabi asosiy iboralarini yo'qotgan edi. Endi birinchi
  20 tasi saqlanadi, eng eski o'rganilgani chiqadi. Yo'qolgan iboralar 4 yozuvga qaytarildi.

- **PRBC: takror ariza va tuman.** «Dublikat ariza» savoliga bot STIR bo'yicha PRBC'dagi mavjud arizalarni (№, holat, sana) ko'rsatadi (nega takror: STIR bir xil, joylashuvi yaqin…); «tumanni tanlab bo'lmayapti» savoliga — yuborilgan lokatsiya bo'yicha viloyat va tumanni aytadi (lokatsiya bo'lmasa so'raydi). Ikkalasi ham faqat o'qiydi.
- **Bitta xabarda bir nechta mijoz.** «Skidka yoqib bering: UZ-…, UZ-…» kabi xabarda har mijoz alohida holat: bot javobida mijozlar ro'yxati, PRBC vazifasida har mijoz uchun alohida band (☐), sarlavhada «N ta mijoz».
- **Test guruh.** Guruh sozlamasida yangi belgi «Test guruh» (VAZIFALAR). Bot unda odatdagidek javob beradi, lekin savollar statistika, tahlil, baholash va nazorat hisoblariga kirmaydi, bilim bazasiga o'rganilmaydi, «hal bo'ldimi?» so'ralmaydi; PRBC vazifa «[TEST]» sarlavhasi bilan, muddat va eslatmasiz ochiladi — Saidabror va Xusniddin'ga shovqin bo'lmaydi.
- **Telefonda qulay.** 768 px dan tor ekranda chap menyu ☰ tugmasi bilan ochiladi (avval doim 72 px joy egallardi), yuqori panel ixchamlashdi. /support, /support/review, /support/knowledge 375 px enida gorizontal surilmaydi.
- **Holat panelidagi savollar soni tuzatildi.** «372 → 181 (−51%)» noto'g'ri edi: o'tgan haftaga guruh tarixidan import qilingan 159 savol va test guruhi (VAZIFALAR) kirgan. Endi panel «Tahlil» bilan bir xil hisoblaydi (faqat jonli savollar, tahlilga qo'shilgan guruhlar); haqiqiy jonli savollar 213 → 221 (+4%).
- **AI tokenlari tejaladi.** AI so'rovining o'zgarmas qismi (bot qoidalari, yangi **bot bilim paketi** — kim nima qiladi, tez javoblar — va mas'ullar ro'yxati) endi har savolda bir xil, provayder uni keshlaydi; savolga xos qism alohida yuboriladi. AI so'rovlar jurnaliga keshdan o'qilgan tokenlar soni yoziladi.
- **Ekran turlariga standart javob.** To'rtta aniq ekran («Новая торговая точка», «Вы не в активной зоне», «Попробовать снова», «пересекающиеся акции») standart javobga biriktirildi: bunday skrinshotga bot o'rgatilgan namuna bo'lmasa ham javob beradi (ekrandagi matn boshqa narsa desa — matn ustun). Mas'uliyatlarda yangi maydon **«Kim uchun»**: agent yoki ofis (ichki IT); support bot agent savollarini faqat agent mas'uliyatlari bo'yicha yo'naltiradi. Real agent iboralari 8 ta mas'uliyatga qo'shildi.
- **Bitta holat — bitta savol (rasm bilan qayta yuborilgan so'rov).** Agent bir xil skidka so'rovini yana rasm bilan yuborsa, AI ishlamayotgan paytda ham endi o'sha savolga qo'shiladi (avval har rasm yangi savol edi). «Этой т.т. тоже нужна скидка», «boshqa klientga ham» — alohida savol. Yangi sinov `support_case_eval`: PM belgilagan 58 suhbatda to'g'ri guruhlangan xabarlar ulushi.
- **Botning xato javoblari tuzatildi (review → Bot javoblari).** «Не работает приложение» (so'zlar teskari tartibda ham) endi «ProTarget sekin / ilova ishlamayapti» standartiga tushadi; avval «решает Supervayzerlar» berilardi. «Navoi sr1», «Sr.1» kabi hudud/pozivnoy savol o'xshashligini buzmaydi. Yangi toifa **Narx**: «изменения в ценах, сделайте синхрон в 1С» — Saidabror'ga (avval Pro-target a'zosiga yuborilardi). Bot javobida tashqi jamoa a'zosining shaxsiy ismi o'rniga jamoa nomi («Pro-target») yoziladi.
- **PRBC'da takror vazifa yaratilmaydi.** PRBC vazifani yaratib javobi yetmasa, bot qayta urinishdan oldin o'sha vazifani
  qidirib topadi (avval bitta savolga ikkita vazifa ochilgan edi — TASK-3281/3284). «Vazifasiz savollar» backfill'i
  takror savolni mavjud vazifaga bog'laydi.
- **Aksiya so'rovida 1C faktlari.** Bot aksiya so'rovi javobiga 1C'dan qo'shadi: TT yopilgan («Закрыто»), TT turi (FOOD;
  «Strong» emas va h.k.), aksiya tovari qoldig'i 0. 30 kundagi 39 aksiya so'rovidan 13 tasida shunday fakt topildi
  (masalan, «скидку можно sr2 Urgench» — TT 1C'da yopilgan). NONFOOD'ning 9 raqamli UZ-kodlari (UZ-000010703) endi
  taniladi — avval bot ularni ko'rmay, kodni qayta so'rardi.
- **O'zbekcha (kirill) yozgan agentga — o'zbekcha javob.** Rus klaviaturasida ў/қ/ғ/ҳ siz yozilgan o'zbekcha («бошка
  клиентларга ишлаяпти», «скидка чикмаяпти») endi o'zbekcha deb aniqlanadi (avval ruscha javob borardi). Faqat skrinshot
  yoki juda qisqa matn bo'lsa — javob tili savol beruvchining oldingi savollaridan, bo'lmasa o'zbekcha (ekrandagi ilova
  ruscha bo'lgani bilan agent o'zbek bo'lishi mumkin). Bilim bazasiga ikki standart (uz + ru): «Товары в подарок» (sovg'a
  tanlash, jami N dona) va «Выбор акции» / «Выбранная акция недоступна» (kesishgan aksiyalar, bittasini tanlash).
  Skrinshotga «bu nima degani», «что делать», «qilolmayapman» kabi umumiy savol yozilsa — javobni ekrandagi aniq xabar hal
  qiladi.

- **AI limitlari — admin chatiga xabar.** Bot AI provayderi balansi yoki limiti tugaganda (🔴/🟠), qayta ishlaganda (🟢),
  ikkala provayder ham ishlamay bot AI'siz qolganda (⚠️) va ichki kunlik limit 50/80/95/100% ga yetganda admin chatiga
  yozadi; har kuni ertalab 📊 AI hisobot (so'rovlar, tokenlar, holat). Batafsil — [Support bot](/docs/support-bot).

- **Agent marshruti 1C'dan.** «Agentda 19 nuqta o'rniga 4», «marshrut kunlar bo'yicha emas» — bot 1C'dagi marshrutni
  kunlar bo'yicha ko'rsatadi («Du 22, Se 32 … Bugun (Pay) — 32 nuqta»); agent — matndagi pozivnoy yoki savol beruvchining
  kartasidan. Ostida PRBC'dagi marshrut muddati. Batafsil — [1C ulanishi](/docs/1c).
- **Qoldiq va tovar 1C'dan.** «Заказ не оформлен: недостаточно остатка» skrinshotiga bot shu ombordagi hozirgi qoldiqni
  aytadi (yetsa — «Повторить отправку», yetmasa — miqdorni kamaytirish); «tovar programmada yo'q» savoliga — qaysi
  omborlarda qancha bor va ombor aniq bo'lsa narxi (narx qo'yilmagan / qoldiq 0 — Saidabror). Qoldiq har soatda, katalog
  har sutkada yangilanadi. Batafsil — [1C ulanishi](/docs/1c).
- **«Отклонена» ekrani — «kuting, moderatsiyada» javobi berilmaydi.** «Уведомления» ro'yxatida «Заявка на регистрацию ТТ
  отклонена» bo'lgan skrinshot rasmi «moderatsiyaga yuborilgan» ekraniga o'xshagani uchun bot «kuting, o'zi tasdiqlanadi»
  degan edi. Endi ekranda «отклонен» / «rad etildi» bo'lsa va tanilgan javob rad etish haqida bo'lmasa — rasm o'xshashligiga
  ishonilmaydi. Bilim bazasiga yangi shablon: «Заявка на регистрацию ТТ отклонена» (sababi bildirishnomada, ko'p uchraydigan
  sabablar, tuzatib qayta yuborish; tushunarsiz bo'lsa — Pro-target).

- **Zakaz holati 1C'dan.** «Заказ №254966 отменен», «359649/1 отклонен», «yetkazildimi» — bot 1C'dagi holatni aytadi
  (qabul qilingan / yig'ilmoqda / yetkazishda / yetkazilgan / bekor / rad etilgan). Ilovada «отменен», 1C'da joyida bo'lsa —
  «xabar ProTarget tomonidan». Raqam yo'q — so'raydi. 1C ulanishi yoqilgach ishlaydi. Batafsil — [1C ulanishi](/docs/1c).
- **1C ulanishi sozlamasi.** Support bot → Sozlash → **1C ulanishi** (`/onec`): FOOD va NONFOOD bazalari uchun manzil,
  login, parol (faqat yoziladi, shifrlangan), yoqish va «Ulanishni tekshirish» (`ping`). Bot 1C'dan faqat o'qiydi —
  zakaz yaratish, status o'zgartirish, vizit va vozvrat so'rovlari kodda bloklangan. Batafsil — [1C ulanishi](/docs/1c).

## 2026-11-28

- **Mijoz kartasida 1C'ning hozirgi holati.** «ProTarget'da / marshrutda chiqmayapti» savolida ariza kartasidagi marshrut,
  ProTarget va bo'linma holati endi 1C'dan qayta so'raladi (natija 1 soatdan eski bo'lsa, har ariza soatiga bir marta) —
  avval kunlar oldingi holat ko'rinardi.
- **«Agentda 19 nuqta o'rniga 4», «marshrut tugagan» — bot 1C marshrutini tekshiradi.** Savol beruvchining 1C'dagi marshrut
  hujjati (muddati, nuqtalar soni, amalda / tez tugaydi / tugagan) PRBC orqali o'qiladi; tugagan bo'lsa — supervayzer
  uzaytirishi aytiladi. Faqat o'qish.
- **«Arizam qachon o'tadi?» — kod yozmasa ham.** Agent ariza holatini so'rasa-yu UZ-kod / STIR yozmasa, bot uning PRBC'dagi
  so'nggi arizalarini (14 kun) o'qib, holati va nima qilish kerakligini aytadi (agent PRBC'ga bog'langan bo'lsa).
- **«Этот ИНН уже есть в 1С» — bot 1C'dagi nuqtalarni ko'rsatadi.** STIR / JShShIR bo'yicha PRBC orqali 1C'dagi kontragent
  va nuqtalar o'qiladi: kod, nomi, hudud, TT turi, faol/yopiq, kimning marshrutida va qaysi kunlari — agent yangi ariza
  ochmasdan mavjud nuqtani marshrutiga qo'shadi. STIR yozilmagan bo'lsa — bot so'raydi. Faqat o'qish.
- **Aksiya so'rovi: bot yetishmagan ma'lumotni so'raydi.** «Skidka yoqib bering», «13% скидка не выходит» kabi savolda
  bot nuqta, aksiya, hudud (va «chiqmayapti»da tovar) bormi tekshiradi; yo'q bo'lsa bitta xabarda faqat shularni so'raydi,
  bor bo'lsa — nima qabul qilinganini yozib, Saidabror'ga shu ma'lumot bilan vazifa ochadi. Avval bot har safar bir xil
  uzun ro'yxatni so'rardi (agent hammasini yozgan bo'lsa ham). 1C tekshiruvi — 1C ulanishidan keyin.
- **O'xshash savol qidiruvi shovqinga chidamli.** Salom, hudud/pozivnoy (Sr1, K4), shahar nomi va «куриб беринг» kabi
  so'zlar o'xshashlikni pasaytirmaydi — savol yadrosi bo'yicha ham solishtiriladi. 14 kunlik 217 jonli savolda 11 tasi
  endi bazadan to'g'ri javob topadi («SR1 Andijon perechesleniya qo'shib berilar» → perechisleniya, «Акция для аптек не
  работает … Urgench SR 1» → aksiya); AI'siz baholash 41% → 46%.
- **PRBC holat kartasi faqat holat savoliga.** «Можете этому клиенту изменить локацию?» + TT skrinshoti (UZ-00034372)
  savoliga bot faqat «Статус в PRBC» kartasini bergan edi. Endi savol matni lokatsiya, aksiya, zakaz, to'lov va boshqa
  ish haqida bo'lsa, karta berilmaydi — savol o'z mavzusi bo'yicha javob/mas'ulga ketadi.

- **AI javobining yorlig'i — javob tuzilgan yozuv.** Avval AI javobiga o'xshash savol qidiruvi topgan yozuv yorliq
  bo'lardi, AI esa boshqa yozuvdan javob yozgan bo'lishi mumkin edi. 28558 da AI aksiya javobini bergan, yorliq PRBC
  «Данные контрагента не получены» bo'lgan: toifa «client» → Pro-target chiqqan va vazifa ochilmagan. Endi yorliq — javob
  matni mos kelgan yozuv (mos kelmasa — yorliqsiz). Oxirgi 7 kundagi AI javoblari yorliqlari qayta hisoblandi.
- **Toifa mas'uli Pro-target bo'lsa ham, ichki xodimning ishi unda qoladi.** Tanilgan yozuv mas'uli yoki javobda nomi
  aytilgan xodim ichki xodim bo'lsa — mas'ul va PRBC vazifasi o'shanga (avval «Pro-target» deb vazifa ochilmasdi).
- **PRBC ijrochisi = support qarori.** Vazifa endi birinchi navbatda support boti tanlagan mas'ulga ochiladi (toifa
  mas'uli, mavzu mas'uli, agent @belgilagan xodim). Avval savolga birinchi javob yozgan xodim va bilim bazasidagi yozuv
  mas'uli oldin turardi, shuning uchun bugun 6 vazifadan 2 tasi noto'g'ri odamga tushdi (TASK-3283, TASK-3286).
  Xodim javobi faqat o'zi bajarayotgan bo'lsa hisoblanadi: «@Guzel_Taipova», «@StargroupSaid караб бер», «Eldar»,
  «manga emas bu», «guruhga yozing», faqat @belgidan iborat xabar — uzatish, javob emas. Ichki xodimga uzatilsa — vazifa o'sha xodimga; tashqi jamoaga
  (Pro-target) uzatilgan savolga vazifa ochilmaydi.
- **Dam olish kunlari.** Ish kuni bo'lmagan kunda (Sozlamalar → Ish vaqti → ish kunlari; standart dushanba–juma) bot javob
  topa olmay savolni mutaxassisga uzatsa, savol egasiga qisqa yozadi: bugun mutaxassislar uchun dam olish kuni, yechimni
  bazadan o'zi qidirdi, topilmadi — keyingi ish kuni ertalab mas'ulga qayta eslatadi. Dam kuni mutaxassislar guruhda
  bezovta qilinmaydi; keyingi ish kuni ertalab (9:05) guruhda «🗓 dam olish kunida tushgan savol» deb eslatiladi.
- **Deploy endi Redis'ni qayta ishga tushirmaydi** (faqat `foydali-redis` unit fayli o'zgarsa yoki to'xtagan bo'lsa) —
  avval har deployda ochiq jonli ulanishlar uzilib, jurnalda «Connection closed by server» xatolari chiqardi.
- **Serverda fayli saqlanmagan («slim») rasmlar — barcha yo'llar tekshirildi.** Albomda 2-rasm (fayli yo'q) eng yaxshi
  moslik bo'lsa, OCR endi o'z rasmidan o'qiladi (avval asosiy rasm matni olinardi). Eskizga almashgan rasm qayta
  ishlanganda OCR eskizdan emas, Telegram'dagi aslidan. PRBC vazifasi, admin xabari va javob biriktirmasi — asli
  (eskiz emas, fayl yo'q bo'lsa ham). Panel: fayli yo'q rasm endi eskiz bilan ko'rinadi (avval faqat «Telegram» havolasi).
  O'rganish: fayli o'chgan namunalarning OCR matni tashlab yuborilmaydi. Eski rasmlarni tozalash bir xil rasmni ishlatayotgan
  yangi savolning faylini o'chirmaydi.
- **«Account is disabled» (PRBC akkaunti to'xtatilgan) — bot sababini aytadi.** Skrinshot yoki matn bo'yicha bot PRBC'dan
  akkauntni topadi va yozadi: kimning akkaunti, bo'lim, qachondan to'xtatilgan, sabab (administrator qo'lda / 1C'da
  bo'shatilgan / guruhdan chiqqan…), 1C xodimi qaysi akkauntga bog'langan (boshqa faol akkaunt bo'lsa — o'sha bilan kirish
  kerak) va nima qilish kerak. Kimniki ekanini aniqlab bo'lmasa — raqam va F.I.Sh. so'raydi. PRBC'da hech narsa
  o'zgartirilmaydi; savol IT mutaxassisiga vazifa bilan.
- **«Raqam boshqa akkauntda» javobi oddiy tilda.** Xodimga G1–G7 ro'yxati o'rniga: qaysi akkauntlar topildi va nega
  avtomatik bog'lab bo'lmaydi (1–3 sabab). To'liq shartlar — mutaxassis kartasida va panel sinovida.
- **«Bu raqam boshqa PRBC akkauntiga bog'langan»: ma'lumot yetmasa bot so'raydi.** Skrinshotda raqam bo'lmasa va bot
  PRBC'da ikkala akkauntni topa olmasa — xodimning telefon raqami va F.I.Sh.ni so'raydi, javobdan keyin PRBC'dan
  tekshirib aniq natija beradi. Avval bu so'rov faqat avtomatik amallar yoqilganda bo'lardi. Skrinshotni ROP/supervayzer
  yuborgan bo'lsa ham akkauntlar xodimning o'zi bo'yicha topiladi.
- **Ketma-ket yuborilgan ikki xil skrinshot — ikki alohida javob.** Agent 1–2 daqiqa ichida ikki turli ekran yuborsa
  (masalan 1C «Таблица ProTarget» va PRBC «This number belongs to another account»), ikkinchisi birinchisining «davomi»
  deb javobsiz yopilardi. Endi ekran turi yoki ekrandagi matn farq qilsa — alohida savol, alohida javob.
- **Tanilgan ekranda ham matn o'qiladi.** Rasm o'xshashlik bo'yicha tanilganda (diskka yozilmagan rasm) OCR bo'sh qolib,
  bot faqat rasm o'xshashligiga (85%) tayanib noto'g'ri standart javob berardi. Endi matn ham o'qiladi va hal qiladi.
- **Backend 5 ta worker bilan (panel parallel so'rovlarda kutmaydi).** Yangi servis `foydali-redis` (faqat unix socket,
  TCP yo'q, diskka yozmaydi) — worker'lar o'rtasida WebSocket xabarlari va kesh. Endi bitta og'ir so'rov (AI, rasm
  guruhlash) sahifadagi boshqa so'rovlarni kutdirmaydi. Bir vaqtda faqat bitta worker AI tarjima qiladi (takror AI
  chaqiruvi yo'q). Redis to'xtasa sayt ishlayveradi (kesh bo'sh deb hisoblanadi). Sozlash va orqaga qaytarish —
  Texnik bo'lim → «Panel tezligi» (`ZONA_WEB_WORKERS`, `ZONA_REDIS_URL`). O'lchov (10 parallel so'rov, 20 marta):
  so'rov p95 2,5 s → 1,1 s, sahifa p95 3,9 s → 1,3 s (3 worker bilan 2,5 s edi — shuning uchun 5). Shu kuni tuzatildi: birinchi deploydan keyin
  WebSocket (jonli yangilanish) har ~5 s da uzilib qayta ulanardi (Redis kutish vaqti = ulanish chegarasi) — endi uzilmaydi.
- **Guruh savollari ro'yxati 100 tadan yuklanadi** (avval 300 ta: har 15 s ~0,9 s va ~650 KB — ochiq har tab backendni
  doimiy band qilardi). Pastda «Yana yuklash (+100)». Havola bilan ochilgan savol (`/support?q=…`, masalan PRBC
  vazifasidan) ro'yxatda bo'lmasa ham alohida yuklanib ochiladi (avval bo'sh oyna qolardi).
- **Semantik qidiruv prod'da yoqildi** — chegara 93%, farq 0.02 (Sozlamalar → Bot). O'lchov: savolga ~45 ms, bot
  xotirasi +~500 MB; AI'siz qamrov 41% → 41–44% (asosiy o'sish — yangi standartlar bilan).
- **Yangi toifa «Yetkazib berish» (dostavka, dostavshik) va akt sverka → To'lov.** Ikkalasi Saidabror ishi: bot javob
  bersa ham PRBC vazifa ochiladi. Sozlamalar → Toifa mas'ullari'da «Yetkazib berish» — Saidabror.
- **Agent xodimni @belgilab yozsa (masalan «@StargroupSaid …») — vazifa o'sha xodimga** (Pro-target'dan tashqari; bot
  standart javob bilan to'liq hal qilgan bo'lsa — yo'q). Faqat skrinshot yuborilgan savol ham vazifa bo'la oladi.
- **PRBC vazifalari: mas'ulning ishi endi har doim vazifa bo'ladi.** Avval vazifa faqat savol odamga uzatilganda ochilardi;
  bot «Saidabror bajaradi» deb uzatganda (handoff), aksiya/to'lov so'roviga ko'rsatma berganda yoki agent bot javobidan
  keyin yana yozib savol qayta ochilganda — vazifa ochilmasdi (28.11 da shunday savollar vazifasiz qoldi). Endi toifa
  mas'uli (Saidabror: aksiya, to'lov, qoldiq, tovar; Xusniddin: kirish, PRBC yangi nuqta; Jahongir: tarmoq) bajaradigan har
  so'rov — vazifa. Bot o'zi to'liq hal qilgan standart javob (shablon, ekran, PRBC holat kartasi) — vazifa emas.
  Pro-target (tashqi jamoa) — hech qachon vazifa yo'q. Bir holat — bitta vazifa (takrorlar izohga qo'shiladi).
- **Panel tezroq (savollar ro'yxati, Support sozlamalari).** Savollar ro'yxati (`messages/`, limit=300) har savol uchun
  vazifa, rasm yorlig'i va javob guruhini alohida so'ramaydi — so'rovlar soni qatorlar soniga bog'liq emas (avval
  300 qatorda ~330 qo'shimcha so'rov, ~1 s). Support sozlamalari sahifasi birinchi ochilishda ~0,8 s kutmaydi (Telegram
  tarix kutubxonasi faqat borligi tekshiriladi, yuklanmaydi). Sababi: panel bitta jarayonda ishlaydi — bitta sekin
  so'rov sahifadagi qolgan so'rovlarni ham kutdiradi (review sahifasida 8–14 s kuzatilgan).
- **PRBC vazifa ijrochisi: «guruhda ko'p javob beradigan xodim» yo'li olib tashlandi.** Savolga javob yozgan xodim,
  mavzu mas'uli, toifa mas'uli va guruh ijrochisi bo'lmasa — standart ijrochi. Avval shu holatda guruhda eng faol xodim
  tanlanardi va toifa egasi qoidasi chetlab o'tilardi (masalan TASK-3272 — ROP guruhidagi faol xodimga tushgan).
  PRBC sozlamalari → Guruh jadvalida «Avto» endi «toifa mas'uli / standart ijrochi».
- **Semantik qidiruv aniqroq — «ikkilanish» qoidasi.** Model o'xshashliklari zich (aloqasiz savollar ham 0.90+), shuning
  uchun faqat chegara yetmas edi: endi eng yaqin yozuv ikkinchisidan kamida 0.02 ga yuqori bo'lishi ham shart, aks holda
  javob yo'q — savol odamga o'tadi. Sozlash (`support_semantic --tune`) endi «standarti yo'q savol»ni ham sinaydi
  (ibora to'g'ri yozuvi yo'qdek qidiriladi — javob berilsa, xato). 374 ta haqiqiy iborada: chegara 94% + farq 0.02 →
  qamrov 37%, aniqlik 99%, standarti yo'q savolga xato javob 3%. Tavsiya etilgan chegara — **94%**. Baholashda
  savolning o'zi indeksda bo'lsa endi hisobga olinmaydi (avval o'zi bilan 1.00 o'xshashlik berib, natijani oshirardi).
- **Izohsiz skrinshot endi e'tiborsiz qolmaydi.** Agent faqat rasm yuborsa, bot izoh kelishini 3 soniya kutadi; qayta
  ishlashda rasm bazadan olinardi, lekin diskda fayli yo'q (joy tejash) bo'lsa matni o'qilmay, savol «bo'sh» deb
  o'chib ketardi («rasmni ko'ryapman» yozuvi chiqib yo'qolardi). Endi rasm Telegram'dan qayta olinib o'qiladi.
- **Skrinshot matni yana o'qiladi (OCR).** Ko'p uchraydigan ekran turidagi rasm diskka yozilmaydigan bo'lgach (joy
  tejash), bot shu rasmlarning matnini ham o'qimay qo'ygandi — 6 soatda 7 rasmdan 5 tasi «ko'r» qolgan. Endi fayl
  saqlanmasa ham rasm xotirada OCR va jonli PRBC tekshiruvidan o'tadi.
- **«✅ Торговая точка создана в 1С» ekrani endi IT support'ga ketmaydi.** Bu muvaffaqiyat xabari — nuqta 1C va PRBC'da
  bor. Bot ekrandagi 1C kodi (UZ-…) bo'yicha PRBC'dan jonli holatni o'qib javob beradi; hammasi joyida bo'lsa —
  «qayta qo'shish shart emas, ProTarget'da sinxronizatsiya qiling, baribir ko'rinmasa ProTarget jamoasi ko'radi»
  (toifa: klient → Pro-target).
- **Bilim bazasi: javobga fayl qo'shish tuzatildi.** Yozuvni tahrirlash oynasida «Javob bilan yuboriladigan fayllar» ga
  rasm/video yuklansa, fayl ro'yxatga tushmay yo'qolardi: bot shu yozuvni ishlatganda (Ishlatildi +1) oyna qayta
  yaratilib, yuklangan fayl va yozilgan matn tushib qolardi; «Saqlash» esa eski ro'yxatni saqlardi. Endi oyna faqat
  boshqa yozuv ochilganda yangilanadi — yuklangan fayl saqlanguncha joyida turadi.
- **To'lov toifasi xatosi tuzatildi.** «chek» so'zi korxona nomidagi «MAS'ULIYATI **CHEK**LANGAN JAMIYAT» ga ham mos kelib,
  savol To'lov toifasiga (Saidabror) tushardi — endi faqat alohida «chek» / «чек» so'zi. Masalan PRBC «Торговая точка
  уже есть в 1С» skrinshoti bilan kelgan savol noto'g'ri Saidabror'ga yo'naltirilgan edi. Shu holat uchun «PRBC → 1C:
  klient 1C'da allaqachon bor» standartiga rus ekran matnining shartlari qo'shildi (javob videosi bilan, bot o'zi yuboradi).
- **AI'siz semantik qidiruv (standart — o'chiq):** FAQ topilmagan savolga serverdagi kichik ko'p tilli model bilan
  ma'nosi eng yaqin tasdiqlangan javob; AI limiti va internetga bog'liq emas. Sozlamalar → Javob berish → «Aniqlik va
  tezlik»: «Semantik qidiruv» va chegara. Chegara belgilangan iboralar to'plamida aniqlik ≥90% bo'yicha tanlanadi.
- **AI'siz sinov to'g'rilandi:** `support_smoke` va `support_eval` (AI'siz) endi jonli botdagidek to'liq yo'lni
  (shablon, FAQ, qoida) tekshiradi, faqat AI chaqirilmaydi. Avval faqat «tez yo'l» tekshirilardi — FAQ pastroq
  ishonch bilan topiladigan savollar «topilmadi» bo'lib, qamrov kam ko'rsatilardi.
- **PRBC «Yangi tochka» tekshiruvi aniqroq.** Bot «yangi tochka qo'sha olmayapman» savoliga PRBC ruxsatlarini tekshirib
  javob beradi. Endi nuqtani allaqachon qo'shgan-u ProTarget'da ko'rmayotgan, aksiya yoki lokatsiya haqida yozgan agentga
  bu javob berilmaydi («подключенияда чикмаябди», «tochka qo'shdim, aksiya qo'shilmayapti» — o'z standart javobiga
  o'tadi); «+» tugmasi, dostup yoki «Новый клиент» bo'limi aniq aytilsa — tekshiruv ishlaydi. Sababi: avtomatik amallar
  sinov rejimida 13 ta haqiqiy savoldan 4 tasi noto'g'ri tanilgan edi.
- **Deploydan keyingi bot sinovi — doimiy buyruq:** `support_smoke` (3 asosiy savol, PASS/FAIL) va `--standards 15`
  (15 standart × 5 haqiqiy ibora, AI'siz qamrov). Texnik bob → deploy tartibi, 6-qadam.
- **Yon menyu:** yig'ilgan holatda guruhlar (Support / Vazifalar / Sozlamalar...) ingichka chiziq bilan ajratiladi;
  belgi ustiga kelinsa nomi chiqadi.
- **Tasdiqlash navbati:** filtrlar bitta qatorda (Claude belgisi — ixcham ro'yxat); kartadagi mas'ul — matn va
  «o'zgartirish»; klaviatura bilan ishlash: ↓/↑, A — tasdiqlash, R — rad, S — standartga, E — tahrir.
- **Sozlamalar tartibli:** guruhlar — ixcham jadval (bitta ekranga sig'adi); «Javob berish» — yig'iladigan bo'limlar va
  bitta «saqlanmagan o'zgarishlar» paneli (3 xil «Saqlash» o'rniga); toifa mas'uli yonida 30 kunlik savollar soni va kim
  haqiqatda javob bergani, mos kelmasa — ⚠.
- **Bosh sahifa — holat paneli:** «Guruh savollari» tepasida 4 ta karta: bot hal qilgan ulush (maqsad 80%, o'tgan
  haftaga nisbatan ▲/▼), odamga uzatilganlar va kimga, xato/👎 javoblar, tasdiq kutayotganlar — har biri o'z sahifasiga.
- **Panel tezligi:** bilim bazasi yozuvlari 60 tadan ko'rsatiladi (pastga yetganda keyingilari o'zi yuklanadi — 400+ karta
  birdan chizilmaydi); rasm turlari sahifasida teg ro'yxati faqat ochilganda to'ldiriladi.
- **Rasmlar tezroq va kam joy:** bir xil rasm qayta o'qilmaydi (iz, OCR, qizil xato — oldingisidan); tanish ekran turida
  yetarli namuna bo'lsa yangi fayl serverga yozilmaydi (Telegram havolasi qoladi, PRBC vazifasiga baribir
  biriktiriladi). Panelda rasmlar faqat ko'ringanda va eskiz sifatida yuklanadi, asli — bosilganda; o'rgatilmagan
  savol rasmlari fayli 30 kun saqlanadi.
- **Yangi toifa «PRBC: yangi nuqta».** PRBC orqali yangi nuqta qo'shish savollari («Заявки на точки», «ИНН/ПИНФЛ уже
  есть в 1С», «magazin dabavit qilolmayapmiz», «Tochka kushilmayabdi») endi «Klient / nuqta» (Pro-target) ga emas,
  alohida toifaga tushadi — mas'uli Sozlamalar → Javob berish → Toifa bo'yicha mas'ul (standart: Xusniddin, zaxira — IT
  support). Matnda ProTarget podklyucheniyesi, moderatsiya yoki vizit bo'lsa — Klient/Vizit'da qoladi. «Подключение»,
  «дукон» so'zlari ham Klient toifasini aniqlaydi. Sabab: baholashda odamga uzatilgan savollarning faqat 41% ida mas'ul
  to'g'ri edi, asosiy xato — shu savollar.
  PRBC zayavkasining holati so'ralsa («Ожидает проверки», «Черновик», «Отклонена») — bu moderatsiya, Klient (Pro-target)
  toifasida qoladi. «Программа секин / долго грузит / ilova ishlamayapti» endi Sinxronizatsiya toifasiga tushadi (avval
  toifasiz qolardi va mas'ul belgilanmasdi).
- **AI himoyasi:** `support_eval` endi standart holatda AI sarflamaydi (`--with-ai`, `--judge` — aniq ko'rsatilsa);
  AI provayderlari ketma-ket xato bersa (limit/balans), suhbat-AI chaqirilmaydi. 27.11 kechasi bepul Gemini limiti
  baholash tufayli tugagan — AI javoblari limit tiklanguncha to'xtagan.
- **Suhbat: bitta savol = bitta holat.** «Assalomu alaykum, hali ham chiqmayapti» endi yangi savol emas — davom;
  shu klient/zakaz kodi — davom, boshqa kod — yangi savol; salom bilan boshlangan savol va izohli rasm noaniq bo'lsa —
  AI qaror qiladi (avval har doim yangi savol ochilardi).
- **Bot aniqligini o'lchash:** yangi server buyrug'i `support_eval` — xodim javob bergan savollarga bot nima javob
  berardi va u to'g'rimi (AI-hakam), qamrov va mas'ul to'g'riligi; natija faylga. Hech kimga hech narsa yuborilmaydi.

## 2026-11-27

- **PRBC vazifalari sifati:** takror qoidasi «bitta holat — bitta vazifa» (agent + klient/zakaz/STIR + muammo): turli
  klientlar — alohida vazifalar, shu klient haqida qayta yozilsa — izoh; «тоже самое» — ochiq vazifaga izoh. Mas'ul
  topilmasa vazifa ochilmaydi. Sarlavha salom/«кушиб беринг» emas — keyingi mazmunli xabardan yoki skrinshot xatosidan.
  @IT_StarGroup ijrochi bo'lmaydi (operatorga).
- **Review navbati haftalik avtomatik yopiladi** — yakshanba 03:45 (`foydali-close-review.timer`, 7 kundan eski yozuvlar).
- **Sozlamalar sahifasi tezlashdi:** «Javob berish» bo'limida raqamli maydondan chiqilganda (o'zgarmagan bo'lsa ham) saqlash
  va sahifaning qayta yaratilishi sikl hosil qilib, serverga to'xtovsiz so'rov yuborardi. Endi faqat qiymat o'zgarsa
  bitta saqlash va bitta yangilash.
- **Salomga javob bermaydi:** «Assalam aleykum», «Ассаламу алейкум», «Всем доброе утро», «Добрый день» endi savol
  hisoblanmaydi (avval bot ularga bilim bazasidagi parol yoki aksiya javobini qaytarardi, chunki bu so'zlar yozuvlarning
  savol ko'rinishlariga tushib qolgan edi). Bilim bazasidan bunday savol ko'rinishlari tozalandi (versiyada saqlangan).
- **PRBC vazifa to'g'riligi:** tashqi jamoa (Pro-target) mas'ul bo'lgan savolga vazifa ochilmaydi va boshqa xodimga
  tushirilmaydi (avval birinchi a'zoga — @Guzel_Taipova ga yoki keyingi xodimga — Saidabrorga ochilardi); Pro-target
  a'zolari ijrochi/kuzatuvchi bo'lmaydi. **Statistika:** Tahlil → xodimlar jadvalida @IT_StarGroup javoblari asosiy
  operatorga (Xusniddin) yoziladi; Pro-target a'zolari alohida qatorda.
- **Inventar: "Tasdiqnomalar" bo'limi olib tashlandi** (`/inv/acks` va mobil menyudagi tab). Havolani IT bo'limi
  ichki tizim orqali yuboradi: Import / Eksport → "Tasdiqlash havolalari (Excel)". Filial xodimi faqat egasining
  telefoni va Telegramini yozadi. Filial xodimlari uchun PDF va video qo'llanma (UZ/RU) tayyorlandi.
- **Bot salomlashuv va mazmunsiz savollardan o'rganmaydi.** «Assalomu alaykum», «Нукус к3», «Тут тоже самое»,
  «@Guzel_Taipova», «Почему так ?» kabi savollar va «Готово», «отвязала, переподключите», «Tuzatildi ✅», «Bu
  so'rovni … bajaradi» kabi javoblar endi bilim bazasiga nomzod bo'lmaydi (standartga qo'shishda ham). Navbatni
  yopish uchun server buyrug'i: `support_close_review` (--dry-run, --older-than, --only-same).
- **Toifa mas'uli — asosiy va zaxira.** Support sozlamalarida har toifaga ikkinchi ustun: zaxira mas'ul (aralash ishlar,
  masalan aksiya). Javobda asosiy bilan birga belgilanadi, PRBC vazifasida kuzatuvchi.
- **Dasturchilar jamoasi:** xodim kartochkasida yangi maydon «Jamoa a'zosi» — Kamoliddin va Timur «Dasturchilar
  jamoasi»ga (Ulug'bek, Alisher bilan) qo'shiladi: jamoa mas'ul bo'lgan savolda belgilanadi, hisobotda jamoa
  ostida, haftalik yuklamada jamoa ulushi.
- **Umumiy akkauntning asosiy operatori:** jamoa a'zolari ro'yxatida «Asosiy operator» — @IT_StarGroup uchun
  Xusniddin: bu akkauntdan yozilgan javoblar hisobotda va PRBC vazifalarida Xusniddinga yoziladi.
- **Toifa qoidalari kengaydi:** «ТТ / точка / tochka» → Klient, «доступ / dostup / ruxsat / позывной / pozivnoy» →
  Kirish.
- **«Bu raqam boshqa PRBC akkauntiga bog'langan» — bot aniqlaydi va ruxsat bilan hal qiladi.** Guruhda shu xato
  (matn yoki skrinshot) kelsa, bot 1C dagi eski akkaunt va Telegram orqali ochilgan yangi akkauntni topadi, 7 ta
  xavfsizlik shartini tekshiradi va javobda yozadi. Panelda amallar yoqilsa: xodimdan raqamini bot shaxsiy chatida
  tugma orqali so'raydi (faqat o'z kontakti), 1C xodimini eski akkauntdan uzib yangisiga bog'laydi, eski akkauntdagi
  raqamni bo'shatadi (buzmaydi); xato bo'lsa hammasini qaytaradi. Har amal jurnalda, ortga qaytariladi. Standart —
  amallar o'chiq. Panelda bitta odamni tekshirish, sinov rejimi va ikki akkauntli xodimlar ro'yxati.
- **Toifa mas'uli — butun jamoa:** Support sozlamalarida har jamoa ro'yxati boshida «Butun jamoa» varianti (masalan
  Pro-target — Guzel va Eldar); tanlansa javobda va vazifada jamoaning barcha a'zolari belgilanadi. Oldin backend
  qabul qilardi, lekin sozlamada tanlab bo'lmasdi.
- **Yangi bot amallari (har biri ruxsat bilan, standart o'chiq):** Telegram ma'lumotini yangilash; «Vazifalar» va
  «Chat» moduliga A'zo ruxsati («PRBC'da vazifalar ko'rinmayapti», «PRBC chat ochilmayapti»); mavjud nuqtani
  marshrutga qayta qo'shish (1C band bo'lgan bo'lsa). Panel sinovida savol turi tanlanadi. Hisobni tasdiqlashga bot
  tegmaydi — guruhga qo'shilganda PRBC o'zi tasdiqlaydi.
- **Bot amallari — har biri alohida ruxsat bilan.** Standart holatda bot «yangi tochka» muammosini faqat aniqlaydi va
  javobda yozadi (nima yetishmaydi, nima kerak) — PRBC'da hech narsa o'zgarmaydi, savol mutaxassisga o'tadi. Panelda
  amal yoqilsa (ruxsat, rol, guruh bo'limi, pozivnoy, ma'lumotnoma yangilash, arizani 1C ga qayta yuborish) — bot o'zi
  bajaradi va javobda nima qilinganini (oldin → keyin) yozadi. Doimiy nazorat endi faqat hisobot.
- **Pozivnoy to'liq yozilguncha so'raladi:** «sr1» kabi noto'liq javobga bot mos variantlarni ko'rsatib qayta so'raydi
  (3 martagacha). **Bo'lim — guruhga qarab:** xodim savol yozilgan guruhga mos PRBC bo'limiga qo'shiladi.
- **Sinab ko'rish va ortga qaytarish:** panelda xodim + savol + guruh bo'yicha bot javobini PRBC'ni o'zgartirmasdan
  ko'rish; jurnalda har o'zgarishning oldingi/keyingi holati va «Ortga qaytarish» tugmasi.
- **«Не удалось подключиться к серверу» / «Долго грузит и выдает ошибку»** — standart javob: «Перезайдите в
  приложение», mas'ul — Guzel.
- **«Yangi tochka qo'sha olmayapman» — bot o'zi hal qiladi.** Guruhda shu savol yoki «ни одно подключение к 1С»
  skrinshoti kelsa, bot xodimni PRBC'da tekshiradi: hisob faol, rol, asosiy bo'lim, «Integratsiyalar» ruxsati va 1C
  pozivnoy. Yetmaganini o'zi beradi, pozivnoyni xodimdan so'raydi va 1C ro'yxatidan topib biriktiradi, so'ng
  «ilovani yopib qayta oching» deydi. Hal qilib bo'lmasa — topganini yozib mutaxassisga uzatadi.
- **Doimiy nazorat:** PRBC worker har soatda barcha savdo vakillarini tekshiradi, ruxsat / rol / bo'limni o'zi beradi.
  Yangi sahifa **Yangi tochka ruxsatlari** (`/prbc/access`): kamchiligi bor xodimlar, bitta xodimni tekshirish,
  jurnal, sozlamalar.

## 2026-11-26

- **Moderatsiya skrinshoti + "qo'shib bering"** endi xodimga uzatilmaydi. "Торговая точка … отправлена на
  модерацию!" ekrani bilan "Кушиб беринг Навоий СР3" kabi iltimos kelsa, bot moderatsiya standart javobini beradi:
  nuqtani Pro-target tasdiqlaydi, u o'zi qo'shiladi. Oldin imzodagi so'zlar alohida savol deb olinib, xodim
  belgilanardi.
- **Rasm matni (OCR) aniqroq:** kirillcha qatordagi qisqa so'z lotin harflari bilan o'qilsa ("отправлена Ha
  модерацию"), u kirillchaga aylantiriladi. Shunda shartlar topiladi; lotincha nomlar o'zgarmaydi.
- **Vazifalar sahifasi qayta ishlandi:** jadvaldagi har raqam bosiladi — ro'yxat aynan shu xodim / guruh va holat
  (muddati o'tgan, bajarilgan, kech bajarilgan, ochiq, bekor) bo'yicha; statistika tanlangan tur va davrga mos (1C
  bo'shash vazifalari "Biz yaratgan"ga aralashmaydi); vazifalar chiroyli kartalarda — qancha qoldi / kechikdi / qancha
  vaqtda bajarildi.
- **Qo'llanma rasmlari ko'rish oynasida** — rasm yangi tabda emas, shu sahifadagi modal oynada ochiladi:
  kattalashtirish/kichraytirish (g'ildirak, +/−, ikki marta bosish), sudrab siljitish, ← → boshqa rasmlar, Esc — yopish.
- **Sozlamalar qo'llanmasi skrinshotlar bilan** — yangi bob: har sozlama qayerda va nima qiladi, 31 ta skrinshot
  (rasmlar faqat kirgan foydalanuvchiga ko'rinadi). Eski guruh kartasida "PRBC vazifa" kaliti endi bloklangan.
- **Logo va nom:** sayt endi **Foydali** — o'z logosi (ko'k-binafsha gradient, "F" va StarGroup yulduzchasi),
  favicon, iPhone belgisi; brauzer sarlavhasi "… · Foydali". Next.js standart belgisi olib tashlandi.
- **Qo'llanma moduli** — butun tizimning yo'riqnomasi (shu hujjat), qidiruv bilan; chap menyuda alohida bo'lim.
- **PRBC vazifalar Support bot menyusida** — Vazifalar nazorati, Vazifalar, 1C xodimlari, Jurnal, PRBC sozlamalari;
  har PRBC sahifasi tepasida bo'limlar paneli.
- **Vazifalar nazorati** sahifasiga xodimlar va guruhlar bo'yicha statistika (30 kun) va 1C xodimlari qisqacha.
- **Eski (yo'naltirilgan) guruhlardan** vazifa ochilmaydi.
- **Guruh qoidalari:** har guruhda "PRBC vazifa" kaliti (VAZIFALAR — o'chiq, ROP — yoqiq); har guruh o'z PRBC
  loyihasiga; ijrochi — vazifa kimga tegishli bo'lsa (javob yozgan xodim → mavzu mas'uli → toifa mas'uli → guruh
  ijrochisi → guruhda ko'p javob beradigan → standart).
- **Vazifa nazorati (SLA):** muddat 10 daqiqa (ish vaqtida), boshlanish, taxminiy vaqt, ustuvorlik; savol holati
  PRBC'ga (In Progress / Done / qayta ochish); muddat o'tsa ogohlantirish; odamga uzatilgan har savolga vazifa;
  vazifasiz savollarga bir bosishda vazifa; Vazifalar nazorati sahifasi.

## 2026-11-25

- **Mijoz holati PRBC'dan** — savolda STIR / JShShIR / 1C kodi bo'lsa, bot ariza holatini jonli tekshiradi;
  PRBC qo'llanmasi asosida 10 ta yangi bilim bazasi yozuvi (holatlar, 1C xatolari).
- **Inventar katalogi:** 35 yangi tur (videokuzatuv faol, qolgani nofaol); turlarni bir bosishda yoqish/o'chirish,
  guruhni birdan yoqish, filtr.
- **ProTarget:** "nuqta marshrutga qo'shildi" — moderatsiya va sinxronlashni kutish (5–10 daqiqa, qo'lda 1 soatgacha)
  standart javobi.
- **"Tasdiq kutilmoqda"** standart javobi; siyrak ekranlarda rasm o'xshashligidan matn ustun; standart javoblarni AI
  qayta yozmaydi.
- **Inventar:** filial direktorlari uchun faqat ko'rish loginlari; barcha loginlar bitta Excel faylda.
- **PRBC:** guruh → loyiha bog'lanishi, savol → vazifa oqimi (fayllar, qo'shimchalar, guruhga hisobot).
