"use client";

import { CircleHelp, Info } from "lucide-react";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

import type { Section } from "./api";
import { useLang, useT, type Lang } from "./i18n";

type L = Record<Lang, string>;
const l = (uz: string, ru: string): L => ({ uz, ru });

export type Kind = "merged" | "dup" | "goods" | "dms" | "units" | "nx" | "wh";
export const kindOf = (s: Section, group: boolean): Kind =>
  group ? "dup" : s.startsWith("merged") ? "merged" : s === "goods_dms" ? "dms" : s.startsWith("goods") ? "goods" : s === "units_pairs" ? "units" : s === "units_nx" ? "nx" : "wh";

/** Amal: tugma ostidagi qisqa izoh, to'liq tushuntirish va faylga nima yozilishi. */
interface ActHelp { title: L; hint: L; text: L; file: L }
const LATER: ActHelp = {
  title: l("Keyinroq", "Отложить"), hint: l("Hozir qaror qilmayman", "Пока без решения"),
  text: l("Qaror qo'yilmaydi. Yozuv «Keyinroq» filtriga o'tadi, istalgan vaqtda qaytib hal qilasiz.", "Решение не ставится. Запись уходит в фильтр «Отложено», к ней можно вернуться в любое время."),
  file: l("Faylga faqat izohingiz yoziladi (yozgan bo'lsangiz).", "В файл попадёт только ваш комментарий (если есть)."),
};
const REOPEN: ActHelp = {
  title: l("Qaytadan ochish", "Открыть заново"), hint: l("Qarorni bekor qiladi", "Отменяет решение"),
  text: l("Saqlangan qaror olib tashlanadi, yozuv «Qilinmagan» ga qaytadi. Eski qaror tarixda qoladi.", "Сохранённое решение снимается, запись возвращается в «Не сделано». Старое решение остаётся в истории."),
  file: l("Ustun yana bo'sh bo'ladi.", "Колонка снова станет пустой."),
};
export const ACT: Record<string, ActHelp> = {
  "dup:merge": {
    title: l("Birlashtirish", "Объединить"), hint: l("Bitta tovar: asosiysi qoladi", "Один товар: остаётся основная"),
    text: l("Guruhdagi kartalar bitta tovar ekanini tasdiqlaysiz. Tanlangan asosiy karta qoladi, qolganlarining qoldig'i unga o'tadi va ular nofaol bo'ladi.", "Вы подтверждаете, что карточки группы — один товар. Выбранная основная остаётся, остаток остальных перейдёт на неё, они станут неактивными."),
    file: l("«Основная» ustunida asosiy kartaga «да».", "В колонке «Основная» — «да» у основной карточки."),
  },
  "dup:notdup": {
    title: l("Dubl emas", "Не дубль"), hint: l("Bular har xil tovar", "Это разные товары"),
    text: l("Guruhdagi kartalar har xil tovar (boshqa ta'm, rang, hajm). Hech biri birlashtirilmaydi; STAR va SUPP da kartalar juftliklar ro'yxatiga alohida qaytadi.", "Карточки — разные товары (другой вкус, цвет, объём). Ничего не объединяется; в STAR и SUPP карточки вернутся в список пар по отдельности."),
    file: l("«не дубль» yoki «Дубль?» — «нет».", "«не дубль» или «Дубль?» — «нет»."),
  },
  "merged:split": {
    title: l("Har xil — ajratish", "Разные — разъединить"), hint: l("Xato birlashtirilgan", "Объединены ошибочно"),
    text: l("Bular har xil tovar (boshqa ta'm, ton, hajm) va xato birlashtirilgan. Ajratish ro'yxatiga tushadi: qoldiq o'z kartasiga qaytariladi. Bu yerda 1C da hech narsa o'zgarmaydi, faqat belgilanadi.", "Это разные товары (вкус, тон, объём), объединены ошибочно. Попадут в список на разъединение: остаток вернётся на свою карточку. Здесь в 1С ничего не меняется, только отметка."),
    file: l("«Решение» — «Разные — разъединить».", "«Решение» — «Разные — разъединить»."),
  },
  "merged:same": {
    title: l("Dubl — to'g'ri", "Дубль — верно"), hint: l("To'g'ri birlashtirilgan", "Объединены правильно"),
    text: l("Bu haqiqatan bitta tovar, birlashtirish to'g'ri. Hech narsa o'zgarmaydi.", "Это действительно один товар, объединение верное. Ничего не меняется."),
    file: l("«Решение» — «Дубль — верно».", "«Решение» — «Дубль — верно»."),
  },
  "merged:unknown": {
    title: l("Bilmayman", "Не знаю"), hint: l("Boshqa xodim ko'rsin", "Пусть проверит другой"),
    text: l("Aniq javob yo'q. Yozuv «Keyinroq» ga o'tadi va boshqa xodim ko'rib chiqadi. Izohga nima noaniqligini yozing.", "Точного ответа нет. Запись уйдёт в «Отложено», её проверит другой сотрудник. Напишите в комментарии, что неясно."),
    file: l("«Решение» — «Не знаю».", "«Решение» — «Не знаю»."),
  },
  "goods:yes": {
    title: l("Mos", "Верно"), hint: l("Ikkalasi bitta tovar", "Это один и тот же товар"),
    text: l("Бух tovari va ДМС tovari bitta tovar ekanini tasdiqlaysiz. Hajm, ton va artikulni solishtiring.", "Вы подтверждаете, что товар Бух и товар ДМС — один и тот же. Сверьте объём, тон и артикул."),
    file: l("«Пара верна?» — «да».", "«Пара верна?» — «да»."),
  },
  "goods:code": {
    title: l("Boshqa kod", "Другой код"), hint: l("To'g'ri ДМС kodini tanlash", "Выбрать верный код ДМС"),
    text: l("Juftlik noto'g'ri. Ro'yxatdan to'g'ri ДМС tovarini topib tanlaysiz — tanlanganda darhol saqlanadi.", "Пара неверна. Найдите в списке правильный товар ДМС — после выбора решение сохраняется сразу."),
    file: l("«Пара верна?» — «нет», «Правильный код ДМС» — tanlangan kod.", "«Пара верна?» — «нет», «Правильный код ДМС» — выбранный код."),
  },
  "goods:none": {
    title: l("DMS'da yo'q", "Нет в ДМС"), hint: l("Bu tovar ДМС da umuman yo'q", "Товара нет в ДМС вообще"),
    text: l("Bu Бух tovariga mos tovar ДМС da umuman yo'q. Avval «Boshqa kod» orqali qidirib ko'ring.", "Для этого товара Бух в ДМС нет соответствия. Сначала поищите через «Другой код»."),
    file: l("«Пара верна?» — «нет», «нет в ДМС».", "«Пара верна?» — «нет», «нет в ДМС»."),
  },
  "dms:code": {
    title: l("Бух kodi", "Код Бух"), hint: l("Бух dagi tovarni tanlash", "Выбрать товар в Бух"),
    text: l("ДМС tovari Бух da boshqa artikul bilan bor. Uni qidirib tanlaysiz — tanlanganda darhol saqlanadi.", "Товар ДМС есть в Бух под другим артикулом. Найдите и выберите — решение сохраняется сразу."),
    file: l("«Код товара Бух» — tanlangan kod.", "«Код товара Бух» — выбранный код."),
  },
  "dms:create": {
    title: l("Бух'da yaratish", "Создать в Бух"), hint: l("Yo'q, yangi ochish kerak", "Нет, нужно завести"),
    text: l("Бух da bu tovar yo'q va yangi karta ochish kerak. Bu yerda hech narsa yaratilmaydi, faqat belgilanadi.", "В Бух такого товара нет, нужно завести карточку. Здесь ничего не создаётся, только отметка."),
    file: l("«создать в Бух».", "«создать в Бух»."),
  },
  "dms:skip": {
    title: l("Бух'da kerak emas", "Не нужен в Бух"), hint: l("Sababini izohga yozing", "Укажите причину"),
    text: l("Bu tovar Бух ga kerak emas (tester, stend, reklama). Sababi izohda majburiy.", "Товар не нужен в Бух (тестер, стенд, реклама). Причина в комментарии обязательна."),
    file: l("«не нужен в Бух» va sababi.", "«не нужен в Бух» и причина."),
  },
  "units:coef": {
    title: l("Saqlash", "Сохранить"), hint: l("Koeffitsient shu juftlikka", "Коэффициент для этой пары"),
    text: l("1 Бух birligida nechta ДМС birligi borligini tasdiqlaysiz. Bu birlik juftligidagi hamma tovarga tegishli — sonini kartada ko'ring.", "Вы подтверждаете, сколько единиц ДМС в 1 единице Бух. Относится ко всем товарам с этой парой единиц — их число на карточке."),
    file: l("«Сколько ед. ДМС в 1 ед. Бух» — kiritilgan son.", "«Сколько ед. ДМС в 1 ед. Бух» — введённое число."),
  },
  "nx:coef": {
    title: l("Saqlash", "Сохранить"), hint: l("Farq sababi — birlik", "Разница из-за единиц"),
    text: l("Qoldiqlar farqi birlik sababli (dona / blok / quti). 1 ДМС birligida nechta Бух birligi borligini kiritasiz.", "Разница остатков из-за единиц (штука / блок / коробка). Укажите, сколько единиц Бух в 1 единице ДМС."),
    file: l("«Сколько ед. Бух в 1 ед. ДМС» — kiritilgan son.", "«Сколько ед. Бух в 1 ед. ДМС» — введённое число."),
  },
  "nx:stock": {
    title: l("Qoldiq xatosi", "Ошибка остатка"), hint: l("Birlik emas, qoldiq noto'g'ri", "Не единица, остаток неверен"),
    text: l("Farq birlikdan emas — qoldiqning o'zi noto'g'ri. Koeffitsient qo'yilmaydi.", "Разница не из-за единиц — неверен сам остаток. Коэффициент не ставится."),
    file: l("Izohga «ошибка остатка, не единица».", "В комментарий — «ошибка остатка, не единица»."),
  },
  "wh:dest": {
    title: l("Saqlash", "Сохранить"), hint: l("Tanlangan baza va ombor", "Выбранная база и склад"),
    text: l("Bu ДМС ombori qaysi Бух bazaga ketishini tasdiqlaysiz. Ombor va bo'linma tanlanmasa — hozirgisi qoladi. «никуда» — hech qaysi bazaga ketmaydi.", "Вы подтверждаете, в какую базу Бух уходит склад ДМС. Если склад и подразделение не выбраны — остаются текущие. «никуда» — не уходит ни в одну базу."),
    file: l("«Куда уходит», «Склад Бух», «Подразделение Бух».", "«Куда уходит», «Склад Бух», «Подразделение Бух»."),
  },
};
const COMMON: Record<string, ActHelp> = { later: LATER, reopen: REOPEN };
export const actHelp = (kind: Kind, verdict: string): ActHelp | undefined => COMMON[verdict] ?? ACT[`${kind}:${verdict}`];

