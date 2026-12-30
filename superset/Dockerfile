FROM apache/superset:3.1.0

USER root

# Устанавливаем netcat для проверки готовности Postgres
RUN apt-get update && apt-get install -y --no-install-recommends netcat-openbsd \
    && rm -rf /var/lib/apt/lists/*

# Копируем конфиг и скрипт
COPY config.py /app/pythonpath/config.py
COPY docker-init.sh /app/docker-init.sh

RUN chmod +x /app/docker-init.sh

USER superset

# Переменная, чтобы Superset подхватил наш конфиг
ENV SUPERSET_CONFIG_PATH=/app/pythonpath/config.py