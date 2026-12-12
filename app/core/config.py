from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_ENV: Literal["development", "testing", "production"] = "development"

    POSTGRES_DB: str
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str

    DATABASE_URL: str
    TEST_DATABASE_URL: str | None = None
    REDIS_URL: str

    SECRET_KEY: str = Field(min_length=32)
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

    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.APP_ENV == "production":
            insecure_patterns = (
                "change_me",
                "changeme",
                "your-secret-key",
                "your_secret_key",
            )

            secret = self.SECRET_KEY.strip().lower()

            if any(pattern in secret for pattern in insecure_patterns):
                raise ValueError("SECRET_KEY must be changed in production.")

            development_hosts = {"localhost", "127.0.0.1", "::1"}

            for origin in self.CORS_ORIGINS:
                hostname = urlparse(origin).hostname

                if hostname in development_hosts:
                    raise ValueError(
                        "Production CORS origins must not include localhost."
                    )

        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


settings = Settings()
