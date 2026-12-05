from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    database_url: str = 'sqlite:///./construction.db'
    jwt_secret: str = 'CHANGE_ME_IN_PRODUCTION'
    cors_origin: str = 'http://localhost:5173'
    seed_demo: bool = False
    tax_rate: float = 0.0825
    quote_expiry_days: int = 30

settings = Settings()
