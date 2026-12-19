"""
CLI Commands for Exporting Data to JSON/CSV
"""

import asyncio
import csv
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table

from whatsapp_sync.cli.main import (
    console,
    get_tenant_id,
    print_error,
    print_json,
    print_success,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import (
    Tenant, Contact, Chat, Message, Media, MessageType, MessageDirection, ContactType
)
from whatsapp_sync.storage.database import get_database_manager

# Create export subcommand app
export_app = typer.Typer(
    name="export",
    help="📤 Export data to JSON/CSV",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

@export_app.command("contacts")
def export_contacts(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    output: Path = typer.Option(..., "--output", "-o", help="Output file path"),
    format: str = typer.Option("json", "--format", "-f", help="Output format: json, csv"),
    contact_type: Optional[str] = typer.Option(None, "--type", help="Filter by contact type"),
    include_blocked: bool = typer.Option(False, "--include-blocked", help="Include blocked contacts"),
    include_deleted: bool = typer.Option(False, "--include-deleted", help="Include soft-deleted contacts"),
    limit: Optional[int] = typer.Option(None, "--limit", help="Maximum records to export"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output summary as JSON"),
):
    """
    Export contacts to JSON or CSV.
    
    Examples:
      wa-sync export contacts --tenant my-company --output contacts.json
      wa-sync export contacts --tenant my-company --output contacts.csv --format csv
      wa-sync export contacts --tenant my-company --type individual --output contacts.json
    """
    asyncio.run(_export_contacts_async(
        tenant=tenant,
        output=output,
        format=format,
        contact_type=contact_type,
        include_blocked=include_blocked,
        include_deleted=include_deleted,
        limit=limit,
        json_output=json_output,
    ))

async def _export_contacts_async(
    tenant: Optional[str],
    output: Path,
    format: str,
    contact_type: Optional[str],
    include_blocked: bool,
    include_deleted: bool,
    limit: Optional[int],
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    if format not in ("json", "csv"):
        print_error(f"Invalid format: {format}. Use 'json' or 'csv'")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # Build query
        stmt = select(Contact).where(Contact.tenant_id == tenant_obj.id)
        
        if not include_deleted:
            stmt = stmt.where(Contact.is_deleted == False)
        if not include_blocked:
            stmt = stmt.where(Contact.is_blocked == False)
        if contact_type:
            try:
                ct = ContactType(contact_type)
                stmt = stmt.where(Contact.contact_type == ct)
            except ValueError:
                print_error(f"Invalid contact type: {contact_type}")
        
        stmt = stmt.order_by(Contact.created_at.desc())
        if limit:
            stmt = stmt.limit(limit)
        
        with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
            task = progress.add_task("Fetching contacts...", total=None)
            result = await session.execute(stmt)
            contacts = list(result.scalars().all())
            progress.update(task, completed=100)
        
        if not contacts:
            print_warning("No contacts found matching criteria")
            return
        
        # Export
        console.print(f"Exporting {len(contacts)} contacts to {output} ({format.upper()})...")
        
        if format == "json":
            _export_contacts_json(contacts, output)
        else:
            _export_contacts_csv(contacts, output)
        
        result_data = {
            "exported": len(contacts),
            "file": str(output),
            "format": format,
            "tenant": tenant_obj.slug,
        }
        
        if json_output:
            print_json(result_data)
        else:
            print_success(f"Exported {len(contacts)} contacts to {output}")

def _export_contacts_json(contacts: List[Contact], output: Path):
    data = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "count": len(contacts),
        "contacts": [
            {
                "id": str(c.id),
                "wa_id": c.wa_id,
                "phone_normalized": c.phone_normalized,
                "phone_raw": c.phone_raw,
                "name": c.name,
                "push_name": c.push_name,
                "short_name": c.short_name,
                "verified_name": c.verified_name,
                "contact_type": c.contact_type.value,
                "is_blocked": c.is_blocked,
                "is_spam": c.is_spam,
                "is_business": c.is_business,
                "profile_pic_url": c.profile_pic_url,
                "about": c.about,
                "source": c.source,
                "source_data": c.source_data,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            }
            for c in contacts
        ],
    }
    output.write_text(json.dumps(data, indent=2, default=str))

def _export_contacts_csv(contacts: List[Contact], output: Path):
    fieldnames = [
        "id", "wa_id", "phone_normalized", "phone_raw", "name", "push_name",
        "short_name", "verified_name", "contact_type", "is_blocked", "is_spam",
        "is_business", "profile_pic_url", "about", "source", "created_at", "updated_at"
    ]
    
    with open(output, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for c in contacts:
            writer.writerow({
                "id": str(c.id),
                "wa_id": c.wa_id,
                "phone_normalized": c.phone_normalized or "",
                "phone_raw": c.phone_raw or "",
                "name": c.name or "",
                "push_name": c.push_name or "",
                "short_name": c.short_name or "",
                "verified_name": c.verified_name or "",
                "contact_type": c.contact_type.value,
                "is_blocked": c.is_blocked,
                "is_spam": c.is_spam,
                "is_business": c.is_business,
                "profile_pic_url": c.profile_pic_url or "",
                "about": c.about or "",
                "source": c.source,
                "created_at": c.created_at.isoformat() if c.created_at else "",
                "updated_at": c.updated_at.isoformat() if c.updated_at else "",
            })

@export_app.command("chats")
def export_chats(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    output: Path = typer.Option(..., "--output", "-o", help="Output file path"),
    format: str = typer.Option("json", "--format", "-f", help="Output format: json, csv"),
    chat_type: Optional[str] = typer.Option(None, "--type", help="Filter by chat type"),
    archived: Optional[bool] = typer.Option(None, "--archived/--active", help="Filter by archive status"),
    include_deleted: bool = typer.Option(False, "--include-deleted", help="Include soft-deleted chats"),
    limit: Optional[int] = typer.Option(None, "--limit", help="Maximum records to export"),
    include_participants: bool = typer.Option(False, "--participants", help="Include participant details"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output summary as JSON"),
):
    """
    Export chats to JSON or CSV.
    
    Examples:
      wa-sync export chats --tenant my-company --output chats.json
      wa-sync export chats --tenant my-company --output chats.csv --format csv --participants
      wa-sync export chats --tenant my-company --type group --archived --output archived_groups.json
    """
    asyncio.run(_export_chats_async(
        tenant=tenant,
        output=output,
        format=format,
        chat_type=chat_type,
        archived=archived,
        include_deleted=include_deleted,
        limit=limit,
        include_participants=include_participants,
        json_output=json_output,
    ))

async def _export_chats_async(
    tenant: Optional[str],
    output: Path,
    format: str,
    chat_type: Optional[str],
    archived: Optional[bool],
    include_deleted: bool,
    limit: Optional[int],
    include_participants: bool,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    if format not in ("json", "csv"):
        print_error(f"Invalid format: {format}. Use 'json' or 'csv'")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        from whatsapp_sync.domain.models import ChatParticipant
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # Build query
        stmt = select(Chat).where(Chat.tenant_id == tenant_obj.id)
        
        if not include_deleted:
            stmt = stmt.where(Chat.is_deleted == False)
        if chat_type:
            try:
                ct = ContactType(chat_type)
                stmt = stmt.where(Chat.chat_type == ct)
            except ValueError:
                print_error(f"Invalid chat type: {chat_type}")
        if archived is not None:
            stmt = stmt.where(Chat.is_archived == archived)
        
        stmt = stmt.order_by(Chat.last_message_at.desc().nullslast())
        if limit:
            stmt = stmt.limit(limit)
        
        with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
            task = progress.add_task("Fetching chats...", total=None)
            result = await session.execute(stmt)
            chats = list(result.scalars().all())
            progress.update(task, completed=100)
        
        if not chats:
            print_warning("No chats found matching criteria")
            return
        
        # Fetch participants if requested
        participants_map = {}
        if include_participants:
            chat_ids = [c.id for c in chats]
            stmt = select(ChatParticipant, Contact).join(Contact).where(
                ChatParticipant.chat_id.in_(chat_ids)
            )
            result = await session.execute(stmt)
            for participant, contact in result:
                if participant.chat_id not in participants_map:
                    participants_map[participant.chat_id] = []
                participants_map[participant.chat_id].append({
                    "contact_id": str(contact.id),
                    "wa_id": contact.wa_id,
                    "name": contact.name,
                    "phone_normalized": contact.phone_normalized,
                    "is_admin": participant.is_admin,
                    "is_creator": participant.is_creator,
                })
        
        # Export
        console.print(f"Exporting {len(chats)} chats to {output} ({format.upper()})...")
        
        if format == "json":
            _export_chats_json(chats, output, participants_map)
        else:
            _export_chats_csv(chats, output, participants_map)
        
        result_data = {
            "exported": len(chats),
            "file": str(output),
            "format": format,
            "tenant": tenant_obj.slug,
        }
        
        if json_output:
            print_json(result_data)
        else:
            print_success(f"Exported {len(chats)} chats to {output}")

def _export_chats_json(chats: List[Chat], output: Path, participants_map: dict):
    data = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "count": len(chats),
        "chats": [
            {
                "id": str(c.id),
                "wa_id": c.wa_id,
                "name": c.name,
                "chat_type": c.chat_type.value,
                "description": c.description,
                "profile_pic_url": c.profile_pic_url,
                "is_archived": c.is_archived,
                "is_pinned": c.is_pinned,
                "mute_until": c.mute_until.isoformat() if c.mute_until else None,
                "last_message_at": c.last_message_at.isoformat() if c.last_message_at else None,
                "message_count": c.message_count,
                "unread_count": c.unread_count,
                "source": c.source,
                "source_data": c.source_data,
                "participants": participants_map.get(c.id, []),
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            }
            for c in chats
        ],
    }
    output.write_text(json.dumps(data, indent=2, default=str))

def _export_chats_csv(chats: List[Chat], output: Path, participants_map: dict):
    fieldnames = [
        "id", "wa_id", "name", "chat_type", "description", "profile_pic_url",
        "is_archived", "is_pinned", "mute_until", "last_message_at",
        "message_count", "unread_count", "source", "participants_count", "created_at", "updated_at"
    ]
    
    with open(output, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for c in chats:
            writer.writerow({
                "id": str(c.id),
                "wa_id": c.wa_id,
                "name": c.name or "",
                "chat_type": c.chat_type.value,
                "description": c.description or "",
                "profile_pic_url": c.profile_pic_url or "",
                "is_archived": c.is_archived,
                "is_pinned": c.is_pinned,
                "mute_until": c.mute_until.isoformat() if c.mute_until else "",
                "last_message_at": c.last_message_at.isoformat() if c.last_message_at else "",
                "message_count": c.message_count,
                "unread_count": c.unread_count,
                "source": c.source,
                "participants_count": len(participants_map.get(c.id, [])),
                "created_at": c.created_at.isoformat() if c.created_at else "",
                "updated_at": c.updated_at.isoformat() if c.updated_at else "",
            })

@export_app.command("messages")
def export_messages(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    output: Path = typer.Option(..., "--output", "-o", help="Output file path"),
    format: str = typer.Option("json", "--format", "-f", help="Output format: json, csv"),
    chat: Optional[str] = typer.Option(None, "--chat", help="Filter by chat name or ID"),
    sender: Optional[str] = typer.Option(None, "--sender", help="Filter by sender name or ID"),
    msg_type: Optional[str] = typer.Option(None, "--type", help="Filter by message type"),
    since: Optional[str] = typer.Option(None, "--since", help="Filter messages after date (ISO format)"),
    until: Optional[str] = typer.Option(None, "--until", help="Filter messages before date (ISO format)"),
    include_media: bool = typer.Option(False, "--include-media", help="Include media details"),
    include_deleted: bool = typer.Option(False, "--include-deleted", help="Include soft-deleted messages"),
    limit: Optional[int] = typer.Option(None, "--limit", help="Maximum records to export"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output summary as JSON"),
):
    """
    Export messages to JSON or CSV.
    
    Examples:
      wa-sync export messages --tenant my-company --output messages.json
      wa-sync export messages --tenant my-company --chat "Family" --since 2024-01-01 --output family_2024.json
      wa-sync export messages --tenant my-company --type image --output images.csv --format csv
    """
    asyncio.run(_export_messages_async(
        tenant=tenant,
        output=output,
        format=format,
        chat=chat,
        sender=sender,
        msg_type=msg_type,
        since=since,
        until=until,
        include_media=include_media,
        include_deleted=include_deleted,
        limit=limit,
        json_output=json_output,
    ))

async def _export_messages_async(
    tenant: Optional[str],
    output: Path,
    format: str,
    chat: Optional[str],
    sender: Optional[str],
    msg_type: Optional[str],
    since: Optional[str],
    until: Optional[str],
    include_media: bool,
    include_deleted: bool,
    limit: Optional[int],
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    if format not in ("json", "csv"):
        print_error(f"Invalid format: {format}. Use 'json' or 'csv'")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select, join
        from whatsapp_sync.domain.models import Chat, Contact, Media
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # Build query
        stmt = select(Message).where(Message.tenant_id == tenant_obj.id)
        
        if not include_deleted:
            stmt = stmt.where(Message.is_deleted == False)
        
        if chat:
            chat_id = await _resolve_chat_id(session, tenant_obj.id, chat)
            if not chat_id:
                print_error(f"Chat not found: {chat}")
            stmt = stmt.where(Message.chat_id == chat_id)
        
        if sender:
            sender_id = await _resolve_contact_id(session, tenant_obj.id, sender)
            if not sender_id:
                print_error(f"Contact not found: {sender}")
            stmt = stmt.where(Message.sender_id == sender_id)
        
        if msg_type:
            try:
                mt = MessageType(msg_type)
                stmt = stmt.where(Message.message_type == mt)
            except ValueError:
                print_error(f"Invalid message type: {msg_type}")
        
        if since:
            try:
                since_dt = datetime.fromisoformat(since.replace("Z", "+00:00"))
                stmt = stmt.where(Message.timestamp >= since_dt)
            except ValueError:
                print_error(f"Invalid date format: {since}")
        
        if until:
            try:
                until_dt = datetime.fromisoformat(until.replace("Z", "+00:00"))
                stmt = stmt.where(Message.timestamp <= until_dt)
            except ValueError:
                print_error(f"Invalid date format: {until}")
        
        stmt = stmt.order_by(Message.timestamp.asc())
        if limit:
            stmt = stmt.limit(limit)
        
        with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
            task = progress.add_task("Fetching messages...", total=None)
            result = await session.execute(stmt)
            messages = list(result.scalars().all())
            progress.update(task, completed=100)
        
        if not messages:
            print_warning("No messages found matching criteria")
            return
        
        # Fetch related data if needed
        chat_map = {}
        sender_map = {}
        media_map = {}
        
        if include_media or format == "json":
            # Get unique chat IDs and sender IDs
            chat_ids = list(set(m.chat_id for m in messages))
            sender_ids = list(set(m.sender_id for m in messages if m.sender_id))
            media_ids = list(set(m.media_id for m in messages if m.media_id))
            
            # Fetch chats
            if chat_ids:
                stmt = select(Chat).where(Chat.id.in_(chat_ids))
                result = await session.execute(stmt)
                chat_map = {c.id: c for c in result.scalars().all()}
            
            # Fetch senders
            if sender_ids:
                stmt = select(Contact).where(Contact.id.in_(sender_ids))
                result = await session.execute(stmt)
                sender_map = {c.id: c for c in result.scalars().all()}
            
            # Fetch media
            if media_ids and include_media:
                stmt = select(Media).where(Media.id.in_(media_ids))
                result = await session.execute(stmt)
                media_map = {m.id: m for m in result.scalars().all()}
        
        # Export
        console.print(f"Exporting {len(messages)} messages to {output} ({format.upper()})...")
        
        if format == "json":
            _export_messages_json(messages, output, chat_map, sender_map, media_map, include_media)
        else:
            _export_messages_csv(messages, output, chat_map, sender_map, media_map)
        
        result_data = {
            "exported": len(messages),
            "file": str(output),
            "format": format,
            "tenant": tenant_obj.slug,
        }
        
        if json_output:
            print_json(result_data)
        else:
            print_success(f"Exported {len(messages)} messages to {output}")

def _export_messages_json(messages: List[Message], output: Path, chat_map: dict, sender_map: dict, media_map: dict, include_media: bool):
    data = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "count": len(messages),
        "messages": [
            {
                "id": str(m.id),
                "chat_id": str(m.chat_id),
                "chat_name": chat_map.get(m.chat_id, {}).name if m.chat_id in chat_map else None,
                "sender_id": str(m.sender_id) if m.sender_id else None,
                "sender_name": sender_map.get(m.sender_id, {}).name if m.sender_id in sender_map else None,
                "sender_push_name": sender_map.get(m.sender_id, {}).push_name if m.sender_id in sender_map else None,
                "wa_message_id": m.wa_message_id,
                "wa_chat_id": m.wa_chat_id,
                "wa_sender_id": m.wa_sender_id,
                "text": m.text,
                "message_type": m.message_type.value,
                "direction": m.direction.value,
                "timestamp": m.timestamp.isoformat() if m.timestamp else None,
                "structured_content": m.structured_content,
                "reactions": m.reactions,
                "is_from_me": m.is_from_me,
                "is_forwarded": m.is_forwarded,
                "is_starred": m.is_starred,
                "is_system": m.is_system,
                "reply_to_message_id": str(m.reply_to_message_id) if m.reply_to_message_id else None,
                "media": (
                    {
                        "id": str(media_map[m.media_id].id),
                        "filename": media_map[m.media_id].filename,
                        "mime_type": media_map[m.media_id].mime_type,
                        "media_type": media_map[m.media_id].media_type.value,
                        "file_size": media_map[m.media_id].file_size,
                        "sha256_hash": media_map[m.media_id].sha256_hash,
                    } if m.media_id in media_map else None
                ),
                "synced_at": m.synced_at.isoformat() if m.synced_at else None,
                "source": m.source,
                "source_data": m.source_data,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in messages
        ],
    }
    output.write_text(json.dumps(data, indent=2, default=str))

def _export_messages_csv(messages: List[Message], output: Path, chat_map: dict, sender_map: dict, media_map: dict):
    fieldnames = [
        "id", "chat_id", "chat_name", "sender_id", "sender_name", "sender_push_name",
        "wa_message_id", "wa_chat_id", "wa_sender_id", "text", "message_type",
        "direction", "timestamp", "is_from_me", "is_forwarded", "is_starred",
        "is_system", "reply_to_message_id", "media_id", "media_filename",
        "media_mime_type", "media_type", "media_size", "synced_at", "source", "created_at"
    ]
    
    with open(output, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for m in messages:
            chat = chat_map.get(m.chat_id)
            sender = sender_map.get(m.sender_id) if m.sender_id else None
            media = media_map.get(m.media_id) if m.media_id else None
            
            writer.writerow({
                "id": str(m.id),
                "chat_id": str(m.chat_id),
                "chat_name": chat.name if chat else "",
                "sender_id": str(m.sender_id) if m.sender_id else "",
                "sender_name": sender.name if sender else "",
                "sender_push_name": sender.push_name if sender else "",
                "wa_message_id": m.wa_message_id,
                "wa_chat_id": m.wa_chat_id,
                "wa_sender_id": m.wa_sender_id or "",
                "text": m.text or "",
                "message_type": m.message_type.value,
                "direction": m.direction.value,
                "timestamp": m.timestamp.isoformat() if m.timestamp else "",
                "is_from_me": m.is_from_me,
                "is_forwarded": m.is_forwarded,
                "is_starred": m.is_starred,
                "is_system": m.is_system,
                "reply_to_message_id": str(m.reply_to_message_id) if m.reply_to_message_id else "",
                "media_id": str(m.media_id) if m.media_id else "",
                "media_filename": media.filename if media else "",
                "media_mime_type": media.mime_type if media else "",
                "media_type": media.media_type.value if media else "",
                "media_size": media.file_size if media else "",
                "synced_at": m.synced_at.isoformat() if m.synced_at else "",
                "source": m.source,
                "created_at": m.created_at.isoformat() if m.created_at else "",
            })

@export_app.command("all")
def export_all(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    output_dir: Path = typer.Option(..., "--output-dir", "-d", help="Output directory"),
    format: str = typer.Option("json", "--format", "-f", help="Output format: json, csv"),
    include_media: bool = typer.Option(False, "--include-media", help="Include media details in messages"),
    since: Optional[str] = typer.Option(None, "--since", help="Filter messages after date (ISO format)"),
    until: Optional[str] = typer.Option(None, "--until", help="Filter messages before date (ISO format)"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output summary as JSON"),
):
    """
    Export all data (contacts, chats, messages) to separate files.
    
    Examples:
      wa-sync export all --tenant my-company --output-dir ./backup
      wa-sync export all --tenant my-company --output-dir ./backup --format csv --since 2024-01-01
    """
    asyncio.run(_export_all_async(
        tenant=tenant,
        output_dir=output_dir,
        format=format,
        include_media=include_media,
        since=since,
        until=until,
        json_output=json_output,
    ))

async def _export_all_async(
    tenant: Optional[str],
    output_dir: Path,
    format: str,
    include_media: bool,
    since: Optional[str],
    until: Optional[str],
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    if format not in ("json", "csv"):
        print_error(f"Invalid format: {format}. Use 'json' or 'csv'")
    
    output_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    tenant_slug = "unknown"
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        tenant_slug = tenant_obj.slug
    
    console.print(f"[bold]Exporting all data for {tenant_slug} to {output_dir}[/bold]")
    
    results = {}
    
    # Export contacts
    contacts_file = output_dir / f"{tenant_slug}_contacts_{timestamp}.{format}"
    await _export_contacts_async(
        tenant=tenant,
        output=contacts_file,
        format=format,
        contact_type=None,
        include_blocked=True,
        include_deleted=True,
        limit=None,
        json_output=False,
    )
    results["contacts"] = str(contacts_file)
    
    # Export chats
    chats_file = output_dir / f"{tenant_slug}_chats_{timestamp}.{format}"
    await _export_chats_async(
        tenant=tenant,
        output=chats_file,
        format=format,
        chat_type=None,
        archived=None,
        include_deleted=True,
        limit=None,
        include_participants=True,
        json_output=False,
    )
    results["chats"] = str(chats_file)
    
    # Export messages
    messages_file = output_dir / f"{tenant_slug}_messages_{timestamp}.{format}"
    await _export_messages_async(
        tenant=tenant,
        output=messages_file,
        format=format,
        chat=None,
        sender=None,
        msg_type=None,
        since=since,
        until=until,
        include_media=include_media,
        include_deleted=True,
        limit=None,
        json_output=False,
    )
    results["messages"] = str(messages_file)
    
    # Create manifest
    manifest = {
        "tenant": tenant_slug,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "format": format,
        "files": results,
    }
    manifest_file = output_dir / f"{tenant_slug}_manifest_{timestamp}.json"
    manifest_file.write_text(json.dumps(manifest, indent=2))
    results["manifest"] = str(manifest_file)
    
    if json_output:
        print_json(results)
    else:
        print_success("Complete export finished!")
        for key, path in results.items():
            console.print(f"  {key}: {path}")

async def _resolve_tenant(session, tenant_id: str):
    """Resolve tenant by ID or slug"""
    from sqlalchemy import select
    import uuid
    
    try:
        tenant_uuid = uuid.UUID(tenant_id)
        stmt = select(Tenant).where(Tenant.id == tenant_uuid)
    except ValueError:
        stmt = select(Tenant).where(Tenant.slug == tenant_id)
    
    result = await session.execute(stmt)
    return result.scalar_one_or_none()

async def _resolve_chat_id(session, tenant_id: uuid.UUID, chat: str) -> Optional[uuid.UUID]:
    """Resolve chat by ID, name, or wa_id"""
    from sqlalchemy import select
    from whatsapp_sync.domain.models import Chat
    
    try:
        chat_uuid = uuid.UUID(chat)
        stmt = select(Chat.id).where(Chat.tenant_id == tenant_id, Chat.id == chat_uuid)
    except ValueError:
        stmt = select(Chat.id).where(
            Chat.tenant_id == tenant_id,
            (Chat.name == chat) | (Chat.wa_id == chat)
        )
    
    result = await session.execute(stmt)
    return result.scalar_one_or_none()

async def _resolve_contact_id(session, tenant_id: uuid.UUID, contact: str) -> Optional[uuid.UUID]:
    """Resolve contact by ID, name, phone, or wa_id"""
    from sqlalchemy import select, or_
    from whatsapp_sync.domain.models import Contact
    
    try:
        contact_uuid = uuid.UUID(contact)
        stmt = select(Contact.id).where(Contact.tenant_id == tenant_id, Contact.id == contact_uuid)
    except ValueError:
        stmt = select(Contact.id).where(
            Contact.tenant_id == tenant_id,
            or_(
                Contact.name == contact,
                Contact.push_name == contact,
                Contact.phone_normalized == contact,
                Contact.wa_id == contact,
            )
        )
    
    result = await session.execute(stmt)
    return result.scalar_one_or_none()

# Import print_warning for use in this module
from whatsapp_sync.cli.main import print_warning

