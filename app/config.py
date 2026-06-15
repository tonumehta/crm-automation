from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ollama_base_url: str = "http://localhost:11434"
    ollama_model_extract: str = "llama3:latest"
    ollama_model_qa: str = "deepseek-r1:latest"
    ollama_model_calendar: str = "deepseek-r1:latest"
    ollama_model_router: str = "gemma:2b"
    ollama_model_fallback: str = "llama3:latest"
    ollama_timeout_seconds: int = 600

    crm_backend: str = "local"  # local | google
    google_sheet_id: str = ""
    google_credentials_path: str = "credentials/oauth_client.json"
    google_token_path: str = "credentials/token.json"
    google_calendar_id: str = "primary"
    google_calendar_timezone: str = "America/New_York"
    google_sender_email: str = "mehtakapil@gmail.com"

    renewal_reminder_days: int = 30
    auto_renewal_tasks: bool = True
    sync_google_contacts_on_save: bool = True

    api_base_url: str = "http://127.0.0.1:8001"
    local_crm_path: str = "data/crm_local.json"

    @property
    def credentials_path(self) -> Path:
        return PROJECT_ROOT / self.google_credentials_path

    @property
    def token_path(self) -> Path:
        return PROJECT_ROOT / self.google_token_path

    @property
    def crm_path(self) -> Path:
        return PROJECT_ROOT / self.local_crm_path


@lru_cache
def get_settings() -> Settings:
    return Settings()
