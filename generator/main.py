import os
import time
import signal
import random
import logging
from datetime import datetime, timedelta
from typing import List, Dict

from dotenv import load_dotenv
import clickhouse_connect

load_dotenv()

CLICKHOUSE_HOST = os.getenv("CLICKHOUSE_HOST", "clickhouse")
CLICKHOUSE_PORT = int(os.getenv("CLICKHOUSE_PORT", "8123"))
CLICKHOUSE_USER = os.getenv("CLICKHOUSE_USER", "default")
CLICKHOUSE_PASSWORD = os.getenv("CLICKHOUSE_PASSWORD", "taxi123")
CLICKHOUSE_DB = os.getenv("CLICKHOUSE_DB", "taxi")

BATCH_INTERVAL = float(os.getenv("BATCH_INTERVAL", "1.5"))   
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "25"))              
SEED = int(os.getenv("SEED", "42"))
INTENSITY = float(os.getenv("INTENSITY", "1.0"))             

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger("generator")

running = True

def handle_signal(signum, frame):
    global running
    logger.info("Получен сигнал завершения. Останавливаем генератор...")
    running = False

signal.signal(signal.SIGINT, handle_signal)
signal.signal(signal.SIGTERM, handle_signal)

# -------------------- Данные для генерации --------------------
CITIES = ["Москва", "Санкт-Петербург", "Владивосток", "Новосибирск", "Екатеринбург"]
VEHICLE_TYPES = ["sedan", "comfort", "business", "minivan"]

ZONES = [
    "Центр", "Центр", "Центр", "Центр",           
    "Аэропорт", "Аэропорт", "Аэропорт",
    "Вокзал", "Вокзал",
    "ДВФУ", "ДВФУ",
    "Север", "Юг", "Восток", "Запад",
    "Парк", "Жилой район", "Южные ворота (ДВФУ)"
]
STATUSES = ["completed", "cancelled", "in_progress"]
STATUS_WEIGHTS = [0.82, 0.13, 0.05]

random.seed(SEED)

def get_client(max_retries: int = 15, base_delay: float = 2.0):
    """Подключается к ClickHouse с экспоненциальным backoff."""
    for attempt in range(1, max_retries + 1):
        try:
            client = clickhouse_connect.get_client(
                host=CLICKHOUSE_HOST,
                port=CLICKHOUSE_PORT,
                username=CLICKHOUSE_USER,
                password=CLICKHOUSE_PASSWORD,
                database=CLICKHOUSE_DB
            )
            # Проверяем, что база отвечает
            client.query("SELECT 1")
            logger.info("Успешно подключились к ClickHouse")
            return client
        except Exception as e:
            delay = base_delay * (2 ** (attempt - 1))
            logger.warning(f"Попытка {attempt}/{max_retries} не удалась: {e}. Ждём {delay:.1f} сек...")
            time.sleep(delay)
    raise RuntimeError("Не удалось подключиться к ClickHouse после всех попыток")

def generate_drivers(client, count: int = 50):
    """Создаёт справочник водителей (если таблица пустая)."""
    existing = client.query("SELECT count() FROM drivers").result_rows[0][0]
    if existing > 0:
        logger.info(f"В таблице drivers уже есть {existing} записей — пропускаем генерацию")
        return

    drivers = []
    for i in range(1, count + 1):
        drivers.append([
            i,                                          # driver_id
            f"Водитель_{i}",                            # name
            random.choice(CITIES),                      # city
            round(random.uniform(3.5, 5.0), 2),         # rating
            random.choice(VEHICLE_TYPES),               # vehicle_type
            datetime.now() - timedelta(days=random.randint(30, 800))  # created_at
        ])

    client.insert(
        "drivers",
        drivers,
        column_names=["driver_id", "name", "city", "rating", "vehicle_type", "created_at"]
    )
    logger.info(f"Создано {count} водителей")

