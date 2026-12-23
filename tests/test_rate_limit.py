import asyncio
import hashlib
from uuid import uuid4

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from starlette.requests import Request

from app.core.config import settings
from app.dependencies.rate_limit import rate_limit
from app.exceptions.rate_limit import RateLimitServiceUnavailableError
from app.main import app
from app.services.rate_limit_service import check_rate_limit


@pytest.fixture
async def redis_client(app_lifespan):
    """Reuse the application-scoped Redis client."""
    # Keep app_lifespan as a parameter so startup runs first!
    return app.state.redis


@pytest.fixture
async def rate_limit_cleanup(redis_client):
    """Track and clean up rate-limit keys created by a test."""
    tracked_keys = set()

    def track(identifier: str, scope: str):
        identifier_hash = hashlib.sha256(identifier.encode("utf-8")).hexdigest()

        base_key = f"rate_limit:{scope}:{identifier_hash}"
        tracked_keys.add(base_key)

    yield track

    # Automatically clean up after the test finishes.
    for base_key in tracked_keys:
        keys = [key async for key in redis_client.scan_iter(match=f"{base_key}:*")]

        if keys:
            await redis_client.delete(*keys)


@pytest.mark.anyio
async def test_rate_limit_allows_requests_up_to_limit(
    redis_client,
    rate_limit_cleanup,
):
    identifier = f"test-user-{uuid4()}"
    scope = "test-login"

    rate_limit_cleanup(identifier, scope)

    results = []

    for _ in range(5):
        result = await check_rate_limit(
            redis_client,
            identifier=identifier,
            scope=scope,
            limit=5,
            window_seconds=3600,
        )

        results.append(result)

    # All five requests should be allowed.
    assert all(result[0] for result in results)

    # The sixth request should be rejected.
    allowed, estimated, reset_after, retry_after = await check_rate_limit(
        redis_client,
        identifier=identifier,
        scope=scope,
        limit=5,
        window_seconds=3600,
    )

    assert allowed is False
    assert estimated == 5
    assert reset_after > 0
    assert retry_after > 0


@pytest.mark.anyio
async def test_rate_limits_are_isolated_by_identifier(
    redis_client,
    rate_limit_cleanup,
):
    scope = "test-isolation"

    identifier_a = f"user-a-{uuid4()}"
    identifier_b = f"user-b-{uuid4()}"

    rate_limit_cleanup(identifier_a, scope)
    rate_limit_cleanup(identifier_b, scope)

    # First request from each user should be allowed.
    result_a = await check_rate_limit(
        redis_client,
        identifier=identifier_a,
        scope=scope,
        limit=1,
        window_seconds=3600,
    )

    result_b = await check_rate_limit(
        redis_client,
        identifier=identifier_b,
        scope=scope,
        limit=1,
        window_seconds=3600,
    )

    assert result_a[0] is True
    assert result_b[0] is True

    # A second request from user A should be rejected.
    result_a_second = await check_rate_limit(
        redis_client,
        identifier=identifier_a,
        scope=scope,
        limit=1,
        window_seconds=3600,
    )

    assert result_a_second[0] is False

    # User B should also be independently rate-limited.
    result_b_second = await check_rate_limit(
        redis_client,
        identifier=identifier_b,
        scope=scope,
        limit=1,
        window_seconds=3600,
    )

    assert result_b_second[0] is False


@pytest.mark.anyio
async def test_rate_limit_handles_concurrent_requests(
    redis_client,
    rate_limit_cleanup,
):
    identifier = f"concurrent-user-{uuid4()}"
    scope = "test-concurrency"

    rate_limit_cleanup(identifier, scope)

    limit = 10
    total_requests = 15

    # Create 30 concurrent requests.
    results = await asyncio.gather(
        *[
            check_rate_limit(
                redis_client,
                identifier=identifier,
                scope=scope,
                limit=limit,
                window_seconds=3600,
            )
            for _ in range(total_requests)
        ]
    )

    allowed_requests = sum(1 for result in results if result[0])

    rejected_requests = sum(1 for result in results if not result[0])

    assert allowed_requests == limit
    assert rejected_requests == total_requests - limit


