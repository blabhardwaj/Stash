from functools import cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).parents[2] / ".env", extra="ignore", env_ignore_empty=True)

    postgres_host: str = "localhost"
    postgres_db: str = "stash"
    postgres_password: str = ""
    web_dir: str = ""
    github_token: str = ""

    notes_prompt: str = ""
    groq_api_key: str = ""
    groq_model: str = ""
    groq_speech_model: str = ""
    groq_max_chars: int = 20_000
    gemini_api_key: str = ""
    gemini_model: str = ""
    gemini_embed_model: str = ""

    spotify_client_id: str = ""
    spotify_client_secret: str = ""
    spotify_redirect_uri: str = ""
    secret_key: str = ""

    @property
    def database_url(self) -> URL:
        return URL.create("postgresql+asyncpg", "stash", self.postgres_password, self.postgres_host, 5432, self.postgres_db)


@cache
def get_settings() -> Settings:
    return Settings()
