import hashlib

from redis.asyncio import Redis


SLIDING_WINDOW_SCRIPT = """
local base_key = KEYS[1]
local limit = tonumber(ARGV[1])
local window = tonumber(ARGV[2])

-- Use Redis server time to avoid application clock differences.
local redis_time = redis.call("TIME")
local now = tonumber(redis_time[1]) + tonumber(redis_time[2]) / 1000000

-- Identify the current and previous time buckets.
local current_bucket = math.floor(now / window)
local previous_bucket = current_bucket - 1

local elapsed = now % window

local current_key = base_key .. ":" .. current_bucket
local previous_key = base_key .. ":" .. previous_bucket

-- Retrieve both counters.
local current_count = tonumber(redis.call("GET", current_key) or "0")
local previous_count = tonumber(redis.call("GET", previous_key) or "0")

-- Calculate the weighted request count.
local weighted_previous =
    previous_count * (1 - elapsed / window)

local estimated_count = weighted_previous + current_count

local window_reset_after = math.ceil(window - elapsed)

-- Reject without incrementing the counter.
if estimated_count + 1 > limit then

    local threshold = limit - 1 - current_count
    local retry_after

    if threshold >= 0 then

        -- Previous bucket is responsible for exceeding the limit.
        retry_after = 
            window * (1 - threshold / previous_count) - elapsed

    else

        -- Current bucket alone is exceeding the limit.
        -- Wait for it to become the previous bucket,
        -- then wait for its weighted contribution to decrease.
        retry_after = 
            (window - elapsed)
            + window * (1 - (limit - 1) / current_count)

    end

    retry_after = math.max(1, math.ceil(retry_after))

    return {
        0,
        estimated_count,
        current_count,
        previous_count,
        window_reset_after,
        retry_after
    }
end

-- Allow the request and increment the current counter.
current_count = redis.call("INCR", current_key)

-- Expire the counter after it is no longer useful.
if current_count == 1 then
    redis.call("EXPIRE", current_key, window * 2)
end

return {
    1,
    estimated_count,
    current_count,
    previous_count,
    window_reset_after,
    0
}
"""


async def check_rate_limit(
    redis: Redis,
    *,
    identifier: str,
    scope: str,
    limit: int,
    window_seconds: int,
) -> tuple[bool, float, int, int]:
    """
    Check whether a request is allowed using a sliding-window counter.

    Returns:
        (allowed, estimated_requests, window_reset_after, retry_after)
    """

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or limit <= 0
    ):
        raise ValueError("Limit must be a positive integer.")
    
    if (
        isinstance(window_seconds, bool)
        or not isinstance(window_seconds, int)
        or window_seconds <= 0
    ):
        raise ValueError("Window must be a positive integer.")

    identifier_hash = hashlib.sha256(
        identifier.encode("utf-8")
    ).hexdigest()

    base_key = f"rate_limit:{scope}:{identifier_hash}"

    result = await redis.eval(
        SLIDING_WINDOW_SCRIPT,
        1,
        base_key,
        limit,
        window_seconds,
    )

    allowed = bool(int(result[0]))
    estimated_requests = float(result[1])
    window_reset_after = int(float(result[4]))
    retry_after = int(float(result[5]))

    return (
        allowed,
        estimated_requests,
        window_reset_after,
        retry_after,
    )