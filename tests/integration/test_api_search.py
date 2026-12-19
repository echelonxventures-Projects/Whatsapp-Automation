"""
Integration tests for Search API endpoints.
Tests unified search, suggestions, and search functionality.
"""

import uuid
from unittest.mock  import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import Chat, Contact, ContactType, Message, MessageDirection, MessageType, Tenant, User
from whatsapp_sync.security.auth import get_auth_manager
from whatsapp_sync.storage.search import SearchManager


class TestUnifiedSearch:
    """Test unified search across messages, chats, contacts"""

    @pytest.mark.asyncio
    async def test_search_all_types(self, authenticated_client: AsyncClient, factory):
        """Test searching across all types"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant, name="John Doe", phone_normalized="+15551234567")
        chat = await factory.create_chat(tenant, name="John's Chat", participants=[contact])
        await factory.create_message(tenant, chat, sender=contact, text="Hello John")
        await factory.create_message(tenant, chat, sender=contact, text="Meeting tomorrow")
        await factory.session.commit()

        # Mock search manager
        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_messages = AsyncMock(return_value={
            "hits": [
                {"id": str(uuid.uuid4()), "text": "Hello John", "chat_name": "John's Chat", "sender_name": "John Doe", "type": "message"},
            ],
            "total": 1,
        })
        mock_search.search_chats = AsyncMock(return_value={
            "hits": [
                {"id": str(uuid.uuid4()), "name": "John's Chat", "type": "chat"},
            ],
            "total": 1,
        })
        mock_search.search_contacts = AsyncMock(return_value={
            "hits": [
                {"id": str(uuid.uuid4()), "name": "John Doe", "phone_normalized": "+15551234567", "type": "contact"},
            ],
            "total": 1,
        })
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get("/api/v1/search?q=John")
        assert response.status_code == 200
        data = response.json()
        assert "messages" in data
        assert "chats" in data
        assert "contacts" in data
        assert data["messages"]["total"] == 1
        assert data["chats"]["total"] == 1
        assert data["contacts"]["total"] == 1

    @pytest.mark.asyncio
    async def test_search_messages_only(self, authenticated_client: AsyncClient, factory):
        """Test searching messages only"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.create_message(tenant, chat, sender=contact, text="Searchable message")
        await factory.session.commit()

        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_messages = AsyncMock(return_value={
            "hits": [{"id": str(uuid.uuid4()), "text": "Searchable message", "type": "message"}],
            "total": 1,
        })
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get("/api/v1/search/messages?q=Searchable")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1

    @pytest.mark.asyncio
    async def test_search_chats_only(self, authenticated_client: AsyncClient, factory):
        """Test searching chats only"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        await factory.create_chat(tenant, name="Searchable Chat", participants=[contact])
        await factory.session.commit()

        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_chats = AsyncMock(return_value={
            "hits": [{"id": str(uuid.uuid4()), "name": "Searchable Chat", "type": "chat"}],
            "total": 1,
        })
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get("/api/v1/search/chats?q=Searchable")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1

    @pytest.mark.asyncio
    async def test_search_contacts_only(self, authenticated_client: AsyncClient, factory):
        """Test searching contacts only"""
        tenant = await factory.create_tenant()
        await factory.create_contact(tenant, name="Searchable Contact")
        await factory.session.commit()

        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_contacts = AsyncMock(return_value={
            "hits": [{"id": str(uuid.uuid4()), "name": "Searchable Contact", "type": "contact"}],
            "total": 1,
        })
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get("/api/v1/search/contacts?q=Searchable")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1


class TestSearchFilters:
    """Test search with filters"""

    @pytest.mark.asyncio
    async def test_search_messages_with_chat_filter(self, authenticated_client: AsyncClient, factory):
        """Test searching messages filtered by chat"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat1 = await factory.create_chat(tenant, name="Chat 1", participants=[contact])
        chat2 = await factory.create_chat(tenant, name="Chat 2", participants=[contact])
        await factory.create_message(tenant, chat1, sender=contact, text="In chat 1")
        await factory.create_message(tenant, chat2, sender=contact, text="In chat 2")
        await factory.session.commit()

        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_messages = AsyncMock(return_value={
            "hits": [{"id": str(uuid.uuid4()), "text": "In chat 1", "chat_name": "Chat 1"}],
            "total": 1,
        })
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get(f"/api/v1/search/messages?q=In&chat_id={chat1.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1

        # Verify filter was passed
        mock_search.search_messages.assert_called_once()
        call_kwargs = mock_search.search_messages.call_args.kwargs
        assert call_kwargs["chat_id"] == chat1.id

    @pytest.mark.asyncio
    async def test_search_messages_with_date_range(self, authenticated_client: AsyncClient, factory):
        """Test searching messages with date range"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.create_message(tenant, chat, sender=contact, text="Recent")
        await factory.session.commit()

        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_messages = AsyncMock(return_value={"hits": [], "total": 0})
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get(
            "/api/v1/search/messages?q=test&date_from=2024-01-01T00:00:00Z&date_to=2024-12-31T23:59:59Z"
        )
        assert response.status_code == 200

        mock_search.search_messages.assert_called_once()
        call_kwargs = mock_search.search_messages.call_args.kwargs
        assert call_kwargs["date_from"] is not None
        assert call_kwargs["date_to"] is not None

    @pytest.mark.asyncio
    async def test_search_messages_by_type(self, authenticated_client: AsyncClient, factory):
        """Test searching messages by type"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await factory.create_message(tenant, chat, sender=contact, message_type=MessageType.IMAGE)
        await factory.session.commit()

        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_messages = AsyncMock(return_value={"hits": [], "total": 0})
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get("/api/v1/search/messages?q=test&message_type=image")
        assert response.status_code == 200

        mock_search.search_messages.assert_called_once()
        call_kwargs = mock_search.search_messages.call_args.kwargs
        assert call_kwargs["message_type"] == "image"

    @pytest.mark.asyncio
    async def test_search_chats_archived_filter(self, authenticated_client: AsyncClient, factory):
        """Test searching chats with archived filter"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        await factory.create_chat(tenant, name="Archived Chat", is_archived=True, participants=[contact])
        await factory.session.commit()

        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_chats = AsyncMock(return_value={"hits": [], "total": 0})
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get("/api/v1/search/chats?is_archived=true")
        assert response.status_code == 200

        mock_search.search_chats.assert_called_once()
        call_kwargs = mock_search.search_chats.call_args.kwargs
        assert call_kwargs["is_archived"] is True


class TestSearchSuggestions:
    """Test search suggestions/autocomplete"""

    @pytest.mark.asyncio
    async def test_get_search_suggestions(self, authenticated_client: AsyncClient, factory):
        """Test getting search suggestions"""
        tenant = await factory.create_tenant()
        for name in ["John Doe", "John Smith", "Jane Doe", "Bob Wilson"]:
            await factory.create_contact(tenant, name=name)
        await factory.session.commit()

        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_contacts = AsyncMock(return_value={
            "hits": [
                {"name": "John Doe"},
                {"name": "John Smith"},
            ],
            "total": 2,
        })
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get("/api/v1/search/suggestions?q=John")
        assert response.status_code == 200
        data = response.json()
        assert "suggestions" in data
        assert len(data["suggestions"]) == 2

    @pytest.mark.asyncio
    async def test_get_search_suggestions_min_length(self, authenticated_client: AsyncClient):
        """Test suggestions require minimum query length"""
        response = await authenticated_client.get("/api/v1/search/suggestions?q=J")
        assert response.status_code == 400
        assert "minimum" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_get_search_suggestions_limit(self, authenticated_client: AsyncClient):
        """Test suggestions limit parameter"""
        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_contacts = AsyncMock(return_value={
            "hits": [{"name": f"Contact {i}"} for i in range(10)],
            "total": 10,
        })
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get("/api/v1/search/suggestions?q=Contact&limit=5")
        assert response.status_code == 200
        data = response.json()
        assert len(data["suggestions"]) <= 5


class TestSearchPagination:
    """Test search result pagination"""

    @pytest.mark.asyncio
    async def test_search_messages_pagination(self, authenticated_client: AsyncClient, factory):
        """Test paginated search results"""
        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_messages = AsyncMock(return_value={
            "hits": [{"id": str(uuid.uuid4()), "text": f"Message {i}"} for i in range(20)],
            "total": 100,
        })
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get("/api/v1/search/messages?q=test&limit=10&offset=0")
        assert response.status_code == 200
        data = response.json()
        assert len(data["hits"]) == 10
        assert data["total"] == 100

        mock_search.search_messages.assert_called_once()
        call_kwargs = mock_search.search_messages.call_args.kwargs
        assert call_kwargs["limit"] == 10
        assert call_kwargs["offset"] == 0

    @pytest.mark.asyncio
    async def test_search_sort(self, authenticated_client: AsyncClient, factory):
        """Test search result sorting"""
        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_messages = AsyncMock(return_value={"hits": [], "total": 0})
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get("/api/v1/search/messages?q=test&sort=timestamp:asc")
        assert response.status_code == 200

        mock_search.search_messages.assert_called_once()
        call_kwargs = mock_search.search_messages.call_args.kwargs
        assert call_kwargs["sort"] == "timestamp:asc"


class TestSearchRBAC:
    """Test RBAC on search endpoints"""

    @pytest.mark.asyncio
    async def test_search_permission(self, async_client: AsyncClient, factory):
        """Test message:search permission required"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="viewer")  # Has message:search
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_messages = AsyncMock(return_value={"hits": [], "total": 0})
        mock_search.search_chats = AsyncMock(return_value={"hits": [], "total": 0})
        mock_search.search_contacts = AsyncMock(return_value={"hits": [], "total": 0})
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await async_client.get("/api/v1/search?q=test")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_search_analytics_permission(self, async_client: AsyncClient, factory):
        """Test analytics:read for search analytics"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="viewer")  # No analytics:read
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/search/analytics")
        assert response.status_code == 403


class TestSearchValidation:
    """Test search validation"""

    @pytest.mark.asyncio
    async def test_search_empty_query(self, authenticated_client: AsyncClient):
        """Test search with empty query"""
        response = await authenticated_client.get("/api/v1/search?q=")
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_search_query_too_long(self, authenticated_client: AsyncClient):
        """Test search with too long query"""
        long_query = "x" * 1000
        response = await authenticated_client.get(f"/api/v1/search?q={long_query}")
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_search_invalid_sort(self, authenticated_client: AsyncClient):
        """Test search with invalid sort field"""
        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.search_messages = AsyncMock(return_value={"hits": [], "total": 0})
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get("/api/v1/search/messages?q=test&sort=invalid_field:desc")
        # Should either reject or ignore invalid sort
        assert response.status_code in (200, 422)


class TestSearchIndexManagement:
    """Test search index management endpoints"""

    @pytest.mark.asyncio
    async def test_reindex_messages(self, authenticated_client: AsyncClient, factory):
        """Test triggering message reindex"""
        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.index_messages_batch = AsyncMock()
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.post("/api/v1/search/reindex/messages")
        assert response.status_code == 202
        data = response.json()
        assert "job_id" in data

    @pytest.mark.asyncio
    async def test_reindex_chats(self, authenticated_client: AsyncClient, factory):
        """Test triggering chat reindex"""
        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.post("/api/v1/search/reindex/chats")
        assert response.status_code == 202

    @pytest.mark.asyncio
    async def test_reindex_contacts(self, authenticated_client: AsyncClient, factory):
        """Test triggering contact reindex"""
        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.post("/api/v1/search/reindex/contacts")
        assert response.status_code == 202

    @pytest.mark.asyncio
    async def test_search_health(self, authenticated_client: AsyncClient, factory):
        """Test search service health check"""
        import whatsapp_sync.storage.search
        mock_search = AsyncMock(spec=SearchManager)
        mock_search.health_check = AsyncMock(return_value=True)
        mock_search.get_stats = AsyncMock(return_value={
            "messages": {"numberOfDocuments": 1000},
            "chats": {"numberOfDocuments": 50},
            "contacts": {"numberOfDocuments": 200},
        })
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        response = await authenticated_client.get("/api/v1/search/health")
        assert response.status_code == 200
        data = response.json()
        assert data["healthy"] is True
        assert "stats" in data