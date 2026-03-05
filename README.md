# tamo_bot

Telegram-бот для расписания уроков и домашних заданий с [tamo.lt](https://tamo.lt).

## Возможности

- Подписка/отписка с вводом логина и пароля
- Расписание уроков на сегодня и ближайшие дни
- Список домашних заданий в одном сообщении (обновляется автоматически)
- Оценки из дневника
- Сообщения (общие шлольные, личные учащегося) 
- Запланированные контрольные
- Выбор произвольной даты с дневником, домашними заданиями и расписанием
- Автоматическая проверка новых заданий каждые N минут, также есть возможность отписаться
- Выбор языка (Литовский, Русский, Украинский, Английский)


---

## Быстрый старт (Docker — рекомендуется)

### Требования
- Docker 24+
- Docker Compose v2+

### 1. Клонировать репозиторий
```bash
git clone <your-repo>
cd tamo_bot
```

### 2. Первоначальная настройка
```bash
chmod +x deploy.sh
./deploy.sh setup
```
Скрипт создаст `.env` и автоматически сгенерирует `FERNET_KEY`.

### 3. Указать токен бота
```bash
nano .env  # или любой редактор
# Вписать BOT_TOKEN=...
```

### 4. Запустить
```bash
./deploy.sh start
```

### Управление ботом
```bash
./deploy.sh logs      # логи в реальном времени
./deploy.sh status    # статус + использование RAM/CPU
./deploy.sh restart   # перезапустить без пересборки
./deploy.sh update    # git pull + пересборка
./deploy.sh backup    # бэкап базы данных → ./backups/
./deploy.sh stop      # остановить
```

---

## Запуск без Docker (разработка)

```bash
# 1. Создать виртуальное окружение
python3 -m venv .venv && source .venv/bin/activate

# 2. Установить зависимости
pip install -r requirements.txt

# 3. Установить TamoAPI
git clone https://github.com/justinas2314/Tamo-API.git
cp -r Tamo-API/TamoAPI ./TamoAPI

# 4. Настроить .env
cp .env.example .env
# Заполнить BOT_TOKEN и FERNET_KEY

# 5. Запустить
python main.py
```

---

## Структура проекта

```
tamo_bot/
├── main.py                 # точка входа
├── config.py               # настройки из .env
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── deploy.sh               # скрипт управления на сервере
├── .env.example
├── docs/
│   ├── ARCHITECTURE.md     # архитектура, переводчик, логирование, сериализаторы
│   └── DEPLOY.md           # проверки перед деплоем и запуск
├── db/
│   ├── models.py           # SQLite, модели (User, Task, Dictionary, …)
│   └── queries.py         # CRUD и работа с БД
├── handlers/
│   ├── auth.py            # /start, /sub, /unsub (FSM)
│   ├── keyboards.py       # общие клавиатуры (homework_keyboard)
│   ├── schedule.py        # расписание, домашка, дневник, экзамены, уроки, сообщения
│   └── serializer.py     # Pydantic-модели и homework_from_tamo_raw()
├── i18n/
│   ├── strings.py         # статические строки UI и коды языков
│   └── translator.py      # перевод: БД dictionary → DeepL, батч, сохранение в БД
├── tamo/
│   └── session.py         # обёртка над TamoAPI.asyn (логирование вызовов)
├── scheduler/
│   └── checker.py         # фоновый polling и уведомления
├── utils/
│   └── logging_decorators.py  # декоратор log_remote_call для Telegram/Tamo/DeepL
└── tests/
    ├── test_serializer.py
    ├── test_translator.py
    └── test_logging_decorators.py
```

---

## Перевод и кэш (dictionary)

- Перевод динамического контента (предметы, тексты заданий, сообщения): сначала поиск в таблице `dictionary`, при отсутствии — запрос к DeepL, результат сохраняется в БД.
- Для списков (расписание, домашка) значения полей собираются в один батч, один запрос к DeepL, затем каждый перевод пишется в `dictionary` и подставляется в ответ.

Подробнее: `docs/ARCHITECTURE.md`.

## Проверки и тесты

```bash
ruff check . --exclude TamoAPI
ruff format . --exclude TamoAPI
python -m unittest discover -s tests -p "test_*.py" -v
```

Чек-лист перед деплоем: `docs/DEPLOY.md`.

## Что нужно доделать

- [ ] Раскомментировать TODO-блоки в `tamo/session.py` после установки TamoAPI
- [ ] Проверить формат данных `tvarkarastis` под свою школу
- [ ] Настроить `CHECK_INTERVAL_MINUTES` в `.env`

---

## База данных

SQLite-файл хранится в Docker volume `tamo_data` → `/app/data/tamo_bot.db`.  
Данные **переживают** пересборку образа и перезапуск контейнера.

Бэкап: `./deploy.sh backup` → сохраняется в `./backups/tamo_bot_TIMESTAMP.db`
