#!/bin/bash
set -e

echo "=== Ожидаем готовности Postgres ==="
while ! nc -z superset-db 5432; do
  sleep 1
done
echo "Postgres готов"

echo "=== Устанавливаем дополнительные пакеты ==="
pip install --quiet clickhouse-connect==0.8.3

echo "=== Запускаем миграции Superset ==="
superset db upgrade

echo "=== Создаём администратора (если ещё нет) ==="
superset fab create-admin \
    --username "$SUPERSET_ADMIN_USERNAME" \
    --firstname Admin \
    --lastname User \
    --email admin@example.com \
    --password "$SUPERSET_ADMIN_PASSWORD" || true

echo "=== Инициализируем роли и права ==="
superset init

echo "=== Добавляем подключение к ClickHouse (если ещё нет) ==="
superset set-database-uri \
    --database-name "Taxi ClickHouse" \
    --uri "clickhousedb://default:taxi123@clickhouse:8123/taxi" || true

echo "=== Инициализация завершена ==="