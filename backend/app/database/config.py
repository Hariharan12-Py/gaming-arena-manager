"""Local database configuration; never embed real passwords in source code."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./gaming_arena_dev.db"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
