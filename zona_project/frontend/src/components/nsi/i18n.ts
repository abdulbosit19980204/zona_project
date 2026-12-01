"use client";

import { useCallback } from "react";

import { useUI } from "@/stores/ui";

import type { Section, Status } from "./api";

/** NSI matnlari: kalit — o'zbekcha matn; «ru» tilida — ruscha, boshqa tillarda o'zbekcha. */
const RU: Record<string, string> = {
  "NSI tozalash": "Очистка НСИ", "Umumiy": "Обзор", "Analitika": "Аналитика", "Tarix": "История", "Import / Eksport": "Импорт / Экспорт", "Dostup": "Доступ",
  "Boshqaruv": "Управление", "Tahlil": "Анализ", "Platformaga qaytish": "Вернуться на платформу", "Chiqish": "Выйти", "Menyu": "Меню",
  "Tovarlar": "Пары товаров", "Dubllar": "Дубли",
  "{n} guruh": "групп: {n}", "{n} karta": "карточек: {n}", "{n} ta bir xil karta": "одинаковых карточек: {n}", "Bir xil «Товар ДМС (код)» — bitta guruh": "Одинаковый «Товар ДМС (код)» — одна группа",
  "Bir xil «Артикул бух.» — bitta guruh": "Одинаковый «Артикул бух.» — одна группа", "Dubl guruhidagi kartalar bu yerda takrorlanmaydi": "Карточки из групп дублей здесь не повторяются",
  "Asosiyga o'xshashligi": "Сходство с основной",   "Yo'riqnoma": "Инструкция", "Tugmalar nima qiladi": "Что делают кнопки", "Excel'ga": "В Excel", "Tushundim, bu amalni boshqa so'ramang": "Понятно, больше не спрашивать",
  "Yo'q, qaytish": "Нет, вернуться", "Ha, saqlash": "Да, сохранить", "Nomlar juda farq qiladi ({n}%). Bitta tovar ekaniga ishonchingiz komilmi?": "Названия сильно отличаются ({n}%). Вы уверены, что это один товар?",
  "Artikullari har xil. Bitta tovar ekaniga ishonchingiz komilmi?": "Артикулы разные. Вы уверены, что это один товар?",
  "Har qarorni keyin qaytarish mumkin: xabardagi «Bekor qilish» yoki Tarix. 1C ga hech narsa yozilmaydi.": "Любое решение можно отменить: «Отменить» в уведомлении или в Истории. В 1С ничего не записывается.",
  "Avval asosiy kartani tanlang": "Сначала выберите основную", "Avval sonni kiriting": "Сначала введите число", "Avval bazani tanlang": "Сначала выберите базу",
  "Birlashtirilganlar": "Объединённые", "5-fayl": "Файл 5", "Bazada birlashtirilgan, lekin har xil tovar bo'lishi mumkin": "Объединены в базе, но могут быть разными товарами",
  "Har xil — ajratish": "Разные — разъединить", "Dubl — to'g'ri": "Дубль — верно", "Bilmayman": "Не знаю", "Dubl (birlashtirilgan karta)": "Дубль (объединённая карточка)",
  "Asosiy (qoldiq shu kartaga o'tgan)": "Основная (остаток перешёл сюда)", "Ko'chgan qoldiq": "Перенесённый остаток", "Qoldiq 01.11": "Остаток 01.11", "Qachon birlashtirilgan": "Когда объединены",
  "Nega shubhali": "Почему подозрительно", "ДМС tovari": "Товар ДМС", "ДМС tovari bir xil": "Товар ДМС один", "ДМС tovari boshqa": "Товары ДМС разные", "Birlashtirilganlar bo'limida": "В разделе «Объединённые»",
  "5-fayl ogohlantirishi: bu kartalar har xil tovar bo'lishi mumkin": "Предупреждение файла 5: эти карточки могут быть разными товарами",
  "Bu guruh 5-faylda shubhali: {w}. Bitta tovar ekaniga ishonchingiz komilmi?": "Группа под сомнением в файле 5: {w}. Вы уверены, что это один товар?",
  "Asl fayl": "Исходный файл", "Qarorlar bilan": "С решениями", "Faylni yuklab olish": "Скачать файл", "Belgilanganlarni «Dubl — to'g'ri» deb saqlash": "Отмеченные — «Дубль — верно»",
  "4-fayl": "Файл 4", "2-fayl": "Файл 2", "3-fayl": "Файл 3", "1-fayl": "Файл 1",
  "4-faylda yo'q takror": "Нет в файле 4", "Birliklar": "Единицы", "Omborlar": "Склады",
  "Qilinmagan": "Не сделано", "Qilingan": "Сделано", "Keyinroq": "Отложено", "Qayta ko'rish": "На пересмотр", "Hammasi": "Все",
  "Karta": "Карточка", "Ro'yxat": "Список", "Qidirish: kod, nom, artikul": "Поиск: код, название, артикул", "Barcha brendlar": "Все бренды",
  "Barcha turlar": "Все типы", "Faqat qoldig'i bor": "Только с остатком", "Men qilganlar": "Сделано мной", "Navbat bo'yicha": "По очереди", "Nomi bo'yicha": "По названию",
  "Fayl tartibida": "Как в файле", "Oxirgi qarorlar": "Последние решения", "Filtrlar": "Фильтры", "Tozalash": "Сбросить",
  "Mos": "Верно", "Mos emas": "Неверно", "Boshqa kod": "Другой код", "DMS'da yo'q": "Нет в ДМС", "Бух kodi": "Код Бух", "Бух'da yaratish": "Создать в Бух",
  "Бух'da kerak emas": "Не нужен в Бух", "Birlashtirish": "Объединить", "Dubl emas": "Не дубль", "Saqlash": "Сохранить", "Qoldiq xatosi": "Ошибка остатка",
  "Qaytadan ochish": "Открыть заново", "Oldingi": "Назад", "Keyingi": "Далее", "Bekor qilish": "Отменить", "Yopish": "Закрыть", "Tanlash": "Выбрать",
  "Izoh": "Комментарий", "Izoh (ixtiyoriy)": "Комментарий (необязательно)", "Barcha ma'lumotlar": "Все данные", "O'zgarishlar tarixi": "История изменений",
  "Artikul bir xil": "Артикул совпадает", "Artikul farq qiladi": "Артикул отличается", "Birlik bir xil": "Единица совпадает", "Birlik farq qiladi": "Единица отличается",
  "Nom o'xshashligi": "Сходство названий", "DMS juftligi yo'q": "Пары в ДМС нет", "Dubl guruhida": "В группе дублей", "Qoldiq N marta farq": "Остаток отличается в N раз",
  "Kod": "Код", "Artikul": "Артикул", "Birlik": "Единица", "Qoldiq": "Остаток", "Brend": "Бренд", "Oxirgi harakat": "Последнее движение",
  "Asosiy": "Основная", "Asosiy qilish": "Сделать основной", "Taklif": "Предлагаем", "Nofaol bo'ladi": "Станет неактивной", "Guruhdan chiqarilgan": "Исключена из группы",
  "Guruhdan chiqarish": "Исключить", "Guruhga qaytarish": "Вернуть в группу", "Karta qo'shish": "Добавить карточку", "Qo'shilgan": "Добавлена",
  "Asosiy kartaga o'tadigan qoldiq": "Остаток перейдёт на основную", "Koeffitsient: 1 {a} = ? {b}": "Коэффициент: 1 {a} = ? {b}", "{n} ta karta nofaol bo'ladi": "{n} карт. станут неактивными",
  "Yakuniy qoldiq": "Итоговый остаток", "Natija": "Результат", "Asosiy kartani tanlang": "Выберите основную карточку",
  "1 {a} ichida nechta {b}?": "Сколько {b} в 1 {a}?", "Taklifni olish": "Взять предложенное", "Tovarlar soni": "Товаров", "Misol": "Пример", "Farq": "Разница",
  "Qayerga ketadi": "Куда уходит", "Бух ombori": "Склад Бух", "Бух bo'linmasi": "Подразделение Бух", "Hozir": "Сейчас", "Hozirgidek qolsin": "Оставить как сейчас",
  "To'g'ri DMS kodini toping": "Найдите правильный код ДМС", "Бух tovarini toping": "Найдите товар Бух", "Kod, nom yoki artikul": "Код, название или артикул", "Topilmadi": "Не найдено",
  "Hammasi bajarildi": "Всё сделано", "Bu filtr bo'yicha yozuv qolmadi": "По этому фильтру записей не осталось", "Filtrni tozalash": "Сбросить фильтр",
  "Bugun: {n}": "Сегодня: {n}", "{n} qoldi": "осталось {n}", "{a} / {b}": "{a} / {b}", "Jami": "Всего", "Qo'lda ko'rish shart": "Проверить обязательно", "Bajarildi": "Выполнено", "Qolgan": "Осталось",
  "{n} ta tanlandi": "Выбрано: {n}", "Ko'ringanlarini tanlash": "Выбрать показанные", "Hammasini «Mos» deb belgilash": "Отметить все «Верно»", "Taklif bo'yicha birlashtirish": "Объединить по предложению",
  "Taklif qilingan koeffitsientni qo'yish": "Поставить предложенный коэффициент", "Hozirgi bazada qoldirish": "Оставить текущую базу", "Keyinroqqa": "Отложить",
  "{n} ta saqlandi": "Сохранено: {n}", "{n} ta o'tkazib yuborildi": "Пропущено: {n}", "Saqlandi": "Сохранено", "Qaytarildi": "Отменено", "Saqlanmadi": "Не сохранено",
  "To'plam bilan saqlash": "Сохранить списком", "{n} ta yozuvga «{v}» qo'yiladi. Har birini ko'rib chiqqaningizni tasdiqlaysizmi?": "К {n} записям будет применено «{v}». Подтверждаете, что проверили каждую?",
  "Ha, tasdiqlayman": "Да, подтверждаю", "Yana ko'rsatish": "Показать ещё", "Ko'ryapti: {n}": "Смотрит: {n}", "Boshqa xodim o'zgartirdi": "Изменил другой сотрудник",
  "Javobgarlik haqida ogohlantirish": "Предупреждение об ответственности", "Ogohlantirish": "Внимание", "O'qidim va javobgarlikni qabul qilaman": "Прочитал(а) и принимаю ответственность",
  "Ishni boshlash": "Начать работу", "Faqat ko'rish": "Только просмотр", "Jonli": "Онлайн", "Ulanmoqda": "Подключение", "Aloqa yo'q": "Нет связи",
  "Boshlash": "Начать", "Davom ettirish": "Продолжить", "Ko'rish": "Смотреть", "Bo'limlar": "Разделы", "Salom, {n}": "Здравствуйте, {n}",
  "Bo'limni tanlang va davom eting": "Выберите раздел и продолжайте", "Sizga hali bo'lim biriktirilmagan": "Вам ещё не назначены разделы", "Bo'lim yopiq": "Раздел закрыт",
  "Kunlik sur'at": "Темп в день", "Tugash prognozi": "Прогноз завершения", "{n} kun": "{n} дн.", "Xodimlar": "Сотрудники", "Xodim": "Сотрудник", "Bo'lim": "Раздел", "Qarorlar": "Решений", "Birma-bir": "По одной",
  "Bugun": "Сегодня", "7 kun": "7 дней", "Kuniga": "В день", "Qaytarilgan": "Отменено", "Oxirgi faollik": "Активность", "30 kunlik qarorlar": "Решения за 30 дней", "Bo'limlar holati": "Состояние разделов",
  "Muammo turlari": "Типы проблем", "Barcha bo'limlar": "Все разделы", "Barcha amallar": "Все действия", "Barcha xodimlar": "Все сотрудники",
  "Qaror": "Решение", "To'plam": "Списком", "Avtomatik": "Автоматически", "Qaytarish": "Отмена", "Import": "Импорт", "Qaytarilgan yozuv": "Отменённая запись", "Yozuvlar yo'q": "Записей нет",
  "Fayl tanlash": "Выбрать файл", "Excel faylni yuklang": "Загрузите файл Excel", "5 ta fayldan biri: omborlar, tovarlar, birliklar, dubllar yoki birlashtirilganlar. Avval tekshiriladi, keyin siz tasdiqlaysiz.": "Один из 5 файлов: склады, товары, единицы, дубли или объединённые. Сначала проверка, затем ваше подтверждение.",
  "Tekshirilmoqda…": "Проверяется…", "Yozish": "Записать", "Yangi": "Новых", "O'zgargan": "Изменено", "Qayta ko'riladi": "На пересмотр", "Faylda yo'q": "Нет в файле", "Qarorlar (faylda)": "Решений в файле", "Qatorlar": "Строк",
  "Yuklandi": "Загружено", "Eksport": "Экспорт", "Yuklab olish": "Скачать", "Fayl": "Файл", "Yuklanmagan": "Не загружен", "Asl fayl ko'rinishida, ✎ ustunlari to'ldirilgan; «Журнал» varag'ida kim va qachon.": "В исходном виде, столбцы ✎ заполнены; на листе «Журнал» — кто и когда.",
  "Foydalanuvchi qo'shish": "Добавить пользователя", "Yangi login": "Новый логин", "Mavjud login": "Существующий логин", "Login": "Логин", "Ism": "Имя", "Familiya": "Фамилия", "Daraja": "Уровень",
  "Boshqaruvchi": "Управляющий", "Tozalovchi": "Исполнитель", "Kuzatuvchi": "Наблюдатель", "Ko'rinadigan bo'limlar": "Доступные разделы", "Vaqtinchalik parol (bir marta ko'rsatiladi)": "Временный пароль (показывается один раз)",
  "Nusxa olish": "Копировать", "Nusxa olindi": "Скопировано", "Yangi parol": "Новый пароль", "Bloklash": "Заблокировать", "Ochish": "Открыть", "Ruxsatni olish": "Убрать доступ", "Bloklangan": "Заблокирован",
  "Ogohlantirishni qabul qilgan": "Принял предупреждение", "Qabul qilmagan": "Не принял", "Yuklanmadi": "Не загрузилось", "Qayta urinish": "Повторить", "Saqlanmoqda…": "Сохраняется…",
  "Ajoyib! Bugun {n} ta": "Отлично! Сегодня {n}", "Klaviatura": "Клавиатура", "Ha": "Да", "Yo'q": "Нет", "Guruh": "Группа", "Qidirish": "Поиск", "Tahrirlash": "Изменить", "Til": "Язык", "Mavzu": "Тема", "Juftlik": "Пара",
  "Yozilganidan keyin ham qarorlar saqlanadi; manbasi o'zgargan qaror «Qayta ko'rish» ga tushadi.": "Решения сохраняются; если источник изменился, решение попадёт в «На пересмотр».",
  "1C ga hech narsa yozilmaydi — natija Excel'ga chiqadi.": "В 1С ничего не записывается — результат выгружается в Excel.",
};

