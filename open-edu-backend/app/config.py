from functools import lru_cache
from pathlib import Path
from typing import List, Literal, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", case_sensitive=False, extra="ignore"
    )

    environment: Literal["development", "test", "production"] = "development"

    # Storage
    database_url: str = "postgresql://user:pass@localhost:5432/open_edu_db"
    redis_url: Optional[str] = "redis://localhost:6379/0"
    cache_ttl_seconds: int = 300

    # Models
    embeddings_model: str = "all-MiniLM-L6-v2"
    stt_model: str = "whisper-base"
    vector_db_type: Literal["qdrant", "faiss"] = "qdrant"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: Optional[str] = None

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: List[str] = ["http://localhost:3000"]

    # Content sources
    harvest_user_agent: str = "LearningAidBot/1.0 (open-education search)"

    # Limits
    max_chunk_size: int = Field(1000, ge=200, le=5000)
    max_file_size_mb: int = Field(50, ge=1, le=500)
    max_audio_seconds: int = Field(3600, ge=1)
    max_concurrent_harvests: int = Field(5, ge=1, le=20)
    max_websocket_connections: int = Field(200, ge=1)
    rate_limit_per_minute: int = Field(120, ge=1)
    analyze_rate_limit_per_minute: int = Field(10, ge=1)

    # Logging
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"

    # Security
    admin_api_key: Optional[str] = None

    @field_validator("redis_url", "qdrant_api_key", "admin_api_key", mode="before")
    @classmethod
    def blank_is_unset(cls, value):
        return value or None

    @field_validator("cors_origins")
    @classmethod
    def no_wildcard_origin(cls, value):
        if "*" in value:
            raise ValueError("CORS_ORIGINS must list exact origins, not '*'")
        return value

    @field_validator("admin_api_key")
    @classmethod
    def strong_admin_key(cls, value):
        if value is not None and (len(value) < 24 or value.startswith("your_")):
            raise ValueError("ADMIN_API_KEY must be a random value of at least 24 characters")
        return value

    @property
    def async_database_url(self) -> str:
        for prefix, driver in (
            ("postgresql://", "postgresql+asyncpg://"),
            ("postgres://", "postgresql+asyncpg://"),
            ("sqlite://", "sqlite+aiosqlite://"),
        ):
            if self.database_url.startswith(prefix):
                return driver + self.database_url[len(prefix) :]
        return self.database_url

    @property
    def max_file_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
