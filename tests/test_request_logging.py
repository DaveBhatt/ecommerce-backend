import asyncio
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.anyio
async def test_request_id_is_returned_in_response_header():
    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get("/")

    assert response.status_code == 200
    assert "x-request-id" in response.headers

    request_id = response.headers["x-request-id"]

    # Verify that the request ID is a valid UUID.
    uuid.UUID(request_id)


@pytest.mark.anyio
async def test_each_request_gets_a_unique_request_id():
    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        first_response = await client.get("/")
        second_response = await client.get("/")

    first_request_id = first_response.headers["x-request-id"]
    second_request_id = second_response.headers["x-request-id"]

    assert first_request_id != second_request_id


@pytest.mark.anyio
async def test_request_id_is_returned_for_not_found_response():
    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get("/does-not-exist")

    assert response.status_code == 404
    assert "x-request-id" in response.headers


@pytest.mark.anyio
async def test_concurrent_requests_receive_unique_request_ids():
    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        responses = await asyncio.gather(
            client.get("/"),
            client.get("/"),
            client.get("/"),
            client.get("/"),
            client.get("/"),
        )

    request_ids = [response.headers["x-request-id"] for response in responses]

    assert len(request_ids) == 5
    assert len(set(request_ids)) == 5

    for request_id in request_ids:
        uuid.UUID(request_id)
