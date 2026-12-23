from fastapi import Depends, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.dependencies.redis import get_redis
from app.exceptions.rate_limit import (
    RateLimitExceededError,
    RateLimitServiceUnavailableError,
)
from app.services.rate_limit_service import check_rate_limit


def rate_limit(
    *,
    scope: str,
    limit: int,
    window_seconds: int,
):
    """
    Create a reusable asychronous rate-limit dependency.

    Each dependency uses the client's IP address and a distinct
    scope to maintain an independent rate-limit counter.
    """

    if not scope.strip():
        raise ValueError("Rate-limit scope cannot be empty.")

    async def enforce_rate_limit(
        request: Request,
        redis: Redis = Depends(get_redis),
    ) -> None:

        if request.client is None:
            raise RuntimeError("Unable to determine the client IP address.")

        identifier = request.client.host

        try:
            allowed, _, _, retry_after = await check_rate_limit(
                redis,
                identifier=identifier,
                scope=scope,
                limit=limit,
                window_seconds=window_seconds,
            )
        except RedisError as exc:
            raise RateLimitServiceUnavailableError() from exc

        if not allowed:
            raise RateLimitExceededError(
                retry_after=retry_after,
            )

    return enforce_rate_limit
