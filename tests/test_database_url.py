import pytest
from sqlalchemy.engine import make_url

from app.database.database import get_async_database_url


def test_converts_postgresql_url_to_asyncpg():
    database_url = "postgresql://user:password@localhost:5432/ecommerce_db"

    result = get_async_database_url(database_url)

    url = make_url(result)

    assert url.drivername == "postgresql+asyncpg"
    assert url.username == "user"
    assert url.password == "password"
    assert url.host == "localhost"
    assert url.port == 5432
    assert url.database == "ecommerce_db"


def test_converts_neon_sslmode_to_asyncpg_ssl():
    database_url = (
        "postgresql://user:password@host.example.com:5432/ecommerce_db?sslmode=require"
    )

    result = get_async_database_url(database_url)

    url = make_url(result)

    assert url.drivername == "postgresql+asyncpg"
    assert url.query["ssl"] == "require"
    assert "sslmode" not in url.query


def test_removes_unsupported_channel_binding_parameter():
    database_url = (
        "postgresql://user:password@host.example.com:5432/ecommerce_db"
        "?sslmode=require&channel_binding=require"
    )

    result = get_async_database_url(database_url)

    url = make_url(result)

    assert url.query["ssl"] == "require"
    assert "sslmode" not in url.query
    assert "channel_binding" not in url.query


def test_preserves_other_query_parameters():
    database_url = (
        "postgresql://user:password@localhost:5432/ecommerce_db"
        "?sslmode=require&application_name=ecommerce"
    )

    result = get_async_database_url(database_url)

    url = make_url(result)

    assert url.query["ssl"] == "require"
    assert url.query["application_name"] == "ecommerce"


def test_rejects_unsupported_database_backend():
    database_url = "mysql://user:password@localhost/ecommerce_db"

    with pytest.raises(
        ValueError,
        match="Only PostgreSQL databases are supported",
    ):
        get_async_database_url(database_url)
