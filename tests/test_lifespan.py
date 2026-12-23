from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import app.main as main_module


@pytest.mark.anyio
async def test_lifespan_closes_redis_and_disposes_database_engine(monkeypatch):
    redis_client = SimpleNamespace(
        ping=AsyncMock(),
        aclose=AsyncMock(),
    )

    dispose_mock = AsyncMock()
    mock_engine = SimpleNamespace(dispose=dispose_mock)

    monkeypatch.setattr(
        main_module,
        "create_redis_client",
        lambda: redis_client,
    )
    monkeypatch.setattr(main_module, "async_engine", mock_engine)

    original_redis = getattr(main_module.app.state, "redis", None)

    try:
        async with main_module.app.router.lifespan_context(main_module.app):
            redis_client.ping.assert_awaited_once()
            redis_client.aclose.assert_not_awaited()
            dispose_mock.assert_not_awaited()

        redis_client.aclose.assert_awaited_once()
        dispose_mock.assert_awaited_once()
    finally:
        main_module.app.state.redis = original_redis


@pytest.mark.anyio
async def test_lifespan_disposes_engine_if_redis_cleanup_fails(monkeypatch):
    redis_client = SimpleNamespace(
        ping=AsyncMock(),
        aclose=AsyncMock(side_effect=RuntimeError("Redis cleanup failed")),
    )

    dispose_mock = AsyncMock()
    mock_engine = SimpleNamespace(dispose=dispose_mock)

    monkeypatch.setattr(
        main_module,
        "create_redis_client",
        lambda: redis_client,
    )
    monkeypatch.setattr(main_module, "async_engine", mock_engine)

    original_redis = getattr(main_module.app.state, "redis", None)

    try:
        with pytest.raises(RuntimeError, match="Redis cleanup failed"):
            async with main_module.app.router.lifespan_context(main_module.app):
                pass

        redis_client.aclose.assert_awaited_once()
        dispose_mock.assert_awaited_once()
    finally:
        main_module.app.state.redis = original_redis