export type T = (text: string, vars?: Record<string, string | number>) => string;
export type Lang = "uz" | "ru";
export function useLang(): Lang {
  return useUI((s) => (s.locale === "ru" ? "ru" : "uz"));
}
export function useT(): T {
  const lang = useLang();
  return useCallback<T>((text, vars) => {
    let s = lang === "ru" ? RU[text] ?? text : text;
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v));
    return s;
  }, [lang]);
}

/** Bo'lim nomlari — fayldagi varaqlar kabi (hamma tilda bir xil taniladi). */
export const SEC: Record<Section, string> = {
  goods_star: "STAR ↔ ДМС", goods_supp: "SUPP ↔ ДМС", goods_dms: "ДМС без пары", dup_star: "Бух STAR", dup_supp: "Бух SUPP", dup_food: "ДМС Food",
  dup_nonfood: "ДМС NonFood", merged_star: "Бух STAR", merged_supp: "Бух SUPP", units_pairs: "Пары единиц", units_nx: "Остаток в N раз", wh: "Склады",
};
export const GROUPS: { key: string; sections: Section[] }[] = [
  { key: "Dubllar", sections: ["dup_star", "dup_supp", "dup_food", "dup_nonfood"] },
  { key: "Birlashtirilganlar", sections: ["merged_star", "merged_supp"] },
  { key: "Tovarlar", sections: ["goods_star", "goods_supp", "goods_dms"] },
  { key: "Birliklar", sections: ["units_pairs", "units_nx"] },
  { key: "Omborlar", sections: ["wh"] },
];
/** Guruh qaysi Excel faylidan va bir xillik nima bo'yicha aniqlanadi. */
export const FILE_OF: Record<string, string> = { Dubllar: "4-fayl", Birlashtirilganlar: "5-fayl", Tovarlar: "2-fayl", Birliklar: "3-fayl", Omborlar: "1-fayl" };
export const RULE: Partial<Record<Section, string>> = {
  dup_star: "Bir xil «Товар ДМС (код)» — bitta guruh", dup_supp: "Bir xil «Товар ДМС (код)» — bitta guruh",
  dup_food: "Bir xil «Артикул бух.» — bitta guruh", dup_nonfood: "Bir xil «Артикул бух.» — bitta guruh",
  merged_star: "Bazada birlashtirilgan, lekin har xil tovar bo'lishi mumkin", merged_supp: "Bazada birlashtirilgan, lekin har xil tovar bo'lishi mumkin",
  goods_star: "Dubl guruhidagi kartalar bu yerda takrorlanmaydi", goods_supp: "Dubl guruhidagi kartalar bu yerda takrorlanmaydi",
};
export const groupOfSection = (s: Section) => GROUPS.find((g) => g.sections.includes(s))!.key;

