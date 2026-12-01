# Практика №3 · Вариант 23 · Этап 1

Асинхронная генерация **EAN-13 в SVG** через HTTP API,
сохраняемую очередь SQLite и **отдельный процесс-исполнитель**.

Выполнен только этап 1 «Асинхронные вычисления».
Long Polling и асинхронный клиент этапа 2 не реализуются;
обязательные 100% branch coverage этапа 3 не заявляются.

Студент: Сысоев Даниил Денисович, ИКБО-71-24.
Преподаватель: Горчаков Артём Владимирович.

Репозиторий: https://github.com/iwannasome/python-practice-3-variant-23

## Основание и важные особенности варианта

Сборник задания №3 ИКБО-71-24, общие правила — с. 4–5,
вариант 23 — с. 72–74, рисунки 45–46.

- PUT **только записывает** Task: `completed=0`, `launched=0`.
  CLI и Response при сохранении не создаются.
- Отдельный процесс читает `Task.completed=0` и обрабатывает
  задачи **последовательно**.
- Перед запуском CLI сохраняет `launched` как Unix-время.
- Передаёт CLI JSON-файл, ждёт stdout и код завершения.
- Сохраняет Response и `completed=1` одной транзакцией.
- Ждёт N секунд **только при пустой очереди**.
  N задаётся через `server --interval N`.
- Этапы журналируются в stdout с PID, UID и временем.

В подписи рисунка 46 напечатано «вариант №22», но рисунок
расположен внутри варианта 23 и прямо указан в его требованиях.
Используется этот рисунок, не схема соседнего варианта.

[Таблица соответствия требованиям](docs/REQUIREMENTS.md).
[Подробный разбор и сценарий защиты](docs/EXPLANATION.md).
[Протокол фактических проверок](docs/VERIFICATION.md).

## Требования к среде и установка

- Linux/POSIX, Python 3.11 или новее, модуль `venv`, make.
- SQLite входит в стандартный Python; нужен локальный диск.
- Единственная вычислительная зависимость: `python-barcode==0.15.1`.
- Установка инструментов проверки перечислена в `requirements-dev.txt`.
- Проверка Windows не заявляется: `fcntl.flock` — POSIX-блокировка.

```bash
git clone https://github.com/iwannasome/python-practice-3-variant-23.git
cd python-practice-3-variant-23
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

Команды далее выполняются из корня проекта.
Не требуется глобальная установка зависимостей.
Если в окружении задан чужой `PYTHONPATH`, убери его на время
установки и проверок: например,
`env -u PYTHONPATH .venv/bin/python -m pip install -r requirements-dev.txt`.

## Быстрая проверка всего первого этапа

```bash
make lint
make test
make demo
make build
```

`make demo` запускает настоящий HTTP-сервер **без** исполнителя,
создаёт участника и две задачи через клиент, проверяет отсутствие
результатов, затем запускает отдельный worker.

В результате проверяются:

1. Сохранение обеих задач до начала вычисления.
2. Разные PID HTTP и исполнителя; отдельные PID CLI видны в журнале.
3. Последовательность: вторая задача начинается после фиксации первой.
4. Реальные SVG с полными номерами `5901234123457` и `4006381333931`.

Демонстрация сохраняет новый каталог `data/demo/run-.../`:
`queue.sqlite3`, `server.log`, `worker.log`, `queued.json`,
`results.json`, `example-1.svg`, `example-2.svg`, входные JSON.
Файлы находятся вне отслеживаемого Git-кода.

## Обычный запуск: приложение само создаёт процесс

```bash
./run.sh server --database data/practice3.sqlite3 --interval 1
```

Адрес по умолчанию: `http://127.0.0.1:8026`.
Поддерживаются `--host`, `--port`, `--database`, `--interval N`,
`--no-worker`. Все параметры доступны через `--help`.

`--interval` принимает только конечное положительное число.
Например, `0.2` — допустимо, `0`, `-1`, `nan`, `inf` — ошибки.

Для завершения нажми Ctrl+C. Сигнал не устанавливает
`multiprocessing.Event` из обработчика: он меняет локальный флаг,
чтобы не получить взаимную блокировку во время ожидания.
Текущая CLI имеет лимит 10 секунд; завершение родителя также
контролирует остановку дочернего исполнителя. Принятый HTTP-сокет
имеет тайм-аут 1 секунду, чтобы незавершённый запрос не мешал
остановке веб-процесса и worker.

## Раздельный запуск для защиты

Терминал 1 — только сохранение и чтение:

