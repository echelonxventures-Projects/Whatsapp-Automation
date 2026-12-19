"""
CLI Commands for Tenant Management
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
from rich.prompt import Prompt, Confirm

from whatsapp_sync.cli.main import (
    console,
    get_tenant_id,
    print_error,
    print_json,
    print_success,
    print_warning,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import Tenant, User
from whatsapp_sync.storage.database import get_database_manager
from whatsapp_sync.security.auth import get_password_hash

# Create tenant subcommand app
tenant_app = typer.Typer(
    name="tenant",
    help="🏢 Manage tenants (multi-tenancy)",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

@tenant_app.command("list")
def list_tenants(
    active_only: bool = typer.Option(True, "--active/--all", help="Show only active tenants"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    List all tenants.
    
    Examples:
      wa-sync tenant list
      wa-sync tenant list --all
    """
    asyncio.run(_list_tenants_async(active_only=active_only, json_output=json_output))

async def _list_tenants_async(active_only: bool, json_output: bool):
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        stmt = select(Tenant)
        if active_only:
            stmt = stmt.where(Tenant.is_active == True)
        stmt = stmt.order_by(Tenant.created_at.desc())
        
        result = await session.execute(stmt)
        tenants = list(result.scalars().all())
        
        if not tenants:
            console.print("No tenants found.")
            return
        
        if json_output:
            print_json({
                "tenants": [_tenant_to_dict(t) for t in tenants]
            })
        else:
            _print_tenants_table(tenants)

@tenant_app.command("create")
def create_tenant(
    slug: str = typer.Argument(..., help="Tenant slug (lowercase, alphanumeric, hyphens)"),
    name: str = typer.Option(..., "--name", "-n", help="Tenant display name"),
    domain: Optional[str] = typer.Option(None, "--domain", "-d", help="Custom domain"),
    description: Optional[str] = typer.Option(None, "--description", help="Tenant description"),
    admin_email: Optional[str] = typer.Option(None, "--admin-email", help="Create admin user with this email"),
    admin_password: Optional[str] = typer.Option(None, "--admin-password", help="Admin user password"),
    admin_username: Optional[str] = typer.Option(None, "--admin-username", help="Admin username"),
    trial_days: int = typer.Option(0, "--trial-days", help="Trial period in days"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Create a new tenant.
    
    Examples:
      wa-sync tenant create my-company --name "My Company" --admin-email admin@example.com
      wa-sync tenant create acme --name "Acme Corp" --domain acme.example.com --trial-days 30
    """
    asyncio.run(_create_tenant_async(
        slug=slug,
        name=name,
        domain=domain,
        description=description,
        admin_email=admin_email,
        admin_password=admin_password,
        admin_username=admin_username,
        trial_days=trial_days,
        json_output=json_output,
    ))

async def _create_tenant_async(
    slug: str,
    name: str,
    domain: Optional[str],
    description: Optional[str],
    admin_email: Optional[str],
    admin_password: Optional[str],
    admin_username: Optional[str],
    trial_days: int,
    json_output: bool,
):
    # Validate slug
    import re
    if not re.match(r'^[a-z0-9-]+$', slug):
        print_error("Slug must be lowercase alphanumeric with hyphens only")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        # Check if slug exists
        existing = await session.execute(select(Tenant).where(Tenant.slug == slug))
        if existing.scalar_one_or_none():
            print_error(f"Tenant with slug '{slug}' already exists")
        
        # Check domain uniqueness
        if domain:
            existing = await session.execute(select(Tenant).where(Tenant.domain == domain))
            if existing.scalar_one_or_none():
                print_error(f"Tenant with domain '{domain}' already exists")
        
        # Create tenant
        trial_ends = None
        if trial_days > 0:
            trial_ends = datetime.now(timezone.utc) + timedelta(days=trial_days)
        
        tenant = Tenant(
            slug=slug,
            name=name,
            domain=domain,
            description=description,
            is_active=True,
            trial_ends_at=trial_ends,
            settings={},
        )
        session.add(tenant)
        await session.flush()
        
        # Create admin user if requested
        admin_user = None
        api_key = None
        if admin_email:
            if not admin_password:
                admin_password = Prompt.ask("Admin password", password=True)
                confirm = Prompt.ask("Confirm password", password=True)
                if admin_password != confirm:
                    print_error("Passwords do not match")
            
            username = admin_username or admin_email.split("@")[0]
            
            # Check username uniqueness
            existing = await session.execute(
                select(User).where(User.tenant_id == tenant.id, User.username == username)
            )
            if existing.scalar_one_or_none():
                username = f"{username}_{uuid.uuid4().hex[:8]}"
                print_warning(f"Username taken, using: {username}")
            
            admin_user = User(
                tenant_id=tenant.id,
                email=admin_email,
                username=username,
                full_name=name + " Admin",
                password_hash=get_password_hash(admin_password),
                is_active=True,
                is_superuser=True,
                is_verified=True,
                timezone="UTC",
                locale="en",
            )
            session.add(admin_user)
            await session.flush()
            
            # Create API key for admin
            from whatsapp_sync.domain.models import APIKey
            import secrets
            key = f"wa_{secrets.token_urlsafe(32)}"
            api_key_obj = APIKey(
                tenant_id=tenant.id,
                user_id=admin_user.id,
                name="Admin API Key",
                key_prefix=key[:8],
                key_hash=get_password_hash(key),
                scopes=["admin", "read", "write"],
            )
            session.add(api_key_obj)
            api_key = key
        
        await session.commit()
        
        output = {
            "tenant": _tenant_to_dict(tenant),
        }
        
        if admin_user:
            output["admin_user"] = {
                "id": str(admin_user.id),
                "email": admin_user.email,
                "username": admin_user.username,
                "is_superuser": admin_user.is_superuser,
            }
            if api_key:
                output["api_key"] = api_key
        
        if json_output:
            print_json(output)
        else:
            print_success(f"Tenant '{name}' ({slug}) created!")
            console.print(f"  Tenant ID: {tenant.id}")
            if domain:
                console.print(f"  Domain: {domain}")
            if trial_ends:
                console.print(f"  Trial ends: {trial_ends.strftime('%Y-%m-%d')}")
            if admin_user:
                console.print(f"  Admin User: {admin_user.email} ({admin_user.username})")
                if api_key:
                    console.print(f"  [bold yellow]API Key: {api_key}[/bold yellow]")
                    console.print("  [dim]Save this key - it won't be shown again![/dim]")

@tenant_app.command("get")
def get_tenant(
    tenant: str = typer.Argument(..., help="Tenant ID or slug"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Get tenant details.
    
    Examples:
      wa-sync tenant get my-company
      wa-sync tenant get <tenant-id>
    """
    asyncio.run(_get_tenant_async(tenant=tenant, json_output=json_output))

async def _get_tenant_async(tenant: str, json_output: bool):
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant}")
        
        # Get stats
        from sqlalchemy import func
        from whatsapp_sync.domain.models import Contact, Chat, Message, Media, User, Subscription
        
        stats = {}
        stats["contacts"] = await session.scalar(
            select(func.count(Contact.id)).where(Contact.tenant_id == tenant_obj.id, Contact.is_deleted == False)
        )
        stats["chats"] = await session.scalar(
            select(func.count(Chat.id)).where(Chat.tenant_id == tenant_obj.id, Chat.is_deleted == False)
        )
        stats["messages"] = await session.scalar(
            select(func.count(Message.id)).where(Message.tenant_id == tenant_obj.id, Message.is_deleted == False)
        )
        stats["media"] = await session.scalar(
            select(func.count(Media.id)).where(Media.tenant_id == tenant_obj.id, Media.is_deleted == False)
        )
        stats["users"] = await session.scalar(
            select(func.count(User.id)).where(User.tenant_id == tenant_obj.id, User.is_deleted == False)
        )
        stats["subscriptions"] = await session.scalar(
            select(func.count(Subscription.id)).where(Subscription.tenant_id == tenant_obj.id, Subscription.is_deleted == False)
        )
        
        output = {
            "tenant": _tenant_to_dict(tenant_obj),
            "stats": stats,
        }
        
        if json_output:
            print_json(output)
        else:
            _print_tenant_details(tenant_obj, stats)

@tenant_app.command("update")
def update_tenant(
    tenant: str = typer.Argument(..., help="Tenant ID or slug"),
    name: Optional[str] = typer.Option(None, "--name", "-n", help="New display name"),
    domain: Optional[str] = typer.Option(None, "--domain", "-d", help="New domain"),
    description: Optional[str] = typer.Option(None, "--description", help="New description"),
    active: Optional[bool] = typer.Option(None, "--active/--inactive", help="Set active status"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Update tenant details.
    
    Examples:
      wa-sync tenant update my-company --name "New Name"
      wa-sync tenant update my-company --inactive
    """
    asyncio.run(_update_tenant_async(
        tenant=tenant,
        name=name,
        domain=domain,
        description=description,
        active=active,
        json_output=json_output,
    ))

async def _update_tenant_async(
    tenant: str,
    name: Optional[str],
    domain: Optional[str],
    description: Optional[str],
    active: Optional[bool],
    json_output: bool,
):
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant}")
        
        if name:
            tenant_obj.name = name
        if domain is not None:
            # Check domain uniqueness
            if domain:
                existing = await session.execute(
                    select(Tenant).where(Tenant.domain == domain, Tenant.id != tenant_obj.id)
                )
                if existing.scalar_one_or_none():
                    print_error(f"Domain '{domain}' already in use")
            tenant_obj.domain = domain
        if description is not None:
            tenant_obj.description = description
        if active is not None:
            tenant_obj.is_active = active
        
        await session.commit()
        
        output = _tenant_to_dict(tenant_obj)
        
        if json_output:
            print_json(output)
        else:
            print_success(f"Tenant '{tenant_obj.name}' updated!")

@tenant_app.command("delete")
def delete_tenant(
    tenant: str = typer.Argument(..., help="Tenant ID or slug"),
    force: bool = typer.Option(False, "--force", "-f", help="Skip confirmation"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Delete a tenant (soft delete - deactivates).
    
    Examples:
      wa-sync tenant delete old-tenant --force
    """
    asyncio.run(_delete_tenant_async(
        tenant=tenant,
        force=force,
        json_output=json_output,
    ))

async def _delete_tenant_async(tenant: str, force: bool, json_output: bool):
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant}")
        
        if not force:
            if not Confirm.ask(f"[bold red]Deactivate tenant '{tenant_obj.name}'? This will disable all access.[/bold red]"):
                return
        
        tenant_obj.is_active = False
        tenant_obj.is_deleted = True
        await session.commit()
        
        if json_output:
            print_json({"deactivated": True, "tenant_id": str(tenant_obj.id)})
        else:
            print_success(f"Tenant '{tenant_obj.name}' deactivated")

@tenant_app.command("stats")
def tenant_stats(
    tenant: str = typer.Argument(..., help="Tenant ID or slug"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Show detailed tenant statistics.
    
    Examples:
      wa-sync tenant stats my-company
    """
    asyncio.run(_tenant_stats_async(tenant=tenant, json_output=json_output))

async def _tenant_stats_async(tenant: str, json_output: bool):
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select, func
        from whatsapp_sync.domain.models import (
            Contact, Chat, Message, Media, User, Subscription, IngestionJob
        )
        
        tenant_obj = await _resolve_tenant(session, tenant)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant}")
        
        # Collect stats
        stats = {}
        
        # Contacts by type
        contact_types = await session.execute(
            select(Contact.contact_type, func.count(Contact.id))
            .where(Contact.tenant_id == tenant_obj.id, Contact.is_deleted == False)
            .group_by(Contact.contact_type)
        )
        stats["contacts_by_type"] = {row.contact_type.value: row[1] for row in contact_types}
        
        # Chats by type
        chat_types = await session.execute(
            select(Chat.chat_type, func.count(Chat.id))
            .where(Chat.tenant_id == tenant_obj.id, Chat.is_deleted == False)
            .group_by(Chat.chat_type)
        )
        stats["chats_by_type"] = {row.chat_type.value: row[1] for row in chat_types}
        
        # Messages by type
        msg_types = await session.execute(
            select(Message.message_type, func.count(Message.id))
            .where(Message.tenant_id == tenant_obj.id, Message.is_deleted == False)
            .group_by(Message.message_type)
        )
        stats["messages_by_type"] = {row.message_type.value: row[1] for row in msg_types}
        
        # Media by type
        media_types = await session.execute(
            select(Media.media_type, func.count(Media.id), func.sum(Media.file_size))
            .where(Media.tenant_id == tenant_obj.id, Media.is_deleted == False)
            .group_by(Media.media_type)
        )
        stats["media_by_type"] = {
            row.media_type.value: {"count": row[1], "size_bytes": row[2] or 0}
            for row in media_types
        }
        
        # Total counts
        stats["totals"] = {
            "contacts": await session.scalar(select(func.count(Contact.id)).where(Contact.tenant_id == tenant_obj.id, Contact.is_deleted == False)),
            "chats": await session.scalar(select(func.count(Chat.id)).where(Chat.tenant_id == tenant_obj.id, Chat.is_deleted == False)),
            "messages": await session.scalar(select(func.count(Message.id)).where(Message.tenant_id == tenant_obj.id, Message.is_deleted == False)),
            "media": await session.scalar(select(func.count(Media.id)).where(Media.tenant_id == tenant_obj.id, Media.is_deleted == False)),
            "users": await session.scalar(select(func.count(User.id)).where(User.tenant_id == tenant_obj.id, User.is_deleted == False)),
            "subscriptions": await session.scalar(select(func.count(Subscription.id)).where(Subscription.tenant_id == tenant_obj.id, Subscription.is_deleted == False)),
        }
        
        # Storage
        stats["storage_bytes"] = await session.scalar(
            select(func.coalesce(func.sum(Media.file_size), 0))
            .where(Media.tenant_id == tenant_obj.id, Media.is_deleted == False)
        )
        
        # Recent ingestion
        stats["last_sync"] = await session.scalar(
            select(func.max(IngestionJob.completed_at))
            .where(IngestionJob.tenant_id == tenant_obj.id, IngestionJob.status == "completed")
        )
        
        output = {
            "tenant": _tenant_to_dict(tenant_obj),
            "stats": stats,
        }
        
        if json_output:
            print_json(output)
        else:
            _print_tenant_detailed_stats(tenant_obj, stats)

def _tenant_to_dict(t: Tenant) -> dict:
    return {
        "id": str(t.id),
        "name": t.name,
        "slug": t.slug,
        "domain": t.domain,
        "description": t.description,
        "is_active": t.is_active,
        "is_deleted": t.is_deleted,
        "settings": t.settings,
        "trial_ends_at": t.trial_ends_at.isoformat() if t.trial_ends_at else None,
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
    }

def _print_tenants_table(tenants):
    table = Table(title="Tenants")
    table.add_column("Name", style="bold")
    table.add_column("Slug")
    table.add_column("Domain")
    table.add_column("Active", justify="center")
    table.add_column("Trial Ends")
    table.add_column("Created")
    
    for t in tenants:
        trial = t.trial_ends_at.strftime("%Y-%m-%d") if t.trial_ends_at else "N/A"
        table.add_row(
            t.name,
            t.slug,
            t.domain or "-",
            "✓" if t.is_active else "✗",
            trial,
            t.created_at.strftime("%Y-%m-%d"),
        )
    console.print(table)

def _print_tenant_details(tenant_obj: Tenant, stats: dict):
    console.print(Panel.fit(
        f"[bold]{tenant_obj.name}[/bold] ({tenant_obj.slug})\n"
        f"ID: {tenant_obj.id}\n"
        f"Domain: {tenant_obj.domain or 'N/A'}\n"
        f"Active: {'Yes' if tenant_obj.is_active else 'No'}\n"
        f"Trial Ends: {tenant_obj.trial_ends_at.strftime('%Y-%m-%d') if tenant_obj.trial_ends_at else 'N/A'}\n"
        f"Created: {tenant_obj.created_at.strftime('%Y-%m-%d %H:%M')}",
        border_style="cyan"
    ))
    
    console.print("\n[bold]Statistics:[/bold]")
    table = Table(show_header=True)
    table.add_column("Metric", style="bold")
    table.add_column("Count", justify="right")
    
    for key, value in stats.items():
        table.add_row(key.replace("_", " ").title(), f"{value:,}" if isinstance(value, int) else str(value))
    
    console.print(table)

def _print_tenant_detailed_stats(tenant_obj: Tenant, stats: dict):
    console.print(Panel.fit(
        f"[bold]{tenant_obj.name}[/bold] ({tenant_obj.slug}) - Detailed Statistics",
        border_style="cyan"
    ))
    
    # Totals
    console.print("\n[bold]Totals:[/bold]")
    table = Table(show_header=True)
    table.add_column("Metric", style="bold")
    table.add_column("Count", justify="right")
    for key, value in stats["totals"].items():
        table.add_row(key.title(), f"{value:,}")
    console.print(table)
    
    # Contacts by type
    if stats["contacts_by_type"]:
        console.print("\n[bold]Contacts by Type:[/bold]")
        table = Table(show_header=True)
        table.add_column("Type", style="bold")
        table.add_column("Count", justify="right")
        for k, v in stats["contacts_by_type"].items():
            table.add_row(k.title(), f"{v:,}")
        console.print(table)
    
    # Chats by type
    if stats["chats_by_type"]:
        console.print("\n[bold]Chats by Type:[/bold]")
        table = Table(show_header=True)
        table.add_column("Type", style="bold")
        table.add_column("Count", justify="right")
        for k, v in stats["chats_by_type"].items():
            table.add_row(k.title(), f"{v:,}")
        console.print(table)
    
    # Messages by type
    if stats["messages_by_type"]:
        console.print("\n[bold]Messages by Type:[/bold]")
        table = Table(show_header=True)
        table.add_column("Type", style="bold")
        table.add_column("Count", justify="right")
        for k, v in stats["messages_by_type"].items():
            table.add_row(k.title(), f"{v:,}")
        console.print(table)
    
    # Media by type
    if stats["media_by_type"]:
        console.print("\n[bold]Media by Type:[/bold]")
        table = Table(show_header=True)
        table.add_column("Type", style="bold")
        table.add_column("Count", justify="right")
        table.add_column("Size", justify="right")
        for k, v in stats["media_by_type"].items():
            table.add_row(k.title(), f"{v['count']:,}", _format_bytes(v['size_bytes']))
        console.print(table)
    
    # Storage
    console.print(f"\n[bold]Total Storage:[/bold] {_format_bytes(stats['storage_bytes'])}")
    
    if stats["last_sync"]:
        console.print(f"[bold]Last Sync:[/bold] {stats['last_sync'].strftime('%Y-%m-%d %H:%M')}")

def _format_bytes(bytes_val: int) -> str:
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