@pytest.mark.anyio
async def test_retry_after_when_previous_bucket_causes_rejection(
    redis_client,
    rate_limit_cleanup,
):
    identifier = f"retry-previous-{uuid4()}"
    scope = "test-retry-previous"
    limit = 5
    window_seconds = 3600

    rate_limit_cleanup(identifier, scope)

    identifier_hash = hashlib.sha256(identifier.encode("utf-8")).hexdigest()

    base_key = f"rate_limit:{scope}:{identifier_hash}"

    # Get Redis server time to identify the current bucket.
    seconds, microseconds = await redis_client.time()
    now = seconds + microseconds / 1_000_000

    current_bucket = int(now // window_seconds)
    previous_bucket = current_bucket - 1

    previous_key = f"{base_key}:{previous_bucket}"

    # Seed the previous bucket with requests.
    elapsed = now % window_seconds
    weight = 1 - elapsed / window_seconds
    previous_count = max(100, int(10 / weight) + 1)

    await redis_client.set(
        previous_key,
        previous_count,
        ex=window_seconds * 2,
    )

    allowed, estimated, window_reset_after, retry_after = await check_rate_limit(
        redis_client,
        identifier=identifier,
        scope=scope,
        limit=limit,
        window_seconds=window_seconds,
    )

    assert allowed is False
    assert estimated > limit - 1
    assert retry_after > 0
    assert retry_after < window_reset_after


@pytest.mark.anyio
async def test_retry_after_when_current_bucket_causes_rejection(
    redis_client,
    rate_limit_cleanup,
):
    identifier = f"retry-current-{uuid4()}"
    scope = "test-retry-current"
    limit = 5
    window_seconds = 3600

    rate_limit_cleanup(identifier, scope)

    identifier_hash = hashlib.sha256(identifier.encode("utf-8")).hexdigest()

    base_key = f"rate_limit:{scope}:{identifier_hash}"

    # Get Redis server time to identify the current bucket.
    seconds, microseconds = await redis_client.time()
    now = seconds + microseconds / 1_000_000

    current_bucket = int(now // window_seconds)
    current_key = f"{base_key}:{current_bucket}"

    # Populate the current bucket to its limit.
    await redis_client.set(
        current_key,
        limit,
        ex=window_seconds * 2,
    )

    allowed, estimated, window_reset_after, retry_after = await check_rate_limit(
        redis_client,
        identifier=identifier,
        scope=scope,
        limit=limit,
        window_seconds=window_seconds,
    )

    assert allowed is False
    assert estimated == limit
    assert window_reset_after > 0

    # We must wait for the current bucket to end
    # and then for its weighted contribution to decrease.
    assert retry_after > window_reset_after


@pytest.mark.anyio
@pytest.mark.parametrize(
    "limit",
    [0, -1, 1.5, True],
)
async def test_rate_limit_rejects_invalid_limits(
    redis_client,
    limit,
):
    with pytest.raises(ValueError, match="Limit must be a positive integer"):
        await check_rate_limit(
            redis_client,
            identifier="test-user",
            scope="test-validation",
            limit=limit,
            window_seconds=60,
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "window_seconds",
    [0, -1, 1.5, True],
)
async def test_rate_limit_rejects_invalid_windows(
    redis_client,
    window_seconds,
):
    with pytest.raises(
        ValueError,
        match="Window must be a positive integer",
    ):
        await check_rate_limit(
            redis_client,
            identifier="test-user",
            scope="test-validation",
            limit=5,
            window_seconds=window_seconds,
        )


@pytest.mark.anyio
async def test_rate_limit_counter_has_expiration(
    redis_client,
    rate_limit_cleanup,
):
    identifier = f"expiry-user-{uuid4()}"
    scope = "test-expiration"
    window_seconds = 3600

    rate_limit_cleanup(identifier, scope)

    await check_rate_limit(
        redis_client,
        identifier=identifier,
        scope=scope,
        limit=5,
        window_seconds=window_seconds,
    )

    identifier_hash = hashlib.sha256(identifier.encode("utf-8")).hexdigest()

    base_key = f"rate_limit:{scope}:{identifier_hash}"

    seconds, microseconds = await redis_client.time()
    now = seconds + microseconds / 1_000_000

    current_bucket = int(now // window_seconds)
    current_key = f"{base_key}:{current_bucket}"

    ttl = await redis_client.ttl(current_key)

    assert ttl > 0
    assert ttl <= window_seconds * 2


@pytest.mark.anyio
async def test_login_endpoint_enforces_rate_limit(
    client_factory,
    rate_limit_cleanup,
):
    """Verify login endpoint enforces its configured rate limit."""

    user_ip = f"198.51.100.{uuid4().int % 254 + 1}"
    login_ip = f"203.0.113.{uuid4().int % 254 + 1}"

    rate_limit_cleanup(user_ip, "auth-register")
    rate_limit_cleanup(login_ip, "auth-login")

    user_payload = {
        "email": f"ratelimit-{uuid4()}@example.com",
        "username": f"ratelimit_{uuid4().hex[:12]}",
        "password": "StrongPassword123",
        "full_name": "Rate Limit User",
    }

    # Register a user using a separate IP.
    async with await client_factory(client=(user_ip, 12345)) as register_client:
        register_response = await register_client.post(
            "/api/v1/auth/register",
            json=user_payload,
        )

    assert register_response.status_code == 201

    login_limit = settings.RATE_LIMIT_LOGIN_REQUESTS

    # Perform requests up to the configured login limit.
    async with await client_factory(client=(login_ip, 12345)) as login_client:
        for _ in range(login_limit):
            response = await login_client.post(
                "/api/v1/auth/login",
                json={
                    "email": user_payload["email"],
                    "password": user_payload["password"],
                },
            )

            assert response.status_code == 200

        # The next request must be rejected.
        rejected_response = await login_client.post(
            "/api/v1/auth/login",
            json={
                "email": user_payload["email"],
                "password": user_payload["password"],
            },
        )

    assert rejected_response.status_code == 429

    assert rejected_response.headers["content-type"].startswith(
        "application/problem+json"
    )

    assert int(rejected_response.headers["Retry-After"]) > 0

    error_data = rejected_response.json()

    assert error_data["status"] == 429
    assert error_data["code"] == "RATE_LIMIT_EXCEEDED"
    assert error_data["instance"] == "/api/v1/auth/login"


@pytest.mark.anyio
async def test_register_endpoint_enforces_rate_limit(
    client_factory,
    rate_limit_cleanup,
):
    """Verify registration endpoint enforces its configured rate limit."""

    client_ip = f"198.51.100.{uuid4().int % 254 + 1}"

    rate_limit_cleanup(client_ip, "auth-register")

    register_limit = settings.RATE_LIMIT_REGISTER_REQUESTS

    async with await client_factory(client=(client_ip, 12345)) as register_client:
        # Requests within the configured limit should succeed.
        for _ in range(register_limit):
            user_payload = {
                "email": f"register-{uuid4()}@example.com",
                "username": f"register_{uuid4().hex[:12]}",
                "password": "StrongPassword123",
                "full_name": "Registration Test User",
            }

            response = await register_client.post(
                "/api/v1/auth/register",
                json=user_payload,
            )

            assert response.status_code == 201

        # The next registration request should be rejected.
        rejected_response = await register_client.post(
            "/api/v1/auth/register",
            json={
                "email": f"blocked-{uuid4()}@example.com",
                "username": f"blocked_{uuid4().hex[:12]}",
                "password": "StrongPassword123",
                "full_name": "Blocked User",
            },
        )

    assert rejected_response.status_code == 429

    assert rejected_response.headers["content-type"].startswith(
        "application/problem+json"
    )

    assert int(rejected_response.headers["Retry-After"]) > 0

    error_data = rejected_response.json()

    assert error_data["status"] == 429
    assert error_data["code"] == "RATE_LIMIT_EXCEEDED"
    assert error_data["instance"] == "/api/v1/auth/register"


@pytest.mark.anyio
async def test_rate_limit_fails_closed_when_redis_is_unavailable(
    monkeypatch,
):
    async def simulate_redis_failure(*args, **kwargs):
        raise RedisConnectionError("Simulated Redis connection failure")

    monkeypatch.setattr(
        "app.dependencies.rate_limit.check_rate_limit",
        simulate_redis_failure,
    )

    dependency = rate_limit(
        scope="test-login",
        limit=5,
        window_seconds=60,
    )

    request = Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/test",
            "raw_path": b"/test",
            "query_string": b"",
            "headers": [],
            "server": ("test", 80),
            "client": ("127.0.0.1", 12345),
        }
    )

    with pytest.raises(RateLimitServiceUnavailableError):
        await dependency(request, redis=None)
