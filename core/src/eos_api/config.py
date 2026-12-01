from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EOS_", extra="ignore")

    database_url: str = (
        "postgresql+asyncpg://eos_app:eos-local-development-only@postgres:5432/eos"
    )
    migration_database_url: str | None = None
    ollama_base_url: str = "http://ollama:11434"
    ollama_model: str = "qwen2.5:1.5b"
    ollama_timeout_seconds: float = 120.0
    chat_context_messages: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()
