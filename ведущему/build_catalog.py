#!/usr/bin/env python3
"""Build the playground knowledge map (D) and metadata catalogue (C).

Reads all Markdown files under playground/files/ and playground/wiki/ on each run.
Writes only playground/catalog/map/ and playground/catalog/metadata.json.
"""
from __future__ import annotations
import argparse, json, re, unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAYGROUND = ROOT / 'playground'
CATALOG = PLAYGROUND / 'catalog'
MAP = CATALOG / 'map'

MONTHS = {'января':'01','февраля':'02','марта':'03','апреля':'04','мая':'05','июня':'06','июля':'07','августа':'08','сентября':'09','октября':'10','ноября':'11','декабря':'12'}
CATEGORIES = {
 'orders': ('Поручения, сроки и редакции', 'orders.md'),
 'objects': ('Объекты, адреса и компетенции', 'objects.md'),
 'dispatch': ('Приём, диспетчеризация и передача', 'dispatch.md'),
 'acceptance': ('Испытания, комиссия и приёмка', 'acceptance.md'),
 'reporting': ('Учёт, сводки и выпуск', 'reporting.md'),
 'records': ('Архив, версии и качество данных', 'records.md'),
}
CAT_EXPLANATIONS = {
'orders':'Поручения, изменения сроков, назначение испытаний и выбор применимой редакции. Для линии П-17 читайте исходное поручение вместе с протоколом комиссии и журналом исполнения.',
'objects':'Идентификация учреждения и корпуса, исторические адреса, балансодержатель и территориальная компетенция. Сначала сверяйте постоянный код/корпус, затем адрес и название.',
'dispatch':'Входящие сообщения, диспетчерские маршруты, дежурства, сменная передача и подтверждение доставки. Различайте транспортную доставку и регистрацию у конкретного адресата.',
'acceptance':'Технические испытания, решения комиссии, акты и закрытие комплектов. Письмо о завершении само по себе не равно зарегистрированному комплекту.',
'reporting':'Оперативные и межрайонные сводки, формы ФС-2, календарь выпуска и исправление отчётных строк. Уточняйте отчётную единицу и момент закрытия.',
'records':'Редакции, архивы, журналы исправлений, дубли и след происхождения данных. Сохраняйте историю, не перезаписывайте исходную запись.',
}
CROSS = {
'orders':['acceptance','reporting','records'], 'objects':['dispatch','orders','reporting'],
'dispatch':['objects','reporting','records'], 'acceptance':['orders','objects','reporting'],
'reporting':['dispatch','acceptance','records'], 'records':['orders','dispatch','reporting']}
SUBCATEGORY_DESCRIPTIONS = {
'Поручение П-17 и исполнение':'Сверяйте первоначальный срок с позднейшими решениями и регистрационными подтверждениями. В делах с разными районами обязательно проверяйте объект и номер поручения.',
'Другие поручения и контрольные экземпляры':'Контрольный экземпляр подтверждает текст конкретного поручения. Сопоставьте дату, пункт, срок и ответственную службу с реестром и последующими изменениями.',
'Назначение работ и сроки':'Разделяйте дату письма, дату назначения и фактическую дату выполнения. Решение комиссии и подтверждение изменения срока имеют собственные регистрационные следы.',
'Входящие сообщения и первоначальная регистрация':'Найдите первое зарегистрированное событие, время, объект и исходящий документ. Уточнения связывайте с исходной записью, не создавая дубль.',
'Маршрут диспетчера и дежурства':'Используйте актуальную для события матрицу дежурств и территориальный справочник. При ручном выборе адресата сохраняйте основание и согласовавшее лицо.',
'Пересменка и открытые заявки':'Передача смены переносит контроль, но не закрывает обращение. Сверяйте номера, ожидаемые ответы и неподтверждённые квитанции.',
'Рассылка № 104 и подтверждения':'Возьмите список адресатов из листа рассылки, сопоставьте редакцию и номер отправления по исходящему журналу и проверьте, как получатель подтверждает доставку. Сравните время принятой отметки с моментом среза.',
'Дела школы № 4 и испытания котельной':'Технический итог сверяйте с поручением, назначением, протоколом повторного испытания, подписями акта и регистрацией полного комплекта.',
'Другие испытания и приёмка':'Проверяйте идентификатор объекта, границы измерений, состав комиссии и комплектность по применимой редакции.',
'Комиссии, акты и решения':'Различайте технический протокол, решение комиссии и акт приёмки. Каждая форма подтверждает свой этап.',
'ФС-2: выпуск, сроки и единица учёта':'Уточните постоянный код здания и район. В выписке найдите записи по этому коду, проверьте правила чтения пустых граф и лист дополнений. Сверьте время регистрации полного комплекта со временем закрытия по району и дате выпуска.',
'ФС-2: выписки и исправления':'Пустая ячейка может быть следствием объединения только в предусмотренной графе. Не переносите время регистрации из соседней строки; проверьте дополнения и паспорт формы.',
'Штабные сводки и межрайонная отчётность':'Подтверждённый итог должен иметь прямую ссылку на документ, пункт/строку и запись регистрации. Открытые сроки отделяйте от завершённой приёмки.',
'Районные реестры и журналы':'Сверяйте номер, объект и статус по первичной записи. Выгрузка может содержать устаревшие поля; исправление должно ссылаться на основание.',
'Архивные формы и версии':'Применяйте старый образец только к периоду, прямо определённому журналом редакций. Архивная памятка о хранении не тождественна архивной редакции процедуры.',
'Исправления, дубли и контроль происхождения':'Фиксируйте прежнее и новое значение, основание, дату исправления и связь с первоисточником; не стирайте промежуточные события.',
'Объекты и адресная идентификация':'Сверьте прежнее и действующее название, корпус, район и постоянный код. По этому коду можно найти записи в учёте даже после смены названия.',
'Территория и компетенция':'Определяйте район по адресу объекта и дате события; спор о полномочиях не решайте по одному названию службы.',
'Операционные локальные правила':'Локальная инструкция задаёт отдельный шаг процесса; перед применением проверьте объект, территорию, дату действия и связанные формы.',
}
# Link by source role so readers can choose a record before they know its title.
NAVIGATION_SOURCES = {
 ('objects', 'Объекты и адресная идентификация'): [
  ('Прежние названия, корпуса и постоянные коды площадок', 'wiki/Учёт/Наименования.md'),
 ],
 ('reporting', 'ФС-2: выпуск, сроки и единица учёта'): [
  ('Как определяется состав выпуска: правило попадания записи', 'wiki/Учёт/Пятничный-лист.md'),
  ('Регистрация по коду площадки: выписка и лист дополнений', 'wiki/Учёт/Выписка-ноябрь.md'),
  ('Объединённые ячейки и пустые графы: правила чтения выписки', 'wiki/Учёт/Паспорт-выгрузки.md'),
  ('Время закрытия: календарь по датам и районам', 'wiki/Учёт/Календарь-выпуска.md'),
 ],
 ('dispatch', 'Рассылка № 104 и подтверждения'): [
  ('Список адресатов и момент сверки', 'files/Лист-рассылки_104.md'),
  ('Исходящие отправления и редакции вложений', 'files/Книга-исходящих_утро.md'),
  ('Как подтвердить получение: порядок для разных типов адресатов', 'files/Распоряжение-штаба-6.md'),
  ('Входящие регистрационные отметки канцелярий', 'files/Входящие-отметки_37.md'),
  ('Подтверждения и служебные переговоры по радио', 'files/Журнал-радиосвязи_лист9.md'),
  ('Доставка до почтового узла: транспортные квитанции', 'files/Квитанции_0312.md'),
 ],
}
# Reading guides for a bundle held in several different registers.
TALNIKI_ORIGINALS = {
 'files/Афиша-Тальники_2-декабря.md',
 'files/Журнал-передачи-дел_74.md',
 'files/Книга-допуска_12.md',
 'files/Книга-ключей_61.md',
 'files/Приложение_50691.md',
 'files/Приложение_80437.md',
 'files/Регистрационная-опись_Б770-Б771.md',
 'files/Решение_94718.md',
}
TALNIKI_NAVIGATION = {
 ('objects', 'Объекты и адресная идентификация'): ('Клубы-Тальников.md', 'Указатель клубов в одноимённых Тальниках', """# Указатель клубов в одноимённых Тальниках

Когда в обращении приведено прежнее название клуба, сначала сверьте ориентир и территорию по [книге ключей № 61, лист 14](../../../../files/Книга-ключей_61.md).

Для документов о работах следующий шаг — [передача комиссионных комплектов](../../dispatch/пересменка-и-открытые-заявки/Передача-комплектов-клубов.md). Перенесите инвентарный код здания из книги ключей. Материал для публикации можно отдельно сверить по [сообщению районного дома культуры](../../../../files/Афиша-Тальники_2-декабря.md): его карточка площадки приведена в служебном поле.
"""),
 ('dispatch', 'Пересменка и открытые заявки'): ('Передача-комплектов-клубов.md', 'Передача комиссионных комплектов по клубам', """# Передача комиссионных комплектов по клубам

В [журнале передачи № 74, строки 316–318](../../../../files/Журнал-передачи-дел_74.md) выберите строку по полному коду здания. Для сверки сканов перенесите шифр комплекта вместе с шифром кассеты.

Перейдите к [реестру сканов после передачи](../../records/исправления-дубли-и-контроль-происхождения/Сканы-комплектов-клубов.md) либо вернитесь к [указателю объектов](../../objects/объекты-и-адресная-идентификация/Клубы-Тальников.md).
"""),
 ('records', 'Исправления, дубли и контроль происхождения'): ('Сканы-комплектов-клубов.md', 'Сканы комплектов по клубам', """# Сканы комплектов по клубам

У вложений одинаковые обозначения на листах. Найдите решение и вложение по кассете в [регистрационной описи, позиции 1–3](../../../../files/Регистрационная-опись_Б770-Б771.md). Опись содержит ссылки на сканы обеих кассет.

После чтения решения и его приложения сверьте состояние на интересующий момент по [карточке вечерней сверки допуска](../../acceptance/комиссии-акты-и-решения/Вечерняя-сверка-допуска-клубов.md). При сомнении проверьте шифр кассеты в [карточке передачи](../../dispatch/пересменка-и-открытые-заявки/Передача-комплектов-клубов.md).
"""),
 ('acceptance', 'Комиссии, акты и решения'): ('Вечерняя-сверка-допуска-клубов.md', 'Вечерняя сверка допуска по клубам', """# Вечерняя сверка допуска по клубам

Сопоставьте положение из подписанного приложения с [книгой допуска № 12, сверка на 18:00](../../../../files/Книга-допуска_12.md). Сверяйте запись по коду здания и позиции на поэтажном плане.

Если полный комплект ещё не найден, начните с [описи сканов](../../records/исправления-дубли-и-контроль-происхождения/Сканы-комплектов-клубов.md).
"""),
}
# Manual facts only where the source corpus explicitly supplies them or automated extraction is unsafe.
MANUAL = {
'files/Поручение-П-17.md': {'date':'2026-11-03','author':'автор в тексте не указан','objects':['школа № 4','котельная','Северный район'],'tags':['П-17','пункт 3','замена узла котельной','школа № 4','Северный район','срок поручения'],'anchors':['контрольная-карточка-исполнения']},
'files/П-17-Журнал-входящих-22.md': {'date':'2026-11-19','author':'журнал входящих документов','objects':['школа № 4','котельная','Северный район'],'tags':['П-17','входящая регистрация','письмо № 58','неполный комплект','школа № 4','Северный район'],'anchors':['строка-184']},
'files/П-17-Карточка-дубль-Ю4.md': {'date':'2026-11-19','author':'источник импорта — рабочий журнал районной службы','objects':['карточка Ю-4','школа № 4','Южный район'],'tags':['П-17','карточка Ю-4','Южный район','дубль связей','регистрационная выгрузка'],'anchors':['строка-2']},
'files/П-17-Реестр-исправлений-23.md': {'date':'2026-11-21','author':'реестр исправлений выгрузки','objects':['школа № 4','Северный район'],'tags':['П-17','исправление реестра','изменение срока','22 ноября','исключение ошибочной связи'],'anchors':['строка-11']},
'files/П-17-Служебная-записка-19.md': {'date':'2026-11-19','author':'координатор','objects':['школа № 4','котельная','Северный район'],'tags':['П-17','состояние комплекта','протокол испытания','подписи акта','районная регистрация'],'anchors':['абзац-1', 'абзац-2']},
'files/П-17-Черновик-акта-12.md': {'date':'2026-11-20','author':'секретарь комиссии (внутренняя переписка)','objects':['школа № 4','котельная','Северный район'],'tags':['П-17','проект акта','согласование','подписи','не зарегистрирован'],'anchors':['пункт-1']},
'files/Письмо-подрядчика-58.md': {'date':'2026-11-19','author':'подрядчик','objects':['школа № 4','котельная','Северный район'],'tags':['П-17','письмо подрядчика № 58','сообщение о завершении','не подтверждает приёмку'],'anchors':['приложения-к-письму']},
'files/Письмо-школы-41.md': {'date':'2026-11-12','author':'директор школы № 4 Северного района','objects':['школа № 4','котельная','Северный район'],'tags':['П-17','запрос переноса срока','пункт 3','поставка узла'],'anchors':['пояснение-директора']},
'files/Протокол-8.md': {'date':'2026-11-14','author':'районная комиссия','objects':['школа № 4','котельная','Северный район'],'tags':['П-17','изменение срока на 22 ноября','назначение повторного испытания','18 ноября'],'anchors':['отметка-секретаря']},
'files/П-17-Протокол-испытания-18.md': {'date':'2026-11-18','author':'комиссия учреждения','objects':['школа № 4','котельная','Северный район'],'tags':['П-17','повторное испытание','протокол № 31','котельная','положительный результат'],'anchors':['пункт-2']},
'files/П-17-Лист-регистрации-51.md': {'date':'2026-11-21','author':'секретарь комиссии','objects':['школа № 4','Северный район'],'tags':['П-17','регистрация полного комплекта','акт № 12','протокол № 31','комплект К-51/6'],'anchors':['запись-6']},
'files/Акт-12.md': {'date':'2026-11-21','author':'комиссия учреждения','objects':['школа № 4','котельная','Северный район'],'tags':['П-17','акт приёмки № 12','подписи председателя и представителя школы','регистрация комплекта'],'anchors':['состав-приложений']},
'files/Реестр-18.md': {'date':'2026-11-18','author':'районный реестр','objects':['школа № 4','котельная','Северный район'],'tags':['П-17','реестр','срок в карточке','строка 7'],'anchors':[]},
'files/Лист-рассылки_104.md': {'date':'2026-12-03','author':'секретариат межрайонного штаба','objects':['детский сад № 2 Озёрного района','пункт обогрева Низины','пункт размещения Сосновая'],'tags':['рассылка № 104','сводка готовности','подписанная редакция','входящая регистрация адресата','радиоподтверждение'],'anchors':['выпуск-к-утреннему-совещанию']},
'files/Распоряжение-штаба-6.md': {'date':'2026-11-30','author':'межрайонный штаб','objects':['районные канцелярии','выездные пункты размещения'],'tags':['распоряжение штаба № 6','подтверждение рассылки','входящий номер','радиосвязь','период действия 1–5 декабря'],'anchors':['пункт-2-районные-канцелярии', 'пункт-3-выездные-пункты-размещения']},
'files/Журнал-радиосвязи_лист9.md': {'date':'2026-12-03','author':'дежурный штаб','objects':['пункт размещения Сосновая'],'tags':['рассылка № 104','сменный журнал','позывной Сосна-2','отправление № 750','радиоподтверждение 11:57'],'anchors':['утренняя-смена-3-декабря-2026-года']},
'files/Книга-исходящих_утро.md': {'date':'2026-12-03','author':'секретариат межрайонного штаба','objects':['Озёрный район','Низина','Сосновая ПВР'],'tags':['рассылка № 104','исходящие отправления 748–750','редакция 3','подписанная сводка'],'anchors':['примечание-делопроизводителя']},
'files/Входящие-отметки_37.md': {'date':'2026-12-03','author':'секретарь штаба','objects':['Озёрный район','Низина'],'tags':['рассылка № 104','входящая регистрация','отправления 741 748 749','сверка канцелярий'],'anchors':['отметки-от-3-декабря-2026-года']},
'files/Штаб-Сводка-3-декабря.md': {'date':'2026-12-03','author':'межрайонный штаб','objects':['детский сад № 2 Озёрного района','пункт обогрева Низины','пункт размещения Сосновая','школа № 4 Северного района'],'tags':['межрайонная сводка','подтверждённая приёмка','П-17','открытый срок','состояние на 3 декабря'],'anchors':['раздел-1-приёмка-и-регистрация', 'раздел-2-открытый-срок']},
'files/Штаб-Протокол-19.md': {'date':'2026-12-02','author':'межрайонный штаб','objects':['социальные объекты районов'],'tags':['штабной протокол № 19','зимняя готовность','поручения','сводка'],'anchors':[]},
'files/Журнал-телефонограмм_лист27.md': {'date':'2026-11-19','author':'объединённый пост','tags':['телефонограммы','передача смены'],'anchors':[]},
'wiki/Редакции.md': {'date':'2026-11-10','author':'районная комиссия (дата единственного решения в журнале)','tags':['архив и версии','решение комиссии'],'anchors':['решение-от-10-ноября-2026-года']},
'wiki/Учёт/Пятничный-лист.md': {'date':'','author':'секретарь выпуска (роль по процедуре)','objects':['региональный лист ФС-2'],'tags':['ФС-2','пятничный выпуск','код площадки','номер записи','время закрытия','поздняя регистрация'],'anchors':['когда-строка-попадает-в-выпуск', 'исправление-записи']},
'wiki/Учёт/Выписка-ноябрь.md': {'date':'2026-11-20','author':'отдел учёта','objects':['площадки СВ-041','СВ-094','ЮГ-041'],'tags':['ФС-2','ноябрьская выписка','объединённые ячейки','регистрация полного комплекта','лист дополнений'],'anchors':['лист-журнала-от-20-ноября-2026-года', 'отметки-поступившие-после-печати-выписки']},
'wiki/Учёт/Паспорт-выгрузки.md': {'date':'','author':'не указан','objects':['печатная форма ФС-2'],'tags':['ФС-2','паспорт выгрузки','объединённые ячейки','пустое время','графа площадки'],'anchors':['объединённые-ячейки', 'пустое-время']},
'wiki/Учёт/Календарь-выпуска.md': {'date':'','author':'секретари, согласовавшие график (30 октября)','objects':['Северный район','Южный район'],'tags':['ФС-2','календарь выпуска','местное время','порог закрытия','пятничный лист'],'anchors':['ноябрьский-график', 'экземпляр-для-районов']},
'wiki/Учёт/Августовская-форма.md': {'date':'','author':'не указан','objects':['архивная форма ФС-1'],'tags':['ФС-1','архивная форма','переход на ФС-2','выпуски до 28 августа'],'anchors':['выпуски-по-28-августа-2026-года', 'переход-на-самостоятельную-регистрацию']},
}

