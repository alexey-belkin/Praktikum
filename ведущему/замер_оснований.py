"""Воспроизводимый замер поисковой выдачи и ссылок карты для ведущего."""

import argparse
import json
from pathlib import Path
import re
import sqlite3
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "playground"))
import find


REGISTRATIONS = {
    "Д-02": ("Журнал_выписка_13906", 21),
    "Д-03": ("Журнал_выписка_92951", 23),
    "Д-04": ("Отметка-канцелярии_14758", 24),
    "Д-05": ("Отметка-канцелярии_11034", 22),
    "Д-06": ("Регкарта_95856", 25),
    "Д-07": ("Журнал_выписка_22207", 21),
    "Д-08": ("Журнал_выписка_56836", 26),
    "Д-09": ("Отметка-канцелярии_89613", 27),
    "Д-10": ("Регкарта_17462", 28),
    "Д-11": ("Отметка-канцелярии_29804", 29),
    "Д-12": ("Отметка-канцелярии_90588", 30),
}
REGISTRATION_51 = "files/П-17-Лист-регистрации-51.md"
EVIDENCE = {
    1: {REGISTRATION_51: ("К-51/6", "09:32", "протокол повторного испытания № 31", "акт приёмки № 12")},
    2: {"files/Журнал-телефонограмм_лист27.md": ("17:20: входящего сообщения от исполнителя нет", "17:25, исходящая", "17:36, входящая")},
    3: {
        f"files/{name}.md": (f"| {case}-К/1 |", f"| {day} ноября | Закрыть строку |", "Подшиты [акт]", "[протокол проверки]")
        for case, (name, day) in REGISTRATIONS.items()
    },
    4: {
        "wiki/Учёт/Наименования.md": ("| СВ-041 |", "Клуб имени Берга", "основной корпус"),
        "wiki/Учёт/Выписка-ноябрь.md": ("| 68 | 13:15 | 14:52 |", "запись 69: полный комплект зарегистрирован в 15:08"),
        "wiki/Учёт/Календарь-выпуска.md": ("| 20 ноября 2026 | 15:00 |",),
        "wiki/Учёт/Пятничный-лист.md": ("время регистрации последней нужной части комплекта",),
    },
    5: {
        "files/Лист-рассылки_104.md": ("Озёрный РК", "Низина РК", "Сосновая ПВР", "12:00"),
        "files/Книга-исходящих_утро.md": ("редакция 2", "748", "749", "750", "редакция 3"),
        "files/Распоряжение-штаба-6.md": ("входящим номером", "время, номер отправления и позывной", "с 1 по 5 декабря"),
        "files/Входящие-отметки_37.md": ("| 749 | НЗ/306 | 11:53 |", "| 748 | ОЗ/449 | 12:07 |"),
        "files/Журнал-радиосвязи_лист9.md": ("11:57", "Сосна-2", "по отправлению № 750"),
    },
    6: {
        "files/Книга-ключей_61.md": ("у старой водонапорной башни | Восточный район | ВР-482",),
        "files/Журнал-передачи-дел_74.md": ("| ВР-482 | ВД-214 | Б-770 |",),
        "files/Регистрационная-опись_Б770-Б771.md": ("Б-770 | ВД-214 | Решение № 27", "Б-770 | ВД-214 | Приложение 1"),
        "files/Решение_94718.md": ("Комплект ВД-214, здание ВР-482", "в пределах перечня приложения 1"),
        "files/Приложение_50691.md": ("Фойе, поз. 01 | Открыть", "Вход только для технических работников", "после контрольного замера"),
        "files/Книга-допуска_12.md": ("на 18:00 2 декабря", "| ВР-482 | 04 |", "Запись об изменении допуска не вносилась"),
    },
}
CONTROLS = {
    2: "Обращение 11-206: телефонограммы 19 ноября, исходящий и входящий звонки",
    3: "Журнал регистрации комплектов с 21 по 30 ноября 2026 года",
    4: "СВ-041 записи 68 и 69: регистрация полного комплекта, календарь и правило выпуска ФС-2 20 ноября",
    5: "Рассылка № 104: лист адресатов, книга исходящих, входящие отметки и журнал радиосвязи, порядок подтверждения",
    6: "ВР-482 ВД-214 Б-770: решение комиссии № 27, приложение 1 и книга допуска на 18:00",
}
CATEGORY = "Учёт, сводки и выпуск"
TAG = "регистрация комплектов"
SINCE, UNTIL = "2026-11-21", "2026-11-30"
DISPATCH_LINKS = (
    "Список адресатов и момент сверки",
    "Исходящие отправления и редакции вложений",
    "Как подтвердить получение: порядок для разных типов адресатов",
    "Входящие регистрационные отметки канцелярий",
    "Подтверждения и служебные переговоры по радио",
)


