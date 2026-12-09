import pytest

from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.anyio
async def test_security_headers_on_http_response():

    transport = ASGITransport(
        app=app,
        client=("192.0.2.10", 12345),
    )

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:

        response = await client.get("/")

    assert response.status_code == 200

    assert response.headers["X-Content-Type-Options"] == "nosniff"

    assert response.headers["X-Frame-Options"] == "DENY"

    assert (
        response.headers["Referrer-Policy"]
        == "strict-origin-when-cross-origin"
    )

    assert (
        response.headers["Permissions-Policy"]
        == "geolocation=(), camera=(), microphone=()"
    )

    assert "Strict-Transport-Security" not in response.headers


@pytest.mark.anyio
async def test_security_headers_on_https_response():

    transport = ASGITransport(
        app=app,
        client=("192.0.2.11", 12345),
    )

    async with AsyncClient(
        transport=transport,
        base_url="https://test",
    ) as client:

        response = await client.get("/")

    assert response.status_code == 200

    assert (
        response.headers["Strict-Transport-Security"]
        == "max-age=31536000"
    )

@pytest.mark.anyio
async def test_security_headers_on_error_response():

    transport = ASGITransport(
        app=app,
        client=("192.0.2.12", 12345),
    )

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:

        response = await client.get("/non-existent-route")

    assert response.status_code == 404

    assert response.headers["X-Content-Type-Options"] == "nosniff"

    assert response.headers["X-Frame-Options"] == "DENY"

    assert (
        response.headers["Referrer-Policy"]
        == "strict-origin-when-cross-origin"
    )

@pytest.mark.anyio
async def test_security_headers_on_internal_server_error():

    from fastapi import FastAPI

    from app.core.exception_handlers import general_exception_handler
    from app.middleware.security_headers import SecurityHeadersMiddleware

    test_app = FastAPI()

    test_app.add_exception_handler(
        Exception,
        general_exception_handler,
    )

    @test_app.get("/test-internal-error")
    async def trigger_internal_error():
        raise RuntimeError("Simulated internal error")

    test_app.add_middleware(SecurityHeadersMiddleware)

    transport = ASGITransport(
        app=test_app,
        client=("192.0.2.13", 12345),
        raise_app_exceptions=False,
    )

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:

        response = await client.get("/test-internal-error")

    assert response.status_code == 500

    assert response.headers["content-type"].startswith(
        "application/problem+json"
    )

    assert response.headers["X-Content-Type-Options"] == "nosniff"

    assert response.headers["X-Frame-Options"] == "DENY"

    assert (
        response.headers["Referrer-Policy"]
        == "strict-origin-when-cross-origin"
    )