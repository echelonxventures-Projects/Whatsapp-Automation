"""
Application settings using Pydantic Settings
Supports environment variables, .env files, and secret files
"""

import os
from pathlib import Path
from typing import Optional, List
from functools import lru_cache

from pydantic import Field, field_validator, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _read_secret_file(path: str) -> Optional[str]:
    """Read secret from file (for Docker secrets)"""
    if not path:
        return None
    try:
        with open(path, 'r') as f:
            return f.read().strip()
    except (FileNotFoundError, PermissionError):
        return None


class Settings(BaseSettings):
    """Application settings with validation"""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_nested_delimiter="__",
    )
    
    # =========================================================================
    # Application
    # =========================================================================
    app_name: str = "WhatsApp Automation"
    app_env: str = Field(default="development", validation_alias="APP_ENV")
    app_debug: bool = Field(default=True, validation_alias="APP_DEBUG")
    app_host: str = Field(default="0.0.0.0", validation_alias="APP_HOST")
    app_port: int = Field(default=8000, validation_alias="APP_PORT")
    app_workers: int = Field(default=4, validation_alias="APP_WORKERS")
    
    @computed_field
    @property
    def is_development(self) -> bool:
        return self.app_env.lower() == "development"
    
    @computed_field
    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"
    
    # =========================================================================
    # Database
    # =========================================================================
    database_url: str = Field(
        default="sqlite+aiosqlite:///./data/whatsapp_sync.db",
        validation_alias="DATABASE_URL"
    )
    db_pool_size: int = Field(default=10, validation_alias="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=20, validation_alias="DB_MAX_OVERFLOW")
    db_pool_timeout: int = Field(default=30, validation_alias="DB_POOL_TIMEOUT")
    db_pool_recycle: int = Field(default=3600, validation_alias="DB_POOL_RECYCLE")
    
    @field_validator("database_url", mode="before")
    @classmethod
    def _resolve_database_url(cls, v: str) -> str:
        """Resolve database URL from secret files if needed"""
        if v.startswith("postgresql") and "${POSTGRES_PASSWORD}" in v:
            # In production, password comes from secret file
            password = _read_secret_file("/run/secrets/postgres_password")
            if password:
                v = v.replace("${POSTGRES_PASSWORD}", password)
        return v
    
    # =========================================================================
    # Security & Authentication
    # =========================================================================
    secret_key: str = Field(
        default="",
        validation_alias="SECRET_KEY"
    )
    
    # Read from secret file if not set
    @field_validator("secret_key", mode="before")
    @classmethod
    def _resolve_secret_key(cls, v: str) -> str:
        if not v or v == "your-super-secret-key-change-in-production-min-32-chars":
            secret = _read_secret_file("/run/secrets/secret_key")
            if secret:
                return secret
        return v
    
    jwt_algorithm: str = Field(default="RS256", validation_alias="JWT_ALGORITHM")
    jwt_access_token_expire_minutes: int = Field(default=15, validation_alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES")
    jwt_refresh_token_expire_days: int = Field(default=7, validation_alias="JWT_REFRESH_TOKEN_EXPIRE_DAYS")
    jwt_issuer: str = Field(default="whatsapp-automation", validation_alias="JWT_ISSUER")
    jwt_audience: str = Field(default="whatsapp-automation-api", validation_alias="JWT_AUDIENCE")
    
    # OAuth2/OIDC
    oidc_provider_url: Optional[str] = Field(default=None, validation_alias="OIDC_PROVIDER_URL")
    oidc_client_id: Optional[str] = Field(default=None, validation_alias="OIDC_CLIENT_ID")
    oidc_client_secret: Optional[str] = Field(default=None, validation_alias="OIDC_CLIENT_SECRET")
    oidc_redirect_uri: str = Field(default="http://localhost:8000/auth/callback", validation_alias="OIDC_REDIRECT_URI")
    
    # API Keys
    api_key_prefix: str = Field(default="wa_", validation_alias="API_KEY_PREFIX")
    api_key_hash_algorithm: str = Field(default="sha256", validation_alias="API_KEY_HASH_ALGORITHM")
    
    # =========================================================================
    # Encryption
    # =========================================================================
    encryption_key: str = Field(
        default="",
        validation_alias="ENCRYPTION_KEY"
    )
    
    @field_validator("encryption_key", mode="before")
    @classmethod
    def _resolve_encryption_key(cls, v: str) -> str:
        if not v or v == "your-encryption-key-32-bytes-hex-encoded":
            secret = _read_secret_file("/run/secrets/encryption_key")
            if secret:
                return secret
        return v
    
    field_encryption_algorithm: str = Field(default="AES-256-GCM", validation_alias="FIELD_ENCRYPTION_ALGORITHM")
    
    # =========================================================================
    # Storage
    # =========================================================================
    storage_type: str = Field(default="s3", validation_alias="STORAGE_TYPE")
    storage_local_path: str = Field(default="./data/media", validation_alias="STORAGE_LOCAL_PATH")
    
    s3_endpoint: str = Field(default="http://localhost:9000", validation_alias="S3_ENDPOINT")
    s3_access_key: str = Field(default="", validation_alias="S3_ACCESS_KEY")
    s3_secret_key: str = Field(default="", validation_alias="S3_SECRET_KEY")
    s3_bucket: str = Field(default="whatsapp-media", validation_alias="S3_BUCKET")
    s3_region: str = Field(default="us-east-1", validation_alias="S3_REGION")
    s3_use_ssl: bool = Field(default=False, validation_alias="S3_USE_SSL")
    
    @field_validator("s3_access_key", mode="before")
    @classmethod
    def _resolve_s3_access_key(cls, v: str) -> str:
        if not v:
            secret = _read_secret_file("/run/secrets/minio_user")
            if secret:
                return secret
        return v
    
    @field_validator("s3_secret_key", mode="before")
    @classmethod
    def _resolve_s3_secret_key(cls, v: str) -> str:
        if not v:
            secret = _read_secret_file("/run/secrets/minio_password")
            if secret:
                return secret
        return v
    
    # =========================================================================
    # Observability
    # =========================================================================
    otel_exporter_otlp_endpoint: str = Field(default="http://localhost:4317", validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT")
    otel_exporter_otlp_insecure: bool = Field(default=True, validation_alias="OTEL_EXPORTER_OTLP_INSECURE")
    otel_service_name: str = Field(default="whatsapp-automation", validation_alias="OTEL_SERVICE_NAME")
    otel_resource_attributes: str = Field(default="", validation_alias="OTEL_RESOURCE_ATTRIBUTES")
    
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")
    log_format: str = Field(default="json", validation_alias="LOG_FORMAT")
    log_output: str = Field(default="stdout", validation_alias="LOG_OUTPUT")
    
    metrics_enabled: bool = Field(default=True, validation_alias="METRICS_ENABLED")
    metrics_port: int = Field(default=9090, validation_alias="METRICS_PORT")
    
    tracing_enabled: bool = Field(default=True, validation_alias="TRACING_ENABLED")
    tracing_sample_rate: float = Field(default=1.0, validation_alias="TRACING_SAMPLE_RATE")
    
    # =========================================================================
    # Message Queue
    # =========================================================================
    redis_url: str = Field(default="redis://localhost:6379/0", validation_alias="REDIS_URL")
    
    @field_validator("redis_url", mode="before")
    @classmethod
    def _resolve_redis_url(cls, v: str) -> str:
        if "${REDIS_PASSWORD}" in v:
            password = _read_secret_file("/run/secrets/redis_password")
            if password:
                v = v.replace("${REDIS_PASSWORD}", password)
        return v
    
    # =========================================================================
    # Feature Flags
    # =========================================================================
    enable_multi_tenancy: bool = Field(default=True, validation_alias="ENABLE_MULTI_TENANCY")
    enable_full_text_search: bool = Field(default=True, validation_alias="ENABLE_FULL_TEXT_SEARCH")
    enable_media_processing: bool = Field(default=True, validation_alias="ENABLE_MEDIA_PROCESSING")
    enable_webhooks: bool = Field(default=True, validation_alias="ENABLE_WEBHOOKS")
    enable_audit_log: bool = Field(default=True, validation_alias="ENABLE_AUDIT_LOG")
    enable_rate_limiting: bool = Field(default=True, validation_alias="ENABLE_RATE_LIMITING")
    
    # =========================================================================
    # External Integrations
    # =========================================================================
    whatsapp_business_api_url: Optional[str] = Field(default=None, validation_alias="WHATSAPP_BUSINESS_API_URL")
    whatsapp_business_api_token: Optional[str] = Field(default=None, validation_alias="WHATSAPP_BUSINESS_API_TOKEN")
    
    telegram_bot_token: Optional[str] = Field(default=None, validation_alias="TELEGRAM_BOT_TOKEN")
    
    smtp_host: Optional[str] = Field(default=None, validation_alias="SMTP_HOST")
    smtp_port: int = Field(default=587, validation_alias="SMTP_PORT")
    smtp_user: Optional[str] = Field(default=None, validation_alias="SMTP_USER")
    smtp_password: Optional[str] = Field(default=None, validation_alias="SMTP_PASSWORD")
    smtp_from: str = Field(default="noreply@whatsapp-automation.local", validation_alias="SMTP_FROM")
    
    # =========================================================================
    # Meilisearch
    # =========================================================================
    meilisearch_url: str = Field(default="http://localhost:7700", validation_alias="MEILISEARCH_URL")
    meilisearch_api_key: str = Field(default="", validation_alias="MEILISEARCH_API_KEY")
    
    @field_validator("meilisearch_api_key", mode="before")
    @classmethod
    def _resolve_meilisearch_key(cls, v: str) -> str:
        if not v:
            secret = _read_secret_file("/run/secrets/meilisearch_key")
            if secret:
                return secret
        return v


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance"""
    return Settings()


# Export for convenience
settings = get_settings()
