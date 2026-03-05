# Проверки перед деплоем и запуск

## Деплой на удалённый сервер (пример)

Параметры подключения (пример): **deploy_user@example.com@deploy.example.com** порт **2222**.

1. **Конфигурация** лежит в `deploy/remote.conf`:
   - `REMOTE_USER=deploy_user`
   - `REMOTE_HOST=deploy.example.com`
   - `REMOTE_PORT=2222`
   - `REMOTE_DIR=~/tamo_bot`
   - При необходимости скопируйте в `deploy/remote.conf.local` и измените (этот файл не уходит на сервер при `push`).

2. **Первый раз на сервере (пример):**
   ```bash
   ./deploy/deploy-remote.sh setup
   ```
   Затем на сервере задать `BOT_TOKEN` и `FERNET_KEY` в `~/tamo_bot/.env` (через `ssh -p 2222 deploy_user@deploy.example.com` и редактирование файла или `scp -P 2222 .env deploy_user@deploy.example.com:~/tamo_bot/`). После этого:
   ```bash
   ./deploy/deploy-remote.sh start
   ```

3. **Обновление кода и перезапуск:**
   ```bash
   ./deploy/deploy-remote.sh push
   ```
   (синхронизирует проект через rsync и выполняет `docker compose up -d --build` на сервере.)

4. **Остальные команды:** `start`, `stop`, `restart`, `logs`, `status`, `backup`, `ssh` — выполняются на удалённом сервере в каталоге проекта.

**Требования на сервере:** установленные `docker` и `docker compose`, доступ по SSH с ключом или паролем.

---

## Чек-лист перед деплоем

1. **Линтер**
   ```bash
   ruff check . --exclude TamoAPI
   ```
   Ожидается: `All checks passed!`

2. **Форматирование**
   ```bash
   ruff format . --exclude TamoAPI
   ```

3. **Тесты**
   ```bash
   python -m unittest discover -s tests -p "test_*.py" -v
   ```
   Все тесты должны пройти (serializer, translator strings, logging decorators).

4. **Переменные окружения**
   - `BOT_TOKEN` — токен Telegram-бота.
   - `FERNET_KEY` — ключ шифрования паролей (см. `.env.example`).
   - Опционально: `DEEPL_API_KEY` — для перевода динамического контента; при отсутствии перевод через DeepL отключён, используется только кэш в БД.
   - Опционально: `DB_PATH`, `CHECK_INTERVAL_MINUTES`, `MASTER_USER`, `SQLALCHEMY_URL`.

5. **База данных**
   - При первом запуске таблицы создаются через `init_db()` (в т.ч. `dictionary` для кэша переводов).
   - Путь к SQLite по умолчанию: `data/tamo_bot.db` (или из `DB_PATH`).

6. **TamoAPI**
   - Локальная копия `TamoAPI/` должна быть на месте (см. README: клонировать репозиторий и скопировать `TamoAPI` в корень проекта).

---

## Запуск после проверок

- **С Docker:** `./deploy.sh start` (или по инструкции в README).
- **Без Docker:**
  ```bash
  python -m venv .venv
  .venv\Scripts\activate   # Windows
  pip install -r requirements.txt
  python main.py
  ```

---

## Если что-то падает

- **ImportError (dotenv, cryptography и т.д.)** — установить зависимости: `pip install -r requirements.txt`.
- **Ошибки в TamoAPI** — не входят в scope нашего кода; при необходимости исключать папку из ruff: `--exclude TamoAPI`.
- **Тесты переводчика** — в `tests/test_translator.py` проверяются только константы кодов языков без загрузки `config` и DeepL.