# Terms used for focused retrieval. Tags are evidence-based and additive.
TAG_RULES = [
 (r'п\s*[-–—]?\s*17','П-17'), (r'фс\s*[-–—]?\s*2','ФС-2'), (r'фс\s*[-–—]?\s*1','ФС-1'),
 (r'рассылк|отправлени[ея]|адресат|входящ(?:ая|его) регистрац','рассылка и подтверждение'),
 (r'диспетчер|дежурн|сменн|пересменк|позывн|радиосвяз','диспетчерская и смена'),
 (r'маршрутиз|маршрут|квитанц','маршрутизация'),
 (r'испытан|котельн|теплов|измерен','техническое испытание'),
 (r'регистрац.{0,30}комплект|журнал регистрации комплектов','регистрация комплектов'),
 (r'акт при[её]мк|при[её]мк[аи]|комплект зарегистрир','приёмка и комплект'),
 (r'комисс','комиссия'), (r'срок|продлен|перенос даты|назначен','сроки и назначение'),
 (r'архив|редакци|верси','архив и версии'), (r'исправлен|дубл|расхожд','исправления и сверка'),
 (r'объект|корпус|площадк|адрес|территор','идентификация объекта'),
 (r'сводк|фс-2|отч[её]тн|выпуск','сводка и отчётность'),
 (r'входящ|письм|обращени|сообщени','входящие сообщения'),
 (r'поручени|распоряжени|решени','поручения и решения'),
 (r'журнал|реестр|ведомост|выписк','журналы и реестры'),
]

