from redis.asyncio import Redis

from app.core.config import settings


def create_redis_client() -> Redis:
    return Redis.from_url(
        settings.REDIS_URL,
        encoding="utf-8",
        decode_responses=True,
        max_connections=20,
        socket_connect_timeout=5,   # Timeout for establishing a connection to the Redis server
        socket_timeout=5,   # Timeout for waiting for a response from the Redis server
        health_check_interval=30,
    )