/** Ekrandagi boshqa elementlar. */
const TIP = {
  main: l("Qoladigan karta. Boshqa kartalarning qoldig'i shu kartaga o'tadi.", "Карточка, которая останется. Остаток остальных перейдёт на неё."),
  out: l("Bu karta boshqa tovar bo'lsa, guruhdan chiqaring: u birlashtirilmaydi va alohida ko'rib chiqiladi. Saqlanmaguncha hech narsa o'zgarmaydi.", "Если это другой товар — исключите: карточка не объединяется и будет проверена отдельно. До сохранения ничего не меняется."),
  add: l("Shu tovarning guruhga tushmagan yana bir kartasini qo'shadi. Saqlanganda kuchga kiradi.", "Добавляет ещё одну карточку этого же товара. Действует после сохранения."),
  coef: l("Birliklar har xil bo'lsa kerak: shu kartaning 1 birligida asosiy kartaning nechta birligi bor. Masalan, 1 пачка (5 шт) = 5.", "Нужен при разных единицах: сколько единиц основной карточки в 1 единице этой. Например, 1 пачка (5 шт) = 5."),
  result: l("Saqlasangiz nima bo'lishi: qaysi karta qoladi, umumiy qoldiq va nechta karta nofaol bo'ladi.", "Что будет после сохранения: какая карточка останется, общий остаток и сколько станут неактивными."),
  suggest: l("Fayldagi taklif: dastur tavsiya qilgan asosiy karta. Siz boshqasini tanlashingiz mumkin.", "Предложение из файла: рекомендуемая основная карточка. Можно выбрать другую."),
  sim: l("Nomlardagi so'zlar necha foiz bir xil. Yuqori foiz ham tovar bir xilligini kafolatlamaydi — hajm, ton va artikulni tekshiring.", "Насколько совпадают слова названий. Высокий процент не гарантирует, что товар один — сверьте объём, тон и артикул."),
  comment: l("Faylning «Комментарий» ustuniga yoziladi. Qaror tugmasi bosilganda saqlanadi.", "Пишется в колонку «Комментарий» файла. Сохраняется вместе с решением."),
  status: l("Qilinmagan — hali qaror yo'q. Qilingan — qaror saqlangan. Keyinroq — siz kechiktirgan. Qayta ko'rish — manba fayl o'zgargan, qaror qayta tekshiriladi.", "Не сделано — решения нет. Сделано — решение сохранено. Отложено — вы отложили. На пересмотр — исходный файл изменился, решение нужно проверить."),
  filters: l("Faqat ko'rinishni o'zgartiradi, ma'lumotga tegmaydi. Son: hal qilingan / jami.", "Меняют только показ, данные не трогают. Число: решено / всего."),
  card: l("Karta: birma-bir ko'rish, qarordan keyin keyingisi o'zi ochiladi.", "Карточка: по одной, после решения открывается следующая."),
  list: l("Ro'yxat: hammasini jadvalda ko'rish, bir nechtasini belgilab birga saqlash.", "Список: таблица, можно отметить несколько и сохранить вместе."),
  bulk: l("Belgilangan yozuvlarning hammasiga bitta qaror qo'yadi (500 tagacha). Avval tasdiq so'raladi, keyin «Bekor qilish» mumkin.", "Ставит одно решение всем отмеченным (до 500). Сначала спросит подтверждение, потом можно отменить."),
  nav: l("Oldingi yoki keyingi yozuvga o'tadi. Hech narsa saqlanmaydi.", "Переход к предыдущей или следующей записи. Ничего не сохраняется."),
  dest: l("Bitta bazani tanlang. Tanlash hali saqlamaydi — pastdagi «Saqlash» ni bosing.", "Выберите одну базу. Выбор ещё не сохраняет — нажмите «Сохранить» внизу."),
  whs: l("Hozirgisi to'g'ri bo'lsa, tegmang. Boshqa bo'lsa, ro'yxatdan tanlang.", "Если текущие верны — не трогайте. Если нет — выберите из списка."),
  speed: l("Oxirgi 7 ish kunida o'rtacha kuniga nechta qaror qo'yilgani.", "Среднее число решений в день за последние 7 рабочих дней."),
  forecast: l("Qolgan ish hozirgi sur'atda necha kunda tugashi.", "За сколько дней закончится при текущем темпе."),
  need: l("Faylda izohi bor yoki juftligi yo'q yozuvlar: birma-bir ko'rish shart.", "Записи с замечанием или без пары: проверять обязательно по одной."),
  undo: l("Shu amaldan oldingi holatni qaytaradi. Keyin yana o'zgargan bo'lsa, qaytarib bo'lmaydi.", "Возвращает состояние до этого действия. Если запись позже изменилась — отменить нельзя."),
  import: l("Fayl avval faqat tekshiriladi. Ma'lumot «Yozish» bosilgandan keyin kiradi; saqlangan qarorlar o'chmaydi.", "Файл сначала только проверяется. Данные запишутся после «Записать»; сохранённые решения не удаляются."),
  export: l("Hozirgi qarorlar bilan Excel faylni yuklab oladi. Ma'lumot o'zgarmaydi.", "Скачивает Excel с текущими решениями. Данные не меняются."),
  level: l("Boshqaruvchi — hammasi va dostup. Tozalovchi — faqat belgilangan bo'limlarda qaror. Kuzatuvchi — faqat ko'radi.", "Управляющий — всё и доступ. Исполнитель — решения только в отмеченных разделах. Наблюдатель — только просмотр."),
  reset: l("Eski parol darhol ishlamay qoladi, yangisi bir marta ko'rsatiladi.", "Старый пароль сразу перестаёт работать, новый показывается один раз."),
} satisfies Record<string, L>;
export type TipKey = keyof typeof TIP;
export function useTip() {
  const lang = useLang();
  return (k: TipKey) => TIP[k][lang];
}