def generate_batch(client, trip_id_start: int) -> int:
    """Генерирует BATCH_SIZE поездок и вставляет их в ClickHouse.
    Возвращает следующий свободный trip_id.
    """
    now = datetime.now()
    hour = now.hour

    # --- Суточная сезонность ---
    # Ночь (0-6) — мало, утро (7-10) — рост, день (11-18) — максимум, вечер (19-23) — спад
    if 0 <= hour < 6:
        season_factor = 0.25
    elif 6 <= hour < 10:
        season_factor = 0.7
    elif 10 <= hour < 18:
        season_factor = 1.3
    else:
        season_factor = 0.9

    # Небольшой тренд (чуть больше поездок с каждым днём)
    day_of_year = now.timetuple().tm_yday
    trend_factor = 1.0 + (day_of_year % 30) * 0.01

    effective_size = max(5, int(BATCH_SIZE * season_factor * trend_factor * INTENSITY))

    trips = []
    for i in range(effective_size):
        trip_id = trip_id_start + i
        driver_id = random.randint(1, 50)
        pickup = random.choice(ZONES)
        dropoff = random.choice([z for z in ZONES if z != pickup])

        distance = round(random.gauss(8.5, 4.5), 2)   
        distance = max(1.2, min(distance, 45.0))      

        base_price = 120 + distance * random.uniform(28, 42)
        price = round(base_price + random.uniform(-30, 50), 2)

        rating = round(random.gauss(4.4, 0.45), 1)
        rating = max(1.0, min(rating, 5.0))

        status = random.choices(STATUSES, weights=STATUS_WEIGHTS)[0]

        # ---------- Аномалии (примерно 2%) ----------
        anomaly_roll = random.random()
        if anomaly_roll < 0.012:
            # Очень длинная поездка (межгород)
            distance = round(random.uniform(55, 140), 2)
            price = round(distance * random.uniform(38, 65), 2)
            logger.debug(f"Аномалия [длинная]: trip_id={trip_id}, distance={distance} км")
        elif anomaly_roll < 0.022:
            # Аномально дорогая поездка
            price = round(price * random.uniform(3.8, 8.5), 2)
            logger.debug(f"Аномалия [цена]: trip_id={trip_id}, price={price}")

        # Небольшое смещение времени
        event_time = now - timedelta(seconds=random.randint(0, 50))

        trips.append([
            trip_id,
            driver_id,
            pickup,
            dropoff,
            distance,
            price,
            rating,
            status,
            event_time
        ])

    # Батчевая вставка
    client.insert(
        "trips",
        trips,
        column_names=[
            "trip_id", "driver_id", "pickup_zone", "dropoff_zone",
            "distance_km", "price", "passenger_rating", "status", "event_time"
        ]
    )

    logger.info(f"Вставлено {len(trips)} поездок (trip_id от {trip_id_start} до {trip_id_start + len(trips) - 1})")
    return trip_id_start + len(trips)

def main():
    logger.info("Генератор запускается...")
    logger.info(f"Параметры: BATCH_INTERVAL={BATCH_INTERVAL}s, BATCH_SIZE={BATCH_SIZE}, SEED={SEED}, INTENSITY={INTENSITY}")

    client = get_client()

    generate_drivers(client, count=50)

    try:
        max_id = client.query("SELECT max(trip_id) FROM trips").result_rows[0][0]
        next_trip_id = (max_id or 0) + 1
    except Exception:
        next_trip_id = 1

    logger.info(f"Начинаем генерацию с trip_id = {next_trip_id}")

    while running:
        try:
            next_trip_id = generate_batch(client, next_trip_id)
        except Exception as e:
            logger.error(f"Ошибка при вставке батча: {e}. Пробуем переподключиться...")
            try:
                client = get_client(max_retries=8)
            except Exception as reconnect_error:
                logger.error(f"Не удалось переподключиться: {reconnect_error}")
                time.sleep(5)
                continue

        for _ in range(int(BATCH_INTERVAL * 10)):
            if not running:
                break
            time.sleep(0.1)

    logger.info("Генератор корректно остановлен")

if __name__ == "__main__":
    main()