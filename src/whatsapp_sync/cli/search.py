"""
CLI Commands for Searching Messages, Chats, and Contacts
"""

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Optional, List

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from whatsapp_sync.cli.main import (
    console,
    get_tenant_id,
    print_error,
    print_json,
    print_success,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import Tenant, MessageType, MessageDirection, ContactType
from whatsapp_sync.storage.database import get_database_manager
from whatsapp_sync.storage.search import get_search_manager

# Create search subcommand app
search_app = typer.Typer(
    name="search",
    help="🔍 Search messages, chats, and contacts",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

@search_app.command("messages")
def search_messages(
    query: str = typer.Argument(..., help="Search query"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    chat: Optional[str] = typer.Option(None, "--chat", help="Filter by chat name or ID"),
    sender: Optional[str] = typer.Option(None, "--sender", help="Filter by sender name or ID"),
    msg_type: Optional[str] = typer.Option(None, "--type", help="Filter by message type"),
    direction: Optional[str] = typer.Option(None, "--direction", help="Filter by direction (inbound/outbound)"),
    from_me: Optional[bool] = typer.Option(None, "--from-me/--from-others", help="Filter by sender"),
    since: Optional[str] = typer.Option(None, "--since", help="Filter messages after date (ISO format)"),
    until: Optional[str] = typer.Option(None, "--until", help="Filter messages before date (ISO format)"),
    limit: int = typer.Option(20, "--limit", "-l", help="Maximum results"),
    offset: int = typer.Option(0, "--offset", help="Results offset"),
    sort: str = typer.Option("timestamp:desc", "--sort", help="Sort order (timestamp:asc/desc)"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Search messages with full-text search.
    
    Examples:
      wa-sync search messages "hello world" --tenant my-company
      wa-sync search messages "meeting" --tenant my-company --chat "Work Group" --since 2024-01-01
      wa-sync search messages "photo" --type image --limit 50
    """
    asyncio.run(_search_messages_async(
        query=query,
        tenant=tenant,
        chat=chat,
        sender=sender,
        msg_type=msg_type,
        direction=direction,
        from_me=from_me,
        since=since,
        until=until,
        limit=limit,
        offset=offset,
        sort=sort,
        json_output=json_output,
    ))

async def _search_messages_async(
    query: str,
    tenant: Optional[str],
    chat: Optional[str],
    sender: Optional[str],
    msg_type: Optional[str],
    direction: Optional[str],
    from_me: Optional[bool],
    since: Optional[str],
    until: Optional[str],
    limit: int,
    offset: int,
    sort: str,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    search = get_search_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # Resolve chat filter
        chat_id = None
        if chat:
            chat_id = await _resolve_chat_id(session, tenant_obj.id, chat)
            if not chat_id:
                print_error(f"Chat not found: {chat}")
        
        # Resolve sender filter
        sender_id = None
        if sender:
            sender_id = await _resolve_contact_id(session, tenant_obj.id, sender)
            if not sender_id:
                print_error(f"Contact not found: {sender}")
        
        # Parse dates
        date_from = None
        date_to = None
        if since:
            try:
                date_from = datetime.fromisoformat(since.replace("Z", "+00:00"))
            except ValueError:
                print_error(f"Invalid date format: {since}")
        if until:
            try:
                date_to = datetime.fromisoformat(until.replace("Z", "+00:00"))
            except ValueError:
                print_error(f"Invalid date format: {until}")
        
        # Perform search
        with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
            task = progress.add_task("Searching...", total=None)
            
            results = await search.search_messages(
                tenant_id=tenant_obj.id,
                query=query,
                chat_id=chat_id,
                sender_id=sender_id,
                message_type=msg_type,
                date_from=date_from,
                date_to=date_to,
                limit=limit,
                offset=offset,
                sort=sort,
            )
            
            progress.update(task, completed=100)
        
        hits = results.get("hits", [])
        total = results.get("estimatedTotalHits", 0)
        
        output = {
            "query": query,
            "total": total,
            "limit": limit,
            "offset": offset,
            "results": [
                {
                    "id": hit["id"],
                    "chat_id": hit.get("chat_id"),
                    "sender_id": hit.get("sender_id"),
                    "text": hit.get("text"),
                    "message_type": hit.get("message_type"),
                    "direction": hit.get("direction"),
                    "is_from_me": hit.get("is_from_me"),
                    "timestamp": hit.get("timestamp"),
                    "chat_name": hit.get("chat_name"),
                    "sender_name": hit.get("sender_name"),
                }
                for hit in hits
            ],
        }
        
        if json_output:
            print_json(output)
        else:
            _print_search_results("Messages", query, total, hits, "message")

@search_app.command("chats")
def search_chats(
    query: str = typer.Argument("", help="Search query (optional)"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    chat_type: Optional[str] = typer.Option(None, "--type", help="Filter by chat type (individual/group/broadcast)"),
    archived: Optional[bool] = typer.Option(None, "--archived/--active", help="Filter by archive status"),
    limit: int = typer.Option(20, "--limit", "-l", help="Maximum results"),
    offset: int = typer.Option(0, "--offset", help="Results offset"),
    sort: str = typer.Option("last_message_at:desc", "--sort", help="Sort order"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Search chats.
    
    Examples:
      wa-sync search chats --tenant my-company
      wa-sync search chats "project" --tenant my-company --type group
      wa-sync search chats --archived --tenant my-company
    """
    asyncio.run(_search_chats_async(
        query=query,
        tenant=tenant,
        chat_type=chat_type,
        archived=archived,
        limit=limit,
        offset=offset,
        sort=sort,
        json_output=json_output,
    ))

async def _search_chats_async(
    query: str,
    tenant: Optional[str],
    chat_type: Optional[str],
    archived: Optional[bool],
    limit: int,
    offset: int,
    sort: str,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    search = get_search_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
            task = progress.add_task("Searching...", total=None)
            
            results = await search.search_chats(
                tenant_id=tenant_obj.id,
                query=query,
                chat_type=chat_type,
                is_archived=archived,
                limit=limit,
                offset=offset,
                sort=sort,
            )
            
            progress.update(task, completed=100)
        
        hits = results.get("hits", [])
        total = results.get("estimatedTotalHits", 0)
        
        output = {
            "query": query,
            "total": total,
            "limit": limit,
            "offset": offset,
            "results": [
                {
                    "id": hit["id"],
                    "name": hit.get("name"),
                    "description": hit.get("description"),
                    "chat_type": hit.get("chat_type"),
                    "is_archived": hit.get("is_archived"),
                    "is_pinned": hit.get("is_pinned"),
                    "last_message_at": hit.get("last_message_at"),
                    "message_count": hit.get("message_count"),
                    "unread_count": hit.get("unread_count"),
                }
                for hit in hits
            ],
        }
        
        if json_output:
            print_json(output)
        else:
            _print_search_results("Chats", query, total, hits, "chat")

@search_app.command("contacts")
def search_contacts(
    query: str = typer.Argument("", help="Search query (optional)"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    contact_type: Optional[str] = typer.Option(None, "--type", help="Filter by contact type (individual/group/business)"),
    limit: int = typer.Option(20, "--limit", "-l", help="Maximum results"),
    offset: int = typer.Option(0, "--offset", help="Results offset"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Search contacts.
    
    Examples:
      wa-sync search contacts --tenant my-company
      wa-sync search contacts "john" --tenant my-company
      wa-sync search contacts --type business --tenant my-company
    """
    asyncio.run(_search_contacts_async(
        query=query,
        tenant=tenant,
        contact_type=contact_type,
        limit=limit,
        offset=offset,
        json_output=json_output,
    ))

async def _search_contacts_async(
    query: str,
    tenant: Optional[str],
    contact_type: Optional[str],
    limit: int,
    offset: int,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    search = get_search_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
            task = progress.add_task("Searching...", total=None)
            
            results = await search.search_contacts(
                tenant_id=tenant_obj.id,
                query=query,
                contact_type=contact_type,
                limit=limit,
                offset=offset,
            )
            
            progress.update(task, completed=100)
        
        hits = results.get("hits", [])
        total = results.get("estimatedTotalHits", 0)
        
        output = {
            "query": query,
            "total": total,
            "limit": limit,
            "offset": offset,
            "results": [
                {
                    "id": hit["id"],
                    "name": hit.get("name"),
                    "push_name": hit.get("push_name"),
                    "phone_normalized": hit.get("phone_normalized"),
                    "contact_type": hit.get("contact_type"),
                    "is_blocked": hit.get("is_blocked"),
                    "is_business": hit.get("is_business"),
                }
                for hit in hits
            ],
        }
        
        if json_output:
            print_json(output)
        else:
            _print_search_results("Contacts", query, total, hits, "contact")

@search_app.command("unified")
def unified_search(
    query: str = typer.Argument(..., help="Search query"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    types: List[str] = typer.Option(["messages", "chats", "contacts"], "--type", help="Types to search"),
    limit: int = typer.Option(10, "--limit", "-l", help="Maximum results per type"),
    offset: int = typer.Option(0, "--offset", help="Results offset"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Unified search across messages, chats, and contacts.
    
    Examples:
      wa-sync search unified "meeting" --tenant my-company
      wa-sync search unified "project" --type messages --type chats --limit 5
    """
    asyncio.run(_unified_search_async(
        query=query,
        tenant=tenant,
        types=types,
        limit=limit,
        offset=offset,
        json_output=json_output,
    ))

async def _unified_search_async(
    query: str,
    tenant: Optional[str],
    types: List[str],
    limit: int,
    offset: int,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    search = get_search_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        results = {"query": query, "total": 0, "messages": [], "chats": [], "contacts": []}
        
        with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
            task = progress.add_task("Searching...", total=None)
            
            if "messages" in types:
                msg_results = await search.search_messages(
                    tenant_id=tenant_obj.id,
                    query=query,
                    limit=limit,
                    offset=offset,
                )
                results["messages"] = msg_results.get("hits", [])
                results["total"] += msg_results.get("estimatedTotalHits", 0)
            
            if "chats" in types:
                chat_results = await search.search_chats(
                    tenant_id=tenant_obj.id,
                    query=query,
                    limit=limit,
                    offset=offset,
                )
                results["chats"] = chat_results.get("hits", [])
                results["total"] += chat_results.get("estimatedTotalHits", 0)
            
            if "contacts" in types:
                contact_results = await search.search_contacts(
                    tenant_id=tenant_obj.id,
                    query=query,
                    limit=limit,
                    offset=offset,
                )
                results["contacts"] = contact_results.get("hits", [])
                results["total"] += contact_results.get("estimatedTotalHits", 0)
            
            progress.update(task, completed=100)
        
        if json_output:
            print_json(results)
        else:
            _print_unified_results(query, results)

def _print_search_results(entity_type: str, query: str, total: int, hits: list, item_type: str):
    if not hits:
        console.print(f"[yellow]No {entity_type.lower()} found for '{query}'[/yellow]")
        return
    
    console.print(f"[bold]{entity_type} Search Results[/bold] for '{query}' ({total} total)\n")
    
    table = Table(show_header=True)
    table.add_column("#", width=4)
    
    if item_type == "message":
        table.add_column("Chat", width=30)
        table.add_column("Sender", width=20)
        table.add_column("Type", width=10)
        table.add_column("Time", width=20)
        table.add_column("Preview", width=60)
        
        for i, hit in enumerate(hits, 1):
            text = hit.get("text", "") or ""
            preview = text[:80] + "..." if len(text) > 80 else text
            timestamp = hit.get("timestamp", "")
            if timestamp:
                try:
                    dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                    timestamp = dt.strftime("%Y-%m-%d %H:%M")
                except:
                    pass
            
            table.add_row(
                str(i),
                hit.get("chat_name", "Unknown")[:28],
                hit.get("sender_name", "Unknown")[:18],
                hit.get("message_type", "").title(),
                timestamp,
                preview,
            )
    
    elif item_type == "chat":
        table.add_column("Name", width=30)
        table.add_column("Type", width=12)
        table.add_column("Status", width=10)
        table.add_column("Messages", justify="right", width=10)
        table.add_column("Last Message", width=20)
        
        for i, hit in enumerate(hits, 1):
            last_msg = hit.get("last_message_at", "")
            if last_msg:
                try:
                    dt = datetime.fromisoformat(last_msg.replace("Z", "+00:00"))
                    last_msg = dt.strftime("%Y-%m-%d %H:%M")
                except:
                    pass
            
            status = "📦 Archived" if hit.get("is_archived") else "💬 Active"
            if hit.get("is_pinned"):
                status = "📌 " + status
            
            table.add_row(
                str(i),
                hit.get("name", "Unnamed")[:28],
                hit.get("chat_type", "").title(),
                status,
                str(hit.get("message_count", 0)),
                last_msg,
            )
    
    elif item_type == "contact":
        table.add_column("Name", width=30)
        table.add_column("Phone", width=20)
        table.add_column("Type", width=12)
        table.add_column("Status", width=15)
        
        for i, hit in enumerate(hits, 1):
            name = hit.get("name") or hit.get("push_name") or "Unknown"
            status_parts = []
            if hit.get("is_blocked"):
                status_parts.append("🚫 Blocked")
            if hit.get("is_business"):
                status_parts.append("🏢 Business")
            if hit.get("is_spam"):
                status_parts.append("📧 Spam")
            status = " | ".join(status_parts) if status_parts else "✅ Normal"
            
            table.add_row(
                str(i),
                name[:28],
                hit.get("phone_normalized", "")[:18],
                hit.get("contact_type", "").title(),
                status,
            )
    
    console.print(table)

def _print_unified_results(query: str, results: dict):
    console.print(f"[bold]Unified Search Results[/bold] for '{query}' ({results['total']} total)\n")
    
    if results["messages"]:
        console.print(f"[bold cyan]Messages ({len(results['messages'])}):[/bold cyan]")
        _print_search_results("Messages", query, len(results["messages"]), results["messages"], "message")
        console.print()
    
    if results["chats"]:
        console.print(f"[bold green]Chats ({len(results['chats'])}):[/bold green]")
        _print_search_results("Chats", query, len(results["chats"]), results["chats"], "chat")
        console.print()
    
    if results["contacts"]:
        console.print(f"[bold yellow]Contacts ({len(results['contacts'])}):[/bold yellow]")
        _print_search_results("Contacts", query, len(results["contacts"]), results["contacts"], "contact")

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

