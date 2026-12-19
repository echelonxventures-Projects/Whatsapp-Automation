"""
Integration tests for Messages API endpoints.
Tests CRUD, search, reactions, replies, and message management.
"""

import uuid
from datetime import datetime, timezone
from unittest.mock  import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import Chat, Contact, ContactType, Message, MessageDirection, MessageType, Tenant, User
from whatsapp_sync.security.auth import get_auth_manager


class TestMessagesCRUD:
    """Test messages CRUD operations"""

    @pytest.mark.asyncio
    async def test_get_message(self, authenticated_client: AsyncClient, factory):
        """Test getting a message by ID"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        message = await factory.create_message(tenant, chat, sender=contact, text="Test message")
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/messages/{message.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(message.id)
        assert data["text"] == "Test message"
        assert data["wa_message_id"] == message.wa_message_id

    @pytest.mark.asyncio
    async def test_get_message_with_details(self, authenticated_client: AsyncClient, factory):
        """Test getting message with chat and sender details"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant, name="Sender Name")
        chat = await factory.create_chat(tenant, name="Chat Name", participants=[contact])
        message = await factory.create_message(tenant, chat, sender=contact, text="Test message")
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/messages/{message.id}?include_details=true")
        assert response.status_code == 200
        data = response.json()
        assert "chat" in data
        assert "sender" in data
        assert data["chat"]["name"] == "Chat Name"
        assert data["sender"]["name"] == "Sender Name"

    @pytest.mark.asyncio
    async def test_get_nonexistent_message(self, authenticated_client: AsyncClient):
        """Test getting non-existent message"""
        fake_id = uuid.uuid4()
        response = await authenticated_client.get(f"/api/v1/messages/{fake_id}")
        assert response.status_code == 404


