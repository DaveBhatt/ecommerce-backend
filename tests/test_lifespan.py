from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import app.main as main_module


@pytest.mark.anyio
async def test_lifespan_disposes_database_engine(monkeypatch):
    # Mock the dispose method of the async_engine
    dispose_mock = AsyncMock()

    mock_engine = SimpleNamespace(
        dispose=dispose_mock,
    )

    monkeypatch.setattr(
        main_module,
        "async_engine",
        mock_engine,
    )

    # Trigger the lifespan events
    async with main_module.app.router.lifespan_context(main_module.app):
        # Engine must not be disposed while the application is running
        dispose_mock.assert_not_awaited()

    # Engine must be disposed during application shutdown.
    # Assert that the dispose method was called once during shutdown.
    dispose_mock.assert_awaited_once()
