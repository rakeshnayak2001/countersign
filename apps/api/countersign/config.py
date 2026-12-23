import re
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COUNTERSIGN_", env_file=".env", extra="ignore")

    # Vercel's Neon integration sets DATABASE_URL by itself.
    database_url: str = Field(
        default="postgresql+psycopg://countersign:countersign@localhost:5432/countersign",
        validation_alias=AliasChoices("COUNTERSIGN_DATABASE_URL", "DATABASE_URL"),
    )
    on_vercel: bool = Field(default=False, validation_alias="VERCEL")
    approval_ttl_hours: int = 72
    documents_dir: Path = Path("data/invoices")

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.1-flash-lite"
    # Paid-tier USD prices per million tokens, used to report cost even on the free tier.
    price_input: float = 0.25
    price_output: float = 1.50

    # Limits for one case. Reaching any of them hands the case to a person.
    max_calls: int = 14
    max_tokens: int = 150_000
    max_cost_usd: float = 0.05
    max_model_seconds: float = 180
    daily_cost_usd: float = 1.0  # for everyone together

    # The public demo
    web_origins: list[str] = ["http://localhost:3000", "https://countersign-psi.vercel.app"]
    demo_step_seconds: float = 0.7  # the scripted AI pauses so people can follow along
    reset_after_hours: int = 24
    runs_per_hour: int = 30  # per visitor
    changes_per_hour: int = 120  # per visitor

    @field_validator("database_url")
    @classmethod
    def use_psycopg(cls, url: str) -> str:
        """Hosts hand out postgres:// or postgresql:// addresses. SQLAlchemy needs the driver."""
        return re.sub(r"^postgres(ql)?://", "postgresql+psycopg://", url)


settings = Settings()
