from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COUNTERSIGN_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://countersign:countersign@localhost:5432/countersign"
    approval_ttl_hours: int = 72


settings = Settings()
