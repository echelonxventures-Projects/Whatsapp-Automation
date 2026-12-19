"""
Integration tests for multi-tenancy.
Tests tenant isolation, cross-tenant queries, and tenant management.
"""

import uuid
from unittest.mock  import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import Chat, Contact, ContactType, Message, MessageDirection, Tenant, User
from whatsapp_sync.security.auth import get_auth_manager


class TestTenantIsolation:
    """Test tenant data isolation"""

    @pytest.mark.asyncio
    async def test_contacts_isolated_by_tenant(self, async_client: AsyncClient, factory):
        """Test contacts are isolated between tenants"""
        tenant1 = await factory.create_tenant(slug="tenant1")
        tenant2 = await factory.create_tenant(slug="tenant2")

        contact1 = await factory.create_contact(tenant1, name="Tenant1 Contact", phone_normalized="+15551111111")
        contact2 = await factory.create_contact(tenant2, name="Tenant2 Contact", phone_normalized="+15552222222")
        await factory.session.commit()

        # Login as tenant1 user
        user1 = await factory.create_user(tenant1, email="user1@test.com")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "user1@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant1.id)

        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["name"] == "Tenant1 Contact"

        # Login as tenant2 user
        user2 = await factory.create_user(tenant2, email="user2@test.com")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "user2@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant2.id)

        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["name"] == "Tenant2 Contact"

    @pytest.mark.asyncio
    async def test_chats_isolated_by_tenant(self, async_client: AsyncClient, factory):
        """Test chats are isolated between tenants"""
        tenant1 = await factory.create_tenant(slug="tenant1")
        tenant2 = await factory.create_tenant(slug="tenant2")

        contact1 = await factory.create_contact(tenant1)
        contact2 = await factory.create_contact(tenant2)
        chat1 = await factory.create_chat(tenant1, participants=[contact1])
        chat2 = await factory.create_chat(tenant2, participants=[contact2])
        await factory.session.commit()

        user1 = await factory.create_user(tenant1, email="user1@test.com")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "user1@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant1.id)

        response = await async_client.get("/api/v1/chats")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["id"] == str(chat1.id)

    @pytest.mark.asyncio
    async def test_messages_isolated_by_tenant(self, async_client: AsyncClient, factory):
        """Test messages are isolated between tenants"""
        tenant1 = await factory.create_tenant(slug="tenant1")
        tenant2 = await factory.create_tenant(slug="tenant2")

        contact1 = await factory.create_contact(tenant1)
        contact2 = await factory.create_contact(tenant2)
        chat1 = await factory.create_chat(tenant1, participants=[contact1])
        chat2 = await factory.create_chat(tenant2, participants=[contact2])
        await factory.create_message(tenant1, chat1, sender=contact1, text="Tenant1 message")
        await factory.create_message(tenant2, chat2, sender=contact2, text="Tenant2 message")
        await factory.session.commit()

        user1 = await factory.create_user(tenant1, email="user1@test.com")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "user1@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant1.id)

        response = await async_client.get("/api/v1/messages")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["text"] == "Tenant1 message"

    @pytest.mark.asyncio
    async def test_cross_tenant_access_denied(self, async_client: AsyncClient, factory):
        """Test accessing another tenant's data is denied"""
        tenant1 = await factory.create_tenant(slug="tenant1")
        tenant2 = await factory.create_tenant(slug="tenant2")

        contact = await factory.create_contact(tenant1, name="Tenant1 Contact")
        await factory.session.commit()

        # Login as tenant2 user
        user2 = await factory.create_user(tenant2, email="user2@test.com")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "user2@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant1.id)  # Try to access tenant1

        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 403
        assert "tenant mismatch" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_cross_tenant_resource_access_denied(self, async_client: AsyncClient, factory):
        """Test accessing specific resource from another tenant"""
        tenant1 = await factory.create_tenant(slug="tenant1")
        tenant2 = await factory.create_tenant(slug="tenant2")

        contact = await factory.create_contact(tenant1)
        await factory.session.commit()

        user2 = await factory.create_user(tenant2, email="user2@test.com")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "user2@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant2.id)

        # Try to access tenant1's contact
        response = await async_client.get(f"/api/v1/contacts/{contact.id}")
        assert response.status_code == 404  # Not found (not 403 to avoid info leak)

    @pytest.mark.asyncio
    async def test_superuser_cross_tenant_access(self, async_client: AsyncClient, factory):
        """Test superuser can access all tenants"""
        tenant1 = await factory.create_tenant(slug="tenant1")
        tenant2 = await factory.create_tenant(slug="tenant2")

        contact1 = await factory.create_contact(tenant1, name="T1 Contact")
        contact2 = await factory.create_contact(tenant2, name="T2 Contact")
        await factory.session.commit()

        # Create superuser
        superuser = await factory.create_user(tenant1, email="super@test.com", is_superuser=True)
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "super@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant1.id)

        # Superuser should see tenant1 contacts
        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["name"] == "T1 Contact"

        # Switch to tenant2 context
        async_client.headers["X-Tenant-ID"] = str(tenant2.id)
        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["name"] == "T2 Contact"