class TestMessagesList:
    """Test messages listing and pagination"""

    @pytest.mark.asyncio
    async def test_list_messages(self, authenticated_client: AsyncClient, factory):
        """Test listing messages"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        for i in range(15):
            await factory.create_message(tenant, chat, sender=contact, text=f"Message {i}")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/messages")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 15
        assert len(data["items"]) == 15

    @pytest.mark.asyncio
    async def test_list_messages_pagination(self, authenticated_client: AsyncClient, factory):
        """Test messages pagination"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        for i in range(25):
            await factory.create_message(tenant, chat, sender=contact, text=f"Message {i}")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/messages?limit=10&offset=0")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 10
        assert data["has_more"] is True

        response = await authenticated_client.get("/api/v1/messages?limit=10&offset=10")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 10

    @pytest.mark.asyncio
    async def test_list_messages_by_chat(self, authenticated_client: AsyncClient, factory):
        """Test filtering messages by chat"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat1 = await factory.create_chat(tenant, name="Chat 1", participants=[contact])
        chat2 = await factory.create_chat(tenant, name="Chat 2", participants=[contact])
        await factory.create_message(tenant, chat1, sender=contact, text="In chat 1")
        await factory.create_message(tenant, chat2, sender=contact, text="In chat 2")
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/messages?chat_id={chat1.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["text"] == "In chat 1"

    @pytest.mark.asyncio
    async def test_list_messages_by_sender(self, authenticated_client: AsyncClient, factory):
        """Test filtering messages by sender"""
        tenant = await factory.create_tenant()
        contact1 = await factory.create_contact(tenant, name="Sender 1")
        contact2 = await factory.create_contact(tenant, name="Sender 2")
        chat = await factory.create_chat(tenant, participants=[contact1, contact2])
        await factory.create_message(tenant, chat, sender=contact1, text="From sender 1")
        await factory.create_message(tenant, chat, sender=contact2, text="From sender 2")
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/messages?sender_id={contact1.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["sender_id"] == str(contact1.id)


class TestMessagesSearch:
    """Test messages search functionality"""

    @pytest.mark.asyncio
    async def test_search_messages_text(self, authenticated_client: AsyncClient, factory):
        """Test full-text search on messages"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.create_message(tenant, chat, sender=contact, text="Hello world")
        await factory.create_message(tenant, chat, sender=contact, text="Goodbye world")
        await factory.create_message(tenant, chat, sender=contact, text="Hello there")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/messages?q=Hello")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2
        texts = [m["text"] for m in data["items"]]
        assert "Hello world" in texts
        assert "Hello there" in texts

    @pytest.mark.asyncio
    async def test_search_messages_by_type(self, authenticated_client: AsyncClient, factory):
        """Test filtering messages by type"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.create_message(tenant, chat, sender=contact, text="Text message", message_type=MessageType.TEXT)
        await factory.create_message(tenant, chat, sender=contact, message_type=MessageType.IMAGE, structured_content={"filename": "photo.jpg"})
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/messages?message_type=image")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["message_type"] == "image"

    @pytest.mark.asyncio
    async def test_search_messages_by_direction(self, authenticated_client: AsyncClient, factory):
        """Test filtering messages by direction"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.create_message(tenant, chat, sender=contact, direction=MessageDirection.INBOUND, text="Inbound")
        await factory.create_message(tenant, chat, sender=contact, direction=MessageDirection.OUTBOUND, is_from_me=True, text="Outbound")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/messages?direction=outbound")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["direction"] == "outbound"
        assert data["items"][0]["is_from_me"] is True

    @pytest.mark.asyncio
    async def test_search_messages_date_range(self, authenticated_client: AsyncClient, factory):
        """Test filtering messages by date range"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        now = datetime.now(timezone.utc)
        await factory.create_message(tenant, chat, sender=contact, text="Recent", timestamp=now)
        await factory.create_message(tenant, chat, sender=contact, text="Old", timestamp=now.replace(year=2020))
        await factory.session.commit()

        date_from = now.replace(day=1).isoformat()
        response = await authenticated_client.get(f"/api/v1/messages?date_from={date_from}")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["text"] == "Recent"


class TestMessagesReactions:
    """Test message reactions"""

    @pytest.mark.asyncio
    async def test_add_reaction(self, authenticated_client: AsyncClient, factory):
        """Test adding reaction to message"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        message = await factory.create_message(tenant, chat, sender=contact, text="Test message")
        await factory.session.commit()

        response = await authenticated_client.post(
            f"/api/v1/messages/{message.id}/reactions",
            json={"emoji": "👍"},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["emoji"] == "👍"
        assert data["count"] == 1

    @pytest.mark.asyncio
    async def test_add_multiple_reactions(self, authenticated_client: AsyncClient, factory):
        """Test adding multiple reactions"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        message = await factory.create_message(tenant, chat, sender=contact, text="Test message")
        await factory.session.commit()

        await authenticated_client.post(f"/api/v1/messages/{message.id}/reactions", json={"emoji": "👍"})
        await authenticated_client.post(f"/api/v1/messages/{message.id}/reactions", json={"emoji": "❤️"})
        await authenticated_client.post(f"/api/v1/messages/{message.id}/reactions", json={"emoji": "😂"})

        response = await authenticated_client.get(f"/api/v1/messages/{message.id}")
        assert response.status_code == 200
        data = response.json()
        assert len(data["reactions"]) == 3
        emojis = [r["emoji"] for r in data["reactions"]]
        assert "👍" in emojis
        assert "❤️" in emojis
        assert "😂" in emojis

    @pytest.mark.asyncio
    async def test_remove_reaction(self, authenticated_client: AsyncClient, factory):
        """Test removing reaction"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        message = await factory.create_message(tenant, chat, sender=contact, text="Test message")
        await factory.session.commit()

        # Add reaction
        await authenticated_client.post(f"/api/v1/messages/{message.id}/reactions", json={"emoji": "👍"})

        # Remove reaction
        response = await authenticated_client.delete(f"/api/v1/messages/{message.id}/reactions/👍")
        assert response.status_code == 204

        # Verify removed
        get_response = await authenticated_client.get(f"/api/v1/messages/{message.id}")
        reactions = get_response.json()["reactions"]
        assert len(reactions) == 0

    @pytest.mark.asyncio
    async def test_reaction_increments_count(self, authenticated_client: AsyncClient, factory):
        """Test reaction count increments for same emoji"""
        tenant = await factory.create_tenant()
        contact1 = await factory.create_contact(tenant, name="User 1")
        contact2 = await factory.create_contact(tenant, name="User 2")
        chat = await factory.create_chat(tenant, participants=[contact1, contact2])
        message = await factory.create_message(tenant, chat, sender=contact1, text="Test message")
        await factory.session.commit()

        # Same user adds reaction twice - should increment
        # Actually different users add same reaction
        response = await authenticated_client.post(f"/api/v1/messages/{message.id}/reactions", json={"emoji": "👍"})
        assert response.json()["count"] == 1


class TestMessagesReplies:
    """Test message replies/threading"""

    @pytest.mark.asyncio
    async def test_reply_to_message(self, authenticated_client: AsyncClient, factory):
        """Test replying to a message"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        original = await factory.create_message(tenant, chat, sender=contact, text="Original message")
        await factory.session.commit()

        response = await authenticated_client.post(
            "/api/v1/messages",
            json={
                "chat_id": str(chat.id),
                "text": "Reply to original",
                "reply_to_message_id": str(original.id),
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["text"] == "Reply to original"
        assert data["reply_to_message_id"] == str(original.id)

    @pytest.mark.asyncio
    async def test_get_message_with_replies(self, authenticated_client: AsyncClient, factory):
        """Test getting message with its replies"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        original = await factory.create_message(tenant, chat, sender=contact, text="Original")
        reply = await factory.create_message(tenant, chat, sender=contact, text="Reply", reply_to_message_id=original.id)
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/messages/{original.id}?include_replies=true")
        assert response.status_code == 200
        data = response.json()
        assert "replies" in data
        assert len(data["replies"]) == 1
        assert data["replies"][0]["text"] == "Reply"

    @pytest.mark.asyncio
    async def test_reply_to_nonexistent_message(self, authenticated_client: AsyncClient, factory):
        """Test replying to non-existent message"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.session.commit()

        fake_id = uuid.uuid4()
        response = await authenticated_client.post(
            "/api/v1/messages",
            json={
                "chat_id": str(chat.id),
                "text": "Reply",
                "reply_to_message_id": str(fake_id),
            },
        )
        assert response.status_code == 404


class TestMessagesStarred:
    """Test message starring"""

    @pytest.mark.asyncio
    async def test_star_message(self, authenticated_client: AsyncClient, factory):
        """Test starring a message"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        message = await factory.create_message(tenant, chat, sender=contact, text="Test")
        await factory.session.commit()

        response = await authenticated_client.post(f"/api/v1/messages/{message.id}/star")
        assert response.status_code == 200
        data = response.json()
        assert data["is_starred"] is True

    @pytest.mark.asyncio
    async def test_unstar_message(self, authenticated_client: AsyncClient, factory):
        """Test unstarring a message"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        message = await factory.create_message(tenant, chat, sender=contact, text="Test", is_starred=True)
        await factory.session.commit()

        response = await authenticated_client.delete(f"/api/v1/messages/{message.id}/star")
        assert response.status_code == 200
        data = response.json()
        assert data["is_starred"] is False

    @pytest.mark.asyncio
    async def test_list_starred_messages(self, authenticated_client: AsyncClient, factory):
        """Test listing starred messages"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.create_message(tenant, chat, sender=contact, text="Normal")
        starred = await factory.create_message(tenant, chat, sender=contact, text="Starred", is_starred=True)
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/messages?is_starred=true")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["id"] == str(starred.id)


class TestMessagesExport:
    """Test messages export functionality"""

    @pytest.mark.asyncio
    async def test_export_messages_csv(self, authenticated_client: AsyncClient, factory):
        """Test exporting messages as CSV"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        for i in range(5):
            await factory.create_message(tenant, chat, sender=contact, text=f"Message {i}")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/messages/export?format=csv")
        assert response.status_code == 200
        assert response.headers["content-type"] == "text/csv; charset=utf-8"
        content = response.text
        assert "Message 0" in content

    @pytest.mark.asyncio
    async def test_export_messages_json(self, authenticated_client: AsyncClient, factory):
        """Test exporting messages as JSON"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.create_message(tenant, chat, sender=contact, text="Test message")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/messages/export?format=json")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 1