/** «i» belgisi: bosilganda (telefonda ham) tushuntirish ochiladi. */
export function InfoTip({ k, className, side = "bottom" }: { k: TipKey; className?: string; side?: "top" | "bottom" | "left" | "right" }) {
  const t = useT();
  const tip = useTip();
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" aria-label={`${t("Izoh")}: ${tip(k)}`} title={tip(k)} onClick={(e) => e.stopPropagation()}
          className={cn("inline-grid size-7 shrink-0 place-items-center rounded-full text-muted-foreground/70 transition-colors hover:bg-muted hover:text-primary sm:size-6", className)}>
          <Info className="size-3.5" />
        </button>
      </PopoverTrigger>
      <PopoverContent side={side} className="w-72 text-[13px] leading-snug" onClick={(e) => e.stopPropagation()}>{tip(k)}</PopoverContent>
    </Popover>
  );
}

/* ------------------------------------------------------------------ bo'lim yo'riqnomasi */
const GUIDE: Record<Kind, { goal: L; steps: L[]; acts: string[] }> = {
  dup: {
    goal: l("Bitta tovarning bir nechta kartasidan bitta asosiysini qoldirish.", "Оставить одну основную карточку из нескольких карточек одного товара."),
    steps: [l("Kartalarni solishtiring: hajm, ton, artikul, birlik (farqi rangda).", "Сравните карточки: объём, тон, артикул, единица (отличия цветом)."),
      l("Qoladigan kartada «Asosiy qilish» ni bosing.", "На остающейся нажмите «Сделать основной»."),
      l("Boshqa tovar bo'lsa, «Guruhdan chiqarish».", "Если карточка — другой товар, «Исключить»."),
      l("«Natija» qatorini tekshirib, «Birlashtirish» ni bosing.", "Проверьте строку «Результат» и нажмите «Объединить».")],
    acts: ["merge", "notdup", "later", "reopen"],
  },
  merged: {
    goal: l("Bazada birlashtirilgan juftlik haqiqatan bitta tovarmi — tekshirish. Riski yuqorilari birinchi chiqadi.", "Проверить, действительно ли объединённая пара — один товар. Сначала идут с высоким риском."),
    steps: [l("Chapda dubl karta, o'ngda qoldiq o'tgan asosiy karta. «Nega shubhali» ni o'qing.", "Слева дубль, справа основная, куда перешёл остаток. Прочитайте «Почему подозрительно»."),
      l("Ta'm, ton, hajm, artikul va ДМС tovarini solishtiring.", "Сравните вкус, тон, объём, артикул и товар ДМС."),
      l("Har xil bo'lsa — «Har xil — ajratish», bitta tovar bo'lsa — «Dubl — to'g'ri».", "Разные — «Разные — разъединить», один товар — «Дубль — верно»."),
      l("Shu kartalar «Dubllar» da ham bo'lsa, ikki joydagi qaror zid bo'lmaydi: tizim to'xtatadi.", "Если карточки есть и в «Дублях», решения не могут противоречить: система остановит.")],
    acts: ["split", "same", "unknown", "later", "reopen"],
  },
  goods: {
    goal: l("Бух tovari va ДМС tovari bitta tovar ekanini tekshirish.", "Проверить, что товар Бух и товар ДМС — один и тот же."),
    steps: [l("Chapda Бух, o'ngda ДМС: farq qilgan so'z va raqam rangda.", "Слева Бух, справа ДМС: отличия подсвечены."), l("Bir xil — «Mos»; boshqa bo'lsa — «Boshqa kod».", "Совпадает — «Верно»; нет — «Другой код»."),
      l("Ishonchingiz komil bo'lmasa — «Keyinroq».", "Не уверены — «Отложить».")],
    acts: ["yes", "code", "none", "later", "reopen"],
  },
  dms: {
    goal: l("ДМС da bor, Бух da juftligi yo'q tovarni hal qilish.", "Решить, что делать с товаром ДМС без пары в Бух."),
    steps: [l("Avval «Бух kodi» orqali qidiring.", "Сначала поищите через «Код Бух»."), l("Topilmasa: yaratish kerakmi yoki kerak emasmi — tanlang.", "Не нашли: выберите, создать или не нужен.")],
    acts: ["code", "create", "skip", "later", "reopen"],
  },
  units: {
    goal: l("1 Бух birligida nechta ДМС birligi borligini belgilash.", "Указать, сколько единиц ДМС в 1 единице Бух."),
    steps: [l("Misol va taklifni ko'ring.", "Посмотрите пример и предложение."), l("Sonni kiriting (bir xil bo'lsa 1) va saqlang.", "Введите число (если одно и то же — 1) и сохраните.")],
    acts: ["coef", "later", "reopen"],
  },
  nx: {
    goal: l("Qoldiq nega bir necha marta farq qilishini aniqlash.", "Выяснить, почему остатки отличаются в несколько раз."),
    steps: [l("Ikki qoldiq va farqni solishtiring.", "Сравните остатки и разницу."), l("Sabab birlik bo'lsa — koeffitsient; bo'lmasa — «Qoldiq xatosi».", "Из-за единиц — коэффициент; если нет — «Ошибка остатка».")],
    acts: ["coef", "stock", "later", "reopen"],
  },
  wh: {
    goal: l("ДМС ombori qaysi Бух bazaga ketishini belgilash.", "Указать, в какую базу Бух уходит склад ДМС."),
    steps: [l("Hozirgi sozlamani ko'ring.", "Посмотрите текущую настройку."), l("To'g'ri bazani tanlang; ombor boshqa bo'lsa — ro'yxatdan.", "Выберите базу; если склад другой — из списка."), l("«Saqlash» ni bosing.", "Нажмите «Сохранить».")],
    acts: ["dest", "later", "reopen"],
  },
};

