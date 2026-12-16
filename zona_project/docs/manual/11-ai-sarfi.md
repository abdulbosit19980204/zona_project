# AI sarfi
> Claude akkauntlari va qurilmalarning token sarfi: qurilma, akkaunt va xodim bo'yicha. Faqat Claude Code sarfi qurilma bo'yicha ko'rinadi.

Panel: chap menyu → **AI sarfi** (faqat administrator). Telegram xabarlari va tashqi API — keyingi bosqichda.

**Hammaga ochiq (15.12 dan).** «AI sarfi» moduli har bir panel foydalanuvchisiga kamida «ko'rish» darajasida ochiq. Shu jumladan
PRBC orqali kirgan yangi yopiq akkauntlarga ham. «Ko'rish» — faqat o'zi: **Mening AI sarfim** (`/my-ai`), ya'ni o'z qurilmalari,
sarfi va qurilmani ulash. Hamma qurilmalar, akkauntlar, limitlar va rahbariyat hisoboti avvalgidek faqat «to'liq» darajada
(administrator). Foydalanuvchilar oynasida AI sarfi uchun «Ruxsat yo'q» o'rniga «Ko'rish — hammaga ochiq» turadi. Undan
pastga tushirib bo'lmaydi, yuqori darajani (to'liq) esa berish mumkin.

## Ma'lumot qayerdan keladi
- **Claude Code telemetriyasi (OpenTelemetry)** — qurilmadagi Claude Code o'zi yuboradi: `POST /api/aiusage/otlp/v1/metrics`
  (`OTEL_EXPORTER_OTLP_PROTOCOL=http/json`). Metrikalar: `claude_code.token.usage`, `claude_code.cost.usage`, `claude_code.active_time.total`.
  Standart — delta; cumulative kelsa ham to'g'ri hisoblanadi.
