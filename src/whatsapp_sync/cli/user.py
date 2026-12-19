"""
CLI Commands for User Management
"""

import asyncio
import uuid
import secrets
from datetime import datetime, timedelta, timezone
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
from whatsapp_sync.domain.models import Tenant, User, APIKey
from whatsapp_sync.storage.database import get_database_manager
from whatsapp_sync.security.auth import get_password_hash, verify_password

# Create user subcommand app
user_app = typer.Typer(
    name="user",
    help="👤 Manage users and API keys",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

@user_app.command("list")
def list_users(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    active_only: bool = typer.Option(True, "--active/--all", help="Show only active users"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    List all users in a tenant.
    
    Examples:
      wa-sync user list --tenant my-company
      wa-sync user list --tenant my-company --all
    """
    asyncio.run(_list_users_async(
        tenant=tenant,
        active_only=active_only,
        json_output=json_output,
    ))

async def _list_users_async(tenant: Optional[str], active_only: bool, json_output: bool):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        stmt = select(User).where(User.tenant_id == tenant_obj.id)
        if active_only:
            stmt = stmt.where(User.is_deleted == False, User.is_active == True)
        
        stmt = stmt.order_by(User.created_at.desc())
        result = await session.execute(stmt)
        users = list(result.scalars().all())
        
        if not users:
            console.print("No users found.")
            return
        
        if json_output:
            print_json({
                "users": [_user_to_dict(u) for u in users]
            })
        else:
            _print_users_table(users)

@user_app.command("create")
def create_user(
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    email: str = typer.Option(..., "--email", "-e", help="User email"),
    username: str = typer.Option(..., "--username", "-u", help="Username"),
    password: Optional[str] = typer.Option(None, "--password", "-p", help="Password (prompt if not provided)"),
    full_name: Optional[str] = typer.Option(None, "--name", help="Full name"),
    superuser: bool = typer.Option(False, "--superuser", help="Make user a superuser"),
    verified: bool = typer.Option(False, "--verified", help="Mark user as verified"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Create a new user.
    
    Examples:
      wa-sync user create --tenant my-company --email user@example.com --username user --password secret
      wa-sync user create --tenant my-company --email admin@example.com --username admin --superuser
    """
    asyncio.run(_create_user_async(
        tenant=tenant,
        email=email,
        username=username,
        password=password,
        full_name=full_name,
        superuser=superuser,
        verified=verified,
        json_output=json_output,
    ))

async def _create_user_async(
    tenant: Optional[str],
    email: str,
    username: str,
    password: Optional[str],
    full_name: Optional[str],
    superuser: bool,
    verified: bool,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    if not password:
        password = Prompt.ask("Password", password=True)
        confirm = Prompt.ask("Confirm password", password=True)
        if password != confirm:
            print_error("Passwords do not match")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        # Check email uniqueness
        existing = await session.execute(
            select(User).where(User.tenant_id == tenant_obj.id, User.email == email)
        )
        if existing.scalar_one_or_none():
            print_error(f"User with email '{email}' already exists")
        
        # Check username uniqueness
        existing = await session.execute(
            select(User).where(User.tenant_id == tenant_obj.id, User.username == username)
        )
        if existing.scalar_one_or_none():
            print_error(f"User with username '{username}' already exists")
        
        user = User(
            tenant_id=tenant_obj.id,
            email=email,
            username=username,
            full_name=full_name or username,
            password_hash=get_password_hash(password),
            is_active=True,
            is_superuser=superuser,
            is_verified=verified,
            timezone="UTC",
            locale="en",
        )
        session.add(user)
        await session.commit()
        
        output = _user_to_dict(user)
        
        if json_output:
            print_json(output)
        else:
            print_success(f"User '{username}' ({email}) created!")
            console.print(f"  User ID: {user.id}")
            console.print(f"  Superuser: {'Yes' if user.is_superuser else 'No'}")
            console.print(f"  Verified: {'Yes' if user.is_verified else 'No'}")

@user_app.command("get")
def get_user(
    user: str = typer.Argument(..., help="User ID, username, or email"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Get user details.
    
    Examples:
      wa-sync user get john --tenant my-company
      wa-sync user get john@example.com --tenant my-company
      wa-sync user get <user-id> --tenant my-company
    """
    asyncio.run(_get_user_async(user=user, tenant=tenant, json_output=json_output))

async def _get_user_async(user: str, tenant: Optional[str], json_output: bool):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select, or_
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        user_obj = await _resolve_user(session, tenant_obj.id, user)
        if not user_obj:
            print_error(f"User not found: {user}")
        
        # Get API keys
        api_keys = await session.execute(
            select(APIKey).where(APIKey.user_id == user_obj.id, APIKey.is_deleted == False)
        )
        keys = list(api_keys.scalars().all())
        
        output = _user_to_dict(user_obj)
        output["api_keys"] = [_api_key_to_dict(k) for k in keys]
        
        if json_output:
            print_json(output)
        else:
            _print_user_details(user_obj, keys)

@user_app.command("update")
def update_user(
    user: str = typer.Argument(..., help="User ID, username, or email"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    email: Optional[str] = typer.Option(None, "--email", "-e", help="New email"),
    full_name: Optional[str] = typer.Option(None, "--name", help="New full name"),
    active: Optional[bool] = typer.Option(None, "--active/--inactive", help="Set active status"),
    verified: Optional[bool] = typer.Option(None, "--verified/--unverified", help="Set verified status"),
    superuser: Optional[bool] = typer.Option(None, "--superuser/--no-superuser", help="Set superuser status"),
    password: Optional[str] = typer.Option(None, "--password", "-p", help="New password"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Update user details.
    
    Examples:
      wa-sync user update john --tenant my-company --email new@example.com
      wa-sync user update john --tenant my-company --inactive
      wa-sync user update john --tenant my-company --password newsecret
    """
    asyncio.run(_update_user_async(
        user=user,
        tenant=tenant,
        email=email,
        full_name=full_name,
        active=active,
        verified=verified,
        superuser=superuser,
        password=password,
        json_output=json_output,
    ))

async def _update_user_async(
    user: str,
    tenant: Optional[str],
    email: Optional[str],
    full_name: Optional[str],
    active: Optional[bool],
    verified: Optional[bool],
    superuser: Optional[bool],
    password: Optional[str],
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
        
        user_obj = await _resolve_user(session, tenant_obj.id, user)
        if not user_obj:
            print_error(f"User not found: {user}")
        
        if email:
            # Check uniqueness
            existing = await session.execute(
                select(User).where(User.tenant_id == tenant_obj.id, User.email == email, User.id != user_obj.id)
            )
            if existing.scalar_one_or_none():
                print_error(f"Email '{email}' already in use")
            user_obj.email = email
        
        if full_name is not None:
            user_obj.full_name = full_name
        
        if active is not None:
            user_obj.is_active = active
        
        if verified is not None:
            user_obj.is_verified = verified
        
        if superuser is not None:
            user_obj.is_superuser = superuser
        
        if password:
            user_obj.password_hash = get_password_hash(password)
        
        await session.commit()
        
        output = _user_to_dict(user_obj)
        
        if json_output:
            print_json(output)
        else:
            print_success(f"User '{user_obj.username}' updated!")

@user_app.command("delete")
def delete_user(
    user: str = typer.Argument(..., help="User ID, username, or email"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    force: bool = typer.Option(False, "--force", "-f", help="Skip confirmation"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Delete a user (soft delete).
    
    Examples:
      wa-sync user delete john --tenant my-company --force
    """
    asyncio.run(_delete_user_async(
        user=user,
        tenant=tenant,
        force=force,
        json_output=json_output,
    ))

async def _delete_user_async(user: str, tenant: Optional[str], force: bool, json_output: bool):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        user_obj = await _resolve_user(session, tenant_obj.id, user)
        if not user_obj:
            print_error(f"User not found: {user}")
        
        if user_obj.is_superuser and not force:
            if not Confirm.ask(f"[bold red]Delete superuser '{user_obj.username}'?[/bold red]"):
                return
        
        if not force:
            if not Confirm.ask(f"Delete user '{user_obj.username}'?"):
                return
        
        user_obj.is_deleted = True
        user_obj.is_active = False
        await session.commit()
        
        if json_output:
            print_json({"deleted": True, "user_id": str(user_obj.id)})
        else:
            print_success(f"User '{user_obj.username}' deleted")

@user_app.command("apikey-create")
def create_api_key(
    user: str = typer.Argument(..., help="User ID, username, or email"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    name: str = typer.Option(..., "--name", "-n", help="API key name"),
    scopes: List[str] = typer.Option(["read"], "--scope", "-s", help="API key scopes (read, write, admin)"),
    expires_days: Optional[int] = typer.Option(None, "--expires", help="Expiration in days"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON (includes secret key)"),
):
    """
    Create an API key for a user.
    
    Examples:
      wa-sync user apikey-create john --tenant my-company --name "Mobile App" --scope read --scope write
      wa-sync user apikey-create admin --tenant my-company --name "Admin Key" --scope admin --expires 365
    """
    asyncio.run(_create_api_key_async(
        user=user,
        tenant=tenant,
        name=name,
        scopes=scopes,
        expires_days=expires_days,
        json_output=json_output,
    ))

async def _create_api_key_async(
    user: str,
    tenant: Optional[str],
    name: str,
    scopes: List[str],
    expires_days: Optional[int],
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    valid_scopes = {"read", "write", "admin"}
    for scope in scopes:
        if scope not in valid_scopes:
            print_error(f"Invalid scope: {scope}. Valid scopes: {', '.join(valid_scopes)}")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        user_obj = await _resolve_user(session, tenant_obj.id, user)
        if not user_obj:
            print_error(f"User not found: {user}")
        
        # Generate API key
        key = f"wa_{secrets.token_urlsafe(32)}"
        key_prefix = key[:8]
        key_hash = get_password_hash(key)
        
        expires_at = None
        if expires_days:
            expires_at = datetime.now(timezone.utc) + timedelta(days=expires_days)
        
        api_key = APIKey(
            tenant_id=tenant_obj.id,
            user_id=user_obj.id,
            name=name,
            key_prefix=key_prefix,
            key_hash=key_hash,
            scopes=scopes,
            expires_at=expires_at,
        )
        session.add(api_key)
        await session.commit()
        
        output = _api_key_to_dict(api_key)
        if json_output:
            output["key"] = key  # Only include secret in JSON output
            print_json(output)
        else:
            print_success(f"API key '{name}' created!")
            console.print(f"  Key ID: {api_key.id}")
            console.print(f"  Prefix: {key_prefix}")
            console.print(f"  Scopes: {', '.join(scopes)}")
            if expires_at:
                console.print(f"  Expires: {expires_at.strftime('%Y-%m-%d')}")
            console.print(f"\n  [bold yellow]Secret Key: {key}[/bold yellow]")
            console.print("  [dim]Save this key - it won't be shown again![/dim]")

@user_app.command("apikey-list")
def list_api_keys(
    user: str = typer.Argument(..., help="User ID, username, or email"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    List API keys for a user.
    
    Examples:
      wa-sync user apikey-list john --tenant my-company
    """
    asyncio.run(_list_api_keys_async(user=user, tenant=tenant, json_output=json_output))

async def _list_api_keys_async(user: str, tenant: Optional[str], json_output: bool):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        user_obj = await _resolve_user(session, tenant_obj.id, user)
        if not user_obj:
            print_error(f"User not found: {user}")
        
        api_keys = await session.execute(
            select(APIKey).where(APIKey.user_id == user_obj.id, APIKey.is_deleted == False)
        )
        keys = list(api_keys.scalars().all())
        
        if not keys:
            console.print("No API keys found.")
            return
        
        if json_output:
            print_json({"api_keys": [_api_key_to_dict(k) for k in keys]})
        else:
            _print_api_keys_table(keys)

@user_app.command("apikey-delete")
def delete_api_key(
    key_id: str = typer.Argument(..., help="API Key ID"),
    user: str = typer.Argument(..., help="User ID, username, or email"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    force: bool = typer.Option(False, "--force", "-f", help="Skip confirmation"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Delete an API key.
    
    Examples:
      wa-sync user apikey-delete <key-id> john --tenant my-company
    """
    asyncio.run(_delete_api_key_async(
        key_id=key_id,
        user=user,
        tenant=tenant,
        force=force,
        json_output=json_output,
    ))

async def _delete_api_key_async(
    key_id: str,
    user: str,
    tenant: Optional[str],
    force: bool,
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    try:
        key_uuid = uuid.UUID(key_id)
    except ValueError:
        print_error(f"Invalid key ID: {key_id}")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        user_obj = await _resolve_user(session, tenant_obj.id, user)
        if not user_obj:
            print_error(f"User not found: {user}")
        
        stmt = select(APIKey).where(
            APIKey.id == key_uuid,
            APIKey.user_id == user_obj.id,
        )
        result = await session.execute(stmt)
        api_key = result.scalar_one_or_none()
        
        if not api_key:
            print_error(f"API key not found: {key_id}")
        
        if not force:
            if not Confirm.ask(f"Delete API key '{api_key.name}' ({api_key.key_prefix})?"):
                return
        
        api_key.is_deleted = True
        await session.commit()
        
        if json_output:
            print_json({"deleted": True, "key_id": key_id})
        else:
            print_success(f"API key '{api_key.name}' deleted")

@user_app.command("password")
def change_password(
    user: str = typer.Argument(..., help="User ID, username, or email"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug"),
    new_password: Optional[str] = typer.Option(None, "--password", "-p", help="New password (prompt if not provided)"),
    current_password: Optional[str] = typer.Option(None, "--current", help="Current password (for verification)"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Change user password.
    
    Examples:
      wa-sync user password john --tenant my-company --current oldpass --password newpass
      wa-sync user password john --tenant my-company  # Interactive
    """
    asyncio.run(_change_password_async(
        user=user,
        tenant=tenant,
        new_password=new_password,
        current_password=current_password,
        json_output=json_output,
    ))

async def _change_password_async(
    user: str,
    tenant: Optional[str],
    new_password: Optional[str],
    current_password: Optional[str],
    json_output: bool,
):
    tenant_id = get_tenant_id(tenant)
    
    if not tenant_id:
        print_error("Tenant required. Use --tenant or set globally.")
    
    if not new_password:
        new_password = Prompt.ask("New password", password=True)
        confirm = Prompt.ask("Confirm new password", password=True)
        if new_password != confirm:
            print_error("Passwords do not match")
    
    db = get_database_manager()
    
    async with db.session() as session:
        from sqlalchemy import select
        
        tenant_obj = await _resolve_tenant(session, tenant_id)
        if not tenant_obj:
            print_error(f"Tenant not found: {tenant_id}")
        
        user_obj = await _resolve_user(session, tenant_obj.id, user)
        if not user_obj:
            print_error(f"User not found: {user}")
        
        # Verify current password if provided
        if current_password:
            if not verify_password(current_password, user_obj.password_hash):
                print_error("Current password is incorrect")
        
        user_obj.password_hash = get_password_hash(new_password)
        await session.commit()
        
        if json_output:
            print_json({"password_changed": True, "user_id": str(user_obj.id)})
        else:
            print_success(f"Password changed for '{user_obj.username}'")

def _user_to_dict(u: User) -> dict:
    return {
        "id": str(u.id),
        "email": u.email,
        "username": u.username,
        "full_name": u.full_name,
        "is_active": u.is_active,
        "is_superuser": u.is_superuser,
        "is_verified": u.is_verified,
        "is_deleted": u.is_deleted,
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        "timezone": u.timezone,
        "locale": u.locale,
        "created_at": u.created_at.isoformat(),
        "updated_at": u.updated_at.isoformat(),
    }

def _api_key_to_dict(k: APIKey) -> dict:
    return {
        "id": str(k.id),
        "name": k.name,
        "key_prefix": k.key_prefix,
        "scopes": k.scopes,
        "expires_at": k.expires_at.isoformat() if k.expires_at else None,
        "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
        "is_deleted": k.is_deleted,
        "created_at": k.created_at.isoformat(),
    }

def _print_users_table(users):
    table = Table(title="Users")
    table.add_column("Username", style="bold")
    table.add_column("Email")
    table.add_column("Name")
    table.add_column("Superuser", justify="center")
    table.add_column("Verified", justify="center")
    table.add_column("Active", justify="center")
    table.add_column("Last Login")
    
    for u in users:
        last_login = u.last_login_at.strftime("%Y-%m-%d %H:%M") if u.last_login_at else "Never"
        table.add_row(
            u.username,
            u.email,
            u.full_name or "-",
            "✓" if u.is_superuser else "✗",
            "✓" if u.is_verified else "✗",
            "✓" if u.is_active else "✗",
            last_login,
        )
    console.print(table)

def _print_user_details(user_obj: User, api_keys: List[APIKey]):
    console.print(Panel.fit(
        f"[bold]{user_obj.username}[/bold] ({user_obj.email})\n"
        f"ID: {user_obj.id}\n"
        f"Full Name: {user_obj.full_name or 'N/A'}\n"
        f"Superuser: {'Yes' if user_obj.is_superuser else 'No'}\n"
        f"Verified: {'Yes' if user_obj.is_verified else 'No'}\n"
        f"Active: {'Yes' if user_obj.is_active else 'No'}\n"
        f"Last Login: {user_obj.last_login_at.strftime('%Y-%m-%d %H:%M') if user_obj.last_login_at else 'Never'}\n"
        f"Timezone: {user_obj.timezone}\n"
        f"Locale: {user_obj.locale}\n"
        f"Created: {user_obj.created_at.strftime('%Y-%m-%d %H:%M')}",
        border_style="cyan"
    ))
    
    if api_keys:
        console.print("\n[bold]API Keys:[/bold]")
        _print_api_keys_table(api_keys)

def _print_api_keys_table(keys: List[APIKey]):
    table = Table(show_header=True)
    table.add_column("Name", style="bold")
    table.add_column("Prefix")
    table.add_column("Scopes")
    table.add_column("Expires")
    table.add_column("Last Used")
    table.add_column("Created")
    
    for k in keys:
        expires = k.expires_at.strftime("%Y-%m-%d") if k.expires_at else "Never"
        last_used = k.last_used_at.strftime("%Y-%m-%d %H:%M") if k.last_used_at else "Never"
        table.add_row(
            k.name,
            k.key_prefix,
            ", ".join(k.scopes),
            expires,
            last_used,
            k.created_at.strftime("%Y-%m-%d"),
        )
    console.print(table)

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

async def _resolve_user(session, tenant_id: uuid.UUID, user: str):
    """Resolve user by ID, username, or email"""
    from sqlalchemy import select, or_
    
    try:
        user_uuid = uuid.UUID(user)
        stmt = select(User).where(User.tenant_id == tenant_id, User.id == user_uuid)
    except ValueError:
        stmt = select(User).where(
            User.tenant_id == tenant_id,
            or_(User.username == user, User.email == user)
        )
    
    result = await session.execute(stmt)
    return result.scalar_one_or_none()

