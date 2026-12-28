CREATE DATABASE IF NOT EXISTS taxi;

CREATE TABLE IF NOT EXISTS taxi.drivers
(
    driver_id       UInt32,
    name            String,
    city            LowCardinality(String),
    rating          Float32,
    vehicle_type    LowCardinality(String),
    created_at      DateTime
)
ENGINE = MergeTree()
ORDER BY (city, driver_id);

CREATE TABLE IF NOT EXISTS taxi.trips
(
    trip_id             UInt64,
    driver_id           UInt32,
    pickup_zone         LowCardinality(String),
    dropoff_zone        LowCardinality(String),
    distance_km         Float32,
    price               Float32,
    passenger_rating    Float32,
    status              LowCardinality(String),
    event_time          DateTime
)
ENGINE = MergeTree()
PARTITION BY toYYYYMMDD(event_time)
ORDER BY (event_time, pickup_zone, driver_id);

CREATE TABLE IF NOT EXISTS taxi.trips_agg_min
(
    minute              DateTime,
    pickup_zone         LowCardinality(String),
    status              LowCardinality(String),
    trips_count         AggregateFunction(count),
    total_distance      AggregateFunction(sum, Float32),
    total_price         AggregateFunction(sum, Float32),
    avg_rating          AggregateFunction(avg, Float32)
)
ENGINE = AggregatingMergeTree()
PARTITION BY toYYYYMMDD(minute)
ORDER BY (minute, pickup_zone, status);

CREATE MATERIALIZED VIEW IF NOT EXISTS taxi.trips_mv
TO taxi.trips_agg_min
AS
SELECT
    toStartOfMinute(event_time) AS minute,
    pickup_zone,
    status,
    countState()                AS trips_count,
    sumState(distance_km)       AS total_distance,
    sumState(price)             AS total_price,
    avgState(passenger_rating)  AS avg_rating
FROM taxi.trips
GROUP BY minute, pickup_zone, status;