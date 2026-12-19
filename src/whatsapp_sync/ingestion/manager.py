"""
Ingestion Manager - Orchestrates the ingestion pipeline
"""

import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import (
    Tenant,
    Contact,
    Chat,
    Message,
    Media,
    Subscription,
    Connector,
    IngestionJob,
    IngestionStatus,
    MessageType,
    MessageDirection,
    ContactType,
)
from whatsapp_sync.ingestion.base import ConnectorResult, ParsedContact, ParsedChat, ParsedMessage, ParsedMedia
from whatsapp_sync.ingestion.whatsapp_export import WhatsAppExportConnector
from whatsapp_sync.storage.database import get_database_manager
from whatsapp_sync.storage.object_storage import get_object_storage
from whatsapp_sync.storage.search import get_search_manager


class IngestionManager:
    """Manages the complete ingestion pipeline"""
    
    def __init__(self, tenant_id: UUID, settings=None):
        self.tenant_id = tenant_id
        self.settings = settings or get_settings()
        self.db = get_database_manager()
        self.object_storage = get_object_storage()
        self.search = get_search_manager()
        self._connectors: dict[str, WhatsAppExportConnector] = {}
    
    def get_connector(self, connector_type: str, config: dict) -> WhatsAppExportConnector:
        """Get or create connector instance"""
        if connector_type not in self._connectors:
            if connector_type == "whatsapp_export":
                self._connectors[connector_type] = WhatsAppExportConnector(config)
            else:
                raise ValueError(f"Unknown connector type: {connector_type}")
        return self._connectors[connector_type]
    
    async def run_subscription(self, subscription: Subscription) -> ConnectorResult:
        """Run a complete subscription ingestion"""
        job = IngestionJob(
            tenant_id=self.tenant_id,
            subscription_id=subscription.id,
            connector_id=subscription.connector_id,
            triggered_by="schedule",
            status=IngestionStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
            config_snapshot=subscription.config,
        )
        
        async with self.db.session() as session:
            session.add(job)
            await session.commit()
            await session.refresh(job)
        
        try:
            result = await self._execute_ingestion(job, subscription)
            
            # Update job with results
            async with self.db.session() as session:
                job.status = IngestionStatus.COMPLETED if result.success else IngestionStatus.FAILED
                job.completed_at = datetime.now(timezone.utc)
                job.total_items = result.items_processed
                job.successful_items = result.items_created + result.items_updated
                job.failed_items = result.items_failed
                job.error_message = result.error_message
                job.error_details = result.error_details
                
                # Update subscription stats
                subscription.last_run_at = datetime.now(timezone.utc)
                subscription.total_runs += 1
                if result.success:
                    subscription.successful_runs += 1
                    subscription.consecutive_failures = 0
                else:
                    subscription.failed_runs += 1
                    subscription.consecutive_failures += 1
                    if subscription.consecutive_failures >= subscription.max_consecutive_failures:
                        subscription.status = "error"
                
                session.add(job)
                session.add(subscription)
                await session.commit()
            
            return result
            
        except Exception as e:
            # Mark job as failed
            async with self.db.session() as session:
                job.status = IngestionStatus.FAILED
                job.completed_at = datetime.now(timezone.utc)
                job.error_message = str(e)
                session.add(job)
                await session.commit()
            
            return ConnectorResult(
                success=False,
                error_message=str(e),
                error_details={"exception": type(e).__name__},
            )
    
    async def _execute_ingestion(self, job: IngestionJob, subscription: Subscription) -> ConnectorResult:
        """Execute the actual ingestion logic"""
        connector = self.get_connector("whatsapp_export", subscription.config)
        await connector.initialize()
        
        result = ConnectorResult(success=True)
        
        # Discover chats
        async for parsed_chat in connector.discover_sources():
            # Apply selection policy filters
            if not self._matches_selection_policy(parsed_chat, subscription.selection_policy, subscription.filters):
                continue
            
            # Process chat
            chat_result = await self._process_chat(session, parsed_chat, connector)
            result.items_processed += chat_result.items_processed
            result.items_created += chat_result.items_created
            result.items_updated += chat_result.items_updated
            result.items_failed += chat_result.items_failed
        
        return result
    
    def _matches_selection_policy(self, chat: ParsedChat, policy: dict, filters: dict) -> bool:
        """Check if chat matches selection policy"""
        # Implement P21-inspired selection policy
        # For now, accept all
        return True
    
    async def _process_chat(
        self,
        session: AsyncSession,
        parsed_chat: ParsedChat,
        connector: WhatsAppExportConnector,
    ) -> ConnectorResult:
        """Process a single chat and its messages"""
        result = ConnectorResult(success=True)
        
        # Upsert contacts (participants)
        contact_map = {}
        for parsed_contact in parsed_chat.participants:
            contact = await self._upsert_contact(session, parsed_contact)
            contact_map[parsed_contact.wa_id] = contact
        
        # Upsert chat
        chat = await self._upsert_chat(session, parsed_chat, contact_map)
        
        # Fetch and process messages
        since = None  # Could be incremental from last sync
        async for parsed_message, parsed_media in connector.fetch_messages(chat.wa_id, since=since):
            msg_result = await self._process_message(session, chat, parsed_message, parsed_media, contact_map)
            result.items_processed += 1
            if msg_result:
                result.items_created += 1
            else:
                result.items_updated += 1
        
        return result
    
    async def _upsert_contact(self, session: AsyncSession, parsed: ParsedContact) -> Contact:
        """Insert or update contact"""
        stmt = select(Contact).where(
            Contact.tenant_id == self.tenant_id,
            Contact.wa_id == parsed.wa_id,
        )
        result = await session.execute(stmt)
        contact = result.scalar_one_or_none()
        
        if contact:
            # Update existing
            contact.name = parsed.name or contact.name
            contact.push_name = parsed.push_name or contact.push_name
            contact.phone_normalized = parsed.phone_normalized or contact.phone_normalized
            contact.phone_raw = parsed.phone_raw or contact.phone_raw
            contact.contact_type = ContactType(parsed.contact_type)
            contact.profile_pic_url = parsed.profile_pic_url or contact.profile_pic_url
            contact.about = parsed.about or contact.about
            contact.is_business = parsed.is_business
            contact.source_data = {**contact.source_data, **parsed.source_data}
        else:
            # Create new
            contact = Contact(
                tenant_id=self.tenant_id,
                wa_id=parsed.wa_id,
                phone_normalized=parsed.phone_normalized,
                phone_raw=parsed.phone_raw,
                name=parsed.name,
                push_name=parsed.push_name,
                contact_type=ContactType(parsed.contact_type),
                profile_pic_url=parsed.profile_pic_url,
                about=parsed.about,
                is_business=parsed.is_business,
                source_data=parsed.source_data,
            )
            session.add(contact)
        
        await session.flush()
        return contact
    
    async def _upsert_chat(
        self,
        session: AsyncSession,
        parsed: ParsedChat,
        contact_map: dict[str, Contact],
    ) -> Chat:
        """Insert or update chat"""
        stmt = select(Chat).where(
            Chat.tenant_id == self.tenant_id,
            Chat.wa_id == parsed.wa_id,
        )
        result = await session.execute(stmt)
        chat = result.scalar_one_or_none()
        
        if chat:
            # Update existing
            chat.name = parsed.name or chat.name
            chat.chat_type = ContactType(parsed.chat_type)
            chat.description = parsed.description or chat.description
            chat.profile_pic_url = parsed.profile_pic_url or chat.profile_pic_url
            chat.is_archived = parsed.is_archived
            chat.is_pinned = parsed.is_pinned
            chat.source_data = {**chat.source_data, **parsed.source_data}
        else:
            # Create new
            chat = Chat(
                tenant_id=self.tenant_id,
                wa_id=parsed.wa_id,
                name=parsed.name,
                chat_type=ContactType(parsed.chat_type),
                description=parsed.description,
                profile_pic_url=parsed.profile_pic_url,
                is_archived=parsed.is_archived,
                is_pinned=parsed.is_pinned,
                source_data=parsed.source_data,
            )
            session.add(chat)
        
        await session.flush()
        
        # Upsert participants
        for wa_id, contact in contact_map.items():
            stmt = select(ChatParticipant).where(
                ChatParticipant.chat_id == chat.id,
                ChatParticipant.contact_id == contact.id,
            )
            result = await session.execute(stmt)
            participant = result.scalar_one_or_none()
            
            if not participant:
                participant = ChatParticipant(
                    chat_id=chat.id,
                    contact_id=contact.id,
                    is_admin=False,
                    is_creator=False,
                )
                session.add(participant)
        
        return chat
    
    async def _process_message(
        self,
        session: AsyncSession,
        chat: Chat,
        parsed_message: ParsedMessage,
        parsed_media: Optional[ParsedMedia],
        contact_map: dict[str, Contact],
    ) -> bool:
        """Process a single message, returns True if created, False if updated"""
        # Check if message already exists
        stmt = select(Message).where(
            Message.tenant_id == self.tenant_id,
            Message.wa_message_id == parsed_message.wa_message_id,
        )
        result = await session.execute(stmt)
        message = result.scalar_one_or_none()
        
        # Get sender contact
        sender = contact_map.get(parsed_message.wa_sender_id)
        
        # Handle media
        media = None
        if parsed_media:
            media = await self._upsert_media(session, parsed_media)
            # Upload to object storage
            if parsed_media.file_path:
                with open(parsed_media.file_path, "rb") as f:
                    storage_path, key = await self.object_storage.put_media(
                        tenant_id=str(self.tenant_id),
                        media_id=str(media.id),
                        filename=parsed_media.filename or "media",
                        data=f,
                        content_type=parsed_media.mime_type,
                    )
                media.storage_path = key
                media.storage_bucket = self.settings.s3_bucket
        
        is_new = False
        if message:
            # Update existing
            message.text = parsed_message.text
            message.message_type = MessageType(parsed_message.message_type)
            message.direction = MessageDirection(parsed_message.direction)
            message.structured_content = parsed_message.structured_content
            message.reactions = parsed_message.reactions
            message.is_from_me = parsed_message.is_from_me
            message.is_forwarded = parsed_message.is_forwarded
            message.is_starred = parsed_message.is_starred
            message.is_system = parsed_message.is_system
            message.edited_at = parsed_message.edited_at
            message.deleted_at = parsed_message.deleted_at
            message.source_data = {**message.source_data, **parsed_message.source_data}
            
            if media:
                message.media_id = media.id
        else:
            # Create new
            is_new = True
            message = Message(
                tenant_id=self.tenant_id,
                chat_id=chat.id,
                sender_id=sender.id if sender else None,
                wa_message_id=parsed_message.wa_message_id,
                wa_chat_id=parsed_message.wa_chat_id,
                wa_sender_id=parsed_message.wa_sender_id,
                text=parsed_message.text,
                message_type=MessageType(parsed_message.message_type),
                direction=MessageDirection(parsed_message.direction),
                timestamp=parsed_message.timestamp,
                structured_content=parsed_message.structured_content,
                reactions=parsed_message.reactions,
                is_from_me=parsed_message.is_from_me,
                is_forwarded=parsed_message.is_forwarded,
                is_starred=parsed_message.is_starred,
                is_system=parsed_message.is_system,
                edited_at=parsed_message.edited_at,
                deleted_at=parsed_message.deleted_at,
                media_id=media.id if media else None,
                source_data=parsed_message.source_data,
            )
            session.add(message)
        
        await session.flush()
        
        # Index in search
        if self.settings.enable_full_text_search:
            sender_name = sender.name if sender else (sender.push_name if sender else "Unknown")
            await self.search.index_message(message, chat.name or "", sender_name)
        
        return is_new
    
    async def _upsert_media(self, session: AsyncSession, parsed: ParsedMedia) -> Media:
        """Insert or update media"""
        stmt = select(Media).where(
            Media.tenant_id == self.tenant_id,
            Media.sha256_hash == parsed.sha256_hash,
        )
        result = await session.execute(stmt)
        media = result.scalar_one_or_none()
        
        if media:
            return media
        
        media = Media(
            tenant_id=self.tenant_id,
            wa_media_id=parsed.wa_media_id,
            filename=parsed.filename,
            mime_type=parsed.mime_type,
            media_type=MessageType(parsed.media_type),
            file_size=parsed.file_size,
            sha256_hash=parsed.sha256_hash,
            width=parsed.width,
            height=parsed.height,
            duration=parsed.duration,
            storage_path="",  # Will be set after upload
            storage_bucket=self.settings.s3_bucket,
            source_data=parsed.source_data,
        )
        session.add(media)
        await session.flush()
        return media
