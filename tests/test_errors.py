import json

import pytest
from fastapi import Request
from httpx import AsyncClient

from app.core.exception_handlers import rate_limit_exceeded_handler
from app.exceptions.rate_limit import RateLimitExceededError
from app.main import app

@pytest.mark.anyio
async def test_validation_error_returns_problem_details(
    client: AsyncClient,
):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "testuser",
            "password": "StrongPassword123",
            "full_name": "Test User",
        },
    )
    assert response.status_code == 422
    assert response.headers["content-type"].startswith(
        "application/problem+json"
    )

    data = response.json()

    assert data["type"] == "about:blank"
    assert data["title"] == "Unprocessable Content"
    assert data["status"] == 422
    assert data["detail"] == "Request validation failed."
    assert data["instance"] == "/api/v1/auth/register"
    assert data["code"] == "VALIDATION_ERROR"

    assert isinstance(data["errors"], list)
    assert len(data["errors"]) > 0

    # Ensure submitted values are not exposed.
    for error in data["errors"]:
        assert "input" not in error
        assert "ctx" not in error

@pytest.mark.anyio
async def test_not_found_returns_problem_details(
    client: AsyncClient,
):
    response = await client.get(
        "/api/v1/this-route-does-not-exist"
    )

    assert response.status_code == 404
    assert response.headers["content-type"].startswith(
        "application/problem+json"
    )

    assert response.json() == {
        "type": "about:blank",
        "title": "Not Found",
        "status": 404,
        "detail": "Not Found",
        "instance": "/api/v1/this-route-does-not-exist",
        "code": "HTTP_ERROR",
    }

@pytest.mark.anyio
@pytest.mark.parametrize("retry_after", [1, 30, 120])
async def test_rate_limit_error_returns_problem_details(
    retry_after: int,
):
    request = Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/v1/auth/login",
            "raw_path": b"/api/v1/auth/login",
            "query_string": b"",
            "headers": [],
            "server": ("test", 80),
            "client": ("127.0.0.1", 12345),
        }
    )

    exception = RateLimitExceededError(
        retry_after=retry_after,
    )

    response = await rate_limit_exceeded_handler(
        request,
        exception,
    )

    assert response.status_code == 429

    assert response.headers["content-type"].startswith(
        "application/problem+json"
    )

    assert response.headers["Retry-After"] == str(retry_after)

    data = json.loads(response.body)

    assert data == {
        "type": "about:blank",
        "title": "Too Many Requests",
        "status": 429,
        "detail": "Rate limit exceeded. Please try again later.",
        "instance": "/api/v1/auth/login",
        "code": "RATE_LIMIT_EXCEEDED",
    }


def test_rate_limit_exception_handler_is_registered():
    assert (
        app.exception_handlers[RateLimitExceededError]
        is rate_limit_exceeded_handler
    )