export const STATUS: Record<Status, string> = { open: "Qilinmagan", done: "Qilingan", later: "Keyinroq", recheck: "Qayta ko'rish" };

const ISSUES: Record<string, [string, string]> = {
  "": ["Izohsiz", "Без замечаний"], dup: ["Бух'da dubl", "Дубль в Бух"], name: ["Nomlar juda farq qiladi", "Названия сильно отличаются"], nopair: ["Juftligi yo'q", "Нет пары"],
  barcode: ["Shtrixkod bo'yicha", "По штрихкоду"], plu: ["Faqat PLU bo'yicha", "Только по PLU"], article: ["Artikul bir necha tovarda", "Артикул у нескольких"], both: ["Ikkala Бух'da", "В обеих Бух"],
  nowhere: ["Qoldiq bor, Бух'ga ketmaydi", "Есть остаток, в Бух не уходит"], units: ["Birliklar har xil", "Разные единицы"], same: ["Nomlar bir xil", "Названия одинаковые"], close: ["Nomlar yaqin", "Названия близкие"], far: ["Nomlar farqli", "Названия отличаются"], nocoef: ["Taklif yo'q", "Нет предложения"],
  r_conf: ["Tasdiqlangan risk", "Подтверждено"], r_high: ["Yuqori risk", "Высокий риск"], r_mid: ["O'rta risk", "Средний риск"], r_low: ["Past risk", "Низкий риск"],
  exact: ["Aniq N marta", "Ровно в N раз"], inexact: ["Aniq emas", "Не ровно"], huge: ["100 martadan ko'p", "Больше 100 раз"], zero: ["Qoldiq nol", "Нулевой остаток"], other: ["Boshqa", "Другое"],
};
export const issueLabel = (code: string, lang: "uz" | "ru") => ISSUES[code]?.[lang === "ru" ? 1 : 0] ?? code;

const VERDICT: Record<string, string> = {
  yes: "Mos", code: "Boshqa kod", none: "DMS'da yo'q", create: "Бух'da yaratish", skip: "Бух'da kerak emas", merge: "Birlashtirish", notdup: "Dubl emas", coef: "Koeffitsient",
  stock: "Qoldiq xatosi", dest: "Qayerga ketadi", split: "Har xil — ajratish", same: "Dubl — to'g'ri", unknown: "Bilmayman",
};
/** Bo'lim qaysi fayl (import turi) dan. */
export const KIND_OF = (s: Section) => (s === "wh" ? "wh" : s.startsWith("goods") ? "goods" : s.startsWith("units") ? "units" : s.startsWith("merged") ? "merged" : "dups");
export const verdictKey = (v: string) => VERDICT[v] ?? v;
export const ACTIONS: Record<string, string> = { decide: "Qaror", bulk: "To'plam", auto: "Avtomatik", undo: "Qaytarish", import: "Import" };
export const LEVELS: Record<string, string> = { manager: "Boshqaruvchi", editor: "Tozalovchi", viewer: "Kuzatuvchi" };
