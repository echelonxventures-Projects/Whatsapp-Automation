"""
WhatsApp Export Connector
Parses WhatsApp chat export files (_chat.txt) and media folders
"""

import re
import hashlib
import mimetypes
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncGenerator, Optional, BinaryIO
from uuid import uuid4

from whatsapp_sync.ingestion.base import (
    BaseConnector,
    ConnectorResult,
    ParsedContact,
    ParsedChat,
    ParsedMessage,
    ParsedMedia,
)
from whatsapp_sync.domain.models import MessageType, MessageDirection, ContactType


class WhatsAppExportConnector(BaseConnector):
    """Connector for WhatsApp chat export files"""
    
    # WhatsApp export format regex patterns
    # Format: [DD/MM/YYYY, HH:MM:SS] Name: Message
    # Or: [DD/MM/YY, HH:MM:SS] Name: Message
    # Or with AM/PM: [DD/MM/YYYY, HH:MM:SS AM] Name: Message
    MSG_PATTERN = re.compile(
        r'^\[(\d{1,2}/\d{1,2}/\d{2,4}),\s*(\d{1,2}:\d{2}:\d{2}(?:\s*[AP]M)?)\]\s+([^:]+):\s*(.*)$'
    )
    
    # System messages: [DD/MM/YYYY, HH:MM:SS] Message (no colon after name)
    SYSTEM_PATTERN = re.compile(
        r'^\[(\d{1,2}/\d{1,2}/\d{2,4}),\s*(\d{1,2}:\d{2}:\d{2}(?:\s*[AP]M)?)\]\s+(.+)$'
    )
    
    # Media message pattern: [DATE] Name: <Media omitted> or <attached: filename>
    MEDIA_PATTERN = re.compile(r'^(?:<attached:\s*([^>]+)>)|(?:<Media omitted>)$')
    
    # Reaction pattern: [DATE] Name: \u200e reacted \u200e"👍" to your message
    REACTION_PATTERN = re.compile(
        r'reacted\s+"([^"]+)"\s+to\s+(?:your|"([^"]+)")\s+message'
    )
    
    # Deleted message pattern: [DATE] Name: This message was deleted
    DELETED_PATTERN = re.compile(r'This message was deleted', re.IGNORECASE)
    
    # Edited message pattern: [DATE] Name: <This message was edited>
    EDITED_PATTERN = re.compile(r'<This message was edited>')
    
    def __init__(self, config: dict):
        super().__init__(config)
        self.export_path = Path(config.get("export_path", "./exports"))
        self.media_path = Path(config.get("media_path", "./exports/media"))
        self.encoding = config.get("encoding", "utf-8")
        self._chat_cache: dict[str, ParsedChat] = {}
    
    @property
    def connector_type(self) -> str:
        return "whatsapp_export"
    
    @property
    def capabilities(self) -> list[str]:
        return [
            "discover_chats",
            "fetch_messages",
            "fetch_media",
            "incremental_sync",
            "parse_text",
            "parse_media",
            "parse_reactions",
            "parse_edits",
            "parse_deletions",
            "parse_system_messages",
            "contact_resolution",
            "group_support",
        ]
    
    @property
    def config_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "export_path": {"type": "string", "description": "Path to exported _chat.txt files"},
                "media_path": {"type": "string", "description": "Path to media files"},
                "encoding": {"type": "string", "default": "utf-8", "description": "File encoding"},
            },
            "required": ["export_path"],
        }
    
    async def test_connection(self) -> ConnectorResult:
        """Verify export path exists and has readable files"""
        result = ConnectorResult(success=False)
        
        if not self.export_path.exists():
            result.error_message = f"Export path does not exist: {self.export_path}"
            return result
        
        if not self.export_path.is_dir():
            result.error_message = f"Export path is not a directory: {self.export_path}"
            return result
        
        # Count export files
        txt_files = list(self.export_path.glob("*_chat.txt"))
        txt_files.extend(self.export_path.glob("*.txt"))
        
        if not txt_files:
            result.error_message = f"No export files found in {self.export_path}"
            return result
        
        result.success = True
        result.items_processed = len(txt_files)
        result.metadata["export_files"] = [f.name for f in txt_files]
        result.metadata["export_path"] = str(self.export_path)
        result.metadata["media_path"] = str(self.media_path) if self.media_path.exists() else None
        
        return result
    
    async def discover_sources(self) -> AsyncGenerator[ParsedChat, None]:
        """Discover all chat export files"""
        txt_files = list(self.export_path.glob("*_chat.txt"))
        txt_files.extend(self.export_path.glob("*.txt"))
        
        for filepath in txt_files:
            if filepath.name.startswith("."):
                continue
            
            chat = await self._parse_chat_file(filepath)
            if chat:
                self._chat_cache[chat.wa_id] = chat
                yield chat
    
    async def fetch_messages(
        self,
        chat_wa_id: str,
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
        limit: Optional[int] = None,
    ) -> AsyncGenerator[tuple[ParsedMessage, Optional[ParsedMedia]], None]:
        """Fetch messages from a specific chat export"""
        chat = self._chat_cache.get(chat_wa_id)
        if not chat:
            # Try to find and parse the chat file
            for filepath in self.export_path.glob("*.txt"):
                if self._extract_chat_id(filepath) == chat_wa_id:
                    chat = await self._parse_chat_file(filepath)
                    if chat:
                        self._chat_cache[chat_wa_id] = chat
                    break
        
        if not chat:
            return
        
        filepath = self.export_path / f"{chat_wa_id.replace('@c.us', '').replace('@g.us', '')}_chat.txt"
        if not filepath.exists():
            # Try alternative naming
            for f in self.export_path.glob("*.txt"):
                if self._extract_chat_id(f) == chat_wa_id:
                    filepath = f
                    break
        
        if not filepath.exists():
            return
        
        count = 0
        async for message, media in self._parse_messages_from_file(filepath, chat):
            # Apply time filters
            if since and message.timestamp < since:
                continue
            if until and message.timestamp > until:
                continue
            
            yield message, media
            count += 1
            
            if limit and count >= limit:
                break
    
    async def fetch_media(self, media: ParsedMedia) -> Optional[bytes]:
        """Fetch media file from export media folder"""
        if not media.file_path:
            return None
        
        file_path = Path(media.file_path)
        if not file_path.is_absolute():
            file_path = self.media_path / media.file_path
        
        if not file_path.exists():
            # Try to find by hash in media folder
            for f in self.media_path.rglob("*"):
                if f.is_file():
                    with open(f, "rb") as fp:
                        if hashlib.sha256(fp.read()).hexdigest() == media.sha256_hash:
                            file_path = f
                            break
        
        if file_path.exists():
            with open(file_path, "rb") as f:
                return f.read()
        
        return None
    
    # =========================================================================
    # Private parsing methods
    # =========================================================================
    
    def _extract_chat_id(self, filepath: Path) -> str:
        """Extract chat identifier from filename"""
        name = filepath.stem
        if name.endswith("_chat"):
            name = name[:-5]
        # Sanitize
        name = re.sub(r'[^\w\-_]', '_', name)
        return f"{name}@c.us" if not name.endswith("@g.us") else name
    
    async def _parse_chat_file(self, filepath: Path) -> Optional[ParsedChat]:
        """Parse chat metadata from export file"""
        chat_id = self._extract_chat_id(filepath)
        chat_name = filepath.stem.replace("_chat", "")
        
        # Peek at first few messages to determine chat type and participants
        participants = []
        message_count = 0
        
        try:
            with open(filepath, 'r', encoding=self.encoding, errors='ignore') as f:
                for line in f:
                    if message_count >= 50:  # Sample first 50 lines
                        break
                    
                    msg_match = self.MSG_PATTERN.match(line)
                    if msg_match:
                        _, _, sender, _ = msg_match.groups()
                        sender = sender.strip()
                        # Create contact from sender
                        contact = ParsedContact(
                            wa_id=f"{sender.replace(' ', '').lower()}@c.us",
                            name=sender,
                            push_name=sender,
                            contact_type=ContactType.INDIVIDUAL.value,
                        )
                        if contact not in participants:
                            participants.append(contact)
                        message_count += 1
        except Exception:
            pass
        
        # Determine chat type
        chat_type = ContactType.GROUP.value if len(participants) > 2 else ContactType.INDIVIDUAL.value
        if chat_id.endswith("@g.us"):
            chat_type = ContactType.GROUP.value
        
        return ParsedChat(
            wa_id=chat_id,
            name=chat_name,
            chat_type=chat_type,
            participants=participants,
            source_data={
                "export_file": filepath.name,
                "export_path": str(filepath),
            },
        )
    
    def _parse_timestamp(self, date_str: str, time_str: str) -> datetime:
        """Parse timestamp from date and time strings"""
        # Handle AM/PM
        time_str = time_str.strip().upper()
        has_am_pm = "AM" in time_str or "PM" in time_str
        if has_am_pm:
            time_str = time_str.replace("AM", "").replace("PM", "").strip()
        
        formats = [
            "%d/%m/%Y %H:%M:%S",
            "%d/%m/%y %H:%M:%S",
            "%d/%m/%Y %I:%M:%S",
            "%d/%m/%y %I:%M:%S",
        ]
        
        for fmt in formats:
            try:
                dt = datetime.strptime(f"{date_str} {time_str}", fmt)
                if has_am_pm and "PM" in time_str.upper() and dt.hour != 12:
                    dt = dt.replace(hour=dt.hour + 12)
                elif has_am_pm and "AM" in time_str.upper() and dt.hour == 12:
                    dt = dt.replace(hour=0)
                return dt.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
        
        return datetime.now(timezone.utc)
    
    def _detect_message_type(self, text: str) -> tuple[MessageType, Optional[dict]]:
        """Detect message type from text content"""
        # Check for media
        media_match = self.MEDIA_PATTERN.match(text.strip())
        if media_match:
            filename = media_match.group(1)
            if filename:
                mime_type, _ = mimetypes.guess_type(filename)
                if mime_type:
                    if mime_type.startswith("image/"):
                        return MessageType.IMAGE, {"filename": filename}
                    elif mime_type.startswith("video/"):
                        return MessageType.VIDEO, {"filename": filename}
                    elif mime_type.startswith("audio/"):
                        return MessageType.AUDIO, {"filename": filename}
                return MessageType.DOCUMENT, {"filename": filename}
            return MessageType.UNKNOWN, {}
        
        # Check for reaction
        reaction_match = self.REACTION_PATTERN.search(text)
        if reaction_match:
            emoji = reaction_match.group(1)
            target_msg = reaction_match.group(2)
            return MessageType.REACTION, {"emoji": emoji, "target_message": target_msg}
        
        # Check for deleted
        if self.DELETED_PATTERN.search(text):
            return MessageType.SYSTEM, {"action": "deleted"}
        
        # Check for edited
        if self.EDITED_PATTERN.search(text):
            return MessageType.SYSTEM, {"action": "edited"}
        
        # Check for location
        if "location" in text.lower() and ("maps.google" in text or "maps.apple" in text):
            return MessageType.LOCATION, {"url": text}
        
        # Check for contact card
        if text.startswith("Contact card:") or "vcard" in text.lower():
            return MessageType.CONTACT, {"vcard": text}
        
        # Check for poll
        if "POLL:" in text.upper() or "poll" in text.lower():
            return MessageType.POLL, {"content": text}
        
        return MessageType.TEXT, {}
    
    async def _parse_messages_from_file(
        self,
        filepath: Path,
        chat: ParsedChat,
    ) -> AsyncGenerator[tuple[ParsedMessage, Optional[ParsedMedia]], None]:
        """Parse all messages from a chat export file"""
        line_num = 0
        current_msg: Optional[ParsedMessage] = None
        current_media: Optional[ParsedMedia] = None
        
        try:
            with open(filepath, 'r', encoding=self.encoding, errors='ignore') as f:
                for line in f:
                    line_num += 1
                    line = line.rstrip('\n')
                    
                    # Try to match message pattern
                    msg_match = self.MSG_PATTERN.match(line)
                    
                    if msg_match:
                        # Yield previous message if exists
                        if current_msg:
                            yield current_msg, current_media
                        
                        date_str, time_str, sender, text = msg_match.groups()
                        timestamp = self._parse_timestamp(date_str, time_str)
                        sender = sender.strip()
                        text = text.strip()
                        
                        # Detect message type
                        msg_type, structured = self._detect_message_type(text)
                        
                        # Check if from me (WhatsApp exports mark own messages differently)
                        is_from_me = "you" in sender.lower() or sender.lower() in ["you", "me"]
                        
                        # Create message
                        current_msg = ParsedMessage(
                            wa_message_id=f"{chat.wa_id}_{int(timestamp.timestamp())}_{line_num}",
                            wa_chat_id=chat.wa_id,
                            wa_sender_id=f"{sender.replace(' ', '').lower()}@c.us",
                            text=text if msg_type == MessageType.TEXT else None,
                            message_type=msg_type.value,
                            direction=MessageDirection.OUTBOUND.value if is_from_me else MessageDirection.INBOUND.value,
                            timestamp=timestamp,
                            structured_content=structured,
                            is_from_me=is_from_me,
                            source_data={
                                "line_number": line_num,
                                "raw_sender": sender,
                                "export_file": filepath.name,
                            },
                        )
                        
                        current_media = None
                        
                        # Handle media if present
                        if msg_type in (MessageType.IMAGE, MessageType.VIDEO, MessageType.AUDIO, MessageType.DOCUMENT):
                            filename = structured.get("filename", "")
                            if filename:
                                media = await self._create_media_record(filename, chat.wa_id)
                                if media:
                                    current_media = media
                                    current_msg.media = {
                                        "wa_media_id": media.wa_media_id,
                                        "filename": filename,
                                        "mime_type": media.mime_type,
                                    }
                        
                    elif current_msg and line.strip():
                        # Continuation of previous message
                        current_msg.text = (current_msg.text or "") + "\n" + line.strip()
                
                # Yield last message
                if current_msg:
                    yield current_msg, current_media
                    
        except Exception as e:
            # Log error but continue
            pass
    
    async def _create_media_record(self, filename: str, chat_wa_id: str) -> Optional[ParsedMedia]:
        """Create media record from exported file"""
        # Search for media file
        media_file = None
        for ext in [".jpg", ".jpeg", ".png", ".gif", ".webp", ".mp4", ".mov", ".opus", ".ogg", ".pdf", ".doc", ".docx"]:
            potential = self.media_path / f"{filename}{ext}"
            if potential.exists():
                media_file = potential
                break
        
        if not media_file:
            # Try without extension
            for f in self.media_path.rglob(f"{filename}*"):
                if f.is_file():
                    media_file = f
                    break
        
        if not media_file or not media_file.exists():
            return None
        
        # Calculate hash
        sha256_hash = hashlib.sha256()
        with open(media_file, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256_hash.update(chunk)
        
        mime_type, _ = mimetypes.guess_type(str(media_file))
        if not mime_type:
            mime_type = "application/octet-stream"
        
        # Determine media type
        media_type = MessageType.DOCUMENT.value
        if mime_type.startswith("image/"):
            media_type = MessageType.IMAGE.value
        elif mime_type.startswith("video/"):
            media_type = MessageType.VIDEO.value
        elif mime_type.startswith("audio/"):
            media_type = MessageType.AUDIO.value
        
        return ParsedMedia(
            wa_media_id=f"media_{sha256_hash.hexdigest()[:16]}",
            filename=media_file.name,
            mime_type=mime_type,
            media_type=media_type,
            file_size=media_file.stat().st_size,
            sha256_hash=sha256_hash.hexdigest(),
            file_path=str(media_file.relative_to(self.media_path)) if media_file.is_relative_to(self.media_path) else str(media_file),
        )
