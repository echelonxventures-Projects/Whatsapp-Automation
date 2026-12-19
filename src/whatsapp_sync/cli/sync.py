"""
CLI Commands for Syncing WhatsApp Data
"""

import asyncio
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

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
    print_warning,
    state,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import (
    Tenant, Subscription, Connector, IngestionJob, IngestionStatus, SubscriptionStatus
)
from whatsapp_sync.ingestion.manager import IngestionManager
from whatsapp_sync.storage.database import get_database_manager
from whatsapp_sync.storage.search import get_search_manager

# Create sync subcommand app
sync_app = typer.Typer(
    name="sync",
    help="🔄 Sync WhatsApp data from exports",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

@sync_app.command("all")
def sync_all(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    export_path: Optional[Path] = typer.Option(None, "--export-path", "-e", help="Path to WhatsApp export files"),
    media_path: Optional[Path] = typer.Option(None, "--media-path", "-m", help="Path to media files"),
    subscription_name: Optional[str] = typer.Option(None, "--subscription", "-s", help="Specific subscription to run"),
    connector_name: Optional[str] = typer.Option(None, "--connector", "-c", help="Specific connector to use"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview what would be synced without making changes"),
    force: bool = typer.Option(False, "--force", help="Force sync even if recently run"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Sync all WhatsApp data from export files.
    
    Examples:
      wa-sync sync all --tenant my-company --export-path ./exports
      wa-sync sync all --tenant my-company --subscription "Daily Backup"
      wa-sync sync all --dry-run
    """
    asyncio.run(_sync_all_async(
        tenant=tenant,
        export_path=export_path,
        media_path=media_path,
        subscription_name=subscription_name,
        connector_name=connector_name,
        dry_run=dry_run,
        force=force,
        json_output=json_output,
    ))

async def _sync_all_async(
    tenant: Optional[str],
    export_path: Optional[Path],
    media_path: Optional[Path],
    subscription_name: Optional[str],
    connector_name: Optional[str],
    dry_run: bool,
    force: bool,
    json_output: bool,
):
    settings = get_settings()
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        # Resolve tenant
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # Get subscription to run
        subscription = None
        if subscription_name:
            stmt = select(Subscription).where(
                Subscription.tenant_id == tenant_obj.id,
                Subscription.name == subscription_name,
            )
            subscription = await session.execute(stmt)
            subscription = subscription.scalar_one_or_none()
            if not subscription:
                print_error(f"Subscription '{subscription_name}' not found")
        else:
            # Get active subscriptions
            stmt = select(Subscription).where(
                Subscription.tenant_id == tenant_obj.id,
                Subscription.status == SubscriptionStatus.ACTIVE,
            )
            result = await session.execute(stmt)
            subscriptions = list(result.scalars().all())
            
            if not subscriptions:
                print_warning("No active subscriptions found. Create one with 'wa-sync ingest subscription create'")
                return
            
            if len(subscriptions) > 1 and not force:
                print_warning(f"Multiple active subscriptions found. Use --subscription to specify one:")
                for sub in subscriptions:
                    console.print(f"  - {sub.name} ({sub.id})")
                return
            
            subscription = subscriptions[0]
        
        console.print(f"[bold]Running subscription:[/bold] {subscription.name}")
        console.print(f"  Tenant: {tenant_obj.name} ({tenant_obj.slug})")
        console.print(f"  Subscription ID: {subscription.id}")
        
        if dry_run:
            print_warning("DRY RUN - No changes will be made")
            return
        
        # Create ingestion manager
        manager = IngestionManager(tenant_obj.id)
        
        # Override config if paths provided
        if export_path or media_path:
            config = dict(subscription.config)
            if export_path:
                config["export_path"] = str(export_path)
            if media_path:
                config["media_path"] = str(media_path)
            subscription.config = config
        
        # Run sync with progress
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            
            task = progress.add_task("Syncing...", total=None)
            
            result = await manager.run_subscription(subscription)
            
            progress.update(task, completed=100)
        
        # Output results
        output = {
            "subscription": subscription.name,
            "subscription_id": str(subscription.id),
            "success": result.success,
            "items_processed": result.items_processed,
            "items_created": result.items_created,
            "items_updated": result.items_updated,
            "items_failed": result.items_failed,
            "duration_seconds": result.duration_seconds,
        }
        
        if result.error_message:
            output["error"] = result.error_message
        
        if json_output:
            print_json(output)
        else:
            if result.success:
                print_success(f"Sync completed successfully!")
            else:
                print_error(f"Sync failed: {result.error_message}")
            
            console.print(f"  Items processed: {result.items_processed}")
            console.print(f"  Created: {result.items_created}")
            console.print(f"  Updated: {result.items_updated}")
            console.print(f"  Failed: {result.items_failed}")
            if result.duration_seconds:
                console.print(f"  Duration: {result.duration_seconds:.1f}s")

@sync_app.command("subscription")
def sync_subscription(
    subscription: str = typer.Argument(..., help="Subscription name or ID"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    export_path: Optional[Path] = typer.Option(None, "--export-path", "-e", help="Path to WhatsApp export files"),
    media_path: Optional[Path] = typer.Option(None, "--media-path", "-m", help="Path to media files"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview without making changes"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Sync a specific subscription by name or ID.
    
    Examples:
      wa-sync sync subscription "Daily Backup" --tenant my-company
      wa-sync sync subscription <uuid> --export-path ./exports
    """
    asyncio.run(_sync_subscription_async(
        subscription=subscription,
        tenant=tenant,
        export_path=export_path,
        media_path=media_path,
        dry_run=dry_run,
        json_output=json_output,
    ))

async def _sync_subscription_async(
    subscription: str,
    tenant: Optional[str],
    export_path: Optional[Path],
    media_path: Optional[Path],
    dry_run: bool,
    json_output: bool,
):
    settings = get_settings()
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        # Resolve tenant
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # Resolve subscription
        sub_obj = await _resolve_subscription(session, tenant_obj.id, subscription)
        if not sub_obj:
            print_error(f"Subscription not found: {subscription}")
        
        console.print(f"[bold]Running subscription:[/bold] {sub_obj.name}")
        
        if dry_run:
            print_warning("DRY RUN - No changes will be made")
            return
        
        # Create ingestion manager
        manager = IngestionManager(tenant_obj.id)
        
        # Override config if paths provided
        if export_path or media_path:
            config = dict(sub_obj.config)
            if export_path:
                config["export_path"] = str(export_path)
            if media_path:
                config["media_path"] = str(media_path)
            sub_obj.config = config
        
        # Run sync
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task("Syncing...", total=None)
            result = await manager.run_subscription(sub_obj)
            progress.update(task, completed=100)
        
        # Output results
        output = {
            "subscription": sub_obj.name,
            "subscription_id": str(sub_obj.id),
            "success": result.success,
            "items_processed": result.items_processed,
            "items_created": result.items_created,
            "items_updated": result.items_updated,
            "items_failed": result.items_failed,
            "duration_seconds": result.duration_seconds,
        }
        
        if result.error_message:
            output["error"] = result.error_message
        
        if json_output:
            print_json(output)
        else:
            if result.success:
                print_success("Sync completed!")
            else:
                print_error(f"Sync failed: {result.error_message}")
            
            console.print(f"  Processed: {result.items_processed}")
            console.print(f"  Created: {result.items_created}")
            console.print(f"  Updated: {result.items_updated}")
            console.print(f"  Failed: {result.items_failed}")

@sync_app.command("manual")
def manual_sync(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    export_path: Path = typer.Option(..., "--export-path", "-e", help="Path to WhatsApp export files"),
    media_path: Optional[Path] = typer.Option(None, "--media-path", "-m", help="Path to media files"),
    chat_filter: Optional[str] = typer.Option(None, "--chat", help="Filter to specific chat (name or wa_id)"),
    since: Optional[str] = typer.Option(None, "--since", help="Only sync messages after this date (ISO format)"),
    limit: Optional[int] = typer.Option(None, "--limit", help="Maximum messages to process"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview without making changes"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Manually trigger a one-time sync from export files without a subscription.
    
    Examples:
      wa-sync sync manual --tenant my-company --export-path ./exports
      wa-sync sync manual --tenant my-company --export-path ./exports --since 2024-01-01
      wa-sync sync manual --tenant my-company --export-path ./exports --chat "Family Group"
    """
    asyncio.run(_manual_sync_async(
        tenant=tenant,
        export_path=export_path,
        media_path=media_path,
        chat_filter=chat_filter,
        since=since,
        limit=limit,
        dry_run=dry_run,
        json_output=json_output,
    ))

async def _manual_sync_async(
    tenant: Optional[str],
    export_path: Path,
    media_path: Optional[Path],
    chat_filter: Optional[str],
    since: Optional[str],
    limit: Optional[int],
    dry_run: bool,
    json_output: bool,
):
    settings = get_settings()
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    if not export_path.exists():
        print_error(f"Export path does not exist: {export_path}")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        # Resolve tenant
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # Get or create a temporary connector for manual sync
        from whatsapp_sync.ingestion.whatsapp_export import WhatsAppExportConnector
        from whatsapp_sync.ingestion.base import ConnectorResult
        
        connector_config = {
            "export_path": str(export_path),
            "media_path": str(media_path) if media_path else str(export_path / "media"),
        }
        
        connector = WhatsAppExportConnector(connector_config)
        test_result = await connector.test_connection()
        
        if not test_result.success:
            print_error(f"Export path validation failed: {test_result.error_message}")
        
        console.print(f"[bold]Manual Sync[/bold]")
        console.print(f"  Tenant: {tenant_obj.name}")
        console.print(f"  Export: {export_path}")
        console.print(f"  Files found: {test_result.items_processed}")
        
        if dry_run:
            print_warning("DRY RUN - No changes will be made")
            # Show what would be synced
            async for chat in connector.discover_sources():
                if chat_filter and chat_filter.lower() not in (chat.name or "").lower() and chat_filter != chat.wa_id:
                    continue
                console.print(f"  Would sync: {chat.name} ({chat.wa_id}) - {len(chat.participants)} participants")
            return
        
        # Create a temporary ingestion job record
        job = IngestionJob(
            tenant_id=tenant_obj.id,
            connector_id=uuid.uuid4(),  # Temporary
            triggered_by="manual",
            status=IngestionStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
            config_snapshot=connector_config,
        )
        session.add(job)
        await session.flush()
        
        # Run ingestion
        manager = IngestionManager(tenant_obj.id)
        
        # We'll use the manager's internal methods directly
        result = ConnectorResult(success=True)
        
        since_dt = None
        if since:
            try:
                since_dt = datetime.fromisoformat(since.replace("Z", "+00:00"))
            except ValueError:
                print_error(f"Invalid date format: {since}. Use ISO format (YYYY-MM-DDTHH:MM:SS)")
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            
            task = progress.add_task("Discovering chats...", total=None)
            
            chat_count = 0
            msg_count = 0
            
            async for parsed_chat in connector.discover_sources():
                if chat_filter and chat_filter.lower() not in (parsed_chat.name or "").lower() and chat_filter != parsed_chat.wa_id:
                    continue
                
                chat_count += 1
                progress.update(task, description=f"Processing: {parsed_chat.name or parsed_chat.wa_id}")
                
                # Process messages
                async for parsed_message, parsed_media in connector.fetch_messages(
                    parsed_chat.wa_id, 
                    since=since_dt,
                    limit=limit,
                ):
                    msg_count += 1
                    if limit and msg_count > limit:
                        break
                
                if limit and msg_count >= limit:
                    break
            
            progress.update(task, description="Syncing to database...", completed=50)
            
            # Now actually run the ingestion through manager
            # We need a subscription-like object
            from whatsapp_sync.domain.models import Subscription, Connector, ConnectorType
            
            # Create temporary subscription for this run
            temp_subscription = Subscription(
                tenant_id=tenant_obj.id,
                connector_id=uuid.uuid4(),  # Will be ignored
                name="Manual Sync",
                config=connector_config,
                status=SubscriptionStatus.ACTIVE,
            )
            
            # Use manager to process
            result = await manager.run_subscription(temp_subscription)
            
            progress.update(task, completed=100)
        
        # Update job
        job.status = IngestionStatus.COMPLETED if result.success else IngestionStatus.FAILED
        job.completed_at = datetime.now(timezone.utc)
        job.total_items = result.items_processed
        job.successful_items = result.items_created + result.items_updated
        job.failed_items = result.items_failed
        job.error_message = result.error_message
        job.error_details = result.error_details
        await session.commit()
        
        # Output results
        output = {
            "job_id": str(job.id),
            "success": result.success,
            "chats_processed": chat_count,
            "messages_processed": msg_count,
            "items_created": result.items_created,
            "items_updated": result.items_updated,
            "items_failed": result.items_failed,
            "duration_seconds": result.duration_seconds,
        }
        
        if result.error_message:
            output["error"] = result.error_message
        
        if json_output:
            print_json(output)
        else:
            if result.success:
                print_success("Manual sync completed!")
            else:
                print_error(f"Sync failed: {result.error_message}")
            
            console.print(f"  Chats: {chat_count}")
            console.print(f"  Messages: {msg_count}")
            console.print(f"  Created: {result.items_created}")
            console.print(f"  Updated: {result.items_updated}")
            console.print(f"  Failed: {result.items_failed}")

@sync_app.command("status")
def sync_status(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    job_id: Optional[str] = typer.Option(None, "--job-id", help="Specific job ID"),
    limit: int = typer.Option(10, "--limit", "-l", help="Number of recent jobs to show"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Show sync status and recent ingestion jobs.
    
    Examples:
      wa-sync sync status --tenant my-company
      wa-sync sync status --job-id <uuid>
    """
    asyncio.run(_sync_status_async(
        tenant=tenant,
        job_id=job_id,
        limit=limit,
        json_output=json_output,
    ))

async def _sync_status_async(
    tenant: Optional[str],
    job_id: Optional[str],
    limit: int,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        # Resolve tenant
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        if job_id:
            # Show specific job
            job_uuid = uuid.UUID(job_id)
            stmt = select(IngestionJob).where(
                IngestionJob.tenant_id == tenant_obj.id,
                IngestionJob.id == job_uuid,
            )
            result = await session.execute(stmt)
            job = result.scalar_one_or_none()
            
            if not job:
                print_error(f"Job not found: {job_id}")
            
            output = _job_to_dict(job)
            if json_output:
                print_json(output)
            else:
                _print_job_details(job)
        else:
            # Show recent jobs
            stmt = select(IngestionJob).where(
                IngestionJob.tenant_id == tenant_obj.id,
            ).order_by(IngestionJob.created_at.desc()).limit(limit)
            
            result = await session.execute(stmt)
            jobs = list(result.scalars().all())
            
            if not jobs:
                console.print("No ingestion jobs found.")
                return
            
            if json_output:
                print_json({"jobs": [_job_to_dict(j) for j in jobs]})
            else:
                _print_jobs_table(jobs)

def _job_to_dict(job: IngestionJob) -> dict:
    return {
        "id": str(job.id),
        "subscription_id": str(job.subscription_id) if job.subscription_id else None,
        "connector_id": str(job.connector_id),
        "triggered_by": job.triggered_by,
        "status": job.status.value,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "total_items": job.total_items,
        "processed_items": job.processed_items,
        "successful_items": job.successful_items,
        "failed_items": job.failed_items,
        "new_contacts": job.new_contacts,
        "new_chats": job.new_chats,
        "new_messages": job.new_messages,
        "new_media": job.new_media,
        "error_message": job.error_message,
    }

def _print_jobs_table(jobs: list[IngestionJob]):
    table = Table(title="Recent Ingestion Jobs")
    table.add_column("ID", style="dim", width=36)
    table.add_column("Trigger", width=10)
    table.add_column("Status", width=12)
    table.add_column("Started", width=20)
    table.add_column("Duration", width=10)
    table.add_column("Processed", justify="right")
    table.add_column("Created", justify="right")
    table.add_column("Failed", justify="right")
    
    for job in jobs:
        status_style = {
            "completed": "green",
            "running": "yellow",
            "failed": "red",
            "pending": "blue",
            "partial": "yellow",
            "cancelled": "dim",
        }.get(job.status.value, "white")
        
        duration = ""
        if job.started_at and job.completed_at:
            duration = f"{(job.completed_at - job.started_at).total_seconds():.1f}s"
        elif job.started_at and job.status.value == "running":
            duration = f"{(datetime.now(timezone.utc) - job.started_at).total_seconds():.1f}s"
        
        table.add_row(
            str(job.id)[:8] + "...",
            job.triggered_by,
            f"[{status_style}]{job.status.value}[/{status_style}]",
            job.started_at.strftime("%Y-%m-%d %H:%M") if job.started_at else "N/A",
            duration,
            str(job.processed_items),
            str(job.successful_items),
            f"[red]{job.failed_items}[/red]" if job.failed_items > 0 else "0",
        )
    
    console.print(table)

def _print_job_details(job: IngestionJob):
    console.print(Panel.fit(
        f"[bold]Ingestion Job Details[/bold]\n"
        f"ID: {job.id}\n"
        f"Subscription: {job.subscription_id or 'N/A'}\n"
        f"Connector: {job.connector_id}\n"
        f"Trigger: {job.triggered_by}\n"
        f"Status: {job.status.value}\n"
        f"Started: {job.started_at}\n"
        f"Completed: {job.completed_at or 'Running'}\n"
        f"Total Items: {job.total_items}\n"
        f"Processed: {job.processed_items}\n"
        f"Successful: {job.successful_items}\n"
        f"Failed: {job.failed_items}\n"
        f"New Contacts: {job.new_contacts}\n"
        f"New Chats: {job.new_chats}\n"
        f"New Messages: {job.new_messages}\n"
        f"New Media: {job.new_media}",
        border_style="cyan"
    ))
    
    if job.error_message:
        console.print(f"\n[bold red]Error:[/bold red] {job.error_message}")

async def _resolve_tenant(session, tenant_id: str):
    """Resolve tenant by ID or slug"""
    from sqlalchemy import select
    
    # Try as UUID first
    try:
        tenant_uuid = uuid.UUID(tenant_id)
        stmt = select(Tenant).where(Tenant.id == tenant_uuid)
    except ValueError:
        # Try as slug
        stmt = select(Tenant).where(Tenant.slug == tenant_id)
    
    result = await session.execute(stmt)
    return result.scalar_one_or_none()

async def _resolve_subscription(session, tenant_id: uuid.UUID, subscription: str):
    """Resolve subscription by ID or name"""
    from sqlalchemy import select
    
    try:
        sub_uuid = uuid.UUID(subscription)
        stmt = select(Subscription).where(
            Subscription.tenant_id == tenant_id,
            Subscription.id == sub_uuid,
        )
    except ValueError:
        stmt = select(Subscription).where(
            Subscription.tenant_id == tenant_id,
            Subscription.name == subscription,
        )
    
    result = await session.execute(stmt)
    return result.scalar_one_or_none()

