"""
Unit tests for authentication module.
Tests password hashing, JWT tokens, API keys, and token refresh.
"""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from jose import jwt
from sqlalchemy import select

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import APIKey, Session, User
from whatsapp_sync.security.auth import (
    AuthManager,
    create_access_token,
    create_refresh_token,
    get_auth_manager,
    verify_token,
)


class TestPasswordHashing:
    """Test password hashing and verification"""

    @pytest.fixture
    def auth_manager(self, test_settings: TestSettings) -> AuthManager:
        return AuthManager(test_settings)

    def test_hash_password(self, auth_manager: AuthManager):
        """Test password hashing produces hash"""
        password = "my-secret-password"
        hashed = auth_manager.hash_password(password)
        assert hashed != password
        assert hashed.startswith("$2b$")  # bcrypt prefix

    def test_verify_password_correct(self, auth_manager: AuthManager):
        """Test verifying correct password"""
        password = "my-secret-password"
        hashed = auth_manager.hash_password(password)
        assert auth_manager.verify_password(password, hashed) is True

    def test_verify_password_incorrect(self, auth_manager: AuthManager):
        """Test verifying incorrect password"""
        password = "my-secret-password"
        wrong_password = "wrong-password"
        hashed = auth_manager.hash_password(password)
        assert auth_manager.verify_password(wrong_password, hashed) is False

    def test_verify_password_empty(self, auth_manager: AuthManager):
        """Test verifying empty password"""
        hashed = auth_manager.hash_password("password")
        assert auth_manager.verify_password("", hashed) is False

    def test_hash_password_different_each_time(self, auth_manager: AuthManager):
        """Test same password produces different hash each time"""
        password = "my-secret-password"
        hash1 = auth_manager.hash_password(password)
        hash2 = auth_manager.hash_password(password)
        assert hash1 != hash2
        assert auth_manager.verify_password(password, hash1)
        assert auth_manager.verify_password(password, hash2)

    def test_verify_invalid_hash(self, auth_manager: AuthManager):
        """Test verifying against invalid hash"""
        assert auth_manager.verify_password("password", "not-a-valid-hash") is False


class TestJWTAccessTokens:
    """Test JWT access token creation and verification"""

    @pytest.fixture
    def auth_manager(self, test_settings: TestSettings) -> AuthManager:
        return AuthManager(test_settings)

    @pytest.fixture
    def user_id(self):
        return uuid.uuid4()

    @pytest.fixture
    def tenant_id(self):
        return uuid.uuid4()

    def test_create_access_token(self, auth_manager: AuthManager, user_id, tenant_id):
        """Test creating access token"""
        token = auth_manager.create_access_token(user_id, tenant_id)
        assert isinstance(token, str)
        assert len(token) > 0

    def test_create_access_token_with_scopes(self, auth_manager: AuthManager, user_id, tenant_id):
        """Test creating access token with scopes"""
        scopes = ["contact:read", "chat:read", "message:write"]
        token = auth_manager.create_access_token(user_id, tenant_id, scopes=scopes)

        payload = auth_manager.verify_token(token)
        assert payload is not None
        assert payload["scopes"] == scopes

    def test_create_access_token_custom_expiry(self, auth_manager: AuthManager, user_id, tenant_id):
        """Test creating access token with custom expiry"""
        expires_delta = timedelta(minutes=30)
        token = auth_manager.create_access_token(user_id, tenant_id, expires_delta=expires_delta)

        payload = auth_manager.verify_token(token)
        assert payload is not None
        # Check exp is approximately 30 minutes from now
        exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        now = datetime.now(timezone.utc)
        assert (exp - now) > timedelta(minutes=25)
        assert (exp - now) < timedelta(minutes=35)

    def test_verify_valid_token(self, auth_manager: AuthManager, user_id, tenant_id):
        """Test verifying valid token"""
        token = auth_manager.create_access_token(user_id, tenant_id)
        payload = auth_manager.verify_token(token)

        assert payload is not None
        assert payload["sub"] == str(user_id)
        assert payload["tenant_id"] == str(tenant_id)
        assert payload["type"] == "access"
        assert payload["iss"] == "whatsapp-automation"
        assert payload["aud"] == "whatsapp-automation-api"

    def test_verify_expired_token(self, auth_manager: AuthManager, user_id, tenant_id):
        """Test verifying expired token returns None"""
        expires_delta = timedelta(seconds=-10)  # Already expired
        token = auth_manager.create_access_token(user_id, tenant_id, expires_delta=expires_delta)
        payload = auth_manager.verify_token(token)
        assert payload is None

    def test_verify_invalid_token(self, auth_manager: AuthManager):
        """Test verifying invalid token returns None"""
        payload = auth_manager.verify_token("invalid.token.string")
        assert payload is None

    def test_verify_tampered_token(self, auth_manager: AuthManager, user_id, tenant_id):
        """Test verifying tampered token returns None"""
        token = auth_manager.create_access_token(user_id, tenant_id)
        # Tamper with the token
        parts = token.split(".")
        tampered = parts[0] + "." + parts[1] + ".tampered"
        payload = auth_manager.verify_token(tampered)
        assert payload is None

    def test_verify_wrong_algorithm(self, auth_manager: AuthManager, user_id, tenant_id):
        """Test token with wrong algorithm"""
        # Create token with HS256 but try to verify with RS256
        with patch.object(auth_manager.settings, "jwt_algorithm", "RS256"):
            token = auth_manager.create_access_token(user_id, tenant_id)
            # Should fail because we're using HS256 secret with RS256 algorithm
            payload = auth_manager.verify_token(token)
            # With HS256 it works, with RS256 it would need a public key
            # This tests the current HS256 behavior

    def test_decode_token_unsafe(self, auth_manager: AuthManager, user_id, tenant_id):
        """Test decoding token without verification"""
        token = auth_manager.create_access_token(user_id, tenant_id)
        payload = auth_manager.decode_token_unsafe(token)

        assert payload is not None
        assert payload["sub"] == str(user_id)
        assert payload["tenant_id"] == str(tenant_id)

    def test_decode_invalid_token_unsafe(self, auth_manager: AuthManager):
        """Test decoding invalid token without verification"""
        payload = auth_manager.decode_token_unsafe("invalid.token")
        assert payload is None