export function GuideButton({ kind }: { kind: Kind }) {
  const t = useT();
  const lang = useLang();
  const [open, setOpen] = useState(false);
  const g = GUIDE[kind];
  return (
    <>
      <Button type="button" variant="outline" className="h-10 shrink-0 sm:h-9" onClick={() => setOpen(true)} aria-label={t("Yo'riqnoma")}><CircleHelp /><span className="hidden sm:inline">{t("Yo'riqnoma")}</span></Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl">
          <DialogHeader><DialogTitle>{t("Yo'riqnoma")}</DialogTitle><DialogDescription className="text-foreground">{g.goal[lang]}</DialogDescription></DialogHeader>
          <ol className="grid gap-2 text-sm">{g.steps.map((x, i) => <li key={i} className="flex gap-3"><span className="grid size-6 shrink-0 place-items-center rounded-full bg-primary/12 text-xs font-semibold text-primary">{i + 1}</span>{x[lang]}</li>)}</ol>
          <div className="text-sm font-medium">{t("Tugmalar nima qiladi")}</div>
          <dl className="grid gap-2">
            {g.acts.map((a) => {
              const h = actHelp(kind, a)!;
              return <div key={a} className="rounded-lg border p-3 text-sm"><dt className="font-medium">{h.title[lang]}</dt><dd className="mt-0.5">{h.text[lang]}</dd><dd className="mt-1 text-xs text-muted-foreground">{t("Excel'ga")}: {h.file[lang]}</dd></div>;
            })}
          </dl>
          <p className="text-xs text-muted-foreground">{t("Har qarorni keyin qaytarish mumkin: xabardagi «Bekor qilish» yoki Tarix. 1C ga hech narsa yozilmaydi.")}</p>
        </DialogContent>
      </Dialog>
    </>
  );
}

