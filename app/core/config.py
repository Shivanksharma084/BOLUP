"""Application configuration using Pydantic Settings."""

import secrets
from functools import lru_cache
from typing import List, Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=True, extra="ignore"
    )

    # --- Application ---
    APP_NAME: str = "Bol UP"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # --- Database ---
    POSTGRES_SERVER: str = "db"
    POSTGRES_USER: str = "bolup"
    POSTGRES_PASSWORD: str = "bolup_password"
    POSTGRES_DB: str = "bolup"
    DATABASE_URL: str = "postgresql+asyncpg://bolup:bolup_password@db:5432/bolup"
    SYNC_DATABASE_URL: str = "postgresql+psycopg2://bolup:bolup_password@db:5432/bolup"

    # --- Redis ---
    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: str = "redis_password"
    REDIS_URL: str = "redis://:redis_password@redis:6379/0"

    # --- Celery ---
    CELERY_BROKER_URL: str = "redis://:redis_password@redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://:redis_password@redis:6379/1"

    # --- LLM Providers ---
    ANTHROPIC_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    LLM_PROVIDER: str = "anthropic"
    LLM_MODEL: str = "claude-3-haiku-20240307"
    ROUTER_MODEL: str = "gpt-4o-mini"
    LLM_TEMPERATURE: float = 0.0

    # --- ASR (Speech-to-Text) ---
    ASR_PROVIDER: str = "faster-whisper"
    WHISPER_MODEL_SIZE: str = "base"
    BHASHINI_ASR_API_KEY: Optional[str] = None
    BHASHINI_ASR_ENDPOINT: Optional[str] = None
    AI4BHARAT_ASR_API_KEY: Optional[str] = None
    AI4BHARAT_ASR_ENDPOINT: Optional[str] = None

    # --- TTS (Text-to-Speech) ---
    TTS_PROVIDER: str = "edge-tts"
    EDGE_TTS_HINDI_VOICE: str = "hi-IN-SwaraNeural"
    EDGE_TTS_BHOJPURI_VOICE: str = "hi-IN-SwaraNeural"
    EDGE_TTS_AWADHI_VOICE: str = "hi-IN-SwaraNeural"
    BHASHINI_TTS_API_KEY: Optional[str] = None
    BHASHINI_TTS_ENDPOINT: Optional[str] = None
    AI4BHARAT_TTS_API_KEY: Optional[str] = None
    AI4BHARAT_TTS_ENDPOINT: Optional[str] = None

    # --- Dialect Processing ---
    DIALECT_CONFIDENCE_THRESHOLD: float = 0.7
    INTENT_CONFIDENCE_THRESHOLD: float = 0.75
    MAX_CLARIFICATION_TURNS: int = 2

    # --- Mock Government Service ---
    MOCK_GOV_URL: str = "http://mock-gov:8001"

    # --- Telephony (Twilio) ---
    TWILIO_ACCOUNT_SID: Optional[str] = None
    TWILIO_AUTH_TOKEN: Optional[str] = None
    TWILIO_PHONE_NUMBER: Optional[str] = None
    TWILIO_WHATSAPP_NUMBER: Optional[str] = None

    # --- Telephony (Exotel) ---
    EXOTEL_SID: Optional[str] = None
    EXOTEL_TOKEN: Optional[str] = None
    EXOTEL_NUMBER: Optional[str] = None
    EXOTEL_API_ENDPOINT: Optional[str] = None

    # --- WhatsApp (Meta Cloud API) ---
    WHATSAPP_ACCESS_TOKEN: Optional[str] = None
    WHATSAPP_PHONE_NUMBER_ID: Optional[str] = None
    WHATSAPP_BUSINESS_ACCOUNT_ID: Optional[str] = None
    WHATSAPP_VERIFY_TOKEN: Optional[str] = None

    # --- SMS ---
    SMS_PROVIDER: str = "twilio"
    MSG91_AUTH_KEY: Optional[str] = None
    MSG91_TEMPLATE_ID: Optional[str] = None

    # --- Security ---
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:8080",
        "http://localhost:8000",
    ]
    BCRYPT_ROUNDS: int = 12

    # --- Privacy & Consent ---
    CONSENT_MESSAGE_HINDI: str = "यह कॉल AI द्वारा प्रोसेस की जा सकती है।"
    CONSENT_MESSAGE_BHOJPURI: str = "ई कॉल AI से प्रोसेस हो सकेला।"
    CONSENT_MESSAGE_AWADHI: str = "ई कॉल AI द्वारे प्रोसेस होई सकेला।"
    AUDIO_RETENTION_HOURS: int = 0
    REDACT_PII_IN_TRANSCRIPTS: bool = True

    # --- Benchmark / Evaluation ---
    BENCHMARK_DATA_DIR: str = "./data/benchmark"
    WER_REPORT_OUTPUT_DIR: str = "./reports/wer"

    # --- Monitoring ---
    PROMETHEUS_METRICS_PORT: int = 9090
    ENABLE_TRACING: bool = False
    JAEGER_ENDPOINT: Optional[str] = None

    # --- Feature Flags ---
    ENABLE_TELEPHONY: bool = True
    ENABLE_WHATSAPP: bool = True
    ENABLE_WEB_DEMO: bool = True
    ENABLE_DIALECT_BENCHMARK: bool = True
    MOCK_MODE: bool = False

    @property
    def is_development(self) -> bool:
        return self.APP_ENV == "development"

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
