from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = 'Sales Intelligence Automator'
    MODEL_NAME: str
    GEMINI_API_KEY: str
    # Created automatically on startup; defaults to <project root>/sqlite.db.
    DB_PATH: str = str(Path(__file__).resolve().parents[2] / 'sqlite.db')
    DEBUG: bool = False

    model_config = SettingsConfigDict(env_file='.env', extra='ignore')


settings = Settings()
