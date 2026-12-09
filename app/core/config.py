from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = 'Sales Intelligence Automator'
    MODEL_NAME: str
    GEMINI_API_KEY: str
    DEBUG: bool = False

    model_config = SettingsConfigDict(env_file='.env', extra='ignore')


settings = Settings()
