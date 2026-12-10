from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    POSTGRES_DB: str
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    DATABASE_URL: str
    TEST_DATABASE_URL: str | None = None
    REDIS_URL: str

    SECRET_KEY: str
    ALGORITHM: Literal["HS256"]

    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(gt=0)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(gt=0)

    RATE_LIMIT_LOGIN_REQUESTS: int = Field(default=5, gt=0)
    RATE_LIMIT_LOGIN_WINDOW_SECONDS: int = Field(default=60, gt=0)

    RATE_LIMIT_REGISTER_REQUESTS: int = Field(default=3, gt=0)
    RATE_LIMIT_REGISTER_WINDOW_SECONDS: int = Field(
        default=3600,
        gt=0,
    )

    CORS_ORIGINS: list[str] = Field(default_factory=list)
    # Defines which frontend origins can access the API

    CORS_ALLOW_METHODS: list[str] = Field(
        default_factory=lambda: ["GET", "POST", "PATCH", "DELETE"]
    )
    # Restricts permitted HTTP methods

    CORS_ALLOW_HEADERS: list[str] = Field(
        default_factory=lambda: [
            "Authorization",
            "Content-Type",
            "Accept",
        ]
    )
    # Restricts permitted request headers

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


settings = Settings()
