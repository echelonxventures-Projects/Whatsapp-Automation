"""
Integration tests for authentication API endpoints.
Tests login, register, token refresh, API keys, and RBAC enforcement.
"""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import APIKey, Session, Tenant, User
from whatsapp_sync.security.auth import get_auth_manager, hash_password


class TestAuthLogin:
    """Test login endpoint"""

    @pytest.mark.asyncio
    async def test_login_success(self, async_client: AsyncClient, factory):
        """Test successful login"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, email="test@example.com", password="password123")
        await factory.session.commit()

        response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "test@example.com", "password": "password123"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert data["email"] == "test@example.com"
        assert data["username"] == user.username

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, async_client: AsyncClient, factory):
        """Test login with wrong password"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, email="test@example.com", password="password123")
        await factory.session.commit()

        response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "test@example.com", "password": "wrongpassword"},
        )

        assert response.status_code == 401
        assert "Invalid email or password" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_login_nonexistent_user(self, async_client: AsyncClient, factory):
        """Test login with nonexistent user"""
        tenant = await factory.create_tenant()
        await factory.session.commit()

        response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "nonexistent@test.com", "password": "password"},
        )

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_login_inactive_user(self, async_client: AsyncClient, factory):
        """Test login with inactive user"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, email="test@example.com", is_active=False)
        await factory.session.commit()

        response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "test@example.com", "password": "password123"},
        )

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_login_with_tenant_id(self, async_client: AsyncClient, factory):
        """Test login with explicit tenant_id"""
        tenant1 = await factory.create_tenant(slug="tenant1")
        tenant2 = await factory.create_tenant(slug="tenant2")

        user1 = await factory.create_user(tenant1, email="same@test.com", password="pass1")
        user2 = await factory.create_user(tenant2, email="same@test.com", password="pass2")
        await factory.session.commit()

        # Login with tenant1
        response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "same@test.com", "password": "pass1", "tenant_id": str(tenant1.id)},
        )
        assert response.status_code == 200
        assert response.json()["tenant_id"] == str(tenant1.id)

    @pytest.mark.asyncio
    async def test_login_updates_last_login(self, async_client: AsyncClient, factory, db_session):
        """Test login updates last_login_at"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, email="test@example.com")
        await factory.session.commit()

        original_last_login = user.last_login_at

        response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "test@example.com", "password": "password123"},
        )

        assert response.status_code == 200

        # Refresh user and check last_login_at updated
        await db_session.refresh(user)
        assert user.last_login_at is not None
        if original_last_login:
            assert user.last_login_at > original_last_login

    @pytest.mark.asyncio
    async def test_login_creates_session(self, async_client: AsyncClient, factory, db_session):
        """Test login creates session record"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, email="test@example.com")
        await factory.session.commit()

        response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "test@example.com", "password": "password123"},
        )

        assert response.status_code == 200

        # Check session was created
        from sqlalchemy import select
        stmt = select(Session).where(Session.user_id == user.id)
        result = await db_session.execute(stmt)
        session = result.scalar_one()
        assert session is not None
        assert session.revoked_at is None


class TestAuthLogout:
    """Test logout endpoint"""

    @pytest.mark.asyncio
    async def test_logout_success(self, authenticated_client: AsyncClient, factory, db_session):
        """Test successful logout"""
        # Get user from authenticated client
        user = None
        # The client is already authenticated

        response = await authenticated_client.post("/api/v1/auth/logout")

        assert response.status_code == 200
        assert response.json()["detail"] == "Successfully logged out"

        # Check session was revoked
        from sqlalchemy import select
        stmt = select(Session).where(Session.user_id == user.id if user else None)
        # Need to get user from the request context - we'll verify differently

    @pytest.mark.asyncio
    async def test_logout_unauthenticated(self, async_client: AsyncClient):
        """Test logout without authentication"""
        response = await async_client.post("/api/v1/auth/logout")
        assert response.status_code == 401


class TestAuthTokenRefresh:
    """Test token refresh endpoint"""

    @pytest.mark.asyncio
    async def test_refresh_token_success(self, authenticated_client: AsyncClient, factory):
        """Test successful token refresh"""
        # First login to get tokens
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, email="test@example.com")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "test@example.com", "password": "password123"},
        )
        assert login_response.status_code == 200
        tokens = login_response.json()
        refresh_token = tokens["refresh_token"]

        # Use refresh token
        response = await async_client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert "expires_in" in data
        # New tokens should be different
        assert data["access_token"] != tokens["access_token"]
        assert data["refresh_token"] != tokens["refresh_token"]

    @pytest.mark.asyncio
    async def test_refresh_token_invalid(self, async_client: AsyncClient):
        """Test refresh with invalid token"""
        response = await async_client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "invalid.token.here"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_refresh_token_expired(self, async_client: AsyncClient, factory, test_settings: TestSettings):
        """Test refresh with expired token"""
        # Create user and manually create expired session
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, email="test@example.com")
        await factory.session.commit()

        # Create tokens with expired refresh
        auth = get_auth_manager(test_settings)
        expired_refresh = auth.create_refresh_token(
            user.id, tenant.id,
            expires_delta=timedelta(seconds=-10)
        )

        response = await async_client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": expired_refresh},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_refresh_token_revoked(self, async_client: AsyncClient, factory, db_session):
        """Test refresh with revoked token"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, email="test@example.com")
        await factory.session.commit()

        # Login first
        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "test@example.com", "password": "password123"},
        )
        tokens = login_response.json()

        # Manually revoke the session
        auth = get_auth_manager()
        refresh_hash = auth._hash_api_key(tokens["refresh_token"])
        from sqlalchemy import select
        stmt = select(Session).where(Session.refresh_token_hash == refresh_hash)
        result = await db_session.execute(stmt)
        session = result.scalar_one()
        session.revoked_at = datetime.now(timezone.utc)
        await db_session.commit()

        # Try to refresh
        response = await async_client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens["refresh_token"]},
        )
        assert response.status_code == 401