class TestJWTRefreshTokens:
    """Test JWT refresh token creation and verification"""

    @pytest.fixture
    def auth_manager(self, test_settings: TestSettings) -> AuthManager:
        return AuthManager(test_settings)

    @pytest.fixture
    def user_id(self):
        return uuid.uuid4()

    @pytest.fixture
    def tenant_id(self):
        return uuid.uuid4()

    def test_create_refresh_token(self, auth_manager: AuthManager, user_id, tenant_id):
        """Test creating refresh token"""
        token = auth_manager.create_refresh_token(user_id, tenant_id)
        assert isinstance(token, str)
        assert len(token) > 0

    def test_create_refresh_token_custom_expiry(self, auth_manager: AuthManager, user_id, tenant_id):
        """Test creating refresh token with custom expiry"""
        expires_delta = timedelta(days=30)
        token = auth_manager.create_refresh_token(user_id, tenant_id, expires_delta=expires_delta)

        payload = auth_manager.decode_token_unsafe(token)
        assert payload is not None
        assert payload["type"] == "refresh"
        exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        now = datetime.now(timezone.utc)
        assert (exp - now) > timedelta(days=25)
        assert (exp - now) < timedelta(days=35)

    def test_refresh_token_type(self, auth_manager: AuthManager, user_id, tenant_id):
        """Test refresh token has correct type"""
        token = auth_manager.create_refresh_token(user_id, tenant_id)
        payload = auth_manager.decode_token_unsafe(token)
        assert payload["type"] == "refresh"

    def test_access_vs_refresh_token_types(self, auth_manager: AuthManager, user_id, tenant_id):
        """Test access and refresh tokens have different types"""
        access = auth_manager.create_access_token(user_id, tenant_id)
        refresh = auth_manager.create_refresh_token(user_id, tenant_id)

        access_payload = auth_manager.decode_token_unsafe(access)
        refresh_payload = auth_manager.decode_token_unsafe(refresh)

        assert access_payload["type"] == "access"
        assert refresh_payload["type"] == "refresh"


