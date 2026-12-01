"""Server xabarlari: X-Lang: ru — ruscha, aks holda o'zbekcha."""
RU = {
    "NSI bo'limiga ruxsatingiz yo'q.": "Нет доступа к разделу НСИ.",
    "Bu bo'limga ruxsatingiz yo'q.": "Нет доступа к этому разделу.",
    "Bu bo'limda faqat ko'rish huquqingiz bor.": "В этом разделе у вас только просмотр.",
    "Avval ogohlantirishni o'qib, rozilik bildiring.": "Сначала прочитайте предупреждение и подтвердите согласие.",
    "Ogohlantirishni o'qib, belgilang.": "Прочитайте предупреждение и отметьте согласие.",
    "Yozuv topilmadi.": "Запись не найдена.",
    "Yozuv topilmadi yoki oxirgi importda yo'q.": "Запись не найдена или отсутствует в последнем импорте.",
    "Bu yozuvni hozirgina boshqa xodim o'zgartirdi.": "Эту запись только что изменил другой сотрудник.",
    "Boshqa xodim o'zgartirgan": "Изменил другой сотрудник",
    "Bu bo'lim uchun noto'g'ri qaror.": "Неверное решение для этого раздела.",
    "DMS juftligi yo'q — «Boshqa kod» yoki «DMS'da yo'q» ni tanlang.": "Пары в ДМС нет — выберите «Другой код» или «Нет в ДМС».",
    "Bunday kod ro'yxatda yo'q — ro'yxatdan tanlang.": "Такого кода нет в списке — выберите из списка.",
    "Bu kod hozirgi juftlikning o'zi — «Mos» ni tanlang.": "Это код текущей пары — выберите «Верно».",
    "«Бух'da kerak emas» uchun sababini izohga yozing.": "Для «Не нужен в Бух» укажите причину в комментарии.",
    "Koeffitsient 0 dan katta son bo'lsin.": "Коэффициент должен быть числом больше 0.",
    "Qayerga ketishini tanlang: STAR, SUPP yoki никуда.": "Выберите, куда уходит: STAR, SUPP или никуда.",
    "Ombor yoki bo'linma ro'yxatda yo'q — ro'yxatdan tanlang.": "Склада или подразделения нет в списке — выберите из списка.",
    "Hozir bu bazada ombor belgilanmagan — Бух omborini tanlang.": "Сейчас в этой базе склад не задан — выберите склад Бух.",
    "Bu kod bir nechta tovarda bor — ro'yxatdan aniq tovarni tanlang.": "Этот код у нескольких товаров — выберите точный товар из списка.",
    "Bu ikki karta dubl guruhida birlashtirilgan — avval o'sha guruhni qayta oching.": "Эти карточки объединены в группе дублей — сначала откройте ту группу заново.",
    "Bu ikki karta dubl guruhida har xil tovar deb belgilangan — avval o'sha guruhni qayta oching.": "Эти карточки в группе дублей отмечены как разные — сначала откройте ту группу заново.",
    "Asosiy kartani tanlang.": "Выберите основную карточку.",
    "Asosiy karta guruhdan chiqarilgan bo'lishi mumkin emas.": "Основная карточка не может быть исключена из группы.",
    "Birlashtirish uchun kamida 2 ta karta qolishi kerak.": "Для объединения должно остаться минимум 2 карточки.",
    "Bu qaror to'plam bilan qo'yilmaydi.": "Это решение нельзя поставить списком.",
    "1 dan 500 tagacha yozuv tanlang.": "Выберите от 1 до 500 записей.",
    "Qaytariladigan yozuv topilmadi.": "Нечего отменять.",
    "Yozuv keyin o'zgargan — qaytarib bo'lmaydi.": "Запись изменилась позже — отменить нельзя.",
    "Tekshirilgan fayl topilmadi — qayta yuklang.": "Проверенный файл не найден — загрузите заново.",
    "Bu fayl allaqachon yuklangan.": "Этот файл уже загружен.",
    "12 MB gacha .xlsx fayl yuklang.": "Загрузите .xlsx до 12 МБ.",
    "Fayl qayta ishlanmadi.": "Файл не обработан.", "Fayl tayyorlanmadi.": "Файл не подготовлен.", "Fayl topilmadi.": "Файл не найден.",
    "Bu fayl hali yuklanmagan.": "Этот файл ещё не загружен.",
    "Fayl formati tanilmadi: varaq nomlari mos emas.": "Формат файла не распознан: имена листов не совпадают.",
    "Faylda tanish varaq yo'q.": "В файле нет известных листов.",
    "Daraja noto'g'ri.": "Неверный уровень.", "Kamida bitta bo'limni tanlang.": "Выберите хотя бы один раздел.",
    "Bunday login topilmadi.": "Логин не найден.", "Bu loginda NSI ruxsati bor.": "У этого логина уже есть доступ к НСИ.",
    "Login kamida 3 belgi bo'lsin.": "Логин — минимум 3 символа.", "Bunday login bor.": "Такой логин уже есть.", "Topilmadi.": "Не найдено.",
}


def translate(request, text):
    if (request.headers.get("X-Lang") or "").lower() != "ru":
        return text
    if text in RU:
        return RU[text]
    return (text.replace("birligi asosiy kartadan farq qiladi", "единица отличается от основной").replace("koeffitsientni kiriting", "укажите коэффициент")
            .replace("bunday karta ro'yxatda yo'q", "такой карточки нет в списке").replace(" va ", " и ")
            .replace("«Birlashtirilganlar» bo'limida har xil tovar deb belgilangan — bittasini guruhdan chiqaring", "в разделе «Объединённые» отмечены как разные — исключите одну из группы"))
