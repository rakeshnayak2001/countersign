from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COUNTERSIGN_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://countersign:countersign@localhost:5432/countersign"
    approval_ttl_hours: int = 72
    documents_dir: Path = Path("data/invoices")

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.1-flash-lite"
    # Paid-tier USD prices per million tokens, used to report cost even on the free tier.
    price_input: float = 0.25
    price_output: float = 1.50


settings = Settings()
