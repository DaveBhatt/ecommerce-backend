from types import SimpleNamespace

import pytest

from scripts.bootstrap_admin_dev import validate_development_database


def test_validate_development_database_success(monkeypatch):
    monkeypatch.setattr(
        "scripts.bootstrap_admin_dev.settings",
        SimpleNamespace(
            APP_ENV="development",
            DATABASE_URL=(
                "postgresql+asyncpg://user:password@localhost:5433/ecommerce_db"
            ),
            POSTGRES_DB="ecommerce_db",
            TEST_DATABASE_URL=(
                "postgresql+asyncpg://user:password@localhost:5433/ecommerce_test_db"
            ),
        ),
    )

    result = validate_development_database()

    assert result == "ecommerce_db"


def test_validate_development_database_rejects_production_environment(
    monkeypatch,
):
    monkeypatch.setattr(
        "scripts.bootstrap_admin_dev.settings",
        SimpleNamespace(
            APP_ENV="production",
            DATABASE_URL=(
                "postgresql+asyncpg://user:password@localhost:5433/ecommerce_db"
            ),
            POSTGRES_DB="ecommerce_db",
            TEST_DATABASE_URL=None,
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="allowed only in development",
    ):
        validate_development_database()


def test_validate_development_database_rejects_remote_host(monkeypatch):
    monkeypatch.setattr(
        "scripts.bootstrap_admin_dev.settings",
        SimpleNamespace(
            APP_ENV="development",
            DATABASE_URL=(
                "postgresql+asyncpg://user:password@remote.example.com/ecommerce_db"
            ),
            POSTGRES_DB="ecommerce_db",
            TEST_DATABASE_URL=None,
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="restricted to a local database host",
    ):
        validate_development_database()


def test_validate_development_database_rejects_database_mismatch(
    monkeypatch,
):
    monkeypatch.setattr(
        "scripts.bootstrap_admin_dev.settings",
        SimpleNamespace(
            APP_ENV="development",
            DATABASE_URL=("postgresql+asyncpg://user:password@localhost:5433/wrong_db"),
            POSTGRES_DB="ecommerce_db",
            TEST_DATABASE_URL=None,
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="does not match POSTGRES_DB",
    ):
        validate_development_database()


def test_validate_development_database_rejects_test_database(
    monkeypatch,
):
    monkeypatch.setattr(
        "scripts.bootstrap_admin_dev.settings",
        SimpleNamespace(
            APP_ENV="development",
            DATABASE_URL=(
                "postgresql+asyncpg://user:password@localhost:5433/ecommerce_test_db"
            ),
            POSTGRES_DB="ecommerce_test_db",
            TEST_DATABASE_URL=(
                "postgresql+asyncpg://user:password@localhost:5433/ecommerce_test_db"
            ),
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="Refusing to bootstrap an administrator",
    ):
        validate_development_database()


def test_validate_development_database_rejects_test_name(
    monkeypatch,
):
    monkeypatch.setattr(
        "scripts.bootstrap_admin_dev.settings",
        SimpleNamespace(
            APP_ENV="development",
            DATABASE_URL=(
                "postgresql+asyncpg://user:password@localhost:5433/ecommerce_test_archive"
            ),
            POSTGRES_DB="ecommerce_test_archive",
            TEST_DATABASE_URL=None,
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="Database name indicates a test database",
    ):
        validate_development_database()


def test_validate_development_database_rejects_missing_database_name(
    monkeypatch,
):
    monkeypatch.setattr(
        "scripts.bootstrap_admin_dev.settings",
        SimpleNamespace(
            APP_ENV="development",
            DATABASE_URL=("postgresql+asyncpg://user:password@localhost:5433"),
            POSTGRES_DB="ecommerce_db",
            TEST_DATABASE_URL=None,
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="Database name could not be determined",
    ):
        validate_development_database()
