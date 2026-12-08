"""
config settings
"""

# from pydantic import BaseSettings
from ctypes import DEFAULT_MODE
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import find_dotenv



class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=find_dotenv(),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        validate_default=False,
    )
    
    APP_NAME: str = "AI ChatKit"
    DEBUG: bool = True
    DATABASE_URL: str | None = None
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    DEV: bool = True
    
    DEEPSEEK_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    OPENAI_BASE_URL: str | None = None
    OLLAMA_BASE_URL: str | None = None
    OLLAMA_MODEL: str | None = None
    
    DEFAULT_MODEL: str | None = None
    
    EMBEDDING_MODEL: str | None = None
    
    CHROMA_PATH: str | None = None

    # comma-separated origins allowed to call the API
    SHOP_NAME: str = "Shop"
    # abuse / cost protection (per customer; login endpoints are per IP)
    CHAT_RATE_PER_MIN: int = 20
    CHAT_DAILY_LIMIT: int = 200
    LOGIN_RATE_PER_MIN: int = 10
    LOG_RETENTION_DAYS: int = 90  # 0 = keep forever
    ADMIN_PASSWORD: str | None = None
    CHAT_JWT_SECRET: str | None = None
    ALLOW_DEV_LOGIN: bool = False
    SUPER_ADMIN_PASSWORD: str | None = None  # operator console (/admin/super): create shops, domains, quotas. Unset = disabled
    ALLOW_GUEST: bool = True  # anonymous visitors may chat (no order/profile data); False = login required
    GUEST_PER_IP_HOUR: int = 20  # new anonymous identities one IP may mint per hour (each gets its own chat limits)

    # hours a product's stock number counts as confirmed (CSV upload / owner entry refreshes it). 0 = always trust.
    STOCK_FRESH_HOURS: int = 0
    CONNECTOR_SYNC_MINUTES: int = 60  # platform connectors re-sync this often; 0 = manual only
    WEB_REFRESH_HOURS: int = 24  # web sources re-read this often; 0 = manual only
    # staff alerts on handoff (set any)
    TELEGRAM_BOT_TOKEN: str | None = None
    TELEGRAM_CHAT_ID: str | None = None
    HANDOFF_WEBHOOK_URL: str | None = None
    # channels
    FB_VERIFY_TOKEN: str | None = None
    FB_APP_SECRET: str | None = None
    FB_PAGE_TOKEN: str | None = None
    ZALO_APP_ID: str | None = None
    ZALO_OA_SECRET: str | None = None
    ZALO_OA_ACCESS_TOKEN: str | None = None

    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:3001"
    
    def is_dev(self):
        return self.DEV



settings = Settings()