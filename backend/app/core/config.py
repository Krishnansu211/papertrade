from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "PaperTrade API"
    APP_VERSION: str = "0.4.0"
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"   # comma separated
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_MINUTES: int = 30
    REFRESH_TOKEN_DAYS: int = 7
    DATABASE_URL: str = "sqlite:///./papertrade.db"
    SECRET_KEY: str = "change-me"
    BCRYPT_ROUNDS: int = 12
    PRICE_PROVIDER: str = "yahoo"  # yahoo | simulated
    NAV_PROVIDER: str = "mfapi"            # mfapi | simulated (simulated is for offline demos only)        
    PRICE_REFRESH_SECONDS: int = 15
    SCHEDULER_ENABLED: bool = True
    ENFORCE_MARKET_HOURS: bool = False
    START_CASH_PAISE: int = 100_000_000    # Rs 10,00,000

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
