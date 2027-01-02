from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///data/netsentinel.db"
    redis_url: str = ""
    model_dir: str = "artifacts/models"
    lake_dir: str = "data/lake"
    api_key: str = ""
    compact_demo: bool = False
    demo_mode: bool = True
    max_events: int = 20000


settings = Settings()