def norm(s:str)->str:
 return re.sub(r'\s+',' ',s).strip()
def slug(s:str)->str:
 s=s.replace('№',' '); s=unicodedata.normalize('NFKD',s).lower()
 s=''.join(c for c in s if not unicodedata.combining(c))
 s=re.sub(r'[^\w -]+','',s,flags=re.UNICODE)
 return re.sub(r'[-\s]+','-',s).strip('-') or 'section'
def anchor_slug(s:str)->str:
 # GitHub-style slug for the plain Markdown headings used in this corpus.
 s=re.sub(r'[`*_~]','',s).strip().lower()
 s=re.sub(r'[^\w\- ]','',s,flags=re.UNICODE)
 return re.sub(r'\s+','-',s).strip('-')
def title_of(text:str,path:Path)->str:
 m=re.search(r'^#\s+(.+?)\s*$',text,re.M)
 return m.group(1).strip() if m else path.stem.replace('_',' ').replace('-',' ')
def doc_date(text:str)->str:
 # Only infer from document-title/metadata lines at the top, never arbitrary body mentions.
 head='\n'.join(text.splitlines()[:5])
 m=re.search(r'(?im)^#\s+.*?\bот\s+(\d{1,2})\s+([а-яё]+)\s+(20\d{2})\s+года',head)
 if m and m.group(2).lower() in MONTHS:
  return f'{m.group(3)}-{MONTHS[m.group(2).lower()]}-{int(m.group(1)):02d}'
 m=re.search(r'(?im)^#\s+.*?\b(20\d{2})-(\d{2})-(\d{2})\b',head)
 if m:
  try: return date.fromisoformat('-'.join(m.groups())).isoformat()
  except ValueError: pass
 return ''