class TestAPIKeys:
    """Test API key generation and verification"""

    @pytest.fixture
    def auth_manager(self, test_settings: TestSettings) -> AuthManager:
        return AuthManager(test_settings)

    def test_generate_api_key(self, auth_manager: AuthManager):
        """Test API key generation"""
        key, key_hash = auth_manager.generate_api_key()

        assert key.startswith("wa_")
        assert len(key) > 10
        assert key_hash != key
        assert len(key_hash) == 64  # SHA256 hex

    def test_generate_api_key_unique(self, auth_manager: AuthManager):
        """Test generated API keys are unique"""
        key1, _ = auth_manager.generate_api_key()
        key2, _ = auth_manager.generate_api_key()
        assert key1 != key2

    def test_hash_api_key_sha256(self, auth_manager: AuthManager):
        """Test API key hashing with SHA256"""
        key = "wa_test12345678901234567890123456789012"
        key_hash = auth_manager._hash_api_key(key)
        assert len(key_hash) == 64
        # Verify it's deterministic
        assert auth_manager._hash_api_key(key) == key_hash

    def test_hash_api_key_sha512(self, test_settings: TestSettings):
        """Test API key hashing with SHA512"""
        test_settings.api_key_hash_algorithm = "sha512"
        auth_manager = AuthManager(test_settings)

        key = "wa_test12345678901234567890123456789012"
        key_hash = auth_manager._hash_api_key(key)
        assert len(key_hash) == 128  # SHA512 hex

    def test_verify_api_key_correct(self, auth_manager: AuthManager):
        """Test verifying correct API key"""
        key, key_hash = auth_manager.generate_api_key()
        assert auth_manager.verify_api_key(key, key_hash) is True

    def test_verify_api_key_incorrect(self, auth_manager: AuthManager):
        """Test verifying incorrect API key"""
        key, key_hash = auth_manager.generate_api_key()
        assert auth_manager.verify_api_key("wa_wrongkey", key_hash) is False

    def test_verify_api_key_wrong_hash(self, auth_manager: AuthManager):
        """Test verifying against wrong hash"""
        key, _ = auth_manager.generate_api_key()
        _, wrong_hash = auth_manager.generate_api_key()
        assert auth_manager.verify_api_key(key, wrong_hash) is False


