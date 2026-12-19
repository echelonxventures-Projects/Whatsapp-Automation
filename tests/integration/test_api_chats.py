"""
Integration tests for Chats API endpoints.
Tests CRUD, participants, archive/pin, and chat management.
"""

import uuid
from unittest.mock  import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import Chat, ChatParticipant, Contact, ContactType, Tenant, User
from whatsapp_sync.security.auth import get_auth_manager


class TestChatsCRUD:
    """Test chats CRUD operations"""

    @pytest.mark.asyncio
    async def test_create_chat(self, authenticated_client: AsyncClient, factory):
        """Test creating a chat"""
        tenant = await factory.create_tenant()
        contact1 = await factory.create_contact(tenant, name="Alice")
        contact2 = await factory.create_contact(tenant, name="Bob")
        await factory.session.commit()

        response = await authenticated_client.post(
            "/api/v1/chats",
            json={
                "wa_id": "group123@g.us",
                "name": "Test Group",
                "chat_type": "group",
                "participant_ids": [str(contact1.id), str(contact2.id)],
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["wa_id"] == "group123@g.us"
        assert data["name"] == "Test Group"
        assert data["chat_type"] == "group"
        assert "id" in data

    @pytest.mark.asyncio
    async def test_create_individual_chat(self, authenticated_client: AsyncClient, factory):
        """Test creating individual chat"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        await factory.session.commit()

        response = await authenticated_client.post(
            "/api/v1/chats",
            json={
                "wa_id": "5551234567@c.us",
                "chat_type": "individual",
                "participant_ids": [str(contact.id)],
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["chat_type"] == "individual"

    @pytest.mark.asyncio
    async def test_get_chat(self, authenticated_client: AsyncClient, factory):
        """Test getting a chat by ID"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/chats/{chat.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(chat.id)
        assert data["wa_id"] == chat.wa_id

    @pytest.mark.asyncio
    async def test_get_chat_with_participants(self, authenticated_client: AsyncClient, factory):
        """Test getting chat with participants"""
        tenant = await factory.create_tenant()
        contact1 = await factory.create_contact(tenant, name="Alice")
        contact2 = await factory.create_contact(tenant, name="Bob")
        chat = await factory.create_chat(tenant, participants=[contact1, contact2])
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/chats/{chat.id}?include_participants=true")
        assert response.status_code == 200
        data = response.json()
        assert "participants" in data
        assert len(data["participants"]) == 2

    @pytest.mark.asyncio
    async def test_update_chat(self, authenticated_client: AsyncClient, factory):
        """Test updating a chat"""
        tenant = await factory.create_tenant()
        chat = await factory.create_chat(tenant, name="Old Name")
        await factory.session.commit()

        response = await authenticated_client.patch(
            f"/api/v1/chats/{chat.id}",
            json={
                "name": "New Name",
                "description": "Updated description",
                "is_pinned": True,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "New Name"
        assert data["description"] == "Updated description"
        assert data["is_pinned"] is True

    @pytest.mark.asyncio
    async def test_delete_chat(self, authenticated_client: AsyncClient, factory):
        """Test deleting a chat"""
        tenant = await factory.create_tenant()
        chat = await factory.create_chat(tenant)
        await factory.session.commit()

        response = await authenticated_client.delete(f"/api/v1/chats/{chat.id}")
        assert response.status_code == 204

        # Verify soft deleted
        get_response = await authenticated_client.get(f"/api/v1/chats/{chat.id}")
        assert get_response.status_code == 404


class TestChatsParticipants:
    """Test chat participant management"""

    @pytest.mark.asyncio
    async def test_add_participant(self, authenticated_client: AsyncClient, factory):
        """Test adding participant to chat"""
        tenant = await factory.create_tenant()
        chat = await factory.create_chat(tenant)
        contact = await factory.create_contact(tenant, name="New Participant")
        await factory.session.commit()

        response = await authenticated_client.post(
            f"/api/v1/chats/{chat.id}/participants",
            json={"contact_id": str(contact.id), "is_admin": False},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["contact_id"] == str(contact.id)
        assert data["is_admin"] is False

    @pytest.mark.asyncio
    async def test_add_participant_already_exists(self, authenticated_client: AsyncClient, factory):
        """Test adding existing participant"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.session.commit()

        response = await authenticated_client.post(
            f"/api/v1/chats/{chat.id}/participants",
            json={"contact_id": str(contact.id)},
        )

        assert response.status_code == 400
        assert "already a participant" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_remove_participant(self, authenticated_client: AsyncClient, factory):
        """Test removing participant from chat"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.session.commit()

        response = await authenticated_client.delete(
            f"/api/v1/chats/{chat.id}/participants/{contact.id}"
        )

        assert response.status_code == 204

        # Verify removed
        get_response = await authenticated_client.get(f"/api/v1/chats/{chat.id}?include_participants=true")
        participants = get_response.json()["participants"]
        assert len(participants) == 0

    @pytest.mark.asyncio
    async def test_update_participant_role(self, authenticated_client: AsyncClient, factory):
        """Test updating participant role"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.session.commit()

        response = await authenticated_client.patch(
            f"/api/v1/chats/{chat.id}/participants/{contact.id}",
            json={"is_admin": True},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["is_admin"] is True

    @pytest.mark.asyncio
    async def test_list_participants(self, authenticated_client: AsyncClient, factory):
        """Test listing chat participants"""
        tenant = await factory.create_tenant()
        contacts = [await factory.create_contact(tenant, name=f"User {i}") for i in range(5)]
        chat = await factory.create_chat(tenant, participants=contacts)
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/chats/{chat.id}/participants")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 5


class TestChatsArchivePin:
    """Test archive and pin functionality"""

    @pytest.mark.asyncio
    async def test_archive_chat(self, authenticated_client: AsyncClient, factory):
        """Test archiving a chat"""
        tenant = await factory.create_tenant()
        chat = await factory.create_chat(tenant, is_archived=False)
        await factory.session.commit()

        response = await authenticated_client.post(f"/api/v1/chats/{chat.id}/archive")
        assert response.status_code == 200
        data = response.json()
        assert data["is_archived"] is True

    @pytest.mark.asyncio
    async def test_unarchive_chat(self, authenticated_client: AsyncClient, factory):
        """Test unarchiving a chat"""
        tenant = await factory.create_tenant()
        chat = await factory.create_chat(tenant, is_archived=True)
        await factory.session.commit()

        response = await authenticated_client.post(f"/api/v1/chats/{chat.id}/unarchive")
        assert response.status_code == 200
        data = response.json()
        assert data["is_archived"] is False

    @pytest.mark.asyncio
    async def test_pin_chat(self, authenticated_client: AsyncClient, factory):
        """Test pinning a chat"""
        tenant = await factory.create_tenant()
        chat = await factory.create_chat(tenant, is_pinned=False)
        await factory.session.commit()

        response = await authenticated_client.post(f"/api/v1/chats/{chat.id}/pin")
        assert response.status_code == 200
        data = response.json()
        assert data["is_pinned"] is True

    @pytest.mark.asyncio
    async def test_unpin_chat(self, authenticated_client: AsyncClient, factory):
        """Test unpinning a chat"""
        tenant = await factory.create_tenant()
        chat = await factory.create_chat(tenant, is_pinned=True)
        await factory.session.commit()

        response = await authenticated_client.post(f"/api/v1/chats/{chat.id}/unpin")
        assert response.status_code == 200
        data = response.json()
        assert data["is_pinned"] is False


class TestChatsList:
    """Test chats listing and filtering"""

    @pytest.mark.asyncio
    async def test_list_chats(self, authenticated_client: AsyncClient, factory):
        """Test listing chats"""
        tenant = await factory.create_tenant()
        for i in range(10):
            await factory.create_chat(tenant, name=f"Chat {i}")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/chats")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 10

    @pytest.mark.asyncio
    async def test_list_chats_filter_archived(self, authenticated_client: AsyncClient, factory):
        """Test filtering chats by archived status"""
        tenant = await factory.create_tenant()
        await factory.create_chat(tenant, is_archived=False)
        await factory.create_chat(tenant, is_archived=True)
        await factory.create_chat(tenant, is_archived=True)
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/chats?is_archived=true")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2
        for chat in data["items"]:
            assert chat["is_archived"] is True

    @pytest.mark.asyncio
    async def test_list_chats_filter_pinned(self, authenticated_client: AsyncClient, factory):
        """Test filtering chats by pinned status"""
        tenant = await factory.create_tenant()
        await factory.create_chat(tenant, is_pinned=True)
        await factory.create_chat(tenant, is_pinned=False)
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/chats?is_pinned=true")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["is_pinned"] is True

    @pytest.mark.asyncio
    async def test_list_chats_filter_type(self, authenticated_client: AsyncClient, factory):
        """Test filtering chats by type"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        await factory.create_chat(tenant, chat_type=ContactType.INDIVIDUAL, participants=[contact])
        await factory.create_chat(tenant, chat_type=ContactType.GROUP, participants=[contact])
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/chats?chat_type=group")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["chat_type"] == "group"

    @pytest.mark.asyncio
    async def test_list_chats_search(self, authenticated_client: AsyncClient, factory):
        """Test searching chats by name"""
        tenant = await factory.create_tenant()
        await factory.create_chat(tenant, name="Family Group")
        await factory.create_chat(tenant, name="Work Chat")
        await factory.create_chat(tenant, name="Friends")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/chats?q=Family")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["name"] == "Family Group"


class TestChatsExport:
    """Test chats export functionality"""

    @pytest.mark.asyncio
    async def test_export_chats_csv(self, authenticated_client: AsyncClient, factory):
        """Test exporting chats as CSV"""
        tenant = await factory.create_tenant()
        for i in range(5):
            await factory.create_chat(tenant, name=f"Chat {i}")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/chats/export?format=csv")
        assert response.status_code == 200
        assert response.headers["content-type"] == "text/csv; charset=utf-8"
        content = response.text
        assert "Chat 0" in content

    @pytest.mark.asyncio
    async def test_export_chats_json(self, authenticated_client: AsyncClient, factory):
        """Test exporting chats as JSON"""
        tenant = await factory.create_tenant()
        await factory.create_chat(tenant, name="Test Chat")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/chats/export?format=json")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 1


class TestChatsRBAC:
    """Test RBAC on chats endpoints"""

    @pytest.mark.asyncio
    async def test_chat_read_permission(self, async_client: AsyncClient, factory):
        """Test chat:read permission required"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="viewer")
        await factory.create_chat(tenant)
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/chats")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_chat_write_permission(self, async_client: AsyncClient, factory):
        """Test chat:write permission required for create"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="analyst")  # No chat:write
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.post("/api/v1/chats", json={"wa_id": "test@c.us"})
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_chat_delete_permission(self, async_client: AsyncClient, factory):
        """Test chat:delete permission required"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="analyst")  # No chat:delete
        chat = await factory.create_chat(tenant)
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.delete(f"/api/v1/chats/{chat.id}")
        assert response.status_code == 403


class TestChatsValidation:
    """Test chat validation"""

    @pytest.mark.asyncio
    async def test_create_chat_invalid_type(self, authenticated_client: AsyncClient):
        """Test creating chat with invalid type"""
        response = await authenticated_client.post(
            "/api/v1/chats",
            json={"wa_id": "test@c.us", "chat_type": "invalid"},
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_chat_no_participants(self, authenticated_client: AsyncClient):
        """Test creating chat without participants"""
        response = await authenticated_client.post(
            "/api/v1/chats",
            json={"wa_id": "test@c.us", "chat_type": "individual"},
        )
        # Should require at least one participant
        assert response.status_code in (400, 422)

    @pytest.mark.asyncio
    async def test_add_participant_invalid_chat(self, authenticated_client: AsyncClient):
        """Test adding participant to non-existent chat"""
        fake_chat_id = uuid.uuid4()
        fake_contact_id = uuid.uuid4()
        response = await authenticated_client.post(
            f"/api/v1/chats/{fake_chat_id}/participants",
            json={"contact_id": str(fake_contact_id)},
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_add_participant_invalid_contact(self, authenticated_client: AsyncClient, factory):
        """Test adding non-existent contact to chat"""
        tenant = await factory.create_tenant()
        chat = await factory.create_chat(tenant)
        await factory.session.commit()

        fake_contact_id = uuid.uuid4()
        response = await authenticated_client.post(
            f"/api/v1/chats/{chat.id}/participants",
            json={"contact_id": str(fake_contact_id)},
        )
        assert response.status_code == 404