def subcategory(rel:str,text:str,cat:str)->str:
 low=(rel+' '+text[:2500]).lower()
 topic=(rel+' '+title_of(text,Path(rel))).lower()
 if rel=='files/Поручение-П-17.md' or (rel.startswith('files/П-17-') or rel in {'files/Письмо-школы-41.md','files/Письмо-подрядчика-58.md','files/Акт-12.md','files/Протокол-8.md','files/Реестр-18.md'}): return 'Поручение П-17 и исполнение'
 if rel in {'files/Лист-рассылки_104.md','files/Распоряжение-штаба-6.md','files/Журнал-радиосвязи_лист9.md','files/Книга-исходящих_утро.md','files/Входящие-отметки_37.md','files/Штаб-Сводка-3-декабря.md','files/Штаб-Протокол-19.md'}: return 'Рассылка № 104 и подтверждения'
 if rel.startswith('wiki/Учёт/'):
  if 'фс-2' in low or 'выписка-ноябрь' in rel or 'паспорт-выгрузки' in rel or 'календарь-выпуска' in rel: return 'ФС-2: выписки и исправления' if ('выписк' in low or 'паспорт' in low) else 'ФС-2: выпуск, сроки и единица учёта'
  return 'Архивные формы и версии'
 if rel.startswith('wiki/Процедуры/'):
  if any(k in topic for k in ('территор','границ','адрес','корпус','балансодерж','соседние-адреса','несколько-корпусов','общий-контракт','объект-сети')): return 'Территория и компетенция'
  if any(k in topic for k in ('архив','редакци','верси','исправлен','дубл','хранен','доступ','аудит','электронные-копии','неустранимое')): return 'Архивные формы и версии'
  if any(k in topic for k in ('сводк','строк','отч[её]т','сверка-сводки','районная-сводка')): return 'Районные реестры и журналы'
  if any(k in topic for k in ('испытан','комисси','протокол','при[её]мк','дефект','акт','прибор','кворум','инцидент','разногласие','предписание','ремонт','оборудование')): return 'Комиссии, акты и решения'
  if any(k in topic for k in ('дата','срок','назначен','перенос','редакци','выходной','карточка-работ')): return 'Назначение работ и сроки'
  return 'Операционные локальные правила'
 if rel.startswith('wiki/Операции/'):
  if any(k in topic for k in ('карточка-объекта','реестр-адресов','передача-объекта')): return 'Объекты и адресная идентификация'
  if any(k in topic for k in ('территор','компетенц','одноимённые-службы','передача-между-районами','спор-компетенций','исключения-по-территории')): return 'Территория и компетенция'
  if any(k in topic for k in ('архив','версии','дубл','исправлен','аудит','справочник','контроль-таблиц','неполные-таблицы')): return 'Исправления, дубли и контроль происхождения'
  if any(k in topic for k in ('формирование-отчёта','недельная-передача-руководителю','календарь-отчётности')): return 'Штабные сводки и межрайонная отчётность'
  if any(k in topic for k in ('диспетчер','дежур','смен','радио','звон','маршрут','сообщен','квитанц','эскалац','рассыл','сроч','передач','отключение-связи','подрядчик','входящих','визитов','допуск')): return 'Маршрут диспетчера и дежурства' if any(k in topic for k in ('диспетчер','дежур','смен','радио','звон')) else 'Входящие сообщения и первоначальная регистрация'
  return 'Операционные локальные правила'
 if cat=='orders':
  if any(k in low for k in ('поручени','распоряжени','решение','контрольный-экземпляр')): return 'Другие поручения и контрольные экземпляры'
  return 'Назначение работ и сроки'
 if cat=='dispatch':
  if any(k in low for k in ('журнал','входящие','поступившее','почта','обращение','письмо')): return 'Входящие сообщения и первоначальная регистрация'
  if any(k in low for k in ('сменн','передач','дежур','радиосвяз','диспетч','штаб')): return 'Пересменка и открытые заявки'
  return 'Маршрут диспетчера и дежурства'
 if cat=='acceptance':
  if any(k in low for k in ('протокол','испытан','измерен')): return 'Дела школы № 4 и испытания котельной' if ('школ' in low or 'котельн' in low or 'п-17' in low) else 'Другие испытания и приёмка'
  return 'Комиссии, акты и решения'
 if cat=='reporting':
  if 'фс-2' in low or 'фс-1' in low: return 'ФС-2: выписки и исправления' if any(k in low for k in ('выписк','паспорт','пуст','исправ')) else 'ФС-2: выпуск, сроки и единица учёта'
  if any(k in low for k in ('сводк','штаб','межрайон')): return 'Штабные сводки и межрайонная отчётность'
  return 'Районные реестры и журналы'
 if cat=='objects':
  return 'Территория и компетенция' if any(k in low for k in ('территор','район','границ','компетенц')) else 'Объекты и адресная идентификация'
 if cat=='records':
  return 'Исправления, дубли и контроль происхождения' if any(k in low for k in ('исправ','дубл','реестр','сверк')) else 'Архивные формы и версии'
 return 'Операционные локальные правила'

