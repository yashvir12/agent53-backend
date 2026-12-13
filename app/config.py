from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "sqlite:///./route53.db"
    SESSION_TTL_HOURS: int = 168
    SESSION_SHORT_TTL_HOURS: int = 12
    SEED_DEMO: bool = True
    DEMO_PASSWORD: str = "Route53Demo!23"
    COOKIE_SECURE: bool = False


settings = Settings()
