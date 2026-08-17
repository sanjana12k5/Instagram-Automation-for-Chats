import os
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "LinkPlease Backend"
    VERSION: str = "1.0.0"
    
    # Database & Redis settings
    # Defaults to SQLite dev.db for instant zero-config local Python running.
    # Docker Compose automatically overrides this with postgresql://...
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", "sqlite:///./dev.db"
    )
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    
    # Mock Instagram / PseudoGram API settings
    MOCK_API_BASE_URL: str = os.getenv(
        "MOCK_API_BASE_URL", "https://pseudogram-api.onrender.com"
    )
    API_KEY: str = os.getenv("API_KEY", "test_api_key")
    WEBHOOK_SECRET: str = os.getenv("WEBHOOK_SECRET", "test_api_key")
    
    # Rate Limiting configuration (10 requests per 60 seconds for mock API)
    RATE_LIMIT_REQUESTS: int = 10
    RATE_LIMIT_WINDOW_SECONDS: int = 60

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