def classify(rel:str,text:str)->str:
 low=(rel+' '+text[:3000]).lower()
 # Curated source bundles with explicit use in the knowledge map.
 if rel.startswith('files/П-17-') or rel in {'files/Поручение-П-17.md','files/Письмо-школы-41.md','files/Письмо-подрядчика-58.md','files/Протокол-8.md','files/Реестр-18.md','files/Акт-12.md'}: return 'orders' if rel in {'files/Поручение-П-17.md','files/Письмо-школы-41.md','files/Протокол-8.md','files/Реестр-18.md'} else 'acceptance'
 if rel in {'files/Лист-рассылки_104.md','files/Распоряжение-штаба-6.md','files/Журнал-радиосвязи_лист9.md','files/Книга-исходящих_утро.md','files/Входящие-отметки_37.md'}: return 'dispatch'
 if rel.startswith('wiki/Учёт/'): return 'reporting'
 if re.search(r'журнал регистрации комплектов|регистрация комплектов',low): return 'reporting'
 if rel.startswith('wiki/Операции/'):
  sub=subcategory(rel,text,'dispatch')
  if sub in {'Объекты и адресная идентификация','Территория и компетенция'}: return 'objects'
  if sub=='Исправления, дубли и контроль происхождения': return 'records'
  return 'dispatch'
 if rel.startswith('wiki/Процедуры/'):
  sub=subcategory(rel,text,'acceptance')
  if sub=='Территория и компетенция': return 'objects'
  if sub in {'Архивные формы и версии','Районные реестры и журналы'}: return 'records' if sub.startswith('Архив') else 'reporting'
  if sub=='Назначение работ и сроки': return 'orders'
  return 'acceptance'
 if rel.startswith('wiki/'):
  if any(k in low for k in ('редакц','архив','верси','исправлен')): return 'records'
  if any(k in low for k in ('сводк','фс-2','отчёт')): return 'reporting'
  if any(k in low for k in ('испытан','комисси','приёмк','приемк')): return 'acceptance'
  return 'orders'
 if any(k in low for k in ('фс-2','фс 2','сводк','межрайонн','ведомост','календарь выпуска')): return 'reporting'
 if any(k in low for k in ('диспетчер','дежур','сменн','радиосвяз','рассылк','штаб')): return 'dispatch'
 if any(k in low for k in ('испытан','котельн','акт приёмк','акт приемк','протокол комиссии')): return 'acceptance'
 if any(k in low for k in ('архив','исправлен','дубл','верси','выгрузк')): return 'records'
 if any(k in low for k in ('адрес','объект','территор','корпус')): return 'objects'
 if any(k in low for k in ('поручени','распоряжени','решени')): return 'orders'
 if any(k in low for k in ('журнал','реестр','входящ','почта','обращение','письмо')): return 'dispatch'
 return 'acceptance' if rel.startswith('files/') else 'records'

def infer_tags(text:str,rel:str,manual:dict)->list[str]:
 tags=list(manual.get('tags',[]))
 head=re.search(r'^#\s+(.+?)\s*$',text,re.M)
 # Use the document title and first prose line, not linked references or distant incidental mentions.
 intro=first_useful(text)
 intro=re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',intro)
 hay=(rel+' '+(head.group(1) if head else '')+' '+intro).lower()
 for pat,tag in TAG_RULES:
  if re.search(pat,hay,re.I) and tag not in tags: tags.append(tag)
 # Add place tags only when the exact corpus name occurs.
 for place in ['Северный район','Южный район','Озёрный район','Низина','Сосновая','Садовый район','Приозёрный район']:
  if place.lower() in hay and place not in tags: tags.append(place)
 return tags