def require_text(path, body, markers):
    for marker in markers:
        if marker not in body:
            raise ValueError(f"{path}: не найден фрагмент {marker!r}")


def measure(rows, questions):
    ranks_by_mode = {}
    for number, query in questions.items():
        lexical = find.lexical(rows, query, None)
        hybrid = find.hybrid(rows, query, lexical)
        sources = EVIDENCE[number]
        print(f"\n№ {number}. {query}")
        for label, ranking in (("A", lexical), ("B", hybrid)):
            paths = dict.fromkeys(rows[index]["path"] for index in ranking)
            positions = {path: position for position, path in enumerate(paths, 1)}
            ranks = [positions.get(path) for path in sources]
            ranks_by_mode[number, label] = ranks
            limits = (6, 20) if number == 3 else (6,)
            coverage = [f"первые {limit}: {sum(rank is not None and rank <= limit for rank in ranks)}/{len(sources)}" for limit in limits]
            print(f"  {label} — {', '.join(coverage)}")
            for path, rank in zip(sources, ranks):
                print(f"    {rank if rank is not None else '—':>3}  {path}")
            if number == 6:
                for path in ("files/Афиша-Тальники_2-декабря.md", "files/Приложение_80437.md"):
                    print(f"    {positions.get(path, '—'):>3}  {path} (другая площадка)")

    return ranks_by_mode


def check_exercises(ranks):
    def hits(number, mode, limit):
        return sum(rank is not None and rank <= limit for rank in ranks[number, mode])

    # The control facts and map evidence are checked against the originals below.
    if hits(1, "A", 6) != len(EVIDENCE[1]):
        raise ValueError("№ 1: полнотекстовый поиск больше не находит исходный реквизит.")
    call_log = "files/Журнал-телефонограмм_лист27.md"
    index = list(EVIDENCE[2]).index(call_log)
    a, b = (ranks[2, mode][index] for mode in ("A", "B"))
    if (a is not None and a <= 6) or b is None or b > 6:
        raise ValueError("№ 2: повторно проверьте, отличается ли доступность журнала в первой шестёрке.")
    if any(hits(3, mode, 20) == len(EVIDENCE[3]) for mode in ("A", "B")):
        raise ValueError("№ 3: контрольный период целиком находится в первой выдаче без фильтров.")
    if any(hits(6, mode, 6) == len(EVIDENCE[6]) for mode in ("A", "B")):
        raise ValueError("№ 6: все опорные документы попали в первую шестёрку.")


def measure_filters(db):
    metadata = find.records()
    categories = {record["category"] for record in metadata}
    tags = {tag for record in metadata for tag in record["tags"]}
    if CATEGORY not in categories or TAG not in tags:
        raise ValueError("В справочнике фасетов нет ожидаемой категории или тега.")
    query = argparse.Namespace(run="C", query="", category=CATEGORY, tag=[TAG], since=SINCE, until=UNTIL, limit=20)
    results = find.search(db, query, "C")["results"]
    if {row["path"] for row in results} != EVIDENCE[3].keys():
        raise ValueError("Фильтр Q3 вернул другой набор регистраций.")
    print(f'\nC, № 3 — search "" --category "{CATEGORY}" --tag "{TAG}" --since {SINCE} --until {UNTIL} --limit 20')
    print(f"  Найдено {len(results)}/{len(EVIDENCE[3])}. Проверенные даты документа и регистрации")
    for row in sorted(results, key=lambda row: (row["date"], row["path"])):
        path = row["path"]
        original = find.read_one(db, argparse.Namespace(run="C", path=path, line=1), "C")["text"]
        day = int(row["date"].split("-")[-1])
        require_text(path, original, (*EVIDENCE[3][path], f"| {day} ноября | Закрыть строку |"))
        print(f"  {row['date']}  {path}")
    query.category = None
    broad = find.search(db, query, "C")["results"]
    extra = {row["path"] for row in broad} - EVIDENCE[3].keys()
    print(f"  Без категории: {len(broad)} документов. Дополнительно: {', '.join(sorted(extra))}")


