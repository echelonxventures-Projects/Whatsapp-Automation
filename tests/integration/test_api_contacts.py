"""
Integration tests for Contacts API endpoints.
Tests CRUD operations, search, and export functionality.
"""

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import Contact, ContactType, Tenant, User
from whatsapp_sync.security.auth import get_auth_manager


class TestContactsCRUD:
    """Test contacts CRUD operations"""

    @pytest.mark.asyncio
    async def test_create_contact(self, authenticated_client: AsyncClient, factory):
        """Test creating a contact"""
        response = await authenticated_client.post(
            "/api/v1/contacts",
            json={
                "wa_id": "5551234567@c.us",
                "phone_normalized": "+15551234567",
                "phone_raw": "(555) 123-4567",
                "name": "John Doe",
                "push_name": "John",
                "contact_type": "individual",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["wa_id"] == "5551234567@c.us"
        assert data["name"] == "John Doe"
        assert data["phone_normalized"] == "+15551234567"
        assert data["contact_type"] == "individual"
        assert "id" in data

    @pytest.mark.asyncio
    async def test_create_contact_minimal(self, authenticated_client: AsyncClient, factory):
        """Test creating contact with minimal fields"""
        response = await authenticated_client.post(
            "/api/v1/contacts",
            json={
                "wa_id": "5559876543@c.us",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["wa_id"] == "5559876543@c.us"

    @pytest.mark.asyncio
    async def test_create_contact_duplicate_wa_id(self, authenticated_client: AsyncClient, factory):
        """Test creating contact with duplicate wa_id"""
        tenant = await factory.create_tenant()
        await factory.create_contact(tenant, wa_id="5551234567@c.us")
        await factory.session.commit()

        response = await authenticated_client.post(
            "/api/v1/contacts",
            json={"wa_id": "5551234567@c.us"},
        )

        assert response.status_code == 400
        assert "already exists" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_get_contact(self, authenticated_client: AsyncClient, factory):
        """Test getting a contact by ID"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant, name="Test Contact")
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/contacts/{contact.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(contact.id)
        assert data["name"] == "Test Contact"

    @pytest.mark.asyncio
    async def test_get_nonexistent_contact(self, authenticated_client: AsyncClient):
        """Test getting non-existent contact"""
        fake_id = uuid.uuid4()
        response = await authenticated_client.get(f"/api/v1/contacts/{fake_id}")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_update_contact(self, authenticated_client: AsyncClient, factory):
        """Test updating a contact"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant, name="Old Name")
        await factory.session.commit()

        response = await authenticated_client.patch(
            f"/api/v1/contacts/{contact.id}",
            json={
                "name": "New Name",
                "push_name": "New Push",
                "about": "Updated bio",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "New Name"
        assert data["push_name"] == "New Push"
        assert data["about"] == "Updated bio"

    @pytest.mark.asyncio
    async def test_update_contact_wa_id_not_allowed(self, authenticated_client: AsyncClient, factory):
        """Test updating wa_id is not allowed"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        await factory.session.commit()

        response = await authenticated_client.patch(
            f"/api/v1/contacts/{contact.id}",
            json={"wa_id": "new@c.us"},
        )

        # Should ignore wa_id update or return error
        assert response.status_code in (200, 400)

    @pytest.mark.asyncio
    async def test_delete_contact(self, authenticated_client: AsyncClient, factory):
        """Test deleting a contact"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        await factory.session.commit()

        response = await authenticated_client.delete(f"/api/v1/contacts/{contact.id}")
        assert response.status_code == 204

        # Verify soft deleted
        get_response = await authenticated_client.get(f"/api/v1/contacts/{contact.id}")
        assert get_response.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_nonexistent_contact(self, authenticated_client: AsyncClient):
        """Test deleting non-existent contact"""
        fake_id = uuid.uuid4()
        response = await authenticated_client.delete(f"/api/v1/contacts/{fake_id}")
        assert response.status_code == 404


class TestContactsList:
    """Test contacts listing and pagination"""

    @pytest.mark.asyncio
    async def test_list_contacts(self, authenticated_client: AsyncClient, factory):
        """Test listing contacts"""
        tenant = await factory.create_tenant()
        for i in range(15):
            await factory.create_contact(tenant, name=f"Contact {i}")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/contacts")
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
        assert "limit" in data
        assert "offset" in data
        assert "has_more" in data
        assert data["total"] == 15
        assert len(data["items"]) == 15  # Default limit 20

    @pytest.mark.asyncio
    async def test_list_contacts_pagination(self, authenticated_client: AsyncClient, factory):
        """Test contacts pagination"""
        tenant = await factory.create_tenant()
        for i in range(25):
            await factory.create_contact(tenant, name=f"Contact {i}")
        await factory.session.commit()

        # First page
        response = await authenticated_client.get("/api/v1/contacts?limit=10&offset=0")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 10
        assert data["offset"] == 0
        assert data["has_more"] is True

        # Second page
        response = await authenticated_client.get("/api/v1/contacts?limit=10&offset=10")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 10
        assert data["offset"] == 10
        assert data["has_more"] is True

        # Third page
        response = await authenticated_client.get("/api/v1/contacts?limit=10&offset=20")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 5
        assert data["has_more"] is False

    @pytest.mark.asyncio
    async def test_list_contacts_limit_max(self, authenticated_client: AsyncClient, factory):
        """Test contacts limit maximum"""
        tenant = await factory.create_tenant()
        for i in range(150):
            await factory.create_contact(tenant, name=f"Contact {i}")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/contacts?limit=1000")
        assert response.status_code == 200
        data = response.json()
        # Should be capped at max limit (100)
        assert len(data["items"]) <= 100


class TestContactsSearch:
    """Test contacts search functionality"""

    @pytest.mark.asyncio
    async def test_search_contacts_by_name(self, authenticated_client: AsyncClient, factory):
        """Test searching contacts by name"""
        tenant = await factory.create_tenant()
        await factory.create_contact(tenant, name="John Doe")
        await factory.create_contact(tenant, name="Jane Smith")
        await factory.create_contact(tenant, name="Bob Johnson")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/contacts?q=John")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2  # John Doe and Bob Johnson
        names = [c["name"] for c in data["items"]]
        assert "John Doe" in names
        assert "Bob Johnson" in names

    @pytest.mark.asyncio
    async def test_search_contacts_by_phone(self, authenticated_client: AsyncClient, factory):
        """Test searching contacts by phone"""
        tenant = await factory.create_tenant()
        await factory.create_contact(tenant, phone_normalized="+15551234567", name="Contact 1")
        await factory.create_contact(tenant, phone_normalized="+15559876543", name="Contact 2")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/contacts?q=555123")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["phone_normalized"] == "+15551234567"

    @pytest.mark.asyncio
    async def test_search_contacts_by_contact_type(self, authenticated_client: AsyncClient, factory):
        """Test filtering contacts by type"""
        tenant = await factory.create_tenant()
        await factory.create_contact(tenant, contact_type=ContactType.INDIVIDUAL)
        await factory.create_contact(tenant, contact_type=ContactType.GROUP)
        await factory.create_contact(tenant, contact_type=ContactType.BUSINESS)
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/contacts?contact_type=group")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["contact_type"] == "group"

    @pytest.mark.asyncio
    async def test_search_contacts_blocked(self, authenticated_client: AsyncClient, factory):
        """Test filtering contacts by blocked status"""
        tenant = await factory.create_tenant()
        await factory.create_contact(tenant, name="Normal")
        contact = await factory.create_contact(tenant, name="Blocked")
        contact.is_blocked = True
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/contacts?is_blocked=true")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["name"] == "Blocked"
        assert data["items"][0]["is_blocked"] is True


class TestContactsExport:
    """Test contacts export functionality"""

    @pytest.mark.asyncio
    async def test_export_contacts_csv(self, authenticated_client: AsyncClient, factory):
        """Test exporting contacts as CSV"""
        tenant = await factory.create_tenant()
        for i in range(5):
            await factory.create_contact(tenant, name=f"Contact {i}", phone_normalized=f"+1555100{i:03d}")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/contacts/export?format=csv")
        assert response.status_code == 200
        assert response.headers["content-type"] == "text/csv; charset=utf-8"
        content = response.text
        assert "Contact 0" in content
        assert "+1555100000" in content

    @pytest.mark.asyncio
    async def test_export_contacts_json(self, authenticated_client: AsyncClient, factory):
        """Test exporting contacts as JSON"""
        tenant = await factory.create_tenant()
        await factory.create_contact(tenant, name="Test Contact")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/contacts/export?format=json")
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/json"
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["name"] == "Test Contact"

    @pytest.mark.asyncio
    async def test_export_contacts_filtered(self, authenticated_client: AsyncClient, factory):
        """Test exporting filtered contacts"""
        tenant = await factory.create_tenant()
        await factory.create_contact(tenant, name="John", contact_type=ContactType.INDIVIDUAL)
        await factory.create_contact(tenant, name="Group", contact_type=ContactType.GROUP)
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/contacts/export?format=csv&contact_type=individual")
        assert response.status_code == 200
        content = response.text
        assert "John" in content
        assert "Group" not in content


class TestContactsRBAC:
    """Test RBAC on contacts endpoints"""

    @pytest.mark.asyncio
    async def test_contact_read_permission(self, async_client: AsyncClient, factory):
        """Test contact:read permission required"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="viewer")  # Has contact:read
        await factory.session.commit()

        await factory.create_contact(tenant)
        await factory.session.commit()

        # Login
        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/contacts")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_contact_write_permission(self, async_client: AsyncClient, factory):
        """Test contact:write permission required for create"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="viewer")  # No contact:write
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.post("/api/v1/contacts", json={"wa_id": "test@c.us"})
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_contact_delete_permission(self, async_client: AsyncClient, factory):
        """Test contact:delete permission required"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="analyst")  # No contact:delete
        contact = await factory.create_contact(tenant)
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.delete(f"/api/v1/contacts/{contact.id}")
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_contact_export_permission(self, async_client: AsyncClient, factory):
        """Test contact:export permission required"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="viewer")  # No contact:export
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/contacts/export")
        assert response.status_code == 403


class TestContactsValidation:
    """Test contact validation"""

    @pytest.mark.asyncio
    async def test_create_contact_invalid_phone(self, authenticated_client: AsyncClient):
        """Test creating contact with invalid phone format"""
        response = await authenticated_client.post(
            "/api/v1/contacts",
            json={
                "wa_id": "invalid",
                "phone_normalized": "not-a-phone",
            },
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_contact_invalid_type(self, authenticated_client: AsyncClient):
        """Test creating contact with invalid contact_type"""
        response = await authenticated_client.post(
            "/api/v1/contacts",
            json={
                "wa_id": "test@c.us",
                "contact_type": "invalid_type",
            },
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_update_contact_partial(self, authenticated_client: AsyncClient, factory):
        """Test partial contact update"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant, name="Original", push_name="Orig", about="Bio")
        await factory.session.commit()

        response = await authenticated_client.patch(
            f"/api/v1/contacts/{contact.id}",
            json={"name": "Updated"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Updated"
        assert data["push_name"] == "Orig"  # Unchanged
        assert data["about"] == "Bio"  # Unchanged


class TestContactsAudit:
    """Test audit logging for contacts"""

    @pytest.mark.asyncio
    async def test_create_contact_audit_log(self, authenticated_client: AsyncClient, factory, db_session):
        """Test audit log created on contact creation"""
        from whatsapp_sync.domain.models import AuditLog, AuditAction

        response = await authenticated_client.post(
            "/api/v1/contacts",
            json={"wa_id": "5551234567@c.us", "name": "Audit Test"},
        )
        assert response.status_code == 201

        # Check audit log
        stmt = db_session.query(AuditLog).filter(
            AuditLog.resource_type == "contact",
            AuditLog.action == AuditAction.CREATE,
        )
        # Actually need to execute properly
        from sqlalchemy import select
        stmt = select(AuditLog).where(
            AuditLog.resource_type == "contact",
            AuditLog.action == AuditAction.CREATE,
        )
        result = await db_session.execute(stmt)
        logs = result.scalars().all()
        assert len(logs) > 0
        log = logs[-1]
        assert log.new_values["name"] == "Audit Test"

    @pytest.mark.asyncio
    async def test_update_contact_audit_log(self, authenticated_client: AsyncClient, factory, db_session):
        """Test audit log created on contact update"""
        from whatsapp_sync.domain.models import AuditLog, AuditAction
        from sqlalchemy import select

        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant, name="Old")
        await factory.session.commit()

        response = await authenticated_client.patch(
            f"/api/v1/contacts/{contact.id}",
            json={"name": "New"},
        )
        assert response.status_code == 200

        stmt = select(AuditLog).where(
            AuditLog.resource_type == "contact",
            AuditLog.action == AuditAction.UPDATE,
            AuditLog.resource_id == contact.id,
        )
        result = await db_session.execute(stmt)
        logs = result.scalars().all()
        assert len(logs) > 0
        log = logs[-1]
        assert log.old_values["name"] == "Old"
        assert log.new_values["name"] == "New"