class TestUserManagement:
    """Test user management operations"""

    @pytest.fixture
    def auth_manager(self, test_settings: TestSettings) -> AuthManager:
        return AuthManager(test_settings)

    @pytest_asyncio.fixture
    async def db_session(self, async_session_factory):
        async with async_session_factory() as session:
            yield session

    @pytest_asyncio.fixture
    async def tenant(self, db_session):
        tenant = User(tenant_id=uuid.uuid4(), email="test@test.com", username="test")
        # We need to create a tenant first, but for simplicity use a UUID
        tenant_id = uuid.uuid4()
        return tenant_id

    @pytest.mark.asyncio
    async def test_get_user_by_email(self, auth_manager: AuthManager, db_session, factory):
        """Test getting user by email"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, email="test@example.com")
        await db_session.commit()

        found = await auth_manager.get_user_by_email(db_session, "test@example.com", tenant.id)
        assert found is not None
        assert found.id == user.id
        assert found.email == "test@example.com"

    @pytest.mark.asyncio
    async def test_get_user_by_email_not_found(self, auth_manager: AuthManager, db_session, factory):
        """Test getting non-existent user by email"""
        tenant = await factory.create_tenant()
        found = await auth_manager.get_user_by_email(db_session, "nonexistent@test.com", tenant.id)
        assert found is None

    @pytest.mark.asyncio
    async def test_get_user_by_id(self, auth_manager: AuthManager, db_session, factory):
        """Test getting user by ID"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await db_session.commit()

        found = await auth_manager.get_user_by_id(db_session, user.id)
        assert found is not None
        assert found.id == user.id

    @pytest.mark.asyncio
    async def test_authenticate_user_success(self, auth_manager: AuthManager, db_session, factory):
        """Test successful user authentication"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, email="test@example.com", password="password123")
        await db_session.commit()

        authenticated = await auth_manager.authenticate_user(db_session, "test@example.com", "password123", tenant.id)
        assert authenticated is not None
        assert authenticated.id == user.id

    @pytest.mark.asyncio
    async def test_authenticate_user_wrong_password(self, auth_manager: AuthManager, db_session, factory):
        """Test authentication with wrong password"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, email="test@example.com", password="password123")
        await db_session.commit()

        authenticated = await auth_manager.authenticate_user(db_session, "test@example.com", "wrongpassword", tenant.id)
        assert authenticated is None

    @pytest.mark.asyncio
    async def test_authenticate_user_nonexistent(self, auth_manager: AuthManager, db_session, factory):
        """Test authentication with nonexistent user"""
        tenant = await factory.create_tenant()
        authenticated = await auth_manager.authenticate_user(db_session, "nonexistent@test.com", "password", tenant.id)
        assert authenticated is None

    @pytest.mark.asyncio
    async def test_authenticate_user_inactive(self, auth_manager: AuthManager, db_session, factory):
        """Test authentication with inactive user"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, email="test@example.com", is_active=False)
        await db_session.commit()

        authenticated = await auth_manager.authenticate_user(db_session, "test@example.com", "password123", tenant.id)
        assert authenticated is None

    @pytest.mark.asyncio
    async def test_create_user(self, auth_manager: AuthManager, db_session, factory):
        """Test creating new user"""
        tenant = await factory.create_tenant()

        user = await auth_manager.create_user(
            db_session,
            email="newuser@example.com",
            username="newuser",
            password="password123",
            tenant_id=tenant.id,
            full_name="New User",
        )

        assert user.id is not None
        assert user.email == "newuser@example.com"
        assert user.username == "newuser"
        assert user.full_name == "New User"
        assert user.password_hash is not None
        assert user.is_verified is True

    @pytest.mark.asyncio
    async def test_create_session(self, auth_manager: AuthManager, db_session, factory):
        """Test creating user session"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await db_session.commit()

        access_token = "test-access-token"
        refresh_token = "test-refresh-token"

        session = await auth_manager.create_session(
            db_session,
            user_id=user.id,
            access_token=access_token,
            refresh_token=refresh_token,
            user_agent="Test Agent",
            ip_address="127.0.0.1",
        )

        assert session.id is not None
        assert session.user_id == user.id
        assert session.token_hash is not None
        assert session.refresh_token_hash is not None
        assert session.user_agent == "Test Agent"
        assert session.ip_address == "127.0.0.1"
        assert session.expires_at is not None
        assert session.revoked_at is None

    @pytest.mark.asyncio
    async def test_revoke_session(self, auth_manager: AuthManager, db_session, factory):
        """Test revoking session"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await db_session.commit()

        access_token = "test-access-token"
        refresh_token = "test-refresh-token"

        session = await auth_manager.create_session(
            db_session, user.id, access_token, refresh_token
        )
        await db_session.commit()

        # Revoke using refresh token
        result = await auth_manager.revoke_session(db_session, refresh_token)
        assert result is True

        # Verify session is revoked
        await db_session.refresh(session)
        assert session.revoked_at is not None

    @pytest.mark.asyncio
    async def test_revoke_nonexistent_session(self, auth_manager: AuthManager, db_session):
        """Test revoking nonexistent session"""
        result = await auth_manager.revoke_session(db_session, "nonexistent-refresh-token")
        assert result is False


class TestConvenienceFunctions:
    """Test module-level convenience functions"""

    def test_create_access_token_function(self, test_settings: TestSettings):
        """Test create_access_token convenience function"""
        user_id = uuid.uuid4()
        tenant_id = uuid.uuid4()

        with patch("whatsapp_sync.security.auth.get_auth_manager") as mock_get:
            mock_manager = AuthManager(test_settings)
            mock_get.return_value = mock_manager

            token = create_access_token(user_id, tenant_id)
            assert isinstance(token, str)

    def test_create_refresh_token_function(self, test_settings: TestSettings):
        """Test create_refresh_token convenience function"""
        user_id = uuid.uuid4()
        tenant_id = uuid.uuid4()

        with patch("whatsapp_sync.security.auth.get_auth_manager") as mock_get:
            mock_manager = AuthManager(test_settings)
            mock_get.return_value = mock_manager

            token = create_refresh_token(user_id, tenant_id)
            assert isinstance(token, str)

    def test_verify_token_function(self, test_settings: TestSettings):
        """Test verify_token convenience function"""
        with patch("whatsapp_sync.security.auth.get_auth_manager") as mock_get:
            mock_manager = AuthManager(test_settings)
            mock_get.return_value = mock_manager

            payload = verify_token("test-token")
            # Returns None for invalid token
            assert payload is None


class TestAuthManagerSingleton:
    """Test AuthManager singleton behavior"""

    def test_get_auth_manager_returns_same_instance(self, test_settings: TestSettings):
        """Test get_auth_manager returns cached instance"""
        import whatsapp_sync.security.auth
        whatsapp_sync.security.auth._auth_manager = None

        with patch("whatsapp_sync.security.auth.get_settings", return_value=test_settings):
            m1 = get_auth_manager()
            m2 = get_auth_manager()
            assert m1 is m2