"""
CLI Commands for Ingestion Pipeline Management
"""

import asyncio
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List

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
from whatsapp_sync.domain.models import (
    Tenant, Connector, Subscription, IngestionJob, IngestionStatus,
    SubscriptionStatus, ConnectorType
)
from whatsapp_sync.ingestion.manager import IngestionManager
from whatsapp_sync.ingestion.whatsapp_export import WhatsAppExportConnector
from whatsapp_sync.storage.database import get_database_manager

# Create ingestion subcommand app
ingestion_app = typer.Typer(
    name="ingest",
    help="⚙️ Manage ingestion pipeline (connectors, subscriptions, jobs)",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

# =============================================================================
# Connector Commands
# =============================================================================

@ingestion_app.command("connectors")
def list_connectors(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    connector_type: Optional[str] = typer.Option(None, "--type", help="Filter by connector type"),
    active_only: bool = typer.Option(True, "--active/--all", help="Show only active connectors"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    List all connectors for a tenant.
    
    Examples:
      wa-sync ingest connectors --tenant my-company
      wa-sync ingest connectors --tenant my-company --type whatsapp_export
    """
    asyncio.run(_list_connectors_async(
        tenant=tenant,
        connector_type=connector_type,
        active_only=active_only,
        json_output=json_output,
    ))

async def _list_connectors_async(
    tenant: Optional[str],
    connector_type: Optional[str],
    active_only: bool,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        stmt = select(Connector).where(Connector.tenant_id == tenant_obj.id)
        
        if active_only:
            stmt = stmt.where(Connector.is_active == True)
        
        if connector_type:
            try:
                ct = ConnectorType(connector_type)
                stmt = stmt.where(Connector.connector_type == ct)
            except ValueError:
                print_error(f"Invalid connector type: {connector_type}")
        
        stmt = stmt.order_by(Connector.created_at.desc())
        result = await session.execute(stmt)
        connectors = list(result.scalars().all())
        
        if not connectors:
            console.print("No connectors found.")
            return
        
        if json_output:
            print_json({
                "connectors": [_connector_to_dict(c) for c in connectors]
            })
        else:
            _print_connectors_table(connectors)

@ingestion_app.command("connector-create")
def create_connector(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    name: str = typer.Option(..., "--name", "-n", help="Connector name"),
    connector_type: str = typer.Option(..., "--type", help="Connector type (whatsapp_export, whatsapp_business_api, telegram, etc.)"),
    description: Optional[str] = typer.Option(None, "--description", help="Description"),
    config: Optional[str] = typer.Option(None, "--config", help="JSON configuration"),
    config_file: Optional[Path] = typer.Option(None, "--config-file", help="Path to JSON config file"),
    auth_type: str = typer.Option("none", "--auth-type", help="Authentication type"),
    auth_config: Optional[str] = typer.Option(None, "--auth-config", help="JSON auth configuration"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Create a new connector.
    
    Examples:
      wa-sync ingest connector-create --tenant my-company --name "WhatsApp Export" --type whatsapp_export --config '{"export_path": "./exports"}'
      wa-sync ingest connector-create --tenant my-company --name "WA Business" --type whatsapp_business_api --config-file config.json
    """
    asyncio.run(_create_connector_async(
        tenant=tenant,
        name=name,
        connector_type=connector_type,
        description=description,
        config=config,
        config_file=config_file,
        auth_type=auth_type,
        auth_config=auth_config,
        json_output=json_output,
    ))

async def _create_connector_async(
    tenant: Optional[str],
    name: str,
    connector_type: str,
    description: Optional[str],
    config: Optional[str],
    config_file: Optional[Path],
    auth_type: str,
    auth_config: Optional[str],
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    # Parse config
    config_dict = {}
    if config:
        try:
            config_dict = json.loads(config)
        except json.JSONDecodeError as e:
            print_error(f"Invalid JSON config: {e}")
    elif config_file:
        if not config_file.exists():
            print_error(f"Config file not found: {config_file}")
        try:
            config_dict = json.loads(config_file.read_text())
        except json.JSONDecodeError as e:
            print_error(f"Invalid JSON in config file: {e}")
    
    # Parse auth config
    auth_config_dict = {}
    if auth_config:
        try:
            auth_config_dict = json.loads(auth_config)
        except json.JSONDecodeError as e:
            print_error(f"Invalid JSON auth config: {e}")
    
    # Validate connector type
    try:
        ct = ConnectorType(connector_type)
    except ValueError:
        print_error(f"Invalid connector type: {connector_type}. Valid types: {[t.value for t in ConnectorType]}")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # Check if name exists
        existing = await session.execute(
            select(Connector).where(Connector.tenant_id == tenant_obj.id, Connector.name == name)
        )
        if existing.scalar_one_or_none():
            print_error(f"Connector with name '{name}' already exists")
        
        # Get default config schema for connector type
        default_config = _get_default_connector_config(connector_type)
        config_dict = {**default_config, **config_dict}
        
        connector = Connector(
            tenant_id=tenant_obj.id,
            name=name,
            connector_type=ct,
            version="1.0.0",
            description=description,
            capabilities=_get_connector_capabilities(connector_type),
            config_schema=_get_connector_config_schema(connector_type),
            default_config=default_config,
            auth_type=auth_type,
            auth_config=auth_config_dict,
            is_active=True,
            is_builtin=False,
            is_healthy=True,
        )
        session.add(connector)
        await session.commit()
        
        output = _connector_to_dict(connector)
        
        if json_output:
            print_json(output)
        else:
            print_success(f"Connector '{name}' created!")
            _print_connector_details(connector)

@ingestion_app.command("connector-test")
def test_connector(
    connector: str = typer.Argument(..., help="Connector name or ID"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Test a connector connection.
    
    Examples:
      wa-sync ingest connector-test "WhatsApp Export" --tenant my-company
    """
    asyncio.run(_test_connector_async(
        connector=connector,
        tenant=tenant,
        json_output=json_output,
    ))

async def _test_connector_async(
    connector: str,
    tenant: Optional[str],
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        connector_obj = await _resolve_connector(session, tenant_obj.id, connector)
        if not connector_obj:
            print_error(f"Connector not found: {connector}")
        
        console.print(f"Testing connector: {connector_obj.name} ({connector_obj.connector_type.value})")
        
        # Create connector instance and test
        if connector_obj.connector_type == ConnectorType.WHATSAPP_EXPORT:
            conn = WhatsAppExportConnector(connector_obj.config)
            result = await conn.test_connection()
        else:
            print_error(f"Testing not implemented for {connector_obj.connector_type.value}")
        
        output = {
            "connector": connector_obj.name,
            "connector_id": str(connector_obj.id),
            "success": result.success,
            "error_message": result.error_message,
            "metadata": result.metadata,
        }
        
        if json_output:
            print_json(output)
        else:
            if result.success:
                print_success("Connection test passed!")
                console.print(f"  Files found: {result.metadata.get('export_files', 0)}")
            else:
                print_error(f"Connection test failed: {result.error_message}")

@ingestion_app.command("connector-delete")
def delete_connector(
    connector: str = typer.Argument(..., help="Connector name or ID"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    force: bool = typer.Option(False, "--force", "-f", help="Skip confirmation"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Delete a connector (soft delete).
    
    Examples:
      wa-sync ingest connector-delete "Old Connector" --tenant my-company --force
    """
    asyncio.run(_delete_connector_async(
        connector=connector,
        tenant=tenant,
        force=force,
        json_output=json_output,
    ))

async def _delete_connector_async(
    connector: str,
    tenant: Optional[str],
    force: bool,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        connector_obj = await _resolve_connector(session, tenant_obj.id, connector)
        if not connector_obj:
            print_error(f"Connector not found: {connector}")
        
        # Check for subscriptions
        subs = await session.execute(
            select(Subscription).where(Subscription.connector_id == connector_obj.id)
        )
        if subs.scalar_one_or_none() and not force:
            if not Confirm.ask(f"Connector has subscriptions. Delete anyway?"):
                return
        
        connector_obj.is_deleted = True
        connector_obj.is_active = False
        await session.commit()
        
        if json_output:
            print_json({"deleted": True, "connector_id": str(connector_obj.id)})
        else:
            print_success(f"Connector '{connector_obj.name}' deleted")

# =============================================================================
# Subscription Commands
# =============================================================================

@ingestion_app.command("subscriptions")
def list_subscriptions(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    connector: Optional[str] = typer.Option(None, "--connector", "-c", help="Filter by connector name/ID"),
    status: Optional[str] = typer.Option(None, "--status", help="Filter by status"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    List all subscriptions for a tenant.
    
    Examples:
      wa-sync ingest subscriptions --tenant my-company
      wa-sync ingest subscriptions --tenant my-company --status active
    """
    asyncio.run(_list_subscriptions_async(
        tenant=tenant,
        connector=connector,
        status=status,
        json_output=json_output,
    ))

async def _list_subscriptions_async(
    tenant: Optional[str],
    connector: Optional[str],
    status: Optional[str],
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        stmt = select(Subscription).where(
            Subscription.tenant_id == tenant_obj.id,
            Subscription.is_deleted == False,
        )
        
        if connector:
            connector_obj = await _resolve_connector(session, tenant_obj.id, connector)
            if connector_obj:
                stmt = stmt.where(Subscription.connector_id == connector_obj.id)
        
        if status:
            try:
                ss = SubscriptionStatus(status)
                stmt = stmt.where(Subscription.status == ss)
            except ValueError:
                print_error(f"Invalid status: {status}")
        
        stmt = stmt.order_by(Subscription.created_at.desc())
        result = await session.execute(stmt)
        subscriptions = list(result.scalars().all())
        
        if not subscriptions:
            console.print("No subscriptions found.")
            return
        
        if json_output:
            print_json({
                "subscriptions": [_subscription_to_dict(s) for s in subscriptions]
            })
        else:
            _print_subscriptions_table(subscriptions)

@ingestion_app.command("subscription-create")
def create_subscription(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    name: str = typer.Option(..., "--name", "-n", help="Subscription name"),
    connector: str = typer.Option(..., "--connector", "-c", help="Connector name or ID"),
    description: Optional[str] = typer.Option(None, "--description", help="Description"),
    config: Optional[str] = typer.Option(None, "--config", help="JSON configuration"),
    config_file: Optional[Path] = typer.Option(None, "--config-file", help="Path to JSON config file"),
    schedule: Optional[str] = typer.Option(None, "--schedule", help="Cron schedule (e.g., '0 2 * * *')"),
    timezone: str = typer.Option("UTC", "--timezone", help="Schedule timezone"),
    filters: Optional[str] = typer.Option(None, "--filters", help="JSON filters"),
    selection_policy: Optional[str] = typer.Option(None, "--selection-policy", help="JSON selection policy"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Create a new subscription.
    
    Examples:
      wa-sync ingest subscription-create --tenant my-company --name "Daily Backup" --connector "WhatsApp Export" --schedule "0 2 * * *"
      wa-sync ingest subscription-create --tenant my-company --name "Manual Sync" --connector "WhatsApp Export"
    """
    asyncio.run(_create_subscription_async(
        tenant=tenant,
        name=name,
        connector=connector,
        description=description,
        config=config,
        config_file=config_file,
        schedule=schedule,
        timezone=timezone,
        filters=filters,
        selection_policy=selection_policy,
        json_output=json_output,
    ))

async def _create_subscription_async(
    tenant: Optional[str],
    name: str,
    connector: str,
    description: Optional[str],
    config: Optional[str],
    config_file: Optional[Path],
    schedule: Optional[str],
    timezone: str,
    filters: Optional[str],
    selection_policy: Optional[str],
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    # Parse configs
    config_dict = _parse_json_input(config, config_file, "config")
    filters_dict = _parse_json_input(filters, None, "filters") or {}
    selection_dict = _parse_json_input(selection_policy, None, "selection policy") or {}
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        connector_obj = await _resolve_connector(session, tenant_obj.id, connector)
        if not connector_obj:
            print_error(f"Connector not found: {connector}")
        
        # Check if name exists
        existing = await session.execute(
            select(Subscription).where(Subscription.tenant_id == tenant_obj.id, Subscription.name == name)
        )
        if existing.scalar_one_or_none():
            print_error(f"Subscription with name '{name}' already exists")
        
        subscription = Subscription(
            tenant_id=tenant_obj.id,
            connector_id=connector_obj.id,
            name=name,
            description=description,
            config={**connector_obj.default_config, **config_dict},
            selection_policy=selection_dict,
            filters=filters_dict,
            schedule_cron=schedule,
            schedule_timezone=timezone,
            status=SubscriptionStatus.ACTIVE if schedule else SubscriptionStatus.ACTIVE,
        )
        session.add(subscription)
        await session.commit()
        
        output = _subscription_to_dict(subscription)
        
        if json_output:
            print_json(output)
        else:
            print_success(f"Subscription '{name}' created!")
            _print_subscription_details(subscription)

@ingestion_app.command("subscription-run")
def run_subscription(
    subscription: str = typer.Argument(..., help="Subscription name or ID"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview without making changes"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Manually trigger a subscription run.
    
    Examples:
      wa-sync ingest subscription-run "Daily Backup" --tenant my-company
    """
    asyncio.run(_run_subscription_async(
        subscription=subscription,
        tenant=tenant,
        dry_run=dry_run,
        json_output=json_output,
    ))

async def _run_subscription_async(
    subscription: str,
    tenant: Optional[str],
    dry_run: bool,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        sub_obj = await _resolve_subscription(session, tenant_obj.id, subscription)
        if not sub_obj:
            print_error(f"Subscription not found: {subscription}")
        
        console.print(f"Running subscription: {sub_obj.name}")
        
        if dry_run:
            print_warning("DRY RUN - No changes will be made")
            return
        
        manager = IngestionManager(tenant_obj.id)
        
        with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
            task = progress.add_task("Running ingestion...", total=None)
            result = await manager.run_subscription(sub_obj)
            progress.update(task, completed=100)
        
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
                print_success("Subscription run completed!")
            else:
                print_error(f"Subscription run failed: {result.error_message}")
            
            console.print(f"  Processed: {result.items_processed}")
            console.print(f"  Created: {result.items_created}")
            console.print(f"  Updated: {result.items_updated}")
            console.print(f"  Failed: {result.items_failed}")

@ingestion_app.command("subscription-pause")
def pause_subscription(
    subscription: str = typer.Argument(..., help="Subscription name or ID"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Pause a subscription.
    
    Examples:
      wa-sync ingest subscription-pause "Daily Backup" --tenant my-company
    """
    asyncio.run(_pause_subscription_async(
        subscription=subscription,
        tenant=tenant,
        json_output=json_output,
    ))

async def _pause_subscription_async(
    subscription: str,
    tenant: Optional[str],
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        sub_obj = await _resolve_subscription(session, tenant_obj.id, subscription)
        if not sub_obj:
            print_error(f"Subscription not found: {subscription}")
        
        sub_obj.status = SubscriptionStatus.PAUSED
        await session.commit()
        
        if json_output:
            print_json({"paused": True, "subscription_id": str(sub_obj.id)})
        else:
            print_success(f"Subscription '{sub_obj.name}' paused")

@ingestion_app.command("subscription-resume")
def resume_subscription(
    subscription: str = typer.Argument(..., help="Subscription name or ID"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Resume a paused subscription.
    
    Examples:
      wa-sync ingest subscription-resume "Daily Backup" --tenant my-company
    """
    asyncio.run(_resume_subscription_async(
        subscription=subscription,
        tenant=tenant,
        json_output=json_output,
    ))

async def _resume_subscription_async(
    subscription: str,
    tenant: Optional[str],
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        sub_obj = await _resolve_subscription(session, tenant_obj.id, subscription)
        if not sub_obj:
            print_error(f"Subscription not found: {subscription}")
        
        sub_obj.status = SubscriptionStatus.ACTIVE
        await session.commit()
        
        if json_output:
            print_json({"resumed": True, "subscription_id": str(sub_obj.id)})
        else:
            print_success(f"Subscription '{sub_obj.name}' resumed")

@ingestion_app.command("subscription-delete")
def delete_subscription(
    subscription: str = typer.Argument(..., help="Subscription name or ID"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    force: bool = typer.Option(False, "--force", "-f", help="Skip confirmation"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Delete a subscription (soft delete).
    
    Examples:
      wa-sync ingest subscription-delete "Old Subscription" --tenant my-company --force
    """
    asyncio.run(_delete_subscription_async(
        subscription=subscription,
        tenant=tenant,
        force=force,
        json_output=json_output,
    ))

async def _delete_subscription_async(
    subscription: str,
    tenant: Optional[str],
    force: bool,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        sub_obj = await _resolve_subscription(session, tenant_obj.id, subscription)
        if not sub_obj:
            print_error(f"Subscription not found: {subscription}")
        
        if not force:
            if not Confirm.ask(f"Delete subscription '{sub_obj.name}'?"):
                return
        
        sub_obj.is_deleted = True
        sub_obj.status = SubscriptionStatus.CANCELLED
        await session.commit()
        
        if json_output:
            print_json({"deleted": True, "subscription_id": str(sub_obj.id)})
        else:
            print_success(f"Subscription '{sub_obj.name}' deleted")

# =============================================================================
# Job Commands
# =============================================================================

@ingestion_app.command("jobs")
def list_jobs(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    subscription: Optional[str] = typer.Option(None, "--subscription", "-s", help="Filter by subscription"),
    status: Optional[str] = typer.Option(None, "--status", help="Filter by status"),
    limit: int = typer.Option(20, "--limit", "-l", help="Maximum results"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    List ingestion jobs.
    
    Examples:
      wa-sync ingest jobs --tenant my-company
      wa-sync ingest jobs --tenant my-company --subscription "Daily Backup" --limit 50
    """
    asyncio.run(_list_jobs_async(
        tenant=tenant,
        subscription=subscription,
        status=status,
        limit=limit,
        json_output=json_output,
    ))

async def _list_jobs_async(
    tenant: Optional[str],
    subscription: Optional[str],
    status: Optional[str],
    limit: int,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        stmt = select(IngestionJob).where(IngestionJob.tenant_id == tenant_obj.id)
        
        if subscription:
            sub_obj = await _resolve_subscription(session, tenant_obj.id, subscription)
            if sub_obj:
                stmt = stmt.where(IngestionJob.subscription_id == sub_obj.id)
        
        if status:
            try:
                ist = IngestionStatus(status)
                stmt = stmt.where(IngestionJob.status == ist)
            except ValueError:
                print_error(f"Invalid status: {status}")
        
        stmt = stmt.order_by(IngestionJob.created_at.desc()).limit(limit)
        result = await session.execute(stmt)
        jobs = list(result.scalars().all())
        
        if not jobs:
            console.print("No jobs found.")
            return
        
        if json_output:
            print_json({
                "jobs": [_job_to_dict(j) for j in jobs]
            })
        else:
            _print_jobs_table(jobs)

@ingestion_app.command("job-cancel")
def cancel_job(
    job_id: str = typer.Argument(..., help="Job ID"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Cancel a running job.
    
    Examples:
      wa-sync ingest job-cancel <job-id> --tenant my-company
    """
    asyncio.run(_cancel_job_async(
        job_id=job_id,
        tenant=tenant,
        json_output=json_output,
    ))

async def _cancel_job_async(
    job_id: str,
    tenant: Optional[str],
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        print_error(f"Invalid job ID: {job_id}")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        stmt = select(IngestionJob).where(
            IngestionJob.tenant_id == tenant_obj.id,
            IngestionJob.id == job_uuid,
        )
        result = await session.execute(stmt)
        job = result.scalar_one_or_none()
        
        if not job:
            print_error(f"Job not found: {job_id}")
        
        if job.status not in [IngestionStatus.PENDING, IngestionStatus.RUNNING]:
            print_error(f"Cannot cancel job with status: {job.status.value}")
        
        job.status = IngestionStatus.CANCELLED
        job.completed_at = datetime.now(timezone.utc)
        await session.commit()
        
        if json_output:
            print_json({"cancelled": True, "job_id": job_id})
        else:
            print_success(f"Job {job_id} cancelled")

# =============================================================================
# Helper Functions
# =============================================================================

def _parse_json_input(json_str: Optional[str], file_path: Optional[Path], name: str) -> Optional[dict]:
    """Parse JSON from string or file"""
    if json_str:
        try:
            return json.loads(json_str)
        except json.JSONDecodeError as e:
            print_error(f"Invalid JSON {name}: {e}")
    elif file_path:
        if not file_path.exists():
            print_error(f"File not found: {file_path}")
        try:
            return json.loads(file_path.read_text())
        except json.JSONDecodeError as e:
            print_error(f"Invalid JSON in {name} file: {e}")
    return None

def _get_default_connector_config(connector_type: str) -> dict:
    """Get default config for connector type"""
    defaults = {
        "whatsapp_export": {
            "export_path": "./exports",
            "media_path": "./exports/media",
            "encoding": "utf-8",
        },
        "whatsapp_business_api": {
            "api_url": "https://graph.facebook.com/v18.0",
            "webhook_verify_token": "",
        },
        "telegram": {
            "api_id": 0,
            "api_hash": "",
        },
    }
    return defaults.get(connector_type, {})

def _get_connector_capabilities(connector_type: str) -> List[str]:
    """Get capabilities for connector type"""
    caps = {
        "whatsapp_export": [
            "discover_chats", "fetch_messages", "fetch_media", "incremental_sync",
            "parse_text", "parse_media", "parse_reactions", "parse_edits",
            "parse_deletions", "parse_system_messages", "contact_resolution", "group_support"
        ],
        "whatsapp_business_api": [
            "discover_chats", "fetch_messages", "fetch_media", "send_messages",
            "webhook_support", "media_upload", "template_messages"
        ],
        "telegram": [
            "discover_chats", "fetch_messages", "fetch_media", "send_messages"
        ],
    }
    return caps.get(connector_type, [])

def _get_connector_config_schema(connector_type: str) -> dict:
    """Get config schema for connector type"""
    schemas = {
        "whatsapp_export": {
            "type": "object",
            "properties": {
                "export_path": {"type": "string", "description": "Path to exported _chat.txt files"},
                "media_path": {"type": "string", "description": "Path to media files"},
                "encoding": {"type": "string", "default": "utf-8", "description": "File encoding"},
            },
            "required": ["export_path"],
        },
    }
    return schemas.get(connector_type, {"type": "object", "properties": {}})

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

async def _resolve_connector(session, tenant_id: uuid.UUID, connector: str):
    """Resolve connector by ID or name"""
    from sqlalchemy import select
    import uuid
    
    try:
        conn_uuid = uuid.UUID(connector)
        stmt = select(Connector).where(
            Connector.tenant_id == tenant_id,
            Connector.id == conn_uuid,
        )
    except ValueError:
        stmt = select(Connector).where(
            Connector.tenant_id == tenant_id,
            Connector.name == connector,
        )
    
    result = await session.execute(stmt)
    return result.scalar_one_or_none()

async def _resolve_subscription(session, tenant_id: uuid.UUID, subscription: str):
    """Resolve subscription by ID or name"""
    from sqlalchemy import select
    import uuid
    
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

def _connector_to_dict(c: Connector) -> dict:
    return {
        "id": str(c.id),
        "name": c.name,
        "connector_type": c.connector_type.value,
        "version": c.version,
        "description": c.description,
        "capabilities": c.capabilities,
        "auth_type": c.auth_type,
        "is_active": c.is_active,
        "is_builtin": c.is_builtin,
        "is_healthy": c.is_healthy,
        "last_health_check": c.last_health_check.isoformat() if c.last_health_check else None,
        "created_at": c.created_at.isoformat(),
    }

def _subscription_to_dict(s: Subscription) -> dict:
    return {
        "id": str(s.id),
        "name": s.name,
        "connector_id": str(s.connector_id),
        "description": s.description,
        "config": s.config,
        "selection_policy": s.selection_policy,
        "filters": s.filters,
        "schedule_cron": s.schedule_cron,
        "schedule_timezone": s.schedule_timezone,
        "next_run_at": s.next_run_at.isoformat() if s.next_run_at else None,
        "last_run_at": s.last_run_at.isoformat() if s.last_run_at else None,
        "status": s.status.value,
        "error_message": s.error_message,
        "total_runs": s.total_runs,
        "successful_runs": s.successful_runs,
        "failed_runs": s.failed_runs,
        "total_messages_ingested": s.total_messages_ingested,
        "created_at": s.created_at.isoformat(),
    }

def _job_to_dict(j: IngestionJob) -> dict:
    return {
        "id": str(j.id),
        "subscription_id": str(j.subscription_id) if j.subscription_id else None,
        "connector_id": str(j.connector_id),
        "triggered_by": j.triggered_by,
        "status": j.status.value,
        "started_at": j.started_at.isoformat() if j.started_at else None,
        "completed_at": j.completed_at.isoformat() if j.completed_at else None,
        "total_items": j.total_items,
        "processed_items": j.processed_items,
        "successful_items": j.successful_items,
        "failed_items": j.failed_items,
        "new_contacts": j.new_contacts,
        "new_chats": j.new_chats,
        "new_messages": j.new_messages,
        "new_media": j.new_media,
        "error_message": j.error_message,
    }

def _print_connectors_table(connectors: List[Connector]):
    table = Table(title="Connectors")
    table.add_column("Name", style="bold")
    table.add_column("Type")
    table.add_column("Version")
    table.add_column("Active", justify="center")
    table.add_column("Healthy", justify="center")
    table.add_column("Last Check")
    
    for c in connectors:
        table.add_row(
            c.name,
            c.connector_type.value,
            c.version,
            "✓" if c.is_active else "✗",
            "✓" if c.is_healthy else "✗",
            c.last_health_check.strftime("%Y-%m-%d %H:%M") if c.last_health_check else "Never",
        )
    console.print(table)

def _print_connector_details(c: Connector):
    console.print(Panel.fit(
        f"[bold]{c.name}[/bold] ({c.connector_type.value} v{c.version})\n"
        f"ID: {c.id}\n"
        f"Description: {c.description or 'N/A'}\n"
        f"Active: {'Yes' if c.is_active else 'No'}\n"
        f"Healthy: {'Yes' if c.is_healthy else 'No'}\n"
        f"Builtin: {'Yes' if c.is_builtin else 'No'}\n"
        f"Auth Type: {c.auth_type}\n"
        f"Capabilities: {', '.join(c.capabilities)}",
        border_style="cyan"
    ))

def _print_subscriptions_table(subscriptions: List[Subscription]):
    table = Table(title="Subscriptions")
    table.add_column("Name", style="bold")
    table.add_column("Connector")
    table.add_column("Status")
    table.add_column("Schedule")
    table.add_column("Last Run")
    table.add_column("Runs", justify="right")
    table.add_column("Messages", justify="right")
    
    for s in subscriptions:
        status_style = {
            "active": "green",
            "paused": "yellow",
            "expired": "red",
            "cancelled": "dim",
            "error": "red",
        }.get(s.status.value, "white")
        
        table.add_row(
            s.name,
            str(s.connector_id)[:8] + "...",
            f"[{status_style}]{s.status.value}[/{status_style}]",
            s.schedule_cron or "Manual",
            s.last_run_at.strftime("%Y-%m-%d %H:%M") if s.last_run_at else "Never",
            str(s.total_runs),
            str(s.total_messages_ingested),
        )
    console.print(table)

def _print_subscription_details(s: Subscription):
    console.print(Panel.fit(
        f"[bold]{s.name}[/bold]\n"
        f"ID: {s.id}\n"
        f"Connector: {s.connector_id}\n"
        f"Description: {s.description or 'N/A'}\n"
        f"Status: {s.status.value}\n"
        f"Schedule: {s.schedule_cron or 'Manual'} ({s.schedule_timezone})\n"
        f"Next Run: {s.next_run_at or 'N/A'}\n"
        f"Last Run: {s.last_run_at or 'Never'}\n"
        f"Total Runs: {s.total_runs}\n"
        f"Successful: {s.successful_runs}\n"
        f"Failed: {s.failed_runs}\n"
        f"Messages Ingested: {s.total_messages_ingested}",
        border_style="cyan"
    ))

def _print_jobs_table(jobs: List[IngestionJob]):
    table = Table(title="Ingestion Jobs")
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

import json

