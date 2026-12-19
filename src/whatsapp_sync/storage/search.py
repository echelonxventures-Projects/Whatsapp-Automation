"""
Full-text search management using Meilisearch
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

import meilisearch
from meilisearch.errors import MeilisearchError

from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import Message, Chat, Contact


class SearchManager:
    """Manages full-text search indexes"""
    
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self._client: Optional[meilisearch.Client] = None
        self._indexes_initialized = False
    
    @property
    def client(self) -> meilisearch.Client:
        if self._client is None:
            self._client = meilisearch.Client(
                self.settings.meilisearch_url,
                self.settings.meilisearch_api_key,
            )
        return self._client
    
    async def initialize_indexes(self) -> None:
        """Create and configure search indexes"""
        if self._indexes_initialized:
            return
        
        # Messages index
        try:
            self.client.create_index("messages", {"primaryKey": "id"})
        except MeilisearchError:
            pass  # Index exists
        
        messages_index = self.client.index("messages")
        messages_index.update_settings({
            "searchableAttributes": [
                "text",
                "sender_name",
                "chat_name",
            ],
            "filterableAttributes": [
                "tenant_id",
                "chat_id",
                "sender_id",
                "message_type",
                "direction",
                "is_from_me",
                "timestamp",
            ],
            "sortableAttributes": [
                "timestamp",
                "created_at",
            ],
            "rankingRules": [
                "words",
                "typo",
                "proximity",
                "attribute",
                "sort",
                "exactness",
            ],
            "pagination": {
                "maxTotalHits": 1000,
            },
        })
        
        # Chats index
        try:
            self.client.create_index("chats", {"primaryKey": "id"})
        except MeilisearchError:
            pass
        
        chats_index = self.client.index("chats")
        chats_index.update_settings({
            "searchableAttributes": [
                "name",
                "description",
            ],
            "filterableAttributes": [
                "tenant_id",
                "chat_type",
                "is_archived",
                "last_message_at",
            ],
            "sortableAttributes": [
                "last_message_at",
                "message_count",
            ],
        })
        
        # Contacts index
        try:
            self.client.create_index("contacts", {"primaryKey": "id"})
        except MeilisearchError:
            pass
        
        contacts_index = self.client.index("contacts")
        contacts_index.update_settings({
            "searchableAttributes": [
                "name",
                "push_name",
                "phone_normalized",
            ],
            "filterableAttributes": [
                "tenant_id",
                "contact_type",
                "is_blocked",
                "is_business",
            ],
            "sortableAttributes": [
                "name",
                "created_at",
            ],
        })
        
        self._indexes_initialized = True
    
    # =========================================================================
    # Message Search
    # =========================================================================
    
    async def index_message(self, message: Message, chat_name: str = "", sender_name: str = "") -> None:
        """Index a single message"""
        await self.initialize_indexes()
        
        document = {
            "id": str(message.id),
            "tenant_id": str(message.tenant_id),
            "chat_id": str(message.chat_id),
            "sender_id": str(message.sender_id) if message.sender_id else None,
            "text": message.text or "",
            "message_type": message.message_type.value,
            "direction": message.direction.value,
            "is_from_me": message.is_from_me,
            "timestamp": message.timestamp.isoformat() if message.timestamp else None,
            "created_at": message.created_at.isoformat() if message.created_at else None,
            "chat_name": chat_name,
            "sender_name": sender_name,
            "wa_message_id": message.wa_message_id,
            "structured_content": message.structured_content,
            "reactions": message.reactions,
        }
        
        self.client.index("messages").add_documents([document])
    
    async def index_messages_batch(self, messages: list[tuple[Message, str, str]]) -> None:
        """Batch index messages (message, chat_name, sender_name)"""
        await self.initialize_indexes()
        
        documents = []
        for message, chat_name, sender_name in messages:
            documents.append({
                "id": str(message.id),
                "tenant_id": str(message.tenant_id),
                "chat_id": str(message.chat_id),
                "sender_id": str(message.sender_id) if message.sender_id else None,
                "text": message.text or "",
                "message_type": message.message_type.value,
                "direction": message.direction.value,
                "is_from_me": message.is_from_me,
                "timestamp": message.timestamp.isoformat() if message.timestamp else None,
                "created_at": message.created_at.isoformat() if message.created_at else None,
                "chat_name": chat_name,
                "sender_name": sender_name,
                "wa_message_id": message.wa_message_id,
                "structured_content": message.structured_content,
                "reactions": message.reactions,
            })
        
        if documents:
            self.client.index("messages").add_documents(documents)
    
    async def search_messages(
        self,
        tenant_id: uuid.UUID,
        query: str,
        chat_id: Optional[uuid.UUID] = None,
        sender_id: Optional[uuid.UUID] = None,
        message_type: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: int = 20,
        offset: int = 0,
        sort: str = "timestamp:desc",
    ) -> dict:
        """Search messages with filters"""
        await self.initialize_indexes()
        
        filter_parts = [f"tenant_id = {tenant_id}"]
        
        if chat_id:
            filter_parts.append(f"chat_id = {chat_id}")
        if sender_id:
            filter_parts.append(f"sender_id = {sender_id}")
        if message_type:
            filter_parts.append(f"message_type = {message_type}")
        if date_from:
            filter_parts.append(f"timestamp >= {date_from.isoformat()}")
        if date_to:
            filter_parts.append(f"timestamp <= {date_to.isoformat()}")
        
        filter_expr = " AND ".join(filter_parts)
        
        return self.client.index("messages").search(query, {
            "filter": filter_expr,
            "limit": limit,
            "offset": offset,
            "sort": [sort],
            "attributesToRetrieve": [
                "id", "tenant_id", "chat_id", "sender_id", "text",
                "message_type", "direction", "is_from_me", "timestamp",
                "chat_name", "sender_name", "wa_message_id",
            ],
        })
    
    async def delete_message(self, message_id: uuid.UUID) -> None:
        """Remove message from index"""
        await self.initialize_indexes()
        self.client.index("messages").delete_document(str(message_id))
    
    async def delete_tenant_messages(self, tenant_id: uuid.UUID) -> None:
        """Delete all messages for a tenant"""
        await self.initialize_indexes()
        self.client.index("messages").delete_documents_by_filter(f"tenant_id = {tenant_id}")
    
    # =========================================================================
    # Chat Search
    # =========================================================================
    
    async def index_chat(self, chat: Chat) -> None:
        """Index a chat"""
        await self.initialize_indexes()
        
        document = {
            "id": str(chat.id),
            "tenant_id": str(chat.tenant_id),
            "name": chat.name or "",
            "description": chat.description or "",
            "chat_type": chat.chat_type.value,
            "is_archived": chat.is_archived,
            "is_pinned": chat.is_pinned,
            "last_message_at": chat.last_message_at.isoformat() if chat.last_message_at else None,
            "message_count": chat.message_count,
            "unread_count": chat.unread_count,
            "wa_id": chat.wa_id,
        }
        
        self.client.index("chats").add_documents([document])
    
    async def search_chats(
        self,
        tenant_id: uuid.UUID,
        query: str = "",
        chat_type: Optional[str] = None,
        is_archived: Optional[bool] = None,
        limit: int = 20,
        offset: int = 0,
        sort: str = "last_message_at:desc",
    ) -> dict:
        """Search chats"""
        await self.initialize_indexes()
        
        filter_parts = [f"tenant_id = {tenant_id}"]
        
        if chat_type:
            filter_parts.append(f"chat_type = {chat_type}")
        if is_archived is not None:
            filter_parts.append(f"is_archived = {str(is_archived).lower()}")
        
        filter_expr = " AND ".join(filter_parts) if filter_parts else ""
        
        return self.client.index("chats").search(query, {
            "filter": filter_expr,
            "limit": limit,
            "offset": offset,
            "sort": [sort],
        })
    
    async def delete_chat(self, chat_id: uuid.UUID) -> None:
        """Remove chat from index"""
        await self.initialize_indexes()
        self.client.index("chats").delete_document(str(chat_id))
    
    # =========================================================================
    # Contact Search
    # =========================================================================
    
    async def index_contact(self, contact: Contact) -> None:
        """Index a contact"""
        await self.initialize_indexes()
        
        document = {
            "id": str(contact.id),
            "tenant_id": str(contact.tenant_id),
            "name": contact.name or "",
            "push_name": contact.push_name or "",
            "phone_normalized": contact.phone_normalized or "",
            "contact_type": contact.contact_type.value,
            "is_blocked": contact.is_blocked,
            "is_business": contact.is_business,
            "wa_id": contact.wa_id,
        }
        
        self.client.index("contacts").add_documents([document])
    
    async def search_contacts(
        self,
        tenant_id: uuid.UUID,
        query: str = "",
        contact_type: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> dict:
        """Search contacts"""
        await self.initialize_indexes()
        
        filter_parts = [f"tenant_id = {tenant_id}"]
        
        if contact_type:
            filter_parts.append(f"contact_type = {contact_type}")
        
        filter_expr = " AND ".join(filter_parts)
        
        return self.client.index("contacts").search(query, {
            "filter": filter_expr,
            "limit": limit,
            "offset": offset,
        })
    
    async def delete_contact(self, contact_id: uuid.UUID) -> None:
        """Remove contact from index"""
        await self.initialize_indexes()
        self.client.index("contacts").delete_document(str(contact_id))
    
    # =========================================================================
    # Health & Stats
    # =========================================================================
    
    async def health_check(self) -> bool:
        """Check search service health"""
        try:
            self.client.health()
            return True
        except Exception:
            return False
    
    async def get_stats(self) -> dict:
        """Get index statistics"""
        await self.initialize_indexes()
        return {
            "messages": self.client.index("messages").get_stats(),
            "chats": self.client.index("chats").get_stats(),
            "contacts": self.client.index("contacts").get_stats(),
        }


# Global instance
_search_manager: Optional[SearchManager] = None


def get_search_manager() -> SearchManager:
    """Get global search manager instance"""
    global _search_manager
    if _search_manager is None:
        _search_manager = SearchManager()
    return _search_manager
