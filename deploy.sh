#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# deploy.sh — управление ботом на домашнем сервере
# Использование:
#   ./deploy.sh setup   — первый запуск (создать .env, сгенерировать ключ)
#   ./deploy.sh start   — запустить / пересобрать
#   ./deploy.sh stop    — остановить
#   ./deploy.sh restart — перезапустить
#   ./deploy.sh update  — обновить код и пересобрать образ
#   ./deploy.sh logs    — показать логи (Ctrl+C для выхода)
#   ./deploy.sh status  — статус контейнера
#   ./deploy.sh backup  — сделать бэкап базы данных
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

COMPOSE="docker compose"
CONTAINER="tamo_bot"
BACKUP_DIR="./backups"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

info()    { echo -e "${GREEN}[INFO]${NC} $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC} $*"; }
error()   { echo -e "${RED}[ERROR]${NC} $*"; exit 1; }

cmd="${1:-help}"

case "$cmd" in

  setup)
    info "Первоначальная настройка..."
    if [ ! -f .env ]; then
      cp .env.example .env
      FERNET_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
      # replace placeholder in .env
      sed -i "s|your_fernet_key_here|${FERNET_KEY}|" .env
      info "Файл .env создан. FERNET_KEY сгенерирован автоматически."
      warn "Укажите BOT_TOKEN в файле .env и запустите: ./deploy.sh start"
    else
      warn ".env уже существует, пропускаю."
    fi
    ;;

  start)
    info "Сборка и запуск контейнера..."
    $COMPOSE up -d --build
    info "Бот запущен. Логи: ./deploy.sh logs"
    ;;

  stop)
    info "Остановка контейнера..."
    $COMPOSE down
    info "Контейнер остановлен."
    ;;

  restart)
    info "Перезапуск контейнера..."
    $COMPOSE restart $CONTAINER
    info "Контейнер перезапущен."
    ;;

  update)
    info "Обновление кода..."
    git pull
    info "Пересборка образа..."
    $COMPOSE up -d --build --force-recreate
    info "Бот обновлён и перезапущен."
    ;;

  logs)
    $COMPOSE logs -f --tail=100 $CONTAINER
    ;;

  status)
    $COMPOSE ps $CONTAINER
    echo ""
    info "Использование ресурсов:"
    docker stats $CONTAINER --no-stream 2>/dev/null || warn "Контейнер не запущен."
    ;;

  backup)
    info "Создание бэкапа базы данных..."
    mkdir -p $BACKUP_DIR
    TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
    BACKUP_FILE="${BACKUP_DIR}/tamo_bot_${TIMESTAMP}.db"
    docker cp "${CONTAINER}:/app/data/tamo_bot.db" "$BACKUP_FILE" 2>/dev/null \
      && info "Бэкап сохранён: $BACKUP_FILE" \
      || error "Не удалось создать бэкап. Контейнер запущен?"
    ;;

  help|*)
    echo ""
    echo "Использование: ./deploy.sh <команда>"
    echo ""
    echo "  setup    — первый запуск: создать .env и сгенерировать ключи"
    echo "  start    — запустить бота (собрать образ если нужно)"
    echo "  stop     — остановить бота"
    echo "  restart  — перезапустить без пересборки"
    echo "  update   — git pull + пересборка + перезапуск"
    echo "  logs     — показать логи в реальном времени"
    echo "  status   — статус контейнера и использование ресурсов"
    echo "  backup   — сохранить копию базы данных"
    echo ""
    ;;
esac
