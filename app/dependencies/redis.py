from fastapi import Request
from redis.asyncio import Redis


def get_redis(request: Request) -> Redis:
    """
    Provide the application-scoped asynchronous Redis client"""

    return request.app.state.redis