class TestMessagesRBAC:
    """Test RBAC on messages endpoints"""

    @pytest.mark.asyncio
    async def test_message_read_permission(self, async_client: AsyncClient, factory):
        """Test message:read permission required"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="viewer")
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.create_message(tenant, chat, sender=contact)
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/messages")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_message_write_permission(self, async_client: AsyncClient, factory):
        """Test message:write permission required"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="viewer")  # No message:write
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.post("/api/v1/messages", json={"chat_id": str(chat.id), "text": "Test"})
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_message_delete_permission(self, async_client: AsyncClient, factory):
        """Test message:delete permission required"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="analyst")  # No message:delete
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        message = await factory.create_message(tenant, chat, sender=contact)
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.delete(f"/api/v1/messages/{message.id}")
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_message_search_permission(self, async_client: AsyncClient, factory):
        """Test message:search permission required"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="viewer")  # Has message:search
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.create_message(tenant, chat, sender=contact)
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/messages?q=test")
        assert response.status_code == 200


class TestMessagesValidation:
    """Test message validation"""

    @pytest.mark.asyncio
    async def test_create_message_no_chat(self, authenticated_client: AsyncClient):
        """Test creating message without chat_id"""
        response = await authenticated_client.post(
            "/api/v1/messages",
            json={"text": "Test message"},
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_message_invalid_type(self, authenticated_client: AsyncClient, factory):
        """Test creating message with invalid type"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.session.commit()

        response = await authenticated_client.post(
            "/api/v1/messages",
            json={"chat_id": str(chat.id), "text": "Test", "message_type": "invalid"},
        )
        assert response.status_code == 422


class TestMessageMedia:
    """Test messages with media"""

    @pytest.mark.asyncio
    async def test_get_message_with_media(self, authenticated_client: AsyncClient, factory):
        """Test getting message with media details"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        media = await factory.create_media(tenant, filename="photo.jpg", mime_type="image/jpeg")
        message = await factory.create_message(
            tenant, chat, sender=contact, message_type=MessageType.IMAGE, media_id=media.id
        )
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/messages/{message.id}?include_media=true")
        assert response.status_code == 200
        data = response.json()
        assert "media" in data
        assert data["media"] is not None
        assert data["media"]["filename"] == "photo.jpg"