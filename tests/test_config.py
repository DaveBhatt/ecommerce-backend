import pytest
from pydantic import ValidationError

from app.core.config import Settings


def valid_settings(**overrides):
    config = {
        "POSTGRES_DB": "test_db",
        "POSTGRES_USER": "test_user",
        "POSTGRES_PASSWORD": "test_password",
        "DATABASE_URL": "postgresql://user:password@localhost/test_db",
        "REDIS_URL": "redis://localhost:6379/0",
        "SECRET_KEY": "a" * 64,
        "ALGORITHM": "HS256",
        "CORS_ORIGINS": [],
        "ACCESS_TOKEN_EXPIRE_MINUTES": 30,
        "REFRESH_TOKEN_EXPIRE_DAYS": 7,
    }

    config.update(overrides)

    return Settings(_env_file=None, **config)


def test_settings_default_to_development():
    settings = valid_settings()

    assert settings.APP_ENV == "development"


def test_settings_accept_valid_environments():
    for environment in ("development", "testing", "production"):
        settings = valid_settings(APP_ENV=environment)

        assert settings.APP_ENV == environment


def test_settings_reject_invalid_environment():
    with pytest.raises(ValidationError):
        valid_settings(APP_ENV="staging")


def test_settings_reject_short_secret_key():
    with pytest.raises(ValidationError):
        valid_settings(SECRET_KEY="too_short")


def test_production_rejects_placeholder_secret():
    with pytest.raises(
        ValidationError,
        match="SECRET_KEY must be changed in production",
    ):
        valid_settings(
            APP_ENV="production",
            SECRET_KEY="change_me_please_replace_this_secret",
        )


def test_production_rejects_localhost_cors_origins():
    with pytest.raises(
        ValidationError,
        match="Production CORS origins must not include localhost",
    ):
        valid_settings(
            APP_ENV="production",
            CORS_ORIGINS=["http://localhost:3000"],
        )


def test_production_accepts_valid_configuration():
    settings = valid_settings(
        APP_ENV="production",
        CORS_ORIGINS=["https://shop.example.com"],
    )

    assert settings.APP_ENV == "production"
    assert settings.CORS_ORIGINS == ["https://shop.example.com"]