/* ------------------------------------------------------------------ birinchi bosishda so'rash */
const KEY = "nsi-known";
function known(uid: number): string[] {
  try {
    return JSON.parse(localStorage.getItem(`${KEY}-${uid}`) ?? "[]") as string[];
  } catch {
    return [];
  }
}
/** Amal bu xodim uchun tanishmi («boshqa so'ralmasin» belgilangan)? */
export const isKnown = (uid: number, k: string) => known(uid).includes(k);
function remember(uid: number, k: string) {
  try {
    localStorage.setItem(`${KEY}-${uid}`, JSON.stringify([...new Set([...known(uid), k])]));
  } catch { /* xotira yopiq — har safar so'raladi */ }
}

export interface Ask { kind: Kind; verdict: string; warn?: string; always?: boolean; run: () => void }
export function AskDialog({ ask, uid, onClose }: { ask: Ask | null; uid: number; onClose: () => void }) {
  const t = useT();
  const lang = useLang();
  const [skip, setSkip] = useState(false);
  const h = ask && actHelp(ask.kind, ask.verdict);
  const done = (run: boolean) => {
    if (run && ask) {
      if (skip && !ask.always) remember(uid, `${ask.kind}:${ask.verdict}`);
      ask.run();
    }
    setSkip(false);
    onClose();
  };
  return (
    <Dialog open={!!ask} onOpenChange={(v) => { if (!v) done(false); }}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader><DialogTitle>{h?.title[lang]}?</DialogTitle><DialogDescription className="text-[15px] leading-relaxed text-foreground">{h?.text[lang]}</DialogDescription></DialogHeader>
        {ask?.warn && <Warn>{ask.warn}</Warn>}
        <p className="rounded-lg bg-muted px-3 py-2 text-sm text-muted-foreground">{t("Excel'ga")}: {h?.file[lang]}</p>
        {!ask?.always && <label className="flex min-h-10 cursor-pointer items-center gap-2.5 text-sm"><Checkbox checked={skip} onCheckedChange={(v) => setSkip(v === true)} />{t("Tushundim, bu amalni boshqa so'ramang")}</label>}
        <DialogFooter><Button type="button" variant="outline" className="h-11" onClick={() => done(false)}>{t("Yo'q, qaytish")}</Button><Button type="button" className="h-11" onClick={() => done(true)}>{t("Ha, saqlash")}</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
function Warn({ children }: { children: ReactNode }) {
  return <p role="alert" className="rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-sm font-medium">{children}</p>;
}
