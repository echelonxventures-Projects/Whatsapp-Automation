"""
WhatsApp Automation Platform - Main CLI Entry Point

This is the primary command-line interface for the WhatsApp Automation Platform.
It provides commands for syncing, searching, exporting, and managing WhatsApp data
without requiring the full API server.
"""

import asyncio
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from whatsapp_sync.config import get_settings
from whatsapp_sync.cli.init import init_app
from whatsapp_sync.cli.sync import sync_app
from whatsapp_sync.cli.stats import stats_app
from whatsapp_sync.cli.search import search_app
from whatsapp_sync.cli.export import export_app
from whatsapp_sync.cli.ingestion import ingestion_app
from whatsapp_sync.cli.tenant import tenant_app
from whatsapp_sync.cli.user import user_app
from whatsapp_sync.cli.config import config_app

# Create main app
app = typer.Typer(
    name="wa-sync",
    help="WhatsApp Automation Platform - Personal/Professional WhatsApp Data Management",
    no_args_is_help=True,
    add_completion=True,
    rich_markup_mode="rich",
)

# Add subcommands
app.add_typer(init_app, name="init", help="🔧 Initialize database, migrations, and tenants")
app.add_typer(sync_app, name="sync", help="🔄 Sync WhatsApp data from exports")
app.add_typer(stats_app, name="stats", help="📊 View statistics and analytics")
app.add_typer(search_app, name="search", help="🔍 Search messages, chats, and contacts")
app.add_typer(export_app, name="export", help="📤 Export data to JSON/CSV")
app.add_typer(ingestion_app, name="ingestion", help="⚙️ Manage ingestion pipeline (connectors, subscriptions, jobs)")
app.add_typer(tenant_app, name="tenant", help="🏢 Manage tenants (multi-tenancy)")
app.add_typer(user_app, name="user", help="👤 Manage users and API keys")
app.add_typer(config_app, name="config", help="⚙️ Configuration management")

# Global options
console = Console()

# Version callback
def version_callback(value: bool):
    if value:
        from whatsapp_sync import __version__
        console.print(f"[bold cyan]WhatsApp Automation Platform[/bold cyan] v{__version__}")
        console.print("Simple-sync evolution for personal/professional use")
        raise typer.Exit()

# Global state
class GlobalState:
    def __init__(self):
        self.tenant_id: Optional[str] = None
        self.json_output: bool = False
        self.verbose: bool = False

state = GlobalState()

# Main callback
@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: bool = typer.Option(False, "--version", "-v", callback=version_callback, is_eager=True, help="Show version and exit"),
    tenant: Optional[str] = typer.Option(None, "--tenant", "-t", help="Tenant ID or slug to operate on"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON for scripting"),
    verbose: bool = typer.Option(False, "--verbose", help="Enable verbose output"),
    config_file: Optional[Path] = typer.Option(None, "--config", "-c", help="Path to config file"),
    env_file: Optional[Path] = typer.Option(None, "--env-file", help="Path to .env file"),
):
    """
    WhatsApp Automation Platform CLI
    
    Manage your WhatsApp data locally without the full API server.
    Perfect for personal backups, analytics, and data portability.
    
    Examples:
      wa-sync init --create-tenant my-tenant
      wa-sync sync --tenant my-tenant --export-path ./exports
      wa-sync search "hello world" --tenant my-tenant
      wa-sync stats --tenant my-tenant --detailed
      wa-sync export messages --tenant my-tenant --format json
    """
    state.tenant_id = tenant
    state.json_output = json_output
    state.verbose = verbose
    
    # Load config if provided
    if config_file:
        # Config loading would be implemented here
        pass
    
    # Show help if no command provided
    if ctx.invoked_subcommand is None:
        show_welcome()
        raise typer.Exit()

def show_welcome():
    """Display welcome message with command overview"""
    console.print(Panel.fit(
        "[bold cyan]WhatsApp Automation Platform[/bold cyan]\n"
        "[dim]Simple-sync evolution for personal/professional use[/dim]",
        border_style="cyan"
    ))
    
    console.print("\n[bold]Available Commands:[/bold]\n")
    
    commands = [
        ("init", "🔧", "Initialize database, run migrations, create tenants"),
        ("sync", "🔄", "Sync WhatsApp exports (chats, messages, media)"),
        ("stats", "📊", "View statistics: contacts, chats, messages, media"),
        ("search", "🔍", "Full-text search across messages, chats, contacts"),
        ("export", "📤", "Export data to JSON/CSV for backup or analysis"),
        ("ingest", "⚙️", "Manage ingestion pipeline: connectors, subscriptions, jobs"),
        ("tenant", "🏢", "Multi-tenant management (create, list, update, delete)"),
        ("user", "👤", "User management: create, list, API keys"),
        ("config", "⚙️", "Configuration: show, validate, generate secrets"),
    ]
    
    table = Table(show_header=True, header_style="bold cyan", box=None)
    table.add_column("Command", style="bold", width=12)
    table.add_column("Icon", width=4)
    table.add_column("Description")
    
    for cmd, icon, desc in commands:
        table.add_row(cmd, icon, desc)
    
    console.print(table)
    
    console.print("\n[bold]Global Options:[/bold]")
    console.print("  [cyan]--tenant, -t[/cyan]     Tenant ID or slug")
    console.print("  [cyan]--json, -j[/cyan]       Output as JSON")
    console.print("  [cyan]--verbose[/cyan]        Verbose output")
    console.print("  [cyan]--config, -c[/cyan]     Config file path")
    console.print("  [cyan]--version, -v[/cyan]    Show version")
    
    console.print("\n[dim]Run 'wa-sync <command> --help' for command-specific help[/dim]")

# Utility functions
def get_tenant_id(tenant_arg: Optional[str] = None) -> Optional[str]:
    """Get tenant ID from argument or state"""
    return tenant_arg or state.tenant_id

def print_json(data: dict):
    """Print data as JSON"""
    import json
    console.print(json.dumps(data, indent=2, default=str))

def print_error(message: str, exit_code: int = 1):
    """Print error message and optionally exit"""
    console.print(f"[bold red]Error:[/bold red] {message}")
    if exit_code:
        raise typer.Exit(exit_code)

def print_success(message: str):
    """Print success message"""
    console.print(f"[bold green]✓[/bold green] {message}")

def print_warning(message: str):
    """Print warning message"""
    console.print(f"[bold yellow]⚠[/bold yellow] {message}")

def print_info(message: str):
    """Print info message"""
    console.print(f"[bold blue]ℹ[/bold blue] {message}")

# Export for use in subcommands
__all__ = [
    "app",
    "console",
    "state",
    "get_tenant_id",
    "print_json",
    "print_error",
    "print_success",
    "print_warning",
    "print_info",
]

if __name__ == "__main__":
    app()
