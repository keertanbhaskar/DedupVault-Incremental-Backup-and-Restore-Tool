
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

    APP_NAME: str = "DedupVault"
    APP_VERSION: str = "0.1.0"
    API_V1_PREFIX: str = "/api/v1"

    # Keep local development convenient.
    # Set DEBUG=false in production.
    DEBUG: bool = True

    # Replace the development fallback with a secure value in production.
    SECRET_KEY: str = "development-only-change-secret"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Local frontend by default; add deployed frontend URL in production.
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]


settings = Settings()

# Never allow the development secret in production.
if not settings.DEBUG and settings.SECRET_KEY == "development-only-change-secret":
    raise RuntimeError(
        "A secure SECRET_KEY must be configured when DEBUG is disabled."
    )
