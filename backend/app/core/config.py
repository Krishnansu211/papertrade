from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./papertrade.db"
    SECRET_KEY: str = "change-me"
    PRICE_PROVIDER: str = "yahoo"          # yahoo | simulated
    ENFORCE_MARKET_HOURS: bool = False
    START_CASH_PAISE: int = 100_000_000    # Rs 10,00,000

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