```bash
./run.sh server --database data/defense.sqlite3 --no-worker
```

После добавления двух задач покажи `completed=0`, `launched=0`
и пустые выборки Response. Затем в терминале 2:

```bash
./run.sh worker --database data/defense.sqlite3 --interval 1
```

Пути к БД в обоих терминалах должны совпадать.
Для повторной чистой демонстрации выбирай новое имя файла БД:
UID существующих записей намеренно не перезаписываются.

## CLI: вычисление из JSON-файла

```bash
mkdir -p data
./run.sh compute examples/case_1.json > data/barcode-1.svg
./run.sh compute examples/case_2.json > data/barcode-2.svg
```

Перед перенаправлением в `data/` создай каталог `mkdir -p data`.
Также можно выводить SVG прямо в терминал, убрав `> ...`.

| Пример | Содержимое входа | Полный номер на SVG |
| --- | --- | --- |
| 1 | `{"ean13":"590123412345"}` | `5901234123457` |
| 2 | `{"ean13":"4006381333931"}` | `4006381333931` |

CLI принимает JSON-объект с единственным полем `ean13`:
12 или 13 ASCII-цифр **в строке**. Для 12 цифр добавляется контрольная;
для 13 проверяется существующая. Ведущие нули сохраняются.
Неверная контрольная цифра, неизвестные поля, неправильные типы,
Unicode-цифры и невалидный JSON отклоняются.
Успех — SVG в stdout и код 0; ошибка — stderr и ненулевой код.

## Схема данных и состояния

| Сущность | Поля |
| --- | --- |
| Member | uid:int, datetime:int, ip:str, locale:str |
| Task | uid:int, datetime:int, input:str, member:int, tags:str, completed:int, launched:int |
| Response | uid:int, datetime:int, response:str, status:str, failure:str, task:int, duration:int |

`Task.member → Member.uid`, `Response.task → Task.uid`.
`datetime` и `launched` — Unix-секунды; `duration` — целые миллисекунды.
UID — положительные целые ключи.

| Состояние | completed | launched | Response |
| --- | --- | --- | --- |
| В очереди | 0 | 0 | Нет |
| Начата | 0 | Время запуска | Пока нет |
| Обработана | 1 | Время запуска | success или error |

`completed=1` — завершённость обработки, **не гарантия успеха**.
Ошибка CLI сохраняется в `status="error"`, `failure`; исполнитель
переходит к следующей задаче.

### Почему SQLite

Задание №3 не требует конкретной СУБД. Вместо TinyDB из практики №2
используется SQLite: независимые соединения процессов, WAL,
внешние ключи, конечное ожидание блокировки и транзакция
`Response + completed=1`. Во время работы CLI запись БД
не заблокирована долгой вычислительной транзакцией.

Порядок очереди: `datetime`, затем `uid`.
Один исполнитель на одну БД обеспечивается `fcntl.flock` на
`<database>.worker.lock`. Наличие оставшегося файла само по себе
не блокирует перезапуск: важна удерживаемая ОС-блокировка.
Не запускай ту же БД через другой hardlink и не используй сетевую ФС.

После аварии до фиксации результата незавершённая задача может
выполниться повторно: **at-least-once**, не exactly-once.
Вычисление SVG не имеет внешних необратимых побочных эффектов.

## HTTP API и синхронный клиент

В каждом запросе обязательны заголовки:

```text
Accept: text/json
Accept-Language: ru
```

Проверяются в этом порядке. Отсутствие/неверное значение — 406.
Успех — 200 с JSON. Входные поля передаются через путь/query,
а не через HTTP JSON-body. Выходной `Content-Type`:
`application/json; charset=utf-8` — отдельный заголовок,
не замена требуемому `Accept: text/json`.

| Метод | Путь | Параметры query |
| --- | --- | --- |
| PUT | `/api/save/member/:uid` | ip, locale; datetime по необходимости |
| POST | `/api/collect/member` | Точные фильтры по полям Member |
| GET | `/api/read/member` | uid |
| PUT | `/api/save/task/:uid` | member, input; tags, datetime по необходимости |
| POST | `/api/collect/task/:member` | Фильтры Task |
| GET | `/api/read/task` | uid |
| POST | `/api/collect/response/:task` | Фильтры Response |
| GET | `/api/read/response` | uid ответа, не UID задачи |
| POST | `/api/collect/report` | Нет |