class TestTenantManagement:
    """Test tenant management endpoints"""

    @pytest.mark.asyncio
    async def test_create_tenant_superuser(self, async_client: AsyncClient, factory):
        """Test superuser can create tenant"""
        superuser = await factory.create_user(
            await factory.create_tenant(slug="main"),
            email="super@test.com",
            is_superuser=True,
        )
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "super@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"

        response = await async_client.post(
            "/api/v1/tenants",
            json={
                "name": "New Tenant",
                "slug": "new-tenant",
                "domain": "new.example.com",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "New Tenant"
        assert data["slug"] == "new-tenant"
        assert data["domain"] == "new.example.com"

    @pytest.mark.asyncio
    async def test_create_tenant_non_superuser_denied(self, async_client: AsyncClient, factory):
        """Test non-superuser cannot create tenant"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="tenant_admin")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"

        response = await async_client.post(
            "/api/v1/tenants",
            json={"name": "New Tenant", "slug": "new-tenant"},
        )

        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_list_tenants_superuser(self, async_client: AsyncClient, factory):
        """Test superuser can list all tenants"""
        await factory.create_tenant(slug="tenant1")
        await factory.create_tenant(slug="tenant2")
        await factory.create_tenant(slug="tenant3")

        superuser = await factory.create_user(
            await factory.create_tenant(slug="main"),
            email="super@test.com",
            is_superuser=True,
        )
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "super@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"

        response = await async_client.get("/api/v1/tenants")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 3

    @pytest.mark.asyncio
    async def test_get_tenant(self, async_client: AsyncClient, factory):
        """Test getting tenant by ID"""
        tenant = await factory.create_tenant(slug="test-tenant")
        await factory.session.commit()

        superuser = await factory.create_user(
            await factory.create_tenant(slug="main"),
            email="super@test.com",
            is_superuser=True,
        )
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "super@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"

        response = await async_client.get(f"/api/v1/tenants/{tenant.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["slug"] == "test-tenant"

    @pytest.mark.asyncio
    async def test_update_tenant(self, async_client: AsyncClient, factory):
        """Test updating tenant"""
        tenant = await factory.create_tenant(slug="test-tenant")
        await factory.session.commit()

        superuser = await factory.create_user(
            await factory.create_tenant(slug="main"),
            email="super@test.com",
            is_superuser=True,
        )
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "super@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"

        response = await async_client.patch(
            f"/api/v1/tenants/{tenant.id}",
            json={"name": "Updated Name", "is_active": False},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Updated Name"
        assert data["is_active"] is False

    @pytest.mark.asyncio
    async def test_delete_tenant(self, async_client: AsyncClient, factory):
        """Test deleting tenant"""
        tenant = await factory.create_tenant(slug="to-delete")
        await factory.session.commit()

        superuser = await factory.create_user(
            await factory.create_tenant(slug="main"),
            email="super@test.com",
            is_superuser=True,
        )
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "super@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"

        response = await async_client.delete(f"/api/v1/tenants/{tenant.id}")
        assert response.status_code == 204

        # Verify soft deleted
        get_response = await async_client.get(f"/api/v1/tenants/{tenant.id}")
        assert get_response.status_code == 404


class TestTenantUsers:
    """Test user management within tenant"""

    @pytest.mark.asyncio
    async def test_tenant_admin_manage_users(self, async_client: AsyncClient, factory):
        """Test tenant admin can manage users in their tenant"""
        tenant = await factory.create_tenant()
        admin = await factory.create_user(tenant, email="admin@test.com", role="tenant_admin")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "admin@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        # Create user
        response = await async_client.post(
            "/api/v1/users",
            json={
                "email": "newuser@test.com",
                "username": "newuser",
                "password": "password123",
                "full_name": "New User",
            },
        )
        assert response.status_code == 201

        # List users
        response = await async_client.get("/api/v1/users")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 2

    @pytest.mark.asyncio
    async def test_tenant_admin_cannot_manage_other_tenant_users(self, async_client: AsyncClient, factory):
        """Test tenant admin cannot manage users in other tenant"""
        tenant1 = await factory.create_tenant()
        tenant2 = await factory.create_tenant()

        admin1 = await factory.create_user(tenant1, email="admin1@test.com", role="tenant_admin")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "admin1@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant1.id)

        # Try to create user in tenant2 context
        async_client.headers["X-Tenant-ID"] = str(tenant2.id)
        response = await async_client.post(
            "/api/v1/users",
            json={"email": "hacker@test.com", "username": "hacker", "password": "password123"},
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_user_list_pagination(self, async_client: AsyncClient, factory):
        """Test user listing with pagination"""
        tenant = await factory.create_tenant()
        admin = await factory.create_user(tenant, email="admin@test.com", role="tenant_admin")
        for i in range(15):
            await factory.create_user(tenant, email=f"user{i}@test.com", username=f"user{i}")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "admin@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/users?limit=10&offset=0")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 10
        assert data["has_more"] is True


class TestTenantSettings:
    """Test tenant settings"""

    @pytest.mark.asyncio
    async def test_get_tenant_settings(self, async_client: AsyncClient, factory):
        """Test getting tenant settings"""
        tenant = await factory.create_tenant(slug="test-tenant")
        tenant.settings = {"timezone": "UTC", "language": "en", "retention_days": 365}
        await factory.session.commit()

        superuser = await factory.create_user(
            await factory.create_tenant(slug="main"),
            email="super@test.com",
            is_superuser=True,
        )
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "super@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"

        response = await async_client.get(f"/api/v1/tenants/{tenant.id}/settings")
        assert response.status_code == 200
        data = response.json()
        assert data["timezone"] == "UTC"
        assert data["language"] == "en"
        assert data["retention_days"] == 365

    @pytest.mark.asyncio
    async def test_update_tenant_settings(self, async_client: AsyncClient, factory):
        """Test updating tenant settings"""
        tenant = await factory.create_tenant(slug="test-tenant")
        await factory.session.commit()

        superuser = await factory.create_user(
            await factory.create_tenant(slug="main"),
            email="super@test.com",
            is_superuser=True,
        )
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "super@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"

        response = await async_client.patch(
            f"/api/v1/tenants/{tenant.id}/settings",
            json={"timezone": "America/New_York", "language": "es"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["timezone"] == "America/New_York"
        assert data["language"] == "es"


class TestTenantStats:
    """Test tenant statistics"""

    @pytest.mark.asyncio
    async def test_get_tenant_stats(self, async_client: AsyncClient, factory):
        """Test getting tenant statistics"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.create_message(tenant, chat, sender=contact)
        await factory.session.commit()

        admin = await factory.create_user(tenant, email="admin@test.com", role="tenant_admin")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "admin@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/tenants/stats")
        assert response.status_code == 200
        data = response.json()
        assert data["contacts"] >= 1
        assert data["chats"] >= 1
        assert data["messages"] >= 1
        assert "storage_bytes" in data
        assert "last_sync" in data


class TestTenantAPIKeys:
    """Test API keys scoped to tenant"""

    @pytest.mark.asyncio
    async def test_api_key_tenant_isolation(self, async_client: AsyncClient, factory):
        """Test API keys are isolated by tenant"""
        tenant1 = await factory.create_tenant()
        tenant2 = await factory.create_tenant()

        user1 = await factory.create_user(tenant1)
        user2 = await factory.create_user(tenant2)
        await factory.session.commit()

        auth = get_auth_manager()
        key1, hash1 = auth.generate_api_key()
        key2, hash2 = auth.generate_api_key()

        from whatsapp_sync.domain.models import APIKey
        api_key1 = APIKey(tenant_id=tenant1.id, user_id=user1.id, name="Key 1", key_prefix=key1[:8], key_hash=hash1, scopes=["contact:read"])
        api_key2 = APIKey(tenant_id=tenant2.id, user_id=user2.id, name="Key 2", key_prefix=key2[:8], key_hash=hash2, scopes=["contact:read"])
        factory.session.add_all([api_key1, api_key2])
        await factory.session.commit()

        # Use tenant1's key with tenant2's context
        async_client.headers["X-API-Key"] = key1
        async_client.headers["X-Tenant-ID"] = str(tenant2.id)

        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 401  # Invalid key for this tenant

        # Use correct key
        async_client.headers["X-Tenant-ID"] = str(tenant1.id)
        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 200


class TestTenantAuditLogs:
    """Test audit logs are isolated by tenant"""

    @pytest.mark.asyncio
    async def test_audit_logs_tenant_isolation(self, async_client: AsyncClient, factory, db_session):
        """Test audit logs are isolated by tenant"""
        from whatsapp_sync.domain.models import AuditLog, AuditAction

        tenant1 = await factory.create_tenant()
        tenant2 = await factory.create_tenant()

        user1 = await factory.create_user(tenant1)
        user2 = await factory.create_user(tenant2)
        await factory.session.commit()

        # Create audit logs for both tenants
        log1 = AuditLog(tenant_id=tenant1.id, user_id=user1.id, action=AuditAction.CREATE, resource_type="contact")
        log2 = AuditLog(tenant_id=tenant2.id, user_id=user2.id, action=AuditAction.CREATE, resource_type="contact")
        db_session.add_all([log1, log2])
        await db_session.commit()

        admin1 = await factory.create_user(tenant1, email="admin1@test.com", role="tenant_admin")
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "admin1@test.com", "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant1.id)

        response = await async_client.get("/api/v1/audit-logs")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["tenant_id"] == str(tenant1.id)