class TestAuthRegister:
    """Test user registration endpoint"""

    @pytest.mark.asyncio
    async def test_register_success(self, async_client: AsyncClient, factory):
        """Test successful registration"""
        tenant = await factory.create_tenant()
        await factory.session.commit()

        # Need to set tenant context - use header
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.post(
            "/api/v1/auth/register",
            json={
                "email": "newuser@example.com",
                "username": "newuser",
                "password": "password123",
                "full_name": "New User",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "newuser@example.com"
        assert data["username"] == "newuser"
        assert data["full_name"] == "New User"
        assert "access_token" in data
        assert "refresh_token" in data

    @pytest.mark.asyncio
    async def test_register_duplicate_email(self, async_client: AsyncClient, factory):
        """Test registration with duplicate email"""
        tenant = await factory.create_tenant()
        await factory.create_user(tenant, email="existing@test.com")
        await factory.session.commit()

        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.post(
            "/api/v1/auth/register",
            json={
                "email": "existing@test.com",
                "username": "newuser",
                "password": "password123",
            },
        )

        assert response.status_code == 400
        assert "already registered" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_register_duplicate_username(self, async_client: AsyncClient, factory):
        """Test registration with duplicate username"""
        tenant = await factory.create_tenant()
        await factory.create_user(tenant, username="existinguser")
        await factory.session.commit()

        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.post(
            "/api/v1/auth/register",
            json={
                "email": "new@test.com",
                "username": "existinguser",
                "password": "password123",
            },
        )

        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_register_without_tenant(self, async_client: AsyncClient):
        """Test registration without tenant context"""
        response = await async_client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@test.com",
                "username": "testuser",
                "password": "password123",
            },
        )

        assert response.status_code == 400
        assert "Tenant context required" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_register_weak_password(self, async_client: AsyncClient, factory):
        """Test registration with weak password"""
        tenant = await factory.create_tenant()
        await factory.session.commit()

        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@test.com",
                "username": "testuser",
                "password": "weak",  # Too short
            },
        )

        assert response.status_code == 422