Повтор UID — 409; неверные параметры — 400;
несуществующая запись/маршрут — 404; неправильный метод — 405;
ошибка доступности БД — 503.
Новая Task не может получить ненулевые completed/launched от клиента.
JSON внутри `input` разбирает CLI после получения задачи исполнителем.

Минимальный пример после старта сервера:

```bash
curl --noproxy '*' -sS -X PUT \
  'http://127.0.0.1:8026/api/save/member/1?ip=127.0.0.1&locale=ru' \
  -H 'Accept: text/json' -H 'Accept-Language: ru'

curl --noproxy '*' -sS -G -X PUT \
  'http://127.0.0.1:8026/api/save/task/1' \
  --data-urlencode 'member=1' --data-urlencode 'tags=first' \
  --data-urlencode 'input={"ean13":"590123412345"}' \
  -H 'Accept: text/json' -H 'Accept-Language: ru'

curl --noproxy '*' -sS -X POST \
  'http://127.0.0.1:8026/api/collect/response/1' \
  -H 'Accept: text/json' -H 'Accept-Language: ru'
```

До завершения последняя команда возвращает `[]`; после — список
ответов с SVG. Полный сценарий для двух примеров находится в разборе.

Синхронный `practice3.client.ApiClient` содержит все девять методов:
`save_member`, `collect_member`, `read_member`, `save_task`,
`collect_task`, `read_task`, `collect_response`, `read_response`,
`collect_report`. Ошибки HTTP оформляются в `ApiError(status, payload)`.
Он не содержит async/Long Polling метода из этапа 2.

Отчёт 4.1 сохраняет формулу варианта 23:
уникальные `[Member.ip, Response.duration, Task.tags]` при связанных
записях и строго `Response.datetime > now - 540`.
Ровно девять минут назад исключается; фильтр status не добавляется.

## Модули и функции

| Файл | Ответственность |
| --- | --- |
| `__main__.py` | CLI, проверка N, выбор compute/server/worker |
| `app.py` | spawn отдельного процесса, HTTP-цикл и завершение |
| `server.py` | Заголовки, HTTP-статусы, JSON-ответы |
| `routes.py` | Девять маршрутов и типизация query |
| `model.py` | Публичные операции; save_task только сохраняет |
| `schema.py` | Поля, типы, UID и начальные состояния |
| `storage.py` | SQLite; save/read/collect/pending/claim/finish |
| `worker.py` | Очередь, входной файл, subprocess, результаты |
| `lifecycle.py` | Безопасные сигналы и ожидание N |
| `barcode.py` | Валидация EAN-13, вызов python-barcode |
| `client.py` | Синхронный HTTP-клиент |
| `events.py` | Записи stdout с PID, временем и UID |

Обработчики, маршруты и синхронный клиент основаны на проекте
практики №2, адаптированы к сохраняемой очереди. Исполнитель,
SQLite-адаптер и управление процессами реализованы для практики №3.

## Строгое оформление и тестирование

```bash
make lint
make test
make coverage
make demo
make build
```

`lint`: pycodestyle, Ruff check, Ruff format --check,
flake8/pep8-naming, AST/tokenize/Radon-аудит.
Применяется ко всем Python-файлам в src/, tests/, scripts/.

- Строки кода ≤79, docstring ≤72 символов.
- Функции ≤40 строк, аргументы ≤7 без self/cls.
- Файлы ≤1000 строк, сложность ≤10.
- Нет обычных `#`-комментариев в Python.
- Нет числовых литералов в операндах сравнений.
- Исключения именования только для обязательных do_GET/do_POST/
  do_PUT/do_DELETE стандартного BaseHTTPRequestHandler.

Coverage измеряет исходники `practice3`, включая дочерние процессы
через `coverage` subprocess patch, затем объединяет результаты.
Отчёт HTML: `htmlcov/index.html`. Процент — диагностический;
100% этапа 3 не подменяется округлением или исключением модулей.

GitHub Actions запускает lint, тесты, демонстрацию и сборку
на Python 3.11 и 3.14. Статус конкретного запуска смотри в Actions;
само наличие YAML не означает успешный CI.

## Состав Git и границы использования

В Git — только исходники, тесты, примеры JSON, документация,
настройки проверок и скрипты. БД/логи/кеши/SVG/wheel/PDF/DOCX
не отслеживаются. README.md остаётся обязательной частью
репозитория; отдельный PDF содержит подробное объяснение.

Это учебный локальный HTTP-сервис, не публичный production-сервер:
нет аутентификации, TLS, квот и распределённой очереди.
Слушает localhost по умолчанию. Не открывай его в Интернет.