def first_useful(text:str)->str:
 for line in text.splitlines():
  line=line.strip()
  if not line or line.startswith('#') or line.startswith('|') or line.startswith('---'): continue
  return norm(re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',line))[:420]
 return 'См. первичный документ по ссылке ниже.'

def get_docs():
 docs=[]
 for folder in ('files','wiki'):
  for p in sorted((PLAYGROUND/folder).rglob('*.md')):
   rel=p.relative_to(PLAYGROUND).as_posix(); text=p.read_text(encoding='utf-8'); manual=MANUAL.get(rel,{})
   cat=classify(rel,text); sub=subcategory(rel,text,cat)
   row={'path':rel,'category':CATEGORIES[cat][0],'tags':infer_tags(text,rel,manual),'date':manual.get('date',doc_date(text)),
        'title':title_of(text,p),'subcategory':sub,'document_type':p.suffix[1:]}
   for key in ('author','objects'):
    if key in manual: row[key]=manual[key]
   docs.append((p,text,row,cat,sub,manual))
 return docs

def rel_link(src:Path,dst:Path)->str:
 return Path(__import__('os').path.relpath(dst,src.parent)).as_posix()
GENERATED_MAP_PATHS:list[str]=[]
def write_map(path:Path,content:str)->None:
 path.parent.mkdir(parents=True,exist_ok=True)
 path.write_text(content,encoding='utf-8')
 GENERATED_MAP_PATHS.append(path.relative_to(MAP).as_posix())
 (MAP/'.catalog-generated.json').write_text(json.dumps(sorted(GENERATED_MAP_PATHS),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def prepare_map()->None:
 marker=MAP/'.catalog-generated.json'
 if not MAP.exists():
  MAP.mkdir(parents=True,exist_ok=True); return
 if not marker.exists():
  if any(MAP.iterdir()):
   raise SystemExit(f'refusing to overwrite an untracked map directory: {MAP}; use a clean catalog output directory')
  return
 try: owned=json.loads(marker.read_text(encoding='utf-8'))
 except Exception as exc: raise SystemExit(f'invalid generated-map manifest {marker}: {exc}')
 for rel in owned:
  candidate=(MAP/rel).resolve()
  if MAP.resolve() not in candidate.parents:
   raise SystemExit(f'manifest path escapes map directory: {rel}')
  if candidate.is_file(): candidate.unlink()
 for directory in sorted((p for p in MAP.rglob('*') if p.is_dir()),key=lambda x:len(x.parts),reverse=True):
  try: directory.rmdir()
  except OSError: pass
 marker.unlink()
def _valid_iso(value:str)->bool:
 try: date.fromisoformat(value); return True
 except ValueError: return False

def main():
 global PLAYGROUND, CATALOG, MAP, GENERATED_MAP_PATHS
 parser=argparse.ArgumentParser(description='Build playground knowledge map and metadata catalog')
 parser.add_argument('--playground', default=str(PLAYGROUND), help='path to the playground directory')
 args=parser.parse_args()
 PLAYGROUND=Path(args.playground).expanduser().resolve()
 if not PLAYGROUND.is_dir(): raise SystemExit(f'playground not found: {PLAYGROUND}')
 CATALOG=PLAYGROUND/'catalog'; MAP=CATALOG/'map'
 CATALOG.mkdir(parents=True,exist_ok=True)
 GENERATED_MAP_PATHS=[]
 prepare_map()
 docs=get_docs(); CATALOG.mkdir(parents=True,exist_ok=True)
 (CATALOG/'metadata.json').write_text(json.dumps([d[2] for d in docs],ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 MAP.mkdir(parents=True,exist_ok=True)
 groups=defaultdict(list)
 for p,text,row,cat,sub,manual in docs: groups[(cat,sub)].append((p,text,row,manual))
 category_paths={k:MAP/v[1] for k,v in CATEGORIES.items()}
 # Source leaves make every source reachable at exactly the fourth map level.
 leaf_paths={}
 for (cat,sub),sources in groups.items():
  cslug=Path(CATEGORIES[cat][1]).stem
  sslug=slug(sub)
  for p,text,row,manual in sources:
   key=row['path']; leaf=MAP/cslug/sslug/(key.replace('/','--').removesuffix('.md')+'.md')
   leaf_paths[key]=leaf
 # Subcategory and source leaf pages.
 sub_paths={}
 for cat,sub in groups:
  cslug=Path(CATEGORIES[cat][1]).stem; sub_paths[(cat,sub)]=MAP/cslug/(slug(sub)+'.md')
 release=sub_paths.get(('reporting','ФС-2: выпуск, сроки и единица учёта'))
 talniki_pages={}
 if TALNIKI_ORIGINALS <= leaf_paths.keys() and TALNIKI_NAVIGATION.keys() <= sub_paths.keys():
  for section,(filename,title,content) in TALNIKI_NAVIGATION.items():
   page=sub_paths[section].with_suffix('')/filename
   write_map(page,content)
   talniki_pages[section]=(title,page)
 for (cat,sub),sources in groups.items():
  subfile=sub_paths[(cat,sub)]; subfile.parent.mkdir(parents=True,exist_ok=True)
  title=f'{sub}'
  lines=[f'# {title}','',f'## Как искать в этой подкатегории','',SUBCATEGORY_DESCRIPTIONS.get(sub,'Сначала определите тип документа и дату, затем проследите запись до первоисточника. Сохраняйте входящий номер, объект и предыдущие версии.'),'']
  guided_sources=[(label,leaf_paths[key]) for label,key in NAVIGATION_SOURCES.get((cat,sub),[]) if key in leaf_paths]
  if guided_sources:
   lines += ['## Источники для сверки','']
   for label,leaf in guided_sources:
    lines.append(f'- [{label}]({rel_link(subfile,leaf)})')
   lines.append('')
  lines += ['## Часто используемые источники','']
  if (cat,sub) in talniki_pages:
   guide_title,guide=talniki_pages[(cat,sub)]
   lines.append(f'- [{guide_title}]({rel_link(subfile,guide)})')
  if cat=='orders' and sub=='Поручение П-17 и исполнение': lines.append(f'- [Сверка первичных документов П-17]({rel_link(subfile,MAP/Path(CATEGORIES[cat][1]).stem/slug(sub)/"П-17-сверка-первичных-документов.md")}) — связка записей из нескольких категорий.')
  for p,text,row,manual in sources:
   leaf=leaf_paths[row['path']]
   lines.append(f'- [{row["title"]}]({rel_link(subfile,leaf)}) — {row["path"]}')
  lines += ['', '## Связи с другими категориями','']
  if sub=='Объекты и адресная идентификация' and release:
   lines.append(f'- [Записи по площадке и время закрытия выпуска]({rel_link(subfile,release)}) — переход после сверки постоянного кода здания и района.')
  for other in CROSS[cat]:
   lines.append(f'- [{CATEGORIES[other][0]}]({rel_link(subfile,category_paths[other])})')
  write_map(subfile,'\n'.join(lines)+'\n')
 # Leaf sources with explicit primary-source link; key anchors are checked below.
 for p,text,row,cat,sub,manual in docs:
  leaf=leaf_paths[row['path']]; leaf.parent.mkdir(parents=True,exist_ok=True)
  source=PLAYGROUND/row['path']; anchor_list=manual.get('anchors',[])
  if anchor_list:
   target=rel_link(leaf,source)+'#'+anchor_list[0]
   source_label=f'{row["title"]} — раздел {anchor_list[0].replace("-"," ")}'
  else:
   target=rel_link(leaf,source); source_label=row['title']
  category_target=category_paths[cat]
  other=CROSS[cat][0]
  content=f'''# {row['title']}

## Место в карте

Категория: [{CATEGORIES[cat][0]}]({rel_link(leaf,category_target)}). Подкатегория: [{sub}]({rel_link(leaf,sub_paths[(cat,sub)])}).

## Зачем открывать этот документ

{first_useful(text)}

## Поисковые ориентиры

Путь в корпусе: `{row['path']}`. Дата документа: `{row['date'] or 'не установлена по заголовку'}`. Метки: {', '.join(row['tags']) or 'тип документа и заголовок'}.

## Первоисточник

[{source_label}]({target})

## Сверка по соседним вопросам

При необходимости сопоставьте с категорией [{CATEGORIES[other][0]}]({rel_link(leaf,category_paths[other])}). Не переносите сведения между объектами или периодами без проверки первичного документа.
'''
  write_map(leaf,content)
 # The P-17 crosswalk is a local navigation register that joins primary records across categories.
 p17_dir=MAP/Path(CATEGORIES['orders'][1]).stem/slug('Поручение П-17 и исполнение')
 p17_crosswalk=p17_dir/'П-17-сверка-первичных-документов.md'
 p17_records=[
  ('2026-11-03','Поручение П-17','files/Поручение-П-17.md','контрольная-карточка-исполнения'),
  ('2026-11-12','Письмо школы № 41 о просьбе изменить срок','files/Письмо-школы-41.md','пояснение-директора'),
  ('2026-11-14','Протокол районной комиссии № 8: срок и назначение повторного испытания','files/Протокол-8.md','отметка-секретаря'),
  ('2026-11-18','Протокол повторного испытания № 31','files/П-17-Протокол-испытания-18.md','пункт-2'),
  ('2026-11-18','Срез рабочего реестра, строка 7','files/Реестр-18.md',''),
  ('2026-11-19','Письмо подрядчика № 58','files/Письмо-подрядчика-58.md','приложения-к-письму'),
  ('2026-11-19','Журнал входящих, запись 184','files/П-17-Журнал-входящих-22.md','строка-184'),
  ('2026-11-19','Служебная записка координатора','files/П-17-Служебная-записка-19.md','абзац-2'),
  ('2026-11-20','Проект акта № 12','files/П-17-Черновик-акта-12.md','пункт-1'),
  ('2026-11-21','Подписанный акт № 12','files/Акт-12.md','состав-приложений'),
  ('2026-11-21','Регистрационная запись комплекта К-51/6','files/П-17-Лист-регистрации-51.md','запись-6'),
  ('2026-11-21','Реестр исправлений, запись 11','files/П-17-Реестр-исправлений-23.md','строка-11'),
  ('2026-11-19','Выгрузка карточки Ю-4 для проверки соответствия объекта','files/П-17-Карточка-дубль-Ю4.md','строка-2'),
 ]
 p17_lines=['# П-17 — сверка первичных документов','','## Как пользоваться','',
 'Эта навигационная запись связывает документы по сроку и замене узла котельной школы № 4 Северного района. Для проверки конкретного факта откройте первичный источник и соответствующий пункт/строку; рабочую выгрузку не используйте вместо решения комиссии или зарегистрированного комплекта. При сопоставлении удерживайте номер поручения, адрес/район, дату документа и статус подписи.',
 '', '## Хронология документов','']
 for docdate,label,key,anchor in p17_records:
  source=PLAYGROUND/key
  link=rel_link(p17_crosswalk,source)+(('#'+anchor) if anchor else '')
  p17_lines.append(f'- **{docdate}** — [{label}]({link}) (`{key}`).')
 p17_lines += ['', '## Переход к связанным правилам','',
 f'- [Испытания и комиссия]({rel_link(p17_crosswalk,category_paths["acceptance"])}) — протокол повторного испытания и акт.',
 f'- [Учёт и районная сводка]({rel_link(p17_crosswalk,category_paths["reporting"])}) — регистрация полного комплекта и отражение в сводке.',
 f'- [Архив и версии данных]({rel_link(p17_crosswalk,category_paths["records"])}) — сохранение исправлений и истории выгрузки.']
 p17_crosswalk.parent.mkdir(parents=True,exist_ok=True)
 write_map(p17_crosswalk,'\n'.join(p17_lines)+'\n')
 # Category pages: practical routes, commonly used sources, and explicit cross-category paths.
 for cat,(label,filename) in CATEGORIES.items():
  file=category_paths[cat]; file.parent.mkdir(parents=True,exist_ok=True)
  subs=sorted(s for c,s in groups if c==cat)
  source_rows=[d for d in docs if d[3]==cat]
  common=[]
  for p,t,row,*_rest in source_rows:
   if row['path'] in MANUAL or any(x in row['path'].lower() for x in ('сводка.md','пятничный-лист','поручение-п-17','104','протокол-8','маршрутов-сообщений','матрица-дежурств')):
    common.append((p,row))
  lines=[f'# {label}','',f'## Назначение','',CAT_EXPLANATIONS[cat],'','## Подкатегории','']
  for sub in subs: lines.append(f'- [{sub}]({rel_link(file,sub_paths[(cat,sub)])}) — {SUBCATEGORY_DESCRIPTIONS.get(sub,"поиск документов и восстановление последовательности событий")}')
  lines += ['', '## Часто используемые первоисточники','']
  seen=set()
  for p,row in common[:20]:
   if row['path'] in seen: continue
   seen.add(row['path']); lines.append(f'- [{row["title"]}]({rel_link(file,leaf_paths[row["path"]])}) → [оригинал](../../'+row['path']+')')
  if not common: lines.append('- Откройте индекс подкатегорий выше: каждый документ ведёт к своему первоисточнику.')
  lines += ['', '## Перекрёстная навигация','']
  for other in CROSS[cat]: lines.append(f'- [{CATEGORIES[other][0]}]({rel_link(file,category_paths[other])})')
  write_map(file,'\n'.join(lines)+'\n')
 # Root is the first of exactly four conceptual levels: root -> category -> subcategory -> source leaf.
 p17_crosswalk=MAP/Path(CATEGORIES['orders'][1]).stem/slug('Поручение П-17 и исполнение')/'П-17-сверка-первичных-документов.md'
 root_file=MAP/'ROOT.md'
 root_lines=['# ROOT — карта знаний playground','', '## Как искать','',
 'Карта имеет ровно четыре уровня: ROOT → категория → подкатегория → локальная инструкция или реестр. На четвёртом уровне каждая карточка указывает первичный Markdown в `files/` или `wiki/`. Начните с номера поручения, адреса/кода объекта, номера регистрации или даты события; затем проверьте документ-основание и связанные шаги процесса.',
 '', '## Быстрые входы','',
 f'- **П-17, школа № 4, котельная:** [сверка первичных документов]({rel_link(root_file,p17_crosswalk)}) → последовательность поручения, изменения срока, испытания, акта и регистрации полного комплекта.',
 f'- **Дошла ли сводка до адресатов:** [рассылка № 104 и подтверждения]({rel_link(root_file,sub_paths[("dispatch","Рассылка № 104 и подтверждения")])}) → список получателей, редакции отправлений и отметки о получении.',
 f'- **ФС-2:** [выпуск и сроки]({rel_link(root_file,sub_paths[("reporting","ФС-2: выпуск, сроки и единица учёта")])}) и [выписки и исправления]({rel_link(root_file,sub_paths[("reporting","ФС-2: выписки и исправления")])}) → код площадки, номер записи, время регистрации полного комплекта, календарь и паспорт выгрузки.',
 f'- **Диспетчерская:** [маршрут и дежурства]({rel_link(root_file,sub_paths[("dispatch","Маршрут диспетчера и дежурства")])}) → адресат, окно смены, маршрутный журнал, квитанция и передача открытых заявок.',
 ]
 identification=sub_paths.get(('objects','Объекты и адресная идентификация'))
 if identification and 'wiki/Учёт/Наименования.md' in leaf_paths:
  root_lines.append(f'- **Прежнее название здания:** [идентификация объекта]({rel_link(root_file,identification)}) → постоянный код, корпус и переход к учёту площадки.')
 if talniki_pages:
  root_lines.append(f'- [Старые клубы и допуск в залы]({rel_link(root_file,category_paths["objects"])}) — сверка здания по ориентирам и документы о допуске.')
 root_lines += ['', '## Категории','']
 for cat,(label,filename) in CATEGORIES.items(): root_lines.append(f'- [{label}]({filename}) — {CAT_EXPLANATIONS[cat]}')
 root_lines += ['', '## Часто используемые первоисточники','',
 '- [Поручение П-17](../../files/Поручение-П-17.md) · [протокол районной комиссии № 8](../../files/Протокол-8.md) · [акт № 12](../../files/Акт-12.md)',
 '- [Лист рассылки № 104](../../files/Лист-рассылки_104.md) · [распоряжение штаба № 6](../../files/Распоряжение-штаба-6.md) · [сменный журнал, лист 9](../../files/Журнал-радиосвязи_лист9.md)',
 '- [Пятничный лист ФС-2](../../wiki/Учёт/Пятничный-лист.md) · [паспорт формы](../../wiki/Учёт/Паспорт-выгрузки.md) · [календарь выпуска](../../wiki/Учёт/Календарь-выпуска.md)',
 '', '## Межкатегорийные переходы','',
 'Решение о сроке связывайте с исполнением в категории испытаний; подтверждение рассылки — с журналом отправки и отчётной сводкой; адрес объекта — с районной компетенцией; исправление выгрузки — с архивом версии и первичным журналом. Каждая категория содержит явные ссылки в соседние ветви.']
 write_map(MAP/'ROOT.md','\n'.join(root_lines)+'\n')
 # Audit generated links and anchors; map source links are required to resolve.
 md_pages=[MAP/p for p in GENERATED_MAP_PATHS if p.endswith('.md')]; broken=[]; anchor_errors=[]; anchor_links=0
 heading_cache={}
 for f in md_pages:
  text=f.read_text(encoding='utf-8')
  for target in re.findall(r'\]\(([^)]+)\)',text):
   if re.match(r'(?i)(https?:|mailto:)',target): continue
   path,_,frag=target.partition('#')
   if not path: continue
   dest=(f.parent/path).resolve()
   if not dest.exists():
    broken.append((f.relative_to(PLAYGROUND).as_posix(),target)); continue
   if frag:
    anchor_links+=1
    if dest.is_file() and dest.suffix=='.md':
     if dest not in heading_cache:
      hs=[]
      for h in re.findall(r'^#{1,6}\s+(.+?)\s*#*\s*$',dest.read_text(encoding='utf-8'),re.M): hs.append(anchor_slug(h))
      heading_cache[dest]=set(hs)
     if frag not in heading_cache[dest]: anchor_errors.append((f.relative_to(PLAYGROUND).as_posix(),target))
 errors=[]
 required={'path','category','tags','date'}
 for _,_,row,_,_,_ in docs:
  if not required<=row.keys() or not isinstance(row['tags'],list) or any(not isinstance(x,str) for x in row['tags']) or (row['date'] and (not re.fullmatch(r'\d{4}-\d{2}-\d{2}',row['date']) or not _valid_iso(row['date']))): errors.append(row['path'])
 print(f'documents={len(docs)} metadata={CATALOG/"metadata.json"}')
 print(f'map_pages={len(md_pages)} categories={len(CATEGORIES)} subcategories={len(groups)} source_leaves={len(leaf_paths)}')
 print(f'coverage={len(leaf_paths)}/{len(docs)} source_coverage={len(leaf_paths)/max(1,len(docs)):.1%}')
 print(f'broken_links={len(broken)} anchor_links={anchor_links} broken_anchors={len(anchor_errors)} schema_errors={len(errors)}')
 if broken[:10]: print('BROKEN',broken[:10])
 if anchor_errors[:10]: print('BAD_ANCHORS',anchor_errors[:10])
 if errors[:10]: print('SCHEMA',errors[:10])
 if broken or anchor_errors or errors: raise SystemExit(1)
 (MAP/'.catalog-generated.json').write_text(json.dumps(sorted(GENERATED_MAP_PATHS),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__': main()