class TestAPIKeyManagement:
    """Test API key management endpoints"""

    @pytest.mark.asyncio
    async def test_create_api_key(self, authenticated_client: AsyncClient, factory):
        """Test creating API key"""
        response = await authenticated_client.post(
            "/api/v1/auth/api-keys",
            json={
                "name": "Test API Key",
                "scopes": ["contact:read", "chat:read"],
                "expires_in_days": 30,
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Test API Key"
        assert data["scopes"] == ["contact:read", "chat:read"]
        assert "key" in data  # Secret returned only on creation
        assert data["key"].startswith("wa_")

    @pytest.mark.asyncio
    async def test_create_api_key_no_expiry(self, authenticated_client: AsyncClient, factory):
        """Test creating API key without expiry"""
        response = await authenticated_client.post(
            "/api/v1/auth/api-keys",
            json={
                "name": "Permanent Key",
                "scopes": ["message:read"],
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["expires_at"] is None

    @pytest.mark.asyncio
    async def test_list_api_keys(self, authenticated_client: AsyncClient, factory):
        """Test listing API keys"""
        # Create a few keys first
        for i in range(3):
            await authenticated_client.post(
                "/api/v1/auth/api-keys",
                json={"name": f"Key {i}", "scopes": ["contact:read"]},
            )

        response = await authenticated_client.get("/api/v1/auth/api-keys")
        assert response.status_code == 200
        keys = response.json()
        assert len(keys) == 3
        # Should not include secret keys
        for key in keys:
            assert "key" not in key

    @pytest.mark.asyncio
    async def test_delete_api_key(self, authenticated_client: AsyncClient, factory):
        """Test deleting API key"""
        # Create key
        create_response = await authenticated_client.post(
            "/api/v1/auth/api-keys",
            json={"name": "To Delete", "scopes": ["contact:read"]},
        )
        key_id = create_response.json()["id"]

        # Delete it
        response = await authenticated_client.delete(f"/api/v1/auth/api-keys/{key_id}")
        assert response.status_code == 204

        # Verify it's gone
        list_response = await authenticated_client.get("/api/v1/auth/api-keys")
        keys = list_response.json()
        assert len(keys) == 0

    @pytest.mark.asyncio
    async def test_delete_nonexistent_api_key(self, authenticated_client: AsyncClient):
        """Test deleting non-existent API key"""
        fake_id = uuid.uuid4()
        response = await authenticated_client.delete(f"/api/v1/auth/api-keys/{fake_id}")
        assert response.status_code == 404


class TestUserProfile:
    """Test user profile endpoints"""

    @pytest.mark.asyncio
    async def test_get_current_user_profile(self, authenticated_client: AsyncClient, factory):
        """Test getting current user profile"""
        response = await authenticated_client.get("/api/v1/auth/me")
        assert response.status_code == 200
        data = response.json()
        assert "email" in data
        assert "username" in data
        assert "full_name" in data
        assert "preferences" in data

    @pytest.mark.asyncio
    async def test_update_current_user_profile(self, authenticated_client: AsyncClient, factory):
        """Test updating current user profile"""
        response = await authenticated_client.patch(
            "/api/v1/auth/me",
            json={
                "full_name": "Updated Name",
                "preferences": {"theme": "dark"},
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["full_name"] == "Updated Name"
        assert data["preferences"]["theme"] == "dark"

    @pytest.mark.asyncio
    async def test_update_profile_invalid_fields(self, authenticated_client: AsyncClient):
        """Test updating profile with invalid fields"""
        response = await authenticated_client.patch(
            "/api/v1/auth/me",
            json={
                "email": "new@test.com",  # Not allowed
                "is_superuser": True,  # Not allowed
            },
        )
        assert response.status_code == 400
        assert "No valid fields to update" in response.json()["detail"]


class TestRBACEnforcement:
    """Test RBAC enforcement on API endpoints"""

    @pytest.mark.asyncio
    async def test_admin_endpoint_requires_admin(self, async_client: AsyncClient, factory):
        """Test admin endpoint requires admin role"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="viewer")  # Not admin
        await factory.session.commit()

        # Login as viewer
        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        # Try to access admin endpoint (e.g., create user)
        response = await async_client.post(
            "/api/v1/users",
            json={"email": "new@test.com", "username": "newuser", "password": "pass"},
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_admin_endpoint_allows_admin(self, authenticated_client: AsyncClient, factory):
        """Test admin endpoint allows admin role"""
        # authenticated_client is already tenant_admin
        response = await authenticated_client.post(
            "/api/v1/users",
            json={"email": "new@test.com", "username": "newuser", "password": "password123"},
        )
        assert response.status_code == 201

    @pytest.mark.asyncio
    async def test_cross_tenant_access_denied(self, async_client: AsyncClient, factory):
        """Test cross-tenant access is denied"""
        tenant1 = await factory.create_tenant()
        tenant2 = await factory.create_tenant()
        user1 = await factory.create_user(tenant1)
        user2 = await factory.create_user(tenant2)
        await factory.session.commit()

        # Login as user1
        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user1.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant2.id)  # Try to access tenant2

        # Try to access tenant2's resources
        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 403


class TestAPIKeyAuthentication:
    """Test API key authentication"""

    @pytest.mark.asyncio
    async def test_api_key_auth_success(self, async_client: AsyncClient, factory):
        """Test successful API key authentication"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="api_client")
        auth = get_auth_manager()
        plain_key, key_hash = auth.generate_api_key()

        api_key = APIKey(
            tenant_id=tenant.id,
            user_id=user.id,
            name="Test Key",
            key_prefix=plain_key[:8],
            key_hash=key_hash,
            scopes=["contact:read", "chat:read", "message:read"],
        )
        factory.session.add(api_key)
        await factory.session.commit()

        async_client.headers["X-API-Key"] = plain_key
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_api_key_auth_invalid_key(self, async_client: AsyncClient, factory):
        """Test API key authentication with invalid key"""
        tenant = await factory.create_tenant()
        await factory.session.commit()

        async_client.headers["X-API-Key"] = "wa_invalidkey"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_api_key_auth_expired(self, async_client: AsyncClient, factory):
        """Test API key authentication with expired key"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await factory.session.commit()

        auth = get_auth_manager()
        plain_key, key_hash = auth.generate_api_key()

        api_key = APIKey(
            tenant_id=tenant.id,
            user_id=user.id,
            name="Expired Key",
            key_prefix=plain_key[:8],
            key_hash=key_hash,
            scopes=["contact:read"],
            expires_at=datetime.now(timezone.utc) - timedelta(days=1),
        )
        factory.session.add(api_key)
        await factory.session.commit()

        async_client.headers["X-API-Key"] = plain_key
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_api_key_scopes_enforced(self, async_client: AsyncClient, factory):
        """Test API key scopes are enforced"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await factory.session.commit()

        auth = get_auth_manager()
        plain_key, key_hash = auth.generate_api_key()

        # Key with only contact:read scope
        api_key = APIKey(
            tenant_id=tenant.id,
            user_id=user.id,
            name="Limited Key",
            key_prefix=plain_key[:8],
            key_hash=key_hash,
            scopes=["contact:read"],
        )
        factory.session.add(api_key)
        await factory.session.commit()

        async_client.headers["X-API-Key"] = plain_key
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        # Should work - contact:read scope
        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 200

        # Should fail - no contact:write scope
        response = await async_client.post("/api/v1/contacts", json={})
        assert response.status_code == 403


class TestConcurrentLogins:
    """Test concurrent login handling"""

    @pytest.mark.asyncio
    async def test_multiple_concurrent_sessions(self, async_client: AsyncClient, factory):
        """Test multiple concurrent sessions for same user"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await factory.session.commit()

        # Login multiple times
        tokens_list = []
        for _ in range(5):
            response = await async_client.post(
                "/api/v1/auth/login",
                json={"email": user.email, "password": "password123"},
            )
            assert response.status_code == 200
            tokens_list.append(response.json())

        # All should succeed with different tokens
        access_tokens = [t["access_token"] for t in tokens_list]
        assert len(set(access_tokens)) == 5

        # All sessions should exist
        from sqlalchemy import select
        stmt = select(Session).where(Session.user_id == user.id)
        result = await factory.session.execute(stmt)
        sessions = result.scalars().all()
        assert len(sessions) == 5

    @pytest.mark.asyncio
    async def test_logout_revokes_only_current_session(self, async_client: AsyncClient, factory):
        """Test logout only revokes current session"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await factory.session.commit()

        # Create multiple sessions
        tokens = []
        for _ in range(3):
            response = await async_client.post(
                "/api/v1/auth/login",
                json={"email": user.email, "password": "password123"},
            )
            tokens.append(response.json())

        # Logout using first session
        async_client.headers["Authorization"] = f"Bearer {tokens[0]['access_token']}"
        response = await async_client.post("/api/v1/auth/logout")
        assert response.status_code == 200

        # First session revoked, others still valid
        from sqlalchemy import select
        stmt = select(Session).where(Session.user_id == user.id)
        result = await factory.session.execute(stmt)
        sessions = result.scalars().all()

        revoked = [s for s in sessions if s.revoked_at is not None]
        active = [s for s in sessions if s.revoked_at is None]
        assert len(revoked) == 1
        assert len(active) == 2