"""
CLI Commands for Statistics and Analytics
"""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.panel import Panel

from whatsapp_sync.cli.main import (
    console,
    get_tenant_id,
    print_error,
    print_json,
    print_success,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import (
    Tenant, Contact, Chat, Message, Media, IngestionJob, Subscription
)
from whatsapp_sync.storage.database import get_database_manager

# Create stats subcommand app
stats_app = typer.Typer(
    name="stats",
    help="📊 View statistics and analytics",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

@stats_app.command("overview")
def stats_overview(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    days: int = typer.Option(30, "--days", "-d", help="Period in days for trends"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Show overview dashboard statistics.
    
    Examples:
      wa-sync stats overview --tenant my-company
      wa-sync stats overview --tenant my-company --days 7
    """
    asyncio.run(_stats_overview_async(tenant=tenant, days=days, json_output=json_output))

async def _stats_overview_async(tenant: Optional[str], days: int, json_output: bool):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select, func, and_
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        since = datetime.now(timezone.utc) - timedelta(days=days)
        
        with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
            task = progress.add_task("Fetching statistics...", total=None)
            
            # Basic counts
            contacts_count = await session.scalar(
                select(func.count(Contact.id)).where(
                    Contact.tenant_id == tenant_obj.id,
                    Contact.is_deleted == False,
                )
            )
            
            chats_count = await session.scalar(
                select(func.count(Chat.id)).where(
                    Chat.tenant_id == tenant_obj.id,
                    Chat.is_deleted == False,
                )
            )
            
            messages_count = await session.scalar(
                select(func.count(Message.id)).where(
                    Message.tenant_id == tenant_obj.id,
                    Message.is_deleted == False,
                )
            )
            
            media_count = await session.scalar(
                select(func.count(Media.id)).where(
                    Media.tenant_id == tenant_obj.id,
                    Media.is_deleted == False,
                )
            )
            
            # Storage
            storage_bytes = await session.scalar(
                select(func.coalesce(func.sum(Media.file_size), 0)).where(
                    Media.tenant_id == tenant_obj.id,
                    Media.is_deleted == False,
                )
            )
            
            # Recent activity
            recent_messages = await session.scalar(
                select(func.count(Message.id)).where(
                    Message.tenant_id == tenant_obj.id,
                    Message.is_deleted == False,
                    Message.timestamp >= since,
                )
            )
            
            # Last sync
            last_sync = await session.scalar(
                select(func.max(IngestionJob.completed_at)).where(
                    IngestionJob.tenant_id == tenant_obj.id,
                    IngestionJob.status == "completed",
                )
            )
            
            # Active subscriptions
            active_subs = await session.scalar(
                select(func.count(Subscription.id)).where(
                    Subscription.tenant_id == tenant_obj.id,
                    Subscription.status == "active",
                    Subscription.is_deleted == False,
                )
            )
            
            progress.update(task, completed=100)
        
        output = {
            "tenant": {"id": str(tenant_obj.id), "name": tenant_obj.name, "slug": tenant_obj.slug},
            "period_days": days,
            "totals": {
                "contacts": contacts_count or 0,
                "chats": chats_count or 0,
                "messages": messages_count or 0,
                "media": media_count or 0,
                "storage_bytes": storage_bytes or 0,
            },
            "recent": {
                "messages_last_period": recent_messages or 0,
            },
            "last_sync": last_sync.isoformat() if last_sync else None,
            "active_subscriptions": active_subs or 0,
        }
        
        if json_output:
            print_json(output)
        else:
            _print_overview(tenant_obj, output)

def _print_overview(tenant_obj: Tenant, data: dict):
    console.print(Panel.fit(
        f"[bold cyan]{tenant_obj.name}[/bold cyan] ({tenant_obj.slug})\n"
        f"Tenant ID: {tenant_obj.id}",
        border_style="cyan"
    ))
    
    # Totals table
    table = Table(title="📊 Overview", show_header=True)
    table.add_column("Metric", style="bold")
    table.add_column("Count", justify="right")
    table.add_column("Recent (30d)", justify="right")
    
    totals = data["totals"]
    table.add_row("Contacts", f"{totals['contacts']:,}", "-")
    table.add_row("Chats", f"{totals['chats']:,}", "-")
    table.add_row("Messages", f"{totals['messages']:,}", f"{data['recent']['messages_last_period']:,}")
    table.add_row("Media Files", f"{totals['media']:,}", "-")
    table.add_row("Storage", _format_bytes(totals['storage_bytes']), "-")
    table.add_row("Active Subscriptions", str(data['active_subscriptions']), "-")
    
    console.print(table)
    
    if data['last_sync']:
        console.print(f"\n[bold]Last Successful Sync:[/bold] {data['last_sync']}")
    else:
        console.print("\n[yellow]No successful syncs yet[/yellow]")

@stats_app.command("contacts")
def stats_contacts(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Show contact statistics.
    
    Examples:
      wa-sync stats contacts --tenant my-company
    """
    asyncio.run(_stats_contacts_async(tenant=tenant, json_output=json_output))

async def _stats_contacts_async(tenant: Optional[str], json_output: bool):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select, func
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # By type
        type_stats = await session.execute(
            select(
                Contact.contact_type,
                func.count(Contact.id).label("count")
            ).where(
                Contact.tenant_id == tenant_obj.id,
                Contact.is_deleted == False,
            ).group_by(Contact.contact_type)
        )
        
        # Special counts
        blocked = await session.scalar(
            select(func.count(Contact.id)).where(
                Contact.tenant_id == tenant_obj.id,
                Contact.is_deleted == False,
                Contact.is_blocked == True,
            )
        )
        
        business = await session.scalar(
            select(func.count(Contact.id)).where(
                Contact.tenant_id == tenant_obj.id,
                Contact.is_deleted == False,
                Contact.is_business == True,
            )
        )
        
        spam = await session.scalar(
            select(func.count(Contact.id)).where(
                Contact.tenant_id == tenant_obj.id,
                Contact.is_deleted == False,
                Contact.is_spam == True,
            )
        )
        
        total = await session.scalar(
            select(func.count(Contact.id)).where(
                Contact.tenant_id == tenant_obj.id,
                Contact.is_deleted == False,
            )
        )
        
        output = {
            "total": total or 0,
            "blocked": blocked or 0,
            "business": business or 0,
            "spam": spam or 0,
            "by_type": [
                {"type": row.contact_type.value, "count": row.count}
                for row in type_stats
            ],
        }
        
        if json_output:
            print_json(output)
        else:
            _print_contacts_stats(tenant_obj, output)

def _print_contacts_stats(tenant_obj: Tenant, data: dict):
    console.print(f"[bold]Contact Statistics - {tenant_obj.name}[/bold]\n")
    
    table = Table(show_header=True)
    table.add_column("Category", style="bold")
    table.add_column("Count", justify="right")
    
    table.add_row("Total Contacts", f"{data['total']:,}")
    table.add_row("Blocked", f"{data['blocked']:,}")
    table.add_row("Business", f"{data['business']:,}")
    table.add_row("Spam", f"{data['spam']:,}")
    table.add_row("", "")
    
    for item in data["by_type"]:
        table.add_row(f"  {item['type'].title()}", f"{item['count']:,}")
    
    console.print(table)

@stats_app.command("chats")
def stats_chats(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Show chat statistics.
    
    Examples:
      wa-sync stats chats --tenant my-company
    """
    asyncio.run(_stats_chats_async(tenant=tenant, json_output=json_output))

async def _stats_chats_async(tenant: Optional[str], json_output: bool):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select, func
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # By type
        type_stats = await session.execute(
            select(
                Chat.chat_type,
                func.count(Chat.id).label("count")
            ).where(
                Chat.tenant_id == tenant_obj.id,
                Chat.is_deleted == False,
            ).group_by(Chat.chat_type)
        )
        
        # Archived vs active
        archived = await session.scalar(
            select(func.count(Chat.id)).where(
                Chat.tenant_id == tenant_obj.id,
                Chat.is_deleted == False,
                Chat.is_archived == True,
            )
        )
        
        pinned = await session.scalar(
            select(func.count(Chat.id)).where(
                Chat.tenant_id == tenant_obj.id,
                Chat.is_deleted == False,
                Chat.is_pinned == True,
            )
        )
        
        total_messages = await session.scalar(
            select(func.coalesce(func.sum(Chat.message_count), 0)).where(
                Chat.tenant_id == tenant_obj.id,
                Chat.is_deleted == False,
            )
        )
        
        total_unread = await session.scalar(
            select(func.coalesce(func.sum(Chat.unread_count), 0)).where(
                Chat.tenant_id == tenant_obj.id,
                Chat.is_deleted == False,
            )
        )
        
        total = await session.scalar(
            select(func.count(Chat.id)).where(
                Chat.tenant_id == tenant_obj.id,
                Chat.is_deleted == False,
            )
        )
        
        output = {
            "total": total or 0,
            "archived": archived or 0,
            "pinned": pinned or 0,
            "total_messages": total_messages or 0,
            "total_unread": total_unread or 0,
            "by_type": [
                {"type": row.chat_type.value, "count": row.count}
                for row in type_stats
            ],
        }
        
        if json_output:
            print_json(output)
        else:
            _print_chats_stats(tenant_obj, output)

def _print_chats_stats(tenant_obj: Tenant, data: dict):
    console.print(f"[bold]Chat Statistics - {tenant_obj.name}[/bold]\n")
    
    table = Table(show_header=True)
    table.add_column("Metric", style="bold")
    table.add_column("Count", justify="right")
    
    table.add_row("Total Chats", f"{data['total']:,}")
    table.add_row("Archived", f"{data['archived']:,}")
    table.add_row("Pinned", f"{data['pinned']:,}")
    table.add_row("Total Messages", f"{data['total_messages']:,}")
    table.add_row("Unread Messages", f"{data['total_unread']:,}")
    table.add_row("", "")
    
    for item in data["by_type"]:
        table.add_row(f"  {item['type'].title()}", f"{item['count']:,}")
    
    console.print(table)

@stats_app.command("messages")
def stats_messages(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    days: int = typer.Option(30, "--days", "-d", help="Period in days"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Show message statistics and trends.
    
    Examples:
      wa-sync stats messages --tenant my-company --days 7
    """
    asyncio.run(_stats_messages_async(tenant=tenant, days=days, json_output=json_output))

async def _stats_messages_async(tenant: Optional[str], days: int, json_output: bool):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select, func
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        since = datetime.now(timezone.utc) - timedelta(days=days)
        
        # By type
        type_stats = await session.execute(
            select(
                Message.message_type,
                func.count(Message.id).label("count")
            ).where(
                Message.tenant_id == tenant_obj.id,
                Message.is_deleted == False,
                Message.timestamp >= since,
            ).group_by(Message.message_type)
        )
        
        # By direction
        direction_stats = await session.execute(
            select(
                Message.direction,
                func.count(Message.id).label("count")
            ).where(
                Message.tenant_id == tenant_obj.id,
                Message.is_deleted == False,
                Message.timestamp >= since,
            ).group_by(Message.direction)
        )
        
        # From me vs others
        from_me = await session.scalar(
            select(func.count(Message.id)).where(
                Message.tenant_id == tenant_obj.id,
                Message.is_deleted == False,
                Message.timestamp >= since,
                Message.is_from_me == True,
            )
        )
        
        # Daily counts
        daily_stats = await session.execute(
            select(
                func.date(Message.timestamp).label("date"),
                func.count(Message.id).label("count")
            ).where(
                Message.tenant_id == tenant_obj.id,
                Message.is_deleted == False,
                Message.timestamp >= since,
            ).group_by(func.date(Message.timestamp)).order_by(func.date(Message.timestamp))
        )
        
        total = await session.scalar(
            select(func.count(Message.id)).where(
                Message.tenant_id == tenant_obj.id,
                Message.is_deleted == False,
                Message.timestamp >= since,
            )
        )
        
        output = {
            "period_days": days,
            "total": total or 0,
            "from_me": from_me or 0,
            "from_others": (total or 0) - (from_me or 0),
            "by_type": [
                {"type": row.message_type.value, "count": row.count}
                for row in type_stats
            ],
            "by_direction": [
                {"direction": row.direction.value, "count": row.count}
                for row in direction_stats
            ],
            "daily": [
                {"date": row.date.isoformat(), "count": row.count}
                for row in daily_stats
            ],
        }
        
        if json_output:
            print_json(output)
        else:
            _print_messages_stats(tenant_obj, output)

def _print_messages_stats(tenant_obj: Tenant, data: dict):
    console.print(f"[bold]Message Statistics - {tenant_obj.name} (Last {data['period_days']} days)[/bold]\n")
    
    table = Table(show_header=True)
    table.add_column("Metric", style="bold")
    table.add_column("Count", justify="right")
    
    table.add_row("Total Messages", f"{data['total']:,}")
    table.add_row("From Me", f"{data['from_me']:,}")
    table.add_row("From Others", f"{data['from_others']:,}")
    table.add_row("", "")
    
    console.print(table)
    
    # By type
    console.print("\n[bold]By Type:[/bold]")
    table = Table(show_header=True)
    table.add_column("Type", style="bold")
    table.add_column("Count", justify="right")
    for item in data["by_type"]:
        table.add_row(item['type'].title(), f"{item['count']:,}")
    console.print(table)
    
    # By direction
    console.print("\n[bold]By Direction:[/bold]")
    table = Table(show_header=True)
    table.add_column("Direction", style="bold")
    table.add_column("Count", justify="right")
    for item in data["by_direction"]:
        table.add_row(item['direction'].title(), f"{item['count']:,}")
    console.print(table)
    
    # Daily trend (last 7 days)
    if data["daily"]:
        console.print("\n[bold]Daily Trend (Last 7 Days):[/bold]")
        table = Table(show_header=True)
        table.add_column("Date", style="bold")
        table.add_column("Messages", justify="right")
        for item in data["daily"][-7:]:
            table.add_row(item['date'], f"{item['count']:,}")
        console.print(table)

@stats_app.command("media")
def stats_media(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Show media statistics.
    
    Examples:
      wa-sync stats media --tenant my-company
    """
    asyncio.run(_stats_media_async(tenant=tenant, json_output=json_output))

async def _stats_media_async(tenant: Optional[str], json_output: bool):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select, func
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # By type
        type_stats = await session.execute(
            select(
                Media.media_type,
                func.count(Media.id).label("count"),
                func.coalesce(func.sum(Media.file_size), 0).label("total_size")
            ).where(
                Media.tenant_id == tenant_obj.id,
                Media.is_deleted == False,
            ).group_by(Media.media_type)
        )
        
        total_count = await session.scalar(
            select(func.count(Media.id)).where(
                Media.tenant_id == tenant_obj.id,
                Media.is_deleted == False,
            )
        )
        
        total_size = await session.scalar(
            select(func.coalesce(func.sum(Media.file_size), 0)).where(
                Media.tenant_id == tenant_obj.id,
                Media.is_deleted == False,
            )
        )
        
        output = {
            "total_count": total_count or 0,
            "total_size_bytes": total_size or 0,
            "by_type": [
                {
                    "type": row.media_type.value,
                    "count": row.count,
                    "total_size_bytes": row.total_size,
                }
                for row in type_stats
            ],
        }
        
        if json_output:
            print_json(output)
        else:
            _print_media_stats(tenant_obj, output)

def _print_media_stats(tenant_obj: Tenant, data: dict):
    console.print(f"[bold]Media Statistics - {tenant_obj.name}[/bold]\n")
    
    table = Table(show_header=True)
    table.add_column("Metric", style="bold")
    table.add_column("Value", justify="right")
    
    table.add_row("Total Files", f"{data['total_count']:,}")
    table.add_row("Total Size", _format_bytes(data['total_size_bytes']))
    table.add_row("", "")
    
    console.print(table)
    
    console.print("\n[bold]By Type:[/bold]")
    table = Table(show_header=True)
    table.add_column("Type", style="bold")
    table.add_column("Count", justify="right")
    table.add_column("Total Size", justify="right")
    for item in data["by_type"]:
        table.add_row(
            item['type'].title(),
            f"{item['count']:,}",
            _format_bytes(item['total_size_bytes'])
        )
    console.print(table)

@stats_app.command("storage")
def stats_storage(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Show storage usage statistics.
    
    Examples:
      wa-sync stats storage --tenant my-company
    """
    asyncio.run(_stats_storage_async(tenant=tenant, json_output=json_output))

async def _stats_storage_async(tenant: Optional[str], json_output: bool):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select, func
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # Media storage
        media_size = await session.scalar(
            select(func.coalesce(func.sum(Media.file_size), 0)).where(
                Media.tenant_id == tenant_obj.id,
                Media.is_deleted == False,
            )
        )
        
        media_count = await session.scalar(
            select(func.count(Media.id)).where(
                Media.tenant_id == tenant_obj.id,
                Media.is_deleted == False,
            )
        )
        
        # By media type
        media_by_type = await session.execute(
            select(
                Media.media_type,
                func.count(Media.id).label("count"),
                func.coalesce(func.sum(Media.file_size), 0).label("size")
            ).where(
                Media.tenant_id == tenant_obj.id,
                Media.is_deleted == False,
            ).group_by(Media.media_type)
        )
        
        output = {
            "media": {
                "total_files": media_count or 0,
                "total_size_bytes": media_size or 0,
                "by_type": [
                    {"type": row.media_type.value, "count": row.count, "size_bytes": row.size}
                    for row in media_by_type
                ],
            },
        }
        
        if json_output:
            print_json(output)
        else:
            _print_storage_stats(tenant_obj, output)

def _print_storage_stats(tenant_obj: Tenant, data: dict):
    console.print(f"[bold]Storage Statistics - {tenant_obj.name}[/bold]\n")
    
    media = data["media"]
    table = Table(show_header=True)
    table.add_column("Metric", style="bold")
    table.add_column("Value", justify="right")
    
    table.add_row("Media Files", f"{media['total_files']:,}")
    table.add_row("Media Size", _format_bytes(media['total_size_bytes']))
    console.print(table)
    
    console.print("\n[bold]Media by Type:[/bold]")
    table = Table(show_header=True)
    table.add_column("Type", style="bold")
    table.add_column("Files", justify="right")
    table.add_column("Size", justify="right")
    for item in media["by_type"]:
        table.add_row(item['type'].title(), f"{item['count']:,}", _format_bytes(item['size_bytes']))
    console.print(table)

@stats_app.command("ingestion")
def stats_ingestion(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    days: int = typer.Option(30, "--days", "-d", help="Period in days"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Show ingestion pipeline statistics.
    
    Examples:
      wa-sync stats ingestion --tenant my-company --days 7
    """
    asyncio.run(_stats_ingestion_async(tenant=tenant, days=days, json_output=json_output))

async def _stats_ingestion_async(tenant: Optional[str], days: int, json_output: bool):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select, func
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        since = datetime.now(timezone.utc) - timedelta(days=days)
        
        # Jobs by status
        status_stats = await session.execute(
            select(
                IngestionJob.status,
                func.count(IngestionJob.id).label("count")
            ).where(
                IngestionJob.tenant_id == tenant_obj.id,
                IngestionJob.created_at >= since,
            ).group_by(IngestionJob.status)
        )
        
        # Jobs by trigger
        trigger_stats = await session.execute(
            select(
                IngestionJob.triggered_by,
                func.count(IngestionJob.id).label("count")
            ).where(
                IngestionJob.tenant_id == tenant_obj.id,
                IngestionJob.created_at >= since,
            ).group_by(IngestionJob.triggered_by)
        )
        
        # Totals
        totals = await session.execute(
            select(
                func.coalesce(func.sum(IngestionJob.total_items), 0),
                func.coalesce(func.sum(IngestionJob.processed_items), 0),
                func.coalesce(func.sum(IngestionJob.successful_items), 0),
                func.coalesce(func.sum(IngestionJob.failed_items), 0),
                func.coalesce(func.sum(IngestionJob.new_contacts), 0),
                func.coalesce(func.sum(IngestionJob.new_chats), 0),
                func.coalesce(func.sum(IngestionJob.new_messages), 0),
                func.coalesce(func.sum(IngestionJob.new_media), 0),
            ).where(
                IngestionJob.tenant_id == tenant_obj.id,
                IngestionJob.created_at >= since,
            )
        )
        total_row = totals.first()
        
        # Subscriptions
        sub_stats = await session.execute(
            select(
                Subscription.status,
                func.count(Subscription.id).label("count")
            ).where(
                Subscription.tenant_id == tenant_obj.id,
                Subscription.is_deleted == False,
            ).group_by(Subscription.status)
        )
        
        output = {
            "period_days": days,
            "jobs_by_status": [
                {"status": row.status.value, "count": row.count}
                for row in status_stats
            ],
            "jobs_by_trigger": [
                {"trigger": row.triggered_by, "count": row.count}
                for row in trigger_stats
            ],
            "totals": {
                "total_items": total_row[0] or 0,
                "processed_items": total_row[1] or 0,
                "successful_items": total_row[2] or 0,
                "failed_items": total_row[3] or 0,
                "new_contacts": total_row[4] or 0,
                "new_chats": total_row[5] or 0,
                "new_messages": total_row[6] or 0,
                "new_media": total_row[7] or 0,
            },
            "subscriptions_by_status": [
                {"status": row.status.value, "count": row.count}
                for row in sub_stats
            ],
        }
        
        if json_output:
            print_json(output)
        else:
            _print_ingestion_stats(tenant_obj, output)

def _print_ingestion_stats(tenant_obj: Tenant, data: dict):
    console.print(f"[bold]Ingestion Statistics - {tenant_obj.name} (Last {data['period_days']} days)[/bold]\n")
    
    # Jobs by status
    console.print("[bold]Jobs by Status:[/bold]")
    table = Table(show_header=True)
    table.add_column("Status", style="bold")
    table.add_column("Count", justify="right")
    for item in data["jobs_by_status"]:
        table.add_row(item['status'].title(), f"{item['count']:,}")
    console.print(table)
    
    # Jobs by trigger
    console.print("\n[bold]Jobs by Trigger:[/bold]")
    table = Table(show_header=True)
    table.add_column("Trigger", style="bold")
    table.add_column("Count", justify="right")
    for item in data["jobs_by_trigger"]:
        table.add_row(item['trigger'].title(), f"{item['count']:,}")
    console.print(table)
    
    # Totals
    console.print("\n[bold]Totals:[/bold]")
    table = Table(show_header=True)
    table.add_column("Metric", style="bold")
    table.add_column("Count", justify="right")
    totals = data["totals"]
    for key, value in totals.items():
        table.add_row(key.replace("_", " ").title(), f"{value:,}")
    console.print(table)
    
    # Subscriptions
    console.print("\n[bold]Subscriptions by Status:[/bold]")
    table = Table(show_header=True)
    table.add_column("Status", style="bold")
    table.add_column("Count", justify="right")
    for item in data["subscriptions_by_status"]:
        table.add_row(item['status'].title(), f"{item['count']:,}")
    console.print(table)

def _format_bytes(bytes_val: int) -> str:
    """Format bytes to human readable"""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if bytes_val < 1024:
            return f"{bytes_val:.1f} {unit}"
        bytes_val /= 1024
    return f"{bytes_val:.1f} PB"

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

