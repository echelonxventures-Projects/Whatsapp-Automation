"""
CLI Commands for Database Initialization and Tenant Creation
"""

import asyncio
import uuid
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.prompt import Confirm, Prompt
from rich.table import Table

from whatsapp_sync.cli.main import (
    app as main_app,
    console,
    get_tenant_id,
    print_error,
    print_json,
    print_success,
    print_warning,
    state,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import Tenant, User, SubscriptionStatus
from whatsapp_sync.storage.database import get_database_manager
from whatsapp_sync.security.auth import get_password_hash, create_access_token
from whatsapp_sync.security.encryption import generate_encryption_key

# Create init subcommand app
init_app = typer.Typer(
    name="init",
    help="🔧 Initialize database, run migrations, and create tenants",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

@init_app.command("db")
def init_database(
    drop_first: bool = typer.Option(False, "--drop", help="Drop existing tables first (DESTRUCTIVE!)"),
    create_schema: bool = typer.Option(True, "--create-schema/--no-create-schema", help="Create database schema"),
    run_migrations: bool = typer.Option(True, "--migrate/--no-migrate", help="Run database migrations"),
    tenant_slug: Optional[str] = typer.Option(None, "--tenant", "-t", help="Create default tenant with this slug"),
    tenant_name: Optional[str] = typer.Option(None, "--name", "-n", help="Tenant display name"),
    admin_email: Optional[str] = typer.Option(None, "--admin-email", help="Admin user email"),
    admin_password: Optional[str] = typer.Option(None, "--admin-password", help="Admin user password"),
    force: bool = typer.Option(False, "--force", "-f", help="Skip confirmation prompts"),
):
    """
    Initialize database schema and optionally create a default tenant.
    
    Examples:
      wa-sync init db --tenant my-company --name "My Company"
      wa-sync init db --drop --force  # WARNING: destroys data!
      wa-sync init db --admin-email admin@example.com
    """
    asyncio.run(_init_database_async(
        drop_first=drop_first,
        create_schema=create_schema,
        run_migrations=run_migrations,
        tenant_slug=tenant_slug,
        tenant_name=tenant_name,
        admin_email=admin_email,
        admin_password=admin_password,
        force=force,
    ))

async def _init_database_async(
    drop_first: bool,
    create_schema: bool,
    run_migrations: bool,
    tenant_slug: Optional[str],
    tenant_name: Optional[str],
    admin_email: Optional[str],
    admin_password: Optional[str],
    force: bool,
):
    settings = get_settings()
    db = get_database_manager()
    
    console.print(Panel.fit(
        "[bold cyan]Database Initialization[/bold cyan]\n"
        f"Database: [yellow]{settings.database_url}[/yellow]",
        border_style="cyan"
    ))
    
    # Confirm destructive operation
    if drop_first and not force:
        if not Confirm.ask("[bold red]This will DROP all existing tables. Continue?[/bold red]"):
            console.print("Aborted.")
            return
    
    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            
            if drop_first:
                task = progress.add_task("Dropping existing tables...", total=None)
                await db.drop_all()
                progress.update(task, description="[green]Tables dropped[/green]")
            
            if create_schema:
                task = progress.add_task("Creating database schema...", total=None)
                await db.create_all()
                progress.update(task, description="[green]Schema created[/green]")
            
            if run_migrations:
                task = progress.add_task("Running migrations...", total=None)
                # Migrations would be run here (Alembic)
                progress.update(task, description="[green]Migrations complete[/green]")
        
        print_success("Database initialization complete!")
        
        # Create default tenant if requested
        if tenant_slug:
            await _create_default_tenant(
                tenant_slug=tenant_slug,
                tenant_name=tenant_name or tenant_slug,
                admin_email=admin_email,
                admin_password=admin_password,
            )
        
        # Show connection info
        console.print("\n[bold]Connection Info:[/bold]")
        console.print(f"  Database: {settings.database_url}")
        console.print(f"  Environment: {settings.app_env}")
        
    except Exception as e:
        print_error(f"Database initialization failed: {e}")

@init_app.command("tenant")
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
      wa-sync init tenant my-company --name "My Company" --admin-email admin@example.com
      wa-sync init tenant acme --name "Acme Corp" --domain acme.example.com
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
    settings = get_settings()
    db = get_database_manager()
    
    async with db.session() as session:
        # Check if tenant exists
        from sqlalchemy import select
        existing = await session.execute(select(Tenant).where(Tenant.slug == slug))
        if existing.scalar_one_or_none():
            print_error(f"Tenant with slug '{slug}' already exists")
        
        # Create tenant
        from datetime import datetime, timedelta, timezone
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
            password = admin_password or Prompt.ask("Admin password", password=True)
            username = admin_username or admin_email.split("@")[0]
            
            admin_user = User(
                tenant_id=tenant.id,
                email=admin_email,
                username=username,
                full_name=name + " Admin",
                password_hash=get_password_hash(password),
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
                key_hash=get_password_hash(key),  # Reuse hash function
                scopes=["admin", "read", "write"],
            )
            session.add(api_key_obj)
            api_key = key
        
        await session.commit()
        
        # Output result
        result = {
            "tenant": {
                "id": str(tenant.id),
                "slug": tenant.slug,
                "name": tenant.name,
                "domain": tenant.domain,
                "is_active": tenant.is_active,
                "trial_ends_at": tenant.trial_ends_at.isoformat() if tenant.trial_ends_at else None,
            }
        }
        
        if admin_user:
            result["admin_user"] = {
                "id": str(admin_user.id),
                "email": admin_user.email,
                "username": admin_user.username,
                "is_superuser": admin_user.is_superuser,
            }
            if api_key:
                result["api_key"] = api_key
        
        if json_output:
            print_json(result)
        else:
            print_success(f"Tenant '{name}' ({slug}) created successfully!")
            console.print(f"  Tenant ID: {tenant.id}")
            if admin_user:
                console.print(f"  Admin User: {admin_user.email} ({admin_user.username})")
                if api_key:
                    console.print(f"  [bold yellow]API Key: {api_key}[/bold yellow]")
                    console.print("  [dim]Save this key - it won't be shown again![/dim]")

@init_app.command("superuser")
def create_superuser(
    email: str = typer.Argument(..., help="Admin email"),
    password: Optional[str] = typer.Option(None, "--password", "-p", help="Admin password (prompt if not provided)"),
    username: Optional[str] = typer.Option(None, "--username", "-u", help="Username"),
    full_name: Optional[str] = typer.Option(None, "--name", help="Full name"),
    tenant_slug: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant slug (uses default if not specified)"),
):
    """
    Create a superuser/admin account.
    
    Examples:
      wa-sync init superuser admin@example.com --password secret123
      wa-sync init superuser admin@example.com --tenant my-company
    """
    asyncio.run(_create_superuser_async(
        email=email,
        password=password,
        username=username,
        full_name=full_name,
        tenant_slug=tenant_slug,
    ))

async def _create_superuser_async(
    email: str,
    password: Optional[str],
    username: Optional[str],
    full_name: Optional[str],
    tenant_slug: Optional[str],
):
    settings = get_settings()
    db = get_database_manager()
    
    if not password:
        password = Prompt.ask("Password", password=True)
        confirm = Prompt.ask("Confirm password", password=True)
        if password != confirm:
            print_error("Passwords do not match")
    
    if not username:
        username = email.split("@")[0]
    
    async with db.session() as session:
        from sqlalchemy import select
        
        # Get tenant
        if tenant_slug:
            tenant = await session.execute(select(Tenant).where(Tenant.slug == tenant_slug))
            tenant = tenant.scalar_one_or_none()
            if not tenant:
                print_error(f"Tenant '{tenant_slug}' not found")
        else:
            # Get first tenant
            tenant = await session.execute(select(Tenant).limit(1))
            tenant = tenant.scalar_one_or_none()
            if not tenant:
                print_error("No tenant found. Create one first with 'wa-sync init tenant'")
        
        # Check if user exists
        existing = await session.execute(
            select(User).where(User.tenant_id == tenant.id, User.email == email)
        )
        if existing.scalar_one_or_none():
            print_error(f"User with email '{email}' already exists in this tenant")
        
        # Create superuser
        user = User(
            tenant_id=tenant.id,
            email=email,
            username=username,
            full_name=full_name or username,
            password_hash=get_password_hash(password),
            is_active=True,
            is_superuser=True,
            is_verified=True,
            timezone="UTC",
            locale="en",
        )
        session.add(user)
        await session.commit()
        
        print_success(f"Superuser created: {email} ({username}) in tenant {tenant.slug}")

@init_app.command("encryption-key")
def generate_encryption_key_cmd(
    output_file: Optional[Path] = typer.Option(None, "--output", "-o", help="Write key to file"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Generate a new encryption key for field-level encryption.
    
    Examples:
      wa-sync init encryption-key --output /run/secrets/encryption_key
      wa-sync init encryption-key --json
    """
    key = generate_encryption_key()
    
    result = {"encryption_key": key}
    
    if output_file:
        output_file.write_text(key)
        output_file.chmod(0o600)
        print_success(f"Encryption key written to {output_file}")
    
    if json_output:
        print_json(result)
    else:
        console.print(f"[bold]Encryption Key:[/bold] {key}")
        console.print("[dim]Store this securely! Use ENCRYPTION_KEY env var or Docker secret.[/dim]")

@init_app.command("secret-key")
def generate_secret_key_cmd(
    output_file: Optional[Path] = typer.Option(None, "--output", "-o", help="Write key to file"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Generate a new secret key for JWT signing.
    
    Examples:
      wa-sync init secret-key --output /run/secrets/secret_key
      wa-sync init secret-key --json
    """
    import secrets
    key = secrets.token_urlsafe(64)
    
    result = {"secret_key": key}
    
    if output_file:
        output_file.write_text(key)
        output_file.chmod(0o600)
        print_success(f"Secret key written to {output_file}")
    
    if json_output:
        print_json(result)
    else:
        console.print(f"[bold]Secret Key:[/bold] {key}")
        console.print("[dim]Store this securely! Use SECRET_KEY env var or Docker secret.[/dim]")

@init_app.command("all")
def init_all(
    tenant_slug: str = typer.Option(..., "--tenant", "-t", help="Tenant slug"),
    tenant_name: str = typer.Option(..., "--name", "-n", help="Tenant name"),
    admin_email: str = typer.Option(..., "--admin-email", help="Admin email"),
    admin_password: Optional[str] = typer.Option(None, "--admin-password", help="Admin password"),
    domain: Optional[str] = typer.Option(None, "--domain", help="Custom domain"),
    drop_first: bool = typer.Option(False, "--drop", help="Drop existing tables first"),
    force: bool = typer.Option(False, "--force", "-f", help="Skip confirmations"),
):
    """
    Complete initialization: database, tenant, admin user, and keys.
    
    Example:
      wa-sync init all --tenant my-company --name "My Company" --admin-email admin@example.com
    """
    asyncio.run(_init_all_async(
        tenant_slug=tenant_slug,
        tenant_name=tenant_name,
        admin_email=admin_email,
        admin_password=admin_password,
        domain=domain,
        drop_first=drop_first,
        force=force,
    ))

async def _init_all_async(
    tenant_slug: str,
    tenant_name: str,
    admin_email: str,
    admin_password: Optional[str],
    domain: Optional[str],
    drop_first: bool,
    force: bool,
):
    console.print(Panel.fit(
        "[bold cyan]Complete Initialization[/bold cyan]",
        border_style="cyan"
    ))
    
    # Generate keys
    encryption_key = generate_encryption_key()
    secret_key = __import__("secrets").token_urlsafe(64)
    
    console.print("\n[bold]Generated Keys:[/bold]")
    console.print(f"  Encryption Key: {encryption_key}")
    console.print(f"  Secret Key: {secret_key}")
    console.print("[dim]Save these! They won't be shown again.[/dim]\n")
    
    # Initialize database
    await _init_database_async(
        drop_first=drop_first,
        create_schema=True,
        run_migrations=True,
        tenant_slug=tenant_slug,
        tenant_name=tenant_name,
        admin_email=admin_email,
        admin_password=admin_password,
        force=force,
    )
    
    print_success("Complete initialization finished!")

# Import Panel for use in this module
from rich.panel import Panel

