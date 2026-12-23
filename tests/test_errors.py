import json
import uuid

import pytest
from fastapi import Request
from httpx import ASGITransport, AsyncClient

from app.core.exception_handlers import (
    rate_limit_exceeded_handler,
    rate_limit_service_unavailable_handler,
)
from app.exceptions.rate_limit import (
    RateLimitExceededError,
    RateLimitServiceUnavailableError,
)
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
    assert response.headers["content-type"].startswith("application/problem+json")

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
    response = await client.get("/api/v1/this-route-does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")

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

    assert response.headers["content-type"].startswith("application/problem+json")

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
    assert app.exception_handlers[RateLimitExceededError] is rate_limit_exceeded_handler


@pytest.mark.anyio
async def test_invalid_uuid_returns_problem_details(
    client: AsyncClient,
):
    response = await client.get("/api/v1/products/not-a-valid-uuid")

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")

    data = response.json()

    assert data["status"] == 422
    assert data["code"] == "VALIDATION_ERROR"
    assert data["instance"] == "/api/v1/products/not-a-valid-uuid"

    assert any(error["location"] == ["path", "product_id"] for error in data["errors"])


@pytest.mark.anyio
async def test_invalid_pagination_returns_problem_details(
    authenticated_client: AsyncClient,
):
    response = await authenticated_client.get(
        "/api/v1/orders",
        params={
            "page": 0,
            "size": 101,
        },
    )

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")

    data = response.json()

    assert data["status"] == 422
    assert data["code"] == "VALIDATION_ERROR"

    error_locations = [error["location"] for error in data["errors"]]

    assert ["query", "page"] in error_locations
    assert ["query", "size"] in error_locations


@pytest.mark.anyio
async def test_invalid_order_status_returns_problem_details(
    admin_client: AsyncClient,
):
    response = await admin_client.patch(
        "/api/v1/orders/00000000-0000-0000-0000-000000000001/status",
        json={
            "status": "INVALID_STATUS",
        },
    )

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")

    data = response.json()

    assert data["status"] == 422
    assert data["code"] == "VALIDATION_ERROR"

    assert any(error["location"] == ["body", "status"] for error in data["errors"])


@pytest.mark.anyio
async def test_malformed_json_returns_problem_details(
    client: AsyncClient,
):
    response = await client.post(
        "/api/v1/auth/register",
        content='{"username": "testuser", "password": ',
        headers={
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")

    data = response.json()

    assert data["status"] == 422
    assert data["code"] == "VALIDATION_ERROR"
    assert data["instance"] == "/api/v1/auth/register"


def test_openapi_documents_reusable_problem_details_schema():
    openapi_schema = app.openapi()

    problem_details_ref = {"$ref": "#/components/schemas/ProblemDetails"}

    # Verify the registration endpoint documents the shared schema.
    register_response = openapi_schema["paths"]["/api/v1/auth/register"]["post"][
        "responses"
    ]["422"]

    assert (
        register_response["content"]["application/problem+json"]["schema"]
        == problem_details_ref
    )

    # Verify the product endpoint documents the shared schema.
    product_response = openapi_schema["paths"]["/api/v1/products/{product_id}"]["get"][
        "responses"
    ]["422"]

    assert (
        product_response["content"]["application/problem+json"]["schema"]
        == problem_details_ref
    )

    # Verify the shared schema is registered.
    problem_details_schema = openapi_schema["components"]["schemas"]["ProblemDetails"]

    assert problem_details_schema["type"] == "object"

    assert {
        "title",
        "status",
        "detail",
        "instance",
        "code",
    }.issubset(set(problem_details_schema["required"]))


@pytest.mark.anyio
async def test_unhandled_exception_returns_request_id():
    async def trigger_error():
        raise RuntimeError("Simulated internal server error")

    app.add_api_route(
        "/_test/unhandled-error",
        trigger_error,
        methods=["GET"],
    )

    test_route = app.router.routes[-1]

    transport = ASGITransport(
        app=app,
        raise_app_exceptions=False,
    )

    try:
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.get("/_test/unhandled-error")

        assert response.status_code == 500

        assert response.headers["content-type"].startswith("application/problem+json")

        assert "x-request-id" in response.headers

        request_id = response.headers["x-request-id"]

        uuid.UUID(request_id)

        data = response.json()

        assert data["status"] == 500
        assert data["code"] == "INTERNAL_SERVER_ERROR"
        assert data["detail"] == "An unexpected error occurred."

        # Ensure internal exception details are never exposed.
        response_text = response.text

        assert "Simulated internal server error" not in response_text
        assert "RuntimeError" not in response_text
        assert "Traceback" not in response_text

    finally:
        app.router.routes.remove(test_route)


@pytest.mark.anyio
async def test_rate_limit_service_unavailable_returns_problem_details():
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

    exception = RateLimitServiceUnavailableError()

    response = await rate_limit_service_unavailable_handler(
        request,
        exception,
    )

    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")

    data = json.loads(response.body)

    assert data == {
        "type": "about:blank",
        "title": "Service Unavailable",
        "status": 503,
        "detail": (
            "The rate-limiting service is temporarily unavailable. "
            "Please try again later."
        ),
        "instance": "/api/v1/auth/login",
        "code": "RATE_LIMIT_SERVICE_UNAVAILABLE",
    }


def test_rate_limit_service_unavailable_handler_is_registered():
    assert (
        app.exception_handlers[RateLimitServiceUnavailableError]
        is rate_limit_service_unavailable_handler
    )
