from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import OperationalError

import app.main as main_module


@pytest.mark.anyio
async def test_root(client: AsyncClient):
    response = await client.get("/")

    assert response.status_code == 200
    assert response.json() == {"message": "Welcome to the E-commerce Backend API!"}


@pytest.mark.anyio
async def test_health_returns_healthy_when_database_is_connected(
    client: AsyncClient,
    monkeypatch,
):
    execute_mock = AsyncMock()

    connection = SimpleNamespace(
        execute=execute_mock,
    )

    class MockConnectionContext:
        async def __aenter__(self):
            return connection

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

    mock_engine = SimpleNamespace(
        connect=lambda: MockConnectionContext(),
    )

    monkeypatch.setattr(
        main_module,
        "async_engine",
        mock_engine,
    )

    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "database": "connected",
    }

    execute_mock.assert_awaited_once()


@pytest.mark.anyio
async def test_health_returns_unhealthy_when_database_is_disconnected(
    client: AsyncClient,
    monkeypatch,
):
    class MockConnectionContext:
        async def __aenter__(self):
            raise OperationalError(
                "SELECT 1",
                {},
                ConnectionError("Database connection failed."),
            )

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

    mock_engine = SimpleNamespace(
        connect=lambda: MockConnectionContext(),
    )

    monkeypatch.setattr(
        main_module,
        "async_engine",
        mock_engine,
    )

    response = await client.get("/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unhealthy",
        "database": "disconnected",
    }


@pytest.mark.anyio
async def test_health_live_returns_alive(client: AsyncClient):
    response = await client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {
        "status": "alive",
    }


@pytest.mark.anyio
async def test_health_ready_returns_ready_when_dependencies_are_connected(
    client: AsyncClient,
    monkeypatch,
):
    monkeypatch.setattr(
        main_module,
        "check_database_connection",
        AsyncMock(return_value=True),
    )

    monkeypatch.setattr(
        main_module,
        "check_redis_connection",
        AsyncMock(return_value=True),
    )

    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "database": "connected",
        "redis": "connected",
    }


@pytest.mark.anyio
async def test_health_ready_returns_not_ready_when_database_is_disconnected(
    client: AsyncClient,
    monkeypatch,
):
    monkeypatch.setattr(
        main_module,
        "check_database_connection",
        AsyncMock(return_value=False),
    )

    monkeypatch.setattr(
        main_module,
        "check_redis_connection",
        AsyncMock(return_value=True),
    )

    response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "database": "disconnected",
        "redis": "connected",
    }


@pytest.mark.anyio
async def test_health_ready_returns_not_ready_when_redis_is_disconnected(
    client: AsyncClient,
    monkeypatch,
):
    monkeypatch.setattr(
        main_module,
        "check_database_connection",
        AsyncMock(return_value=True),
    )

    monkeypatch.setattr(
        main_module,
        "check_redis_connection",
        AsyncMock(return_value=False),
    )

    response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "database": "connected",
        "redis": "disconnected",
    }


@pytest.mark.anyio
async def test_check_redis_connection_returns_false_when_redis_fails():
    redis_client = SimpleNamespace(
        ping=AsyncMock(side_effect=RedisConnectionError("Redis connection failed."))
    )

    result = await main_module.check_redis_connection(redis_client)

    assert result is False
    redis_client.ping.assert_awaited_once()
