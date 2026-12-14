from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class CoreSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EOS_", extra="ignore")

    database_url: str = (
        "postgresql+asyncpg://eos_app:eos-local-development-only@postgres:5432/eos"
    )
    redis_host: str = "redis"
    redis_port: int = 6379
    redis_database: int = 0
    redis_password: SecretStr = SecretStr("local-development-only")
    approval_token: SecretStr = SecretStr("local-approval-token-not-for-production")
    llm_provider: Literal["ollama", "openai", "anthropic", "nim"] = "ollama"
    llm_model: str = "qwen2.5:1.5b"
    llm_api_base: str = "http://ollama:11434"
    llm_api_key: SecretStr | None = None
    llm_timeout_seconds: float = 90.0
    llm_max_tokens: int = 256
    # Fase 3. Sin URL del deployer, aprobar un despliegue responde 503.
    deployer_url: str = ""
    deployer_token: SecretStr = SecretStr("")
    templates_dir: str = "/opt/eos/templates"
    apps_domain: str = "apps.local"
    deployer_timeout_seconds: float = 900.0

    @model_validator(mode="after")
    def require_external_provider_key(self) -> "CoreSettings":
        # ollama and nim are self-hosted (NAS-local Ollama container, or an
        # NVIDIA NIM/LiteLLM proxy such as the Nemotron deployment on the NAS);
        # neither requires an external API key.
        if self.llm_provider not in ("ollama", "nim") and (
            self.llm_api_key is None or not self.llm_api_key.get_secret_value()
        ):
            raise ValueError("EOS_LLM_API_KEY is required for external providers")
        return self


@lru_cache
def get_core_settings() -> CoreSettings:
    return CoreSettings()
