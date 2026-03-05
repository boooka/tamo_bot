# Архитектура и компоненты tamo_bot

## Обзор

Бот получает данные с портала tamo.lt через TamoAPI, хранит их в SQLite, переводит динамический контент (литовский → язык пользователя) с кэшем в БД и отправляет уведомления в Telegram.

---

## 1. Логирование удалённых вызовов

Все вызовы во внешние системы обёрнуты декоратором `@log_remote_call(scope)` из `utils/logging_decorators.py`.

- **scope** — метка в логах: `telegram`, `tamo`, `deepl`, `remote`.
- Логируется: имя вызова, длительность, аргументы (без паролей и токенов), успех/ошибка.

**Где используется:**

| Область | Файл | Методы/функции |
|--------|------|----------------|
| Telegram | `handlers/schedule.py` | `send_message` |
| Telegram | `scheduler/checker.py` | `send_message` |
| Tamo API | `tamo/session.py` | `login`, `get_todays_schedule`, `get_homework`, `get_grades`, `get_exams`, `get_lessons`, `get_messages` |
| DeepL | `i18n/translator.py` | `translate`, `translate_batch_sync` |

---

## 2. Переводчик и таблица dictionary

### Логика перевода

1. **Приоритет БД** — для каждой строки сначала ищется перевод в таблице `dictionary` по паре `(source_entity, source_lang, target_lang)`.
2. **Перевод по значениям** — ключ кэша и поиска в БД — именно значение текста (например, название предмета «Matematika»), а не ключ интерфейса.
3. **Сохранение в БД** — каждый новый перевод (из DeepL) сохраняется в `dictionary` для последующих запросов.
4. **Один запрос к API** — для списков данных (расписание, домашка) собираются все уникальные значения полей, один батч-запрос к DeepL, результаты сохраняются в БД и подставляются в записи.

### Функции и методы

- `get_dictionary(text, source_lang, target_lang)` — поиск перевода в БД, возвращает `str | None`.
- `get_dictionary_batch(texts, ...)` — пакетный поиск по списку строк, возвращает `dict[str, str]`.
- `add_dictionary(chat_id, source_entity, target_entity, source_lang, target_lang)` — запись пары в БД.
- `DeepLTranslator.translate(text, target_lang_code)` — async: БД → при отсутствии DeepL → сохранение в БД.
- `DeepLTranslator.tr_list(data, keys, lang, chat_id?)` — перевод полей `keys` в списке словарей; батч DeepL и сохранение каждого перевода в БД.

### Модель Dictionary (db/models.py)

- `source_lang`, `target_lang` — коды (ru, uk, lt, en и т.д.).
- `source_entity` — исходный текст.
- `target_entity` — переведённый текст.
- `chat_id` — опционально, для персонального кэша.

---

## 3. Сериализаторы и преобразование данных

В `handlers/serializer.py`:

- **Модели Pydantic** — `Topic`, `Teacher`, `Subject`, `Lesson`, `Homework` для типизации и сериализации ответов.
- **homework_from_tamo_raw(items)** — преобразует сырой ответ Tamo API (список dict с ключами `dalykas`, `namu darbas`, `atlikimo data` и т.д.) в список нормализованных записей вида `{subject, text, due_date, tamo_hash}`.
- В `tamo/session.py` методы `get_*` возвращают уже нормализованные dict’ы; для домашки используется `homework_from_tamo_raw()`.

Структура ответов Tamo API не меняется — адаптация только в маппинге полей в наши модели и в нормализованный формат для БД и хендлеров.

---

## 4. Клавиатуры и циклические импорты

Чтобы избежать цикла `handlers/schedule` ↔ `scheduler/checker`, общая клавиатура вынесена в `handlers/keyboards.py`:

- `homework_keyboard(tasks)` — инлайн-кнопки для списка заданий (toggle по id).

Оба модуля импортируют `homework_keyboard` из `handlers/keyboards`.

---

## 5. Точки входа и поток данных

- **main.py** — инициализация БД, переводчика, диспетчера aiogram, планировщика; запуск long polling и фоновой задачи.
- **handlers/auth.py** — /start, /sub, /unsub, смена языка.
- **handlers/schedule.py** — команды и кнопки: расписание, домашка, дневник, экзамены, уроки, сообщения; вызовы `get_translator().tr_list()` и `_tr()` для перевода.
- **scheduler/checker.py** — периодическая проверка пользователей, обновление данных в БД, уведомления о новых сообщениях, обновление сообщения с расписанием; перевод через `get_translator().translate()` и `tr_list()`.

---

## 6. Зависимости между модулями

```
main.py
  → db.models (init_db)
  → i18n (init_translator, get_translator)
  → handlers.auth, handlers.schedule, handlers.master
  → scheduler.checker (check_all_users)

handlers/schedule.py
  → db.queries, i18n, tamo.session, handlers.keyboards, utils.logging_decorators
  → scheduler.checker (check_all_users для планировщика)

scheduler/checker.py
  → db.queries, handlers.keyboards, i18n, tamo.session, utils.logging_decorators

i18n/translator.py
  → config, db.models (Dictionary), i18n.strings (DEEPL_LANG_MAP), utils.logging_decorators
```