- **Lokal log agenti** — `~/.claude/projects/**/*.jsonl` dagi `message.usage` sonlari, soatlik jami: `POST /api/aiusage/ingest`
  (qayta yuborilsa ustidan yoziladi, ikki marta qo'shilmaydi). Bir qurilma-soat uchun ikkalasi kelsa — **ko'proq sarfni ko'rgani** olinadi (ikki marta sanalmaydi;
  qisman ishlagan telemetriya to'liq jurnalni yashirmaydi). Telemetriyaning modelsiz qatori (faol vaqt) shu soatda eng ko'p ishlatilgan
  modelga yoziladi — «unknown» model chiqmaydi.
- claude.ai chat, telefon ilovasi qurilma bo'yicha ko'rinmaydi.

## Xodim o'zi ro'yxatdan o'tadi
Kirish sahifasida «ro'yxatdan o'tish» havolasi yoki to'g'ridan-to'g'ri `https://<domen>/register`:
ism, familiya, **korporativ email**, **Telegram username**, parol (kamida 8 belgi, oddiy bo'lmasin).
- Ruxsat etilgan pochta domenlari: serverdagi `ZONA_CORP_EMAIL_DOMAINS` (vergul bilan; standart `stargroup.uz`). Boshqa pochta rad etiladi.
- Bitta email va bitta Telegram — bitta hisob. Login — email.
- Ro'yxatdan o'tgan xodim rolini **«Faqat AI sarfi (o'z qurilmalari)»** oladi va `/my-ai` sahifasiga tushadi: o'z qurilmalari, ularning sarfi,
  ishlatilgan Claude akkauntlari, qurilmani ulash va bekor qilish. Platformaning boshqa bo'limlari va boshqalarning qurilmalari yopiq.
- Boshqa bo'limni ochish: Sozlamalar → Foydalanuvchilar → rolni o'zgartiring (masalan «Kuzatuvchi»). «Mening qurilmalarim» unda ham qoladi
  (AI sarfi menyusida).
- Bir soatda bir manzildan 5 tadan ortiq urinish bo'lsa — vaqtincha bloklanadi.

## Qurilmani ulash (Windows va Mac)
- Xodim: `/my-ai` → **Qurilmani ulash** → **Kod yaratish**. Qurilma uning hisobiga bog'lanadi.
- Administrator: AI sarfi → **Qurilmani ulash** → egasini tanlang (yoki keyin biriktiring) → kod.

Chiqqan buyruqni o'sha kompyuterda ishga tushiring:
- Windows (PowerShell): `& ([scriptblock]::Create((irm https://<domen>/api/aiusage/install.ps1))) -Code XXXX-XXXX`
- Mac (Terminal): `curl -fsSL https://<domen>/api/aiusage/install.sh | bash -s -- XXXX-XXXX`

Buyruq: qurilmani ro'yxatdan o'tkazadi, oxirgi 30 kunlik sarfni darhol yuboradi, har 15 daqiqada yuborishni yoqadi (Windows — vazifalar
rejasi, Mac — launchd) va Claude Code telemetriyasini yoqadi (`~/.claude/settings.json`, eskisi `settings.json.bak-aiusage`). Administrator
huquqi va Python kerak emas. Token: Windows — DPAPI bilan shifrlangan fayl, Mac — Keychain; Claude Code sarlavhani `otelHeadersHelper`
orqali oladi. Holat: Windows `agent.ps1 -Status`, Mac `osascript -l JavaScript agent.js status`. Olib tashlash: Windows `agent.ps1 -Uninstall`,
Mac `curl -fsSL https://<domen>/api/aiusage/install.sh | bash -s -- uninstall`. Qurilma inventarga bog'lanmaydi.

## Agent 1.4.0 — xodim ishtirokisiz to'liq yig'ish (09.12)
Agent server yangi versiyani e'lon qilganda **o'zini o'zi yangilaydi** (5 daqiqa ichida, xodim hech narsa qilmaydi) va yangilanishda
oxirgi 30 kunni qayta o'qiydi — ilgari o'qilmay qolgan sarf ham keladi.
- **Claude desktop ilovasidagi ish (Code / Cowork sessiyalari).** Desktop ilova Claude Code'ni o'zi ishga tushiradi; uning loglari
  `.claude\projects\C--Users-…-Claude-Data-…-scratch-workspaces-…` kabi juda uzun papkalarda. Windows PowerShell 5.1 260 belgidan uzun
  yo'lni ocholmasdi («Не удалось найти часть пути …» — qurilma qatorida sariq xato) va bu sessiyalar umuman o'qilmasdi. 1.4.0 uzun yo'llarni
  ochadi (`\\?\` prefiksi) — Windows sozlamasini (LongPathsEnabled) o'zgartirish shart emas.
- **Desktop sessiyasi qaysi akkauntda.** Desktop ilova har sessiyani akkaunt bo'yicha saqlaydi (`Claude-Data\…\claude-code-sessions\<akkaunt>\<tashkilot>`)
  — agent shu orqali har desktop sessiyasining sarfini **aniq o'z akkauntiga** yozadi (vaqt bo'yicha taxmin emas). Faqat id'lar o'qiladi.
- **Haqiqiy limit foizi o'zi keladi.** Desktop ilova akkauntning haftalik va 5 soatlik foizini o'zi yozib boradi (`plan-usage-history.json`);
  agent bu foizlarni yuboradi — kartada manba «desktop». Status satri yoki qo'lda kiritilgan yangiroq foiz bo'lsa — o'sha ustun.
- **Faqat desktop ilova ishlatiladigan kompyuter** (Claude Code'ga kirilmagan): 1.4.1 dan qurilmaning akkaunti desktop'da hozir kirilgan
  akkauntdan olinadi. Desktop ilova emailni faylda saqlamaydi — akkaunt kartada **«uuid:…»** bo'lib chiqadi va tepasida sariq
  «Email noma'lum … Qaysi akkaunt ekanini tanlang» bo'ladi: ro'yxatdagi (masalan qo'lda qo'shilgan `claude@stargroup.uz`) yozuvni tanlab
  **«Birlashtirish»** — sarf, almashish tarixi, foiz va qurilma o'sha yozuvga o'tadi, keyingi signallar ham o'sha yozuvga keladi.
- **Akkaunt qayerda ko'ringan (14.12).** Har akkaunt uchun yoziladi: qaysi kompyuter (nomi / Windows yoki Mac foydalanuvchisi), egasi,
  qayerdan bilindi (Claude Code'da kirilgan, desktop ilovada kirilgan, desktop foizi, almashish tarixi, sarf logi), IP manzil, birinchi va
  oxirgi marta. Email'i noma'lum akkaunt kartasida shu ro'yxat ochiq turadi — kimning kompyuterida ishlatilayotganiga qarab ro'yxatdagi
  yozuvni tanlang **yoki emailni o'zingiz yozing** → «Birlashtirish». Boshqa akkauntlarda — «Qayerda ishlatilgan (N)». Ofisdagi barcha
  kompyuterlar bitta tashqi IP dan chiqadi — aniqlash uchun asosan kompyuter nomi va egasi.
- **Bir akkaunt desktop'da faqat id bilan, keyin Claude Code'da email bilan kelsa** (13.12 Ulug'bek holati) — yozuvlar o'zi birlashadi.
  Oldin bu holatda server 500 xato berib, shu kompyuterning hamma sarfi rad etilardi (13.12–14.12); agent kutib turgan soatlarni keyingi
  ulanishda o'zi yuboradi.
- **Faqat desktop chat ishlatilsa** (Claude Code / desktop «Code» emas) — chatning token soni kompyuterda umuman yozilmaydi (claude.ai
  serverda), shuning uchun bunday xodimning sarfi qurilma jadvalida bo'sh bo'ladi; ko'rinadigani — akkauntning **haqiqiy haftalik / 5 soatlik
  foizi** (desktop'dan o'zi keladi) va akkaunt / qurilma bog'lanishi. Telefon va claude.ai sayti — xuddi shunday, faqat foizda.
- Mac'da ham xuddi shunday (`~/Library/Application Support/Claude`).

## Claude ilovasi — sessiyalar va sozlamalar (agent 1.5.0, 15.12)
Agent endi Claude desktop ilovasining o'zidan ham o'qiydi. Yangilanish o'zi keladi (5 daqiqa ichida), xodim hech narsa qilmaydi.
Ko'rish: xodim profili (administrator — «Xodimlar va Claude muhiti» jadvalida qatorni bosing; xodim — «Claude muhitim») → **Claude ilovasi** tabi.
- **Ilova**: versiyasi, ichidagi Claude Code versiyasi, tili, birinchi ishga tushgan kun, Remote Control yoqilganmi, rejalashtirilgan
  vazifalar (Code / Cowork) yoqilganmi, Cowork brauzer va web qidiruv, ishonchli papkalar, yon eslatmalar va masofaviy sessiya joylari
  soni, ulangan connector'lar (PRBC, Gmail …), o'rnatilgan artifact ilovalari, Cowork rejalashtirilgan vazifalari.
- **Jami (30 kun)**: ilovadagi sessiyalar, turn (javob) soni, rejalashtirilgan ishga tushishlar, xato / limit, $ (Claude Code logidan).
- **Model bo'yicha** va **rejalashtirilgan vazifa bo'yicha** (masalan `foydali-tungi-qabul` necha marta ishlagan, oxirgi marta, nechtasi
  xato bilan tugagan); **ishlatilgan connector'lar** (masalan «PRBC · 45» — 45 ta chaqiruv).
- **Ilovadagi sessiyalar**: sarlavha, loyiha, model va effort, turn soni, boshlangan → oxirgi faollik, holat (bajarildi / ko'rib chiqishga
  tayyor / to'xtab qolgan, «javob kutmoqda»), xato bo'lsa «limit tugagan» yoki «xato» (ustiga olib borilsa — xabar matni), token va $
  (shu sessiyaning Claude Code logidan; log bo'lmasa «—»). Belgilar: rejalashtirilgan vazifa nomi, yon sessiya, telefondan boshqarilgan,
  Chrome, kompyuter boshqaruvi (qaysi dasturlar — ustiga olib boring), artifact (nomlari), arxivda. Filtr: hammasi / qo'lda /
  rejalashtirilgan / xato-limit va qidiruv.
- «Xodimlar va Claude muhiti» jadvalida «Sessiya 7 kun» ustunida «+N ilovada» — shu xodimning 7 kunlik ilova sessiyalari.

Nima yuborilmaydi: prompt va javob matni, sessiya xulosasi, fayl yo'llari (faqat loyiha nomi), URL'lar, connector sozlamalari, kalit va
tokenlar (`config.json` dan faqat versiya, til va birinchi ishga tushish vaqti olinadi). Sessiya **sarlavhasi** (200 belgigacha) va
artifact nomlari yuboriladi.

Tezlik: ilovaning sessiya fayllari katta (har biri ~0,5 MB). Agent faqat **o'zgargan** faylni o'qiydi (natija kompyuterdagi
`desk-cache.json` da saqlanadi), bir ishga tushishda ko'pi bilan 60 ta — birinchi marta hammasi 2–3 ishga tushishda (10–15 daqiqa) to'ladi,
keyin har safar bir necha fayl. Ro'yxat 30 kun, 300 sessiyagacha; faqat o'zgarganda yuboriladi.

**Desktop chat (oddiy suhbat) tokenlari** kompyuterda yozilmaydi — ular faqat claude.ai serverida (Enterprise tarifidagi Analytics API).
Shuning uchun chat sarfi faqat akkauntning haqiqiy haftalik / 5 soatlik foizida ko'rinadi (yuqoriga qarang).

## Akkaunt almashish tarixi va statistika (09.12)
«AI sarfi» sahifasida (administrator) **«Akkauntlar statistikasi va almashish tarixi»** bo'limi. Davr: 7 / 30 / 90 kun yoki 1 yil.
- **Umumiy:** ishlatilgan akkauntlar, qurilmalar, almashishlar soni, yangi token, API narxi, faol soatlar.
- **Har akkaunt:** kimga berilgan va yana kimlar ishlatgan (qurilma egalari), nechta qurilmada, faol soat / kun, qurilmalarda shu akkauntda
  o'tgan vaqt, almashishlar, sessiyalar, yangi token, API narxi, haqiqiy haftalik foiz va oxirgi ishlatilgan vaqt. Akkaunt nomini bosing —
  pastdagi tarix shu akkauntga filtrlanadi.
- **Almashish tarixi:** har qatorda — qachondan qachongacha, qaysi kompyuter va xodim, qaysi akkaunt (← qaysi akkauntdan o'tilgan),
  davomiyligi va shu oraliqdagi sarf. Qurilma bo'yicha filtr bor.
Manba: agent har 5 daqiqada qaysi akkaunt kirilganini aytadi; 1.4.0 o'rnatilganda qurilmaning **o'rnatilgandan beri** saqlangan almashish
tarixi ham yuboriladi. Qurilma o'chiq bo'lgan vaqt davrning ichida qoladi (keyingi akkauntga o'tilguncha).

## Qaysi Claude akkaunti
Agent har yuborishda Claude Code'da hozir kirilgan akkauntni (email, tashkilot) aytadi (`~/.claude.json` → `oauthAccount`; parol va token
o'qilmaydi). Qurilmalar jadvalida «Claude akkaunti» va qachon ko'ringani. Akkaunt almashtirilsa, keyingi sarf yangi akkauntga yoziladi; o'sha
soat ikki marta sanalmaydi. Birinchi ulashdagi 30 kunlik o'tmish ulash paytidagi akkauntga yoziladi (log faylida akkaunt yozilmaydi).
Telemetriya (OpenTelemetry) har o'lchovda akkaunt emailini o'zi yuboradi.

## Bitta kompyuter — bitta yozuv
- Kompyuter Windows MachineGuid / Mac IOPlatformUUID bo'yicha taniladi (bo'lmasa seriya + nom). Shu kompyuterda buyruq qayta ishga
  tushirilsa yangi qurilma **qo'shilmaydi** — mavjud yozuv yangilanadi, sarf ikki marta sanalmaydi. O'rnatuvchi buni yozib chiqaradi.
- Xodimning qurilmasi allaqachon ulangan bo'lsa, «Qurilmani ulash» oynasida «qayta qo'shish shart emas» deb ko'rsatiladi.
- **Boshqa xodim** o'z kodi bilan shu kompyuterni ulasa, egasi darhol almashmaydi: sahifa tepasida «Bu kompyuter X nomida — egasini
  almashtirasizmi?» taklifi chiqadi. Yangi xodim «O'zimga o'tkazish» (yoki administrator «Almashtirish») bosadi, hozirgi egasi «Menda qolsin»
  deyishi mumkin. Sarf tarixi qurilma bilan birga o'tadi.
- Oldingi versiyada bir kompyuter bir necha marta ulangan bo'lsa, `manage.py aiusage_dedupe` yozuvlarni bittaga qo'shadi (deployda ishlaydi).

## Akkaunt limiti — faqat haqiqiy foiz
Har akkaunt kartasida: **bu hafta %** (claude.ai dagi «This week N%»), joriy hafta oralig'i (haqiqiy yangilanish vaqtidan, masalan
Du 03:00 → Du 03:00), shu haftadagi yangi token va $ ekvivalenti, 5 soatlik foiz va «shu sur'atda qachon tugaydi» bashorati.
Taxminiy tarif jadvali **ishlatilmaydi** — foiz faqat shu akkauntning haqiqiy ma'lumotidan:
1. **Claude Code status satri** (agent 1.2.0 qo'shadi; CLI / terminalda ishlaydi) — foiz har 5 daqiqada o'zi keladi, belgi «haqiqiy».
2. **Qo'lda**: administrator akkaunt kartasida «claude.ai dagi foizni kiritish» → claude.ai → Settings → Usage dagi foiz va «Resets» vaqti.
   Desktop ilova va VS Code status satrini ko'rsatmaydi — bu holda shu usul.
3. **Claude Code keshi**: Claude Code'da `/usage` buyrug'i bajarilganda u haqiqiy foizni va mahsulotlar ulushini saqlaydi, agent uni o'zi yuboradi.
Haqiqiy foiz kelganda tizim shu akkauntning haftalik limitini hisoblaydi: limit = shu haftadagi qurilmalardagi sarf ÷ **Claude Code qismi**
(API narxi ekvivalentida). claude.ai dagi «This week's usage by product» — **ulush** (yig'indisi 100%), shuning uchun Claude Code qismi =
umumiy foiz × Claude Code ulushi (masalan 86% × 86% = 74%); qolgani (Cowork, chat, telefon) qurilmalarda ko'rinmaydi va alohida ko'rsatiladi.
Qo'lda kiritishda shu ulushlarni ham yozing (ixtiyoriy) — yozilmasa oxirgi ma'lum ulush ishlatiladi.
Keyingi soatlarda foiz **oxirgi haqiqiy foizdan** davom etadi: unga faqat o'shandan keyingi Claude Code sarfi qo'shiladi
(belgi «hisoblangan · haqiqiy N% dan · o'shandan beri +$X»). Haqiqiy foiz 6 soatdan eski bo'lsa kartada ogohlantirish chiqadi —
`/usage` yoki claude.ai dagi foizni kiritish ko'rsatkichni yana aniq qiladi. Kuniga bir marta yangilash yetarli.
Hisoblangan foiz **100% dan oshmaydi** — 100% da Claude haftalik limitga yetgan bo'ladi.

## Analitika — erkin davr va bo'linma
Sahifadagi filtr paneli:
- **Davr**: 24 soat, 7 / 30 / 90 kun, «Limit haftasi» (akkauntning joriy haftasi), «Shu oy» yoki istalgan sana oralig'i (1 yilgacha).
- **Qadam**: avto, soat, kun, hafta, oy (soatlik — 31 kungacha).
- **Guruhlash**: model, qurilma, akkaunt, xodim (administrator), loyiha, vosita yoki umumiy.
- **Ko'rsatkich**: yangi token, barcha token, input, output, kesh yozish, kesh o'qish, so'rovlar, API narxi; qurilma va akkaunt filtri.
Ko'rsatkich kartalarida oldingi shuncha davrga nisbatan o'zgarish (%), grafik ostida o'rtacha / eng yuqori qadam, taqsimot jadvali,
hafta kuni × soat issiqlik xaritasi, loyihalar va «nimaga sarflanyapti» (suhbat / subagent / skill / MCP) top-10.

## «Nimaga sarflanyapti» — har tur nima
Claude Code sarfi ish turi bo'yicha (agent har log yozuvidan aniqlaydi; kartadagi «Bu nima?» va qatorga sichqonchani olib borganda ham chiqadi):
- **Oddiy suhbat** — Claude Code'ning asosiy oynasidagi ish: so'rovingiz va Claude javobi, shu jumladan u o'zi ishlatadigan ichki vositalar
  (fayl o'qish / yozish, terminal buyrug'i, kod qidirish, veb qidiruv). Terminal, VS Code va Claude desktop ilovasidagi «Code» — hammasi shu.
  claude.ai saytidagi chat bu yerga kirmaydi (qurilmada logi yo'q — u faqat akkaunt foizida).
- **Subagentlar** — Claude ishni bo'lib, alohida yordamchi agentlarga bergan qismi (katta qidiruv, parallel tekshiruv, uzun tahlil).
- **Skill · nom** — tayyor yo'riqnoma paketi (hujjat, Excel, PDF va h.k.) ishlagan javoblar.
- **MCP · nom** — tashqi xizmat ulanishi (PRBC, Google Drive, Slack …) vositalari chaqirilgan javoblar.
- **Plugin · nom** — Claude Code'ga o'rnatilgan qo'shimcha ishlagan javoblar.

## Qurilmalar jadvali
Har qurilma: holati (onlayn / kutish / oflayn), OS, model, agent versiyasi, egasi, Claude akkaunti, **24 soat / 7 kun / 30 kun** yangi
token va $, 14 kunlik mini grafik, oxirgi signal va oxirgi ishlatilgan vaqt. Qidiruv va «Faol / Onlayn / Oflayn / Bekor qilingan» filtri;
«Analitika» tugmasi grafiklarni shu qurilmaga filtrlaydi.

### Qurilmadan sarf kelmasa — sababi qatorning o'zida
Agent (1.3.1 dan) har ishga tushishda loglarni o'qishdan **oldin** qisqa signal yuboradi: Claude Code papkasi bormi, akkauntga kirilganmi,
nechta log fayl bor, oxirgi xato qaysi. Muammo bo'lsa qurilma qatori ostida sariq yozuv chiqadi:

| Yozuv | Ma'nosi | Nima qilish kerak |
|---|---|---|
| Bu foydalanuvchida Claude Code ishlatilmagan | shu Windows/Mac foydalanuvchisida `.claude` papkasi yo'q | Claude Code'ni shu foydalanuvchida o'rnatib, bir marta ishga tushiring |
| Claude Code'ga akkaunt bilan kirilmagan | `.claude.json` da akkaunt yo'q | Claude Code'da `/login` |
| Claude Code loglari hali yo'q | akkaunt bor, lekin hali so'rov yuborilmagan | Claude Code'da ishlang — 5 daqiqada keladi |
| Agent xatosi: … | agent qaysi qatorda to'xtagani | matnni administratorga yuboring |
| Loglar katta — bir necha safarda o'qilmoqda | har safar 10 daqiqagacha o'qiydi, o'qilgan joy saqlanadi | kuting — har 5 daqiqada davom etadi |
| Не удалось найти часть пути / Could not find a part of the path | uzun yo'lli log (desktop ilova sessiyasi), agent 1.3 | 1.4.0 o'zi yangilanadi va o'qiydi — kuting |

Faqat Claude desktop ilovasi (Chat/Cowork) yoki claude.ai ishlatilsa, kompyuterda Claude Code logi bo'lmaydi — bunday sarf faqat akkaunt
foizida (claude.ai → Usage) ko'rinadi.

## Akkauntni qo'lda ro'yxatga olish
«Akkauntlar va haftalik limit» → **Akkaunt qo'shish**: email, tarif, $/oy, holati (**Sinovda** / Faol) va kimga berilgani.
Akkauntni xodimga berishdan oldin o'zingiz sinab ko'rishingiz uchun: shu akkaunt bilan Claude Code ishlatilgan har qanday ulangan
qurilmadagi agent sarfni avtomatik shu yozuvga yozadi (email bo'yicha). Kartada holatni (Sinovda / Faol / Yopilgan) va «Kimga
berilgan»ni istalgan vaqtda almashtirish mumkin; xodim o'ziga berilgan akkauntni «Mening AI sarfim» da ko'radi. Sarf tarixi yo'q
qo'lda qo'shilgan akkauntni ro'yxatdan o'chirish mumkin; tarixi bor akkaunt o'chirilmaydi — «Yopilgan» bo'ladi.

**Bir akkaunt — bir nechta qurilma va xodim.** Bitta akkaunt istalgancha qurilmada (Windows, Mac, noutbuk) ishlatilsa ham **bitta tarif va
bitta haftalik limit**: hamma qurilmaning sarfi shu akkauntga qo'shiladi va foiz 100% dan oshmaydi. Har qurilmaga agent o'rnating —
aks holda uning sarfi «Telefon, claude.ai chat, Cowork» qismiga tushadi. Kartada **Kimga berilgan** (asosiy egasi) va **Zaxira** —
asosiy egasi bo'lmaganda shu akkauntni almashtirib ishlatadiganlar; zaxira xodim ham akkauntni «Mening AI sarfim» da ko'radi.
**30 kunda ishlatganlar** — qurilma egalari bo'yicha haqiqiy sarf. Eslatma: shaxsiy Pro / Max / Ultra tarifi Anthropic shartlariga ko'ra
bitta odam uchun; bir nechta xodimga rasmiy yo'l — Team / Enterprise o'rinlari.

## Telefon va claude.ai
Telefon (Claude ilovasi), claude.ai sayti va Cowork sarfi qurilmalar jadvalida ko'rinmaydi (u yerda agent yo'q), lekin akkauntning
**haqiqiy haftalik foiziga kiradi**. Claude Code foizni qismlarga bo'lib bersa, kartada alohida: «Claude Code (qurilmalar)» va
«Telefon, claude.ai chat, Cowork». Limit ($) faqat Claude Code qismidan kalibrlanadi, shuning uchun telefon sarfi qurilmalardagi
hisobni buzmaydi; oradagi foiz = qurilmalar sarfi bo'yicha Claude Code qismi + oxirgi o'lchangan telefon / chat qismi.

claude.ai dagi **Local devices** ro'yxatidan qurilmani o'chirish va sessiyalardan chiqish — faqat claude.ai sozlamalarida (kartadagi
«Telefon va boshqa qurilmalar» → claude.ai/settings). Anthropic buning uchun ochiq API bermaydi, akkaunt paroli yoki tokenini bu
saytga berish esa xavfli — shuning uchun panel buni qilmaydi. Team akkauntida a'zoni chiqarish — tashkilot administratori
sozlamalarida. Panelda esa qurilmadagi agentni bloklash mumkin (tarix saqlanadi).

## Rahbariyat hisoboti
«AI sarfi» → **Rahbariyat hisoboti** (`/ai/report`, administrator). Davr: shu oy, o'tgan oy, 30 kun, chorak, yil yoki istalgan sanalar.
- Jami: yangi token, API narxi ekvivalenti, davr uchun obuna narxi va **qiymat** (API narxi / obuna — akkauntlarda «$/oy» kiritilgan
  bo'lsa), so'rovlar, sessiyalar, faol xodimlar va kunlar.
- **Oylar bo'yicha (12 oy)** — doimiy nazorat uchun oyma-oy grafik.
- **Xodimlar**: har biri qancha, ulushi, sessiya, faol kun, qurilmalari, asosiy loyihalari va nimaga ishlatgani.
- **Akkauntlar va obuna qiymati**, **Nimaga ishlatilgan** (suhbat, skill, MCP, subagent), **Loyihalar**, **Modellar**, **Qurilmalar**.
- **Excel** — hamma jadvallar alohida varaqlarda; **Chop etish / PDF** — brauzer orqali.

API narxi — shu tokenlar Anthropic API orqali ishlatilganda qancha turishi; obuna (Pro / Max / Team) to'lovi emas.

## Bloklangan qurilmalar
Qurilmani bekor qilish (bloklash) faqat uning kalitini o'chiradi — **sarf tarixi, sessiyalar va muhit saqlanadi**. Bloklangan qurilma
qurilmalar jadvalida «Bekor qilingan» filtrida, xodim profilida («bloklangan — tarix saqlanadi»), xodimlar ro'yxatida va hisobotda
ko'rinadi; uning sarfi davr statistikasiga kiradi.

## Qurilma egasi
Qurilmalar jadvalida «Xodim» ustuni: egasiz qurilmada **«Biriktirish: …»** tugmasi — tizim taklif qiladi (shu Claude akkaunti, shu Windows / Mac
foydalanuvchisi yoki shu kompyuter nomi ildizi bo'lgan boshqa qurilmaning egasi). «tanlash» / «almashtirish» — istalgan xodimni qidirib
biriktirish yoki egasini olib tashlash. Xodim ismini bosing — uning profili.

Eski agent (1.0 / 1.1) o'zini yangilay olmaydi — jadvalda «agentni yangilang» belgisi. O'sha kompyuterda «Qurilmani ulash» buyrug'ini
bir marta qayta ishga tushiring: yozuv o'sha qoladi, agent 1.3.0 boshlang'ich ma'lumotni to'liq yuboradi, keyin faqat o'zgarishlarni.

## Xodim profili — analitika va akkaunt limiti
Profilning birinchi bo'limi **Analitika**: davr (24 soat / 7 / 30 / 90 kun), qadam (soat / kun / hafta), guruh (qurilma, model, akkaunt,
loyiha, vosita), ko'rsatkich (yangi token, $, so'rov) — xodimning barcha qurilmalari bo'yicha, oldingi davr bilan solishtirish.
Pastda har akkaunt kartasi: haqiqiy haftalik foiz, hafta sarfi va limit ($), 5 soatlik foiz, qayerda ishlatilgani va **shu haftada
qaysi qurilmadan qancha** — qurilmalar yig'indisi akkaunt jamiga teng (limit foizi aynan shu jamidan). Boshqa xodimning qurilmasi
xodimning o'z ko'rinishida «boshqa qurilma» deb ko'rsatiladi.

**Haqiqiy foiz qayerdan**: shaxsiy Pro / Max / Ultra uchun Anthropic ochiq API bermaydi — agent Claude Code o'zi saqlagan foizni oladi
(Claude Code limitni ko'rsatganda yangilanadi; CLI status satri har xabarda). Ikkisi orasida foiz shu akkauntning haqiqiy sarfidan
kalibrlangan limit bo'yicha hisoblanadi. Avvalgidek claude.ai → Settings → Usage dagi foizni qo'lda kiritish ham mumkin.

## Bir nechta akkaunt (almashtirib ishlatish)
Bitta kompyuterda bir nechta Claude akkaunti (masalan shaxsiy Ultra va ishdagi Max / Team) almashtirib ishlatilsa — har akkaunt sarfi
**alohida** yoziladi. Agent har 5 daqiqada qaysi akkaunt kirilganini eslab qoladi va har xabarni o'sha vaqtdagi akkauntga yozadi
(telemetriya yoqilgan bo'lsa — Claude Code'ning o'zi har daqiqa akkaunt bilan yuboradi, u aniqroq va ustun). Analitikada «Guruh: Akkaunt»
yoki akkaunt filtri bilan ko'ring. Har akkauntning haqiqiy haftalik foizi ham alohida: Claude Code o'zi saqlagan foiz
(`~/.claude.json`, desktop ilova va VS Code'da ham) qaysi akkauntniki ekani bo'yicha yoziladi; tarif turi (Pro / Max / Team) o'zi aniqlanadi.

## Xodim profili — Claude muhiti
«Xodimlar va Claude muhiti» jadvali (administrator): har xodimning qurilmalari, akkauntlari, hozir ochiq sessiyalari, 7 kunlik sessiyalar,
skill / plugin / MCP soni, rejalashtirilgan vazifalar va sarf. Qatorni (yoki qurilmalar jadvalida «Batafsil») bosing — to'liq profil:
- **Umumiy**: Claude Code versiyasi, hozirgi va ishlatilgan akkauntlar, tarif turi va darajasi, rol, model va ruxsat rejimi, telemetriya.
- **Sessiyalar**: hozir ochiq sessiyalar (nomi, loyiha, Desktop / VS Code / CLI, band yoki bo'sh) va 30 kunlik tarix (loyiha, akkaunt,
  vaqt, so'rovlar, token, $, nimaga sarflangan).
- **Claude ilovasi** (agent 1.5.0): desktop ilovaning sozlamalari va sessiyalari — sarlavha, model, turn, rejalashtirilgan vazifa,
  xato / limit, connector'lar (yuqorida «Claude ilovasi — sessiyalar va sozlamalar»).
- **Skillar** (o'rnatilgan va ishlatilgani, necha marta, oxirgi marta), **Pluginlar**, **MCP** (server va claude.ai connectorlari),
  **Vazifalar** (rejalashtirilgan vazifalar, vazifa ro'yxatlari soni, hook / agent / buyruqlar), **Loyihalar**.
Xodim o'zi «Claude muhitim» tugmasi bilan o'z profilini ko'radi.

Yuborilmaydi: suhbat va prompt matni, fayllar, MCP sozlamasi (kalitlar, env, URL), hook buyruqlari, vazifa matnlari. Faqat nomlar,
qisqa tavsiflar (skill / vazifa tavsifi 200 belgigacha), sessiya nomi va ilova sessiyasining sarlavhasi, sonlar va vaqtlar.

**Tarmoq**: agent har 5 daqiqada har bo'limning xeshini hisoblaydi va **faqat o'zgargan bo'limni** yuboradi; sessiyalardan faqat shu
oraliqda o'zgarganlari, sarfdan faqat yangi soatlar. Odatiy ishga tushish 1–4 soniya, bir necha KB.

## Tarif rejasi (kimga qaysi tarif)
Administrator panelida «Tarif rejasi»: avval **haqiqiy Claude tariflari jadvali** — narx oyiga va yillik to'lovda (oyiga), **NDS bilan**
narx, haftalik limit nisbati (Pro = 1) va haftalik limit ($ ekvivalenti; ✓ — haqiqiy foizdan o'lchangan). Narxlar claude.com/pricing
dan olingan (04.12.2026, soliqsiz): Pro $20 (yillik $17), Max $100, Ultra $200, Team Standard $25 / o'rin (yillik $20), Team Premium
$125 / o'rin (yillik $100), Enterprise $20 / o'rin yillik + sarf API narxida. Anthropic narxni o'zgartirsa — **Tariflar va narxlar**
tugmasi: narxlar, limit nisbati va **NDS foizi** (standart 12%). NDS obuna hisob-kitoblarining hammasiga (akkaunt kartasi, rahbariyat
hisoboti, Excel) qo'shiladi. Akkaunt kartasidagi «$/oy» bo'sh bo'lsa — tarif narxi olinadi.

Pastda har xodim bo'yicha 4 haftalik yangi token, shu va eng yuqori hafta, akkaunt foizi va **tavsiya** — eng yuqori haftaga 20% zaxira
bilan yetadigan **eng arzon** tarif (NDS bilan narxi). Tavsiya uchun kamida bitta akkauntning tarifi va haqiqiy foizi kerak.

Loyihalar va «Nimaga sarflanyapti» ro'yxatida har qator yonida kichik qilib **kimniki** ekani yoziladi — bir xil nomli papka bir
nechta xodimda bo'lsa aralashmaydi.

## Akkauntga kirish kodi va Claude'ga ulanish — nega yo'q
- **Pochtaga keladigan kirish kodini panelga yo'naltirib xodimlarga tarqatish qilinmaydi.** Bu bitta shaxsiy (Pro / Max / Ultra)
  akkauntni bir necha kishi ishlatishi — Anthropic shartlari buni taqiqlaydi, akkaunt bloklanishi mumkin; kod esa parol bilan teng
  sir, uni uchinchi tizimda saqlash va uzatish xavfli.
- **Panel claude.ai ga sizning login / parol / Google orqali kira olmaydi** va u yerdan ma'lumot ololmaydi: buning uchun ochiq API yo'q.
- **To'g'ri yo'l — Team yoki Enterprise.** Har xodimga alohida o'rin (Standard $25 / Premium $125, yillik $20 / $100): administrator
  taklif qiladi va chiqaradi, xodim o'z pochtasi bilan kiradi, kod tarqatish kerak emas. Team va Enterprise'da SSO (Google Workspace
  bilan kirish) va claude.ai dagi **Analytics** (har a'zo sarfi) bor; Enterprise'da SCIM (xodimni avtomatik qo'shish / o'chirish) va
  **Enterprise Analytics API** — har xodimning kunlik Claude Code va chat faoliyati: shu kalit berilsa panel uni to'g'ridan-to'g'ri
  ulay oladi. Hozircha haqiqiy foiz va sarf agent (Claude Code keshidan) va qo'lda kiritish orqali keladi.

## Yangilanish va tezlik
Panel har 30 soniyada o'zi yangilanadi; agent har 5 daqiqada, telemetriya har daqiqada yuboradi. Agent serverda yangi versiya bo'lsa o'zini
yangilaydi (1.2.0 dan boshlab; hozirgi 1.5.0). 1.3.0 agent loglarni o'qishda to'xtab qolsa o'zini yangilay olmaydi — bunday
kompyuterda (qatorda signal yo'q, faqat telemetriya keladi) «Qurilmani ulash» buyrug'ini bir marta qayta ishga tushiring; 1.3.1 dan boshlab
yangilanish loglarni o'qishdan oldin bo'ladi. Eski agent (1.0–1.1) o'rnatilgan kompyuterda bir marta qayta o'rnating: yangi kod oling va buyruqni qayta
ishga tushiring — eski yozuv o'zi bekor bo'ladi, sarf tarixi yangisiga ko'chadi (ikki marta sanalmaydi).

## Ro'yxatdan o'tish (API)
Administrator kod yaratadi (`POST /api/aiusage/enroll-codes/`, 8 belgi, 24 soat, bir marta) → qurilma `POST /api/aiusage/enroll`
bilan qurilma tokenini oladi. Token serverda faqat HMAC xeshi bilan saqlanadi; qurilma kod egasiga bog'lanadi.
Qurilmani bekor qilish — token darhol ishlamay qoladi, sarf tarixi saqlanadi.

## Maxfiylik
Prompt, javob, fayl mazmuni, OAuth token qabul qilinmaydi va saqlanmaydi — faqat sonlar, model nomi, akkaunt identifikatorlari va
nomlar (skill, connector, sessiya sarlavhasi). Server ham kalit / token / env nomli maydonlarni o'zi tashlab yuboradi.
Kelajakdagi yoki 7 kundan eski soatlar rad etiladi (bir martalik o'tmish yuborish — 30 kungacha).

## Narx
API narxidagi qiymat model narxlari jadvali bo'yicha (1M token uchun: input, output, kesh yozish 5 daqiqa / 1 soat, kesh o'qish).
«Yangi token» = input + output + kesh yozish; kesh o'qish alohida ko'rsatiladi. Raqamlar taxminiy.

## Modulni o'chirish
Boshqaruv markazi → Modullar → «AI sarfi». O'chirilganda qurilmalar yuborgani 503 bilan qaytadi (agent navbatda saqlab turadi).
