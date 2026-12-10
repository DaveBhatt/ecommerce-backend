import pytest


ALLOWED_ORIGIN = "http://localhost:3000"
DISALLOWED_ORIGIN = "https://untrusted.example.com"


@pytest.mark.anyio
async def test_allowed_origin_receives_cors_headers(client):
    response = await client.get(
        "/",
        headers={"Origin": ALLOWED_ORIGIN},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert "Origin" in response.headers.get("vary", "")

    exposed_headers = response.headers[
        "access-control-expose-headers"
    ].lower()
    
    assert "retry-after" in exposed_headers


@pytest.mark.anyio
async def test_disallowed_origin_does_not_receive_cors_permission(client):
    response = await client.get(
        "/",
        headers={"Origin": DISALLOWED_ORIGIN},
    )

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.anyio
async def test_allowed_preflight_request(client):
    response = await client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert response.status_code == 200

    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN

    assert "POST" in response.headers["access-control-allow-methods"]

    allowed_headers = response.headers["access-control-allow-headers"].lower()

    assert "authorization" in allowed_headers
    assert "content-type" in allowed_headers


@pytest.mark.anyio
async def test_disallowed_preflight_request_is_rejected(client):
    response = await client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": DISALLOWED_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers