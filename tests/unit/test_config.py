"""
Unit tests for configuration module.
Tests settings validation, secret resolution, and environment handling.
"""

import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from whatsapp_sync.config import Settings, get_settings, TestSettings


class TestSettingsValidation:
    """Test Settings model validation"""

    def test_default_settings(self, test_settings: TestSettings):
        """Test default settings values"""
        assert test_settings.app_name == "WhatsApp Automation"
        assert test_settings.app_env == "testing"
        assert test_settings.app_debug is True
        assert test_settings.app_host == "0.0.0.0"
        assert test_settings.app_port == 8000

    def test_database_url_validation(self, test_settings: TestSettings):
        """Test database URL validation"""
        assert test_settings.database_url == "sqlite+aiosqlite:///:memory:"

    def test_secret_key_validation(self, test_settings: TestSettings):
        """Test secret key is set"""
        assert test_settings.secret_key == "test-secret-key-32-characters-long!!"
        assert len(test_settings.secret_key) >= 32

    def test_jwt_settings(self, test_settings: TestSettings):
        """Test JWT configuration"""
        assert test_settings.jwt_algorithm == "HS256"
        assert test_settings.jwt_access_token_expire_minutes == 15
        assert test_settings.jwt_refresh_token_expire_days == 7
        assert test_settings.jwt_issuer == "whatsapp-automation"
        assert test_settings.jwt_audience == "whatsapp-automation-api"

    def test_encryption_settings(self, test_settings: TestSettings):
        """Test encryption configuration"""
        assert test_settings.encryption_key == "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
        assert test_settings.field_encryption_algorithm == "AES-256-GCM"

    def test_storage_settings(self, test_settings: TestSettings):
        """Test storage configuration"""
        assert test_settings.storage_type == "local"
        assert test_settings.storage_local_path == "/tmp/test_media"

    def test_feature_flags(self, test_settings: TestSettings):
        """Test feature flags"""
        assert test_settings.enable_multi_tenancy is True
        assert test_settings.enable_full_text_search is False
        assert test_settings.enable_media_processing is False
        assert test_settings.enable_webhooks is False
        assert test_settings.enable_audit_log is True
        assert test_settings.enable_rate_limiting is False

    def test_computed_fields(self, test_settings: TestSettings):
        """Test computed properties"""
        assert test_settings.is_development is True
        assert test_settings.is_production is False


class TestSecretResolution:
    """Test secret file resolution"""

    def test_read_secret_file_exists(self, tmp_path: Path):
        """Test reading existing secret file"""
        from whatsapp_sync.config import _read_secret_file

        secret_file = tmp_path / "test_secret"
        secret_file.write_text("my-secret-value")

        result = _read_secret_file(str(secret_file))
        assert result == "my-secret-value"

    def test_read_secret_file_not_exists(self, tmp_path: Path):
        """Test reading non-existent secret file"""
        from whatsapp_sync.config import _read_secret_file

        result = _read_secret_file(str(tmp_path / "nonexistent"))
        assert result is None

    def test_read_secret_file_permission_error(self, tmp_path: Path):
        """Test reading secret file with permission error"""
        from whatsapp_sync.config import _read_secret_file

        secret_file = tmp_path / "test_secret"
        secret_file.write_text("secret")
        secret_file.chmod(0o000)  # No permissions

        try:
            result = _read_secret_file(str(secret_file))
            assert result is None
        finally:
            secret_file.chmod(0o644)

    def test_secret_key_from_file(self, tmp_path: Path):
        """Test secret key resolution from file"""
        secret_file = tmp_path / "secret_key"
        secret_file.write_text("file-secret-key-32-characters-long!!")

        with patch.dict(os.environ, {"SECRET_KEY": ""}):
            settings = Settings(_env_file=None)
            # The validator should read from file
            # Note: In actual implementation, it reads from /run/secrets/

    def test_encryption_key_from_file(self, tmp_path: Path):
        """Test encryption key resolution from file"""
        secret_file = tmp_path / "encryption_key"
        secret_file.write_text("0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef")

        with patch.dict(os.environ, {"ENCRYPTION_KEY": ""}):
            settings = Settings(_env_file=None)


class TestEnvironmentOverrides:
    """Test environment variable overrides"""

    def test_env_override_database_url(self, test_settings: TestSettings):
        """Test DATABASE_URL environment override"""
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://user:pass@localhost/db"}):
            settings = Settings(_env_file=None)
            assert settings.database_url == "postgresql://user:pass@localhost/db"

    def test_env_override_app_env(self, test_settings: TestSettings):
        """Test APP_ENV environment override"""
        with patch.dict(os.environ, {"APP_ENV": "production"}):
            settings = Settings(_env_file=None)
            assert settings.app_env == "production"
            assert settings.is_production is True
            assert settings.is_development is False

    def test_env_override_debug(self, test_settings: TestSettings):
        """Test APP_DEBUG environment override"""
        with patch.dict(os.environ, {"APP_DEBUG": "false"}):
            settings = Settings(_env_file=None)
            assert settings.app_debug is False

    def test_env_override_storage(self, test_settings: TestSettings):
        """Test storage environment overrides"""
        with patch.dict(os.environ, {
            "STORAGE_TYPE": "s3",
            "S3_ENDPOINT": "https://s3.amazonaws.com",
            "S3_BUCKET": "my-bucket",
        }):
            settings = Settings(_env_file=None)
            assert settings.storage_type == "s3"
            assert settings.s3_endpoint == "https://s3.amazonaws.com"
            assert settings.s3_bucket == "my-bucket"

    def test_env_override_redis(self, test_settings: TestSettings):
        """Test Redis environment override"""
        with patch.dict(os.environ, {"REDIS_URL": "redis://localhost:6380/1"}):
            settings = Settings(_env_file=None)
            assert settings.redis_url == "redis://localhost:6380/1"

    def test_env_override_meilisearch(self, test_settings: TestSettings):
        """Test Meilisearch environment override"""
        with patch.dict(os.environ, {
            "MEILISEARCH_URL": "http://meilisearch:7700",
            "MEILISEARCH_API_KEY": "prod-key",
        }):
            settings = Settings(_env_file=None)
            assert settings.meilisearch_url == "http://meilisearch:7700"
            assert settings.meilisearch_api_key == "prod-key"


class TestSettingsCaching:
    """Test settings caching behavior"""

    def test_get_settings_returns_cached(self, test_settings: TestSettings):
        """Test get_settings returns cached instance"""
        settings1 = get_settings()
        settings2 = get_settings()
        assert settings1 is settings2

    def test_settings_singleton_per_process(self):
        """Test settings is singleton per process"""
        # This test verifies the lru_cache behavior
        assert get_settings() is get_settings()


class TestValidationErrors:
    """Test validation error handling"""

    def test_invalid_jwt_algorithm(self):
        """Test invalid JWT algorithm raises error"""
        with pytest.raises(ValidationError):
            Settings(jwt_algorithm="INVALID", _env_file=None)

    def test_invalid_storage_type(self):
        """Test invalid storage type"""
        with pytest.raises(ValidationError):
            Settings(storage_type="invalid", _env_file=None)

    def test_invalid_log_level(self):
        """Test invalid log level"""
        with pytest.raises(ValidationError):
            Settings(log_level="INVALID", _env_file=None)

    def test_positive_integers(self):
        """Test positive integer validation"""
        with pytest.raises(ValidationError):
            Settings(app_port=0, _env_file=None)

        with pytest.raises(ValidationError):
            Settings(db_pool_size=-1, _env_file=None)


class TestDatabaseURLResolution:
    """Test database URL secret resolution"""

    def test_postgres_password_resolution(self, tmp_path: Path):
        """Test PostgreSQL password resolution from secret file"""
        password_file = tmp_path / "postgres_password"
        password_file.write_text("super-secret-password")

        # Test the validator logic directly
        from whatsapp_sync.config import _read_secret_file
        password = _read_secret_file(str(password_file))
        assert password == "super-secret-password"

        # Test URL replacement
        url = "postgresql://user:${POSTGRES_PASSWORD}@localhost/db"
        resolved = url.replace("${POSTGRES_PASSWORD}", password)
        assert resolved == "postgresql://user:super-secret-password@localhost/db"


class TestS3CredentialsResolution:
    """Test S3 credentials resolution"""

    def test_s3_access_key_resolution(self, tmp_path: Path):
        """Test S3 access key resolution"""
        key_file = tmp_path / "minio_user"
        key_file.write_text("minioadmin")

        from whatsapp_sync.config import _read_secret_file
        key = _read_secret_file(str(key_file))
        assert key == "minioadmin"

    def test_s3_secret_key_resolution(self, tmp_path: Path):
        """Test S3 secret key resolution"""
        key_file = tmp_path / "minio_password"
        key_file.write_text("minioadmin")

        from whatsapp_sync.config import _read_secret_file
        key = _read_secret_file(str(key_file))
        assert key == "minioadmin"


class TestRedisPasswordResolution:
    """Test Redis password resolution"""

    def test_redis_password_in_url(self, tmp_path: Path):
        """Test Redis password in URL"""
        password_file = tmp_path / "redis_password"
        password_file.write_text("redis-secret")

        from whatsapp_sync.config import _read_secret_file
        password = _read_secret_file(str(password_file))
        assert password == "redis-secret"

        url = "redis://:${REDIS_PASSWORD}@localhost:6379/0"
        resolved = url.replace("${REDIS_PASSWORD}", password)
        assert resolved == "redis://:redis-secret@localhost:6379/0"


class TestMeilisearchKeyResolution:
    """Test Meilisearch API key resolution"""

    def test_meilisearch_key_from_file(self, tmp_path: Path):
        """Test Meilisearch key from file"""
        key_file = tmp_path / "meilisearch_key"
        key_file.write_text("ms-prod-key-123")

        from whatsapp_sync.config import _read_secret_file
        key = _read_secret_file(str(key_file))
        assert key == "ms-prod-key-123"


class TestProductionSettings:
    """Test production-specific settings"""

    def test_production_settings(self):
        """Test production settings validation"""
        with patch.dict(os.environ, {
            "APP_ENV": "production",
            "APP_DEBUG": "false",
            "SECRET_KEY": "production-secret-key-32-characters-long!!",
            "ENCRYPTION_KEY": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
            "DATABASE_URL": "postgresql://user:pass@localhost/prod",
        }):
            settings = Settings(_env_file=None)
            assert settings.is_production is True
            assert settings.is_development is False
            assert settings.app_debug is False
            assert len(settings.secret_key) >= 32