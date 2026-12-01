from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EOS_", extra="ignore")

    redis_host: str = "redis"
    redis_port: int = 6379
    redis_database: int = 0
    redis_password: SecretStr
    sandbox_url: str = "http://sandbox:9000"


class SandboxSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EOS_", extra="ignore")

    sandbox_image: str = "eos-sandbox:local"
    sandbox_workspace_volume: str = "eos-skinfactory_workspace_data"
    audit_path: str = "/var/lib/eos/audit/events.jsonl"


@lru_cache
def get_worker_settings() -> WorkerSettings:
    return WorkerSettings()


@lru_cache
def get_sandbox_settings() -> SandboxSettings:
    return SandboxSettings()