def measure_map(db):
    def open_path(path):
        return find.read_one(db, argparse.Namespace(run="D", path=path, line=1), "D")

    def follow(page, label):
        # Подпись ссылки берётся с открытой страницы, путь проверяет штатный open.
        markdown = re.findall(rf"\[{re.escape(label)}\]\([^)\n]+\)", page["text"])
        links = find.links_from(find.ROOT / page["path"], "\n".join(markdown))
        if len(links) != 1 or links[0] not in page["links"]:
            raise ValueError(f"В {page['path']} не удалось однозначно открыть ссылку {label!r}")
        result = open_path(links[0])
        print(f"    {label} → {result['path']}")
        return result

    def check_route(number, sources):
        evidence = EVIDENCE[number]
        if {source["path"] for source in sources} != evidence.keys():
            raise ValueError(f"Маршрут № {number} не открыл ожидаемый набор оригиналов.")
        for source in sources:
            path = source["path"]
            require_text(path, source["text"], evidence[path])

    find.grant(db, "D", [find.ROOT_MAP])
    root = open_path(find.ROOT_MAP)
    print(f"\nD, № 5 и № 6 — {root['path']}")
    print("  № 5. Подтверждение итоговой сводки")
    dispatch = follow(root, "рассылка № 104 и подтверждения")
    sources = []
    for label in DISPATCH_LINKS:
        card = follow(dispatch, label)
        originals = [path for path in card["links"] if path.startswith("files/")]
        if len(originals) != 1:
            raise ValueError(f"В {card['path']} ожидалась одна ссылка на оригинал.")
        source = open_path(originals[0])
        print(f"      → {source['path']}")
        sources.append(source)
    check_route(5, sources)

    print("  № 6. Допуск в большой зал старого клуба")
    objects = follow(root, "Старые клубы и допуск в залы")
    identification = follow(objects, "Объекты и адресная идентификация")
    clubs = follow(identification, "Указатель клубов в одноимённых Тальниках")
    keys = follow(clubs, "книге ключей № 61, лист 14")
    notice = follow(clubs, "сообщению районного дома культуры")
    transfers = follow(clubs, "передача комиссионных комплектов")
    journal = follow(transfers, "журнале передачи № 74, строки 316–318")
    scans = follow(transfers, "реестру сканов после передачи")
    inventory = follow(scans, "регистрационной описи, позиции 1–3")
    key_row = re.search(r"\| Старый клуб \| [^|]*у старой водонапорной башни \| [^|]+\| ([^|]+) \|", keys["text"])
    if key_row is None:
        raise ValueError("В книге ключей нет старого клуба у башни.")
    building = key_row[1]
    transfer_row = re.search(rf"\| \d+ \| {re.escape(building)} \| ([^|]+) \| ([^|]+) \|", journal["text"])
    if transfer_row is None:
        raise ValueError(f"В журнале передачи нет здания {building}.")
    case, cassette = transfer_row.groups()
    print(f"      {building} → комплект {case}, кассета {cassette}")
    labels = re.findall(rf"\| {re.escape(cassette)} \| {re.escape(case)} \| [^|]+\| \[([^\]]+)\]", inventory["text"])
    exhibits = [follow(inventory, label) for label in labels]
    evening = follow(scans, "карточке вечерней сверки допуска")
    access = follow(evening, "книгой допуска № 12, сверка на 18:00")
    require_text(notice["path"], notice["text"], ("карточка площадки ОР-482",))
    check_route(6, [keys, journal, inventory, *exhibits, access])


def main():
    find.ensure_vector_runtime()
    start = (find.ROOT / "СТАРТ.md").read_text(encoding="utf-8")
    questions = {int(number): query for number, query in re.findall(r"^\| (\d+) \| (.+) \|$", start, re.M)}
    if questions.keys() != EVIDENCE.keys():
        raise ValueError("Номера вопросов в СТАРТ.md изменились. Сверьте список оснований.")
    for sources in EVIDENCE.values():
        for path, markers in sources.items():
            require_text(path, (find.ROOT / path).read_text(encoding="utf-8"), markers)
    rows = json.loads((find.INDEX / "sections.json").read_text(encoding="utf-8"))
    print(f"Оригиналы в индексе: {len({row['path'] for row in rows})}. Фрагменты: {len(rows)}.")
    print("Исходные вопросы из СТАРТ.md. Ранги разных путей. Лимиты A и B одинаковы.")
    check_exercises(measure(rows, questions))
    print("\nОтдельный контроль. Уточнения задаёт ведущий, это не продолжение первого прогона.")
    measure(rows, CONTROLS)
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
            CREATE TABLE grants (run TEXT, path TEXT, PRIMARY KEY (run, path));
            CREATE TABLE actions (run TEXT, stamp TEXT, op TEXT, data TEXT);
        """)
        measure_filters(db)
        measure_map(db)
    db.close()


if __name__ == "__main__":
    main()
