import os
from functools import lru_cache
from typing import List
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Environment-driven configuration for LeadHunter AI SaaS."""

    APP_NAME: str = os.getenv("APP_NAME", "LeadHunter AI")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    API_V1_PREFIX: str = "/api/v1"

    # Safety default: dry-run enabled unless explicitly disabled
    DRY_RUN: bool = os.getenv("DRY_RUN", "true").lower() == "true"

    # Security
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "dev-insecure-secret-change-in-production-leadhunter")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120"))
    ENCRYPTION_KEY: str = os.getenv("ENCRYPTION_KEY", "")

    # CORS
    CORS_ORIGINS_RAW: str = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:8000")

    @property
    def CORS_ORIGINS(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS_RAW.split(",") if o.strip()]

    # Database & Redis
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./leadhunter_saas.db")
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # External Providers
    SERPAPI_KEY: str = os.getenv("SERPAPI_KEY", "")
    GOOGLE_PLACES_API_KEY: str = os.getenv("GOOGLE_PLACES_API_KEY", "")
    MAX_LEADS_PER_SEARCH: int = int(os.getenv("MAX_LEADS", "100"))

    OPENROUTER_API_KEY: str = os.getenv("OPENROUTER_API_KEY", "")
    OPENROUTER_MODEL: str = os.getenv("OPENROUTER_MODEL", "google/gemini-2.0-flash-001")
    OPENROUTER_BASE_URL: str = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")

    SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "465"))
    SMTP_USE_SSL: bool = os.getenv("SMTP_USE_SSL", "true").lower() == "true"
    SENDER_EMAIL: str = os.getenv("SENDER_EMAIL", "")
    GMAIL_APP_PASSWORD: str = os.getenv("GMAIL_APP_PASSWORD", "")

    WHATSAPP_API_VERSION: str = os.getenv("WHATSAPP_API_VERSION", "v21.0")
    WHATSAPP_TOKEN: str = os.getenv("WHATSAPP_TOKEN", "")
    WHATSAPP_PHONE_ID: str = os.getenv("WHATSAPP_PHONE_ID", "")
    WHATSAPP_WEBHOOK_VERIFY_TOKEN: str = os.getenv("WHATSAPP_WEBHOOK_VERIFY_TOKEN", "")
    WHATSAPP_APP_SECRET: str = os.getenv("WHATSAPP_APP_SECRET", "")

    MAX_EMAILS_PER_HOUR: int = int(os.getenv("MAX_EMAILS_PER_HOUR", "10"))
    MAX_WHATSAPP_PER_HOUR: int = int(os.getenv("MAX_WHATSAPP_PER_HOUR", "20"))
    DEMO_BASE_URL: str = os.getenv("DEMO_BASE_URL", "http://127.0.0.1:8000/preview")

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")


@lru_cache()
def get_settings() -> Settings:
    cfg = Settings()
    if cfg.ENVIRONMENT.lower() == "production" and cfg.JWT_SECRET_KEY.startswith("dev-insecure-"):
        raise RuntimeError("JWT_SECRET_KEY must be set to a strong secret in production.")
    return cfg


settings = get_settings()
