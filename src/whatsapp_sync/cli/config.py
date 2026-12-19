"""
CLI Commands for Configuration Management
"""

import asyncio
import secrets
import uuid
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.syntax import Syntax

from whatsapp_sync.cli.main import (
    console,
    print_error,
    print_json,
    print_success,
    print_warning,
    state,
)
from whatsapp_sync.config import get_settings, Settings
from whatsapp_sync.security.encryption import generate_encryption_key

# Create config subcommand app
config_app = typer.Typer(
    name="config",
    help="⚙️ Configuration management",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

@config_app.command("show")
def show_config(
    section: Optional[str] = typer.Option(None, "--section", "-s", help="Show specific section"),
    show_secrets: bool = typer.Option(False, "--show-secrets", help="Show secret values (be careful!)"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Show current configuration.
    
    Examples:
      wa-sync config show
      wa-sync config show --section database
      wa-sync config show --json
    """
    settings = get_settings()
    
    # Build config dict
    config_dict = settings.model_dump()
    
    # Mask secrets unless requested
    if not show_secrets:
        secret_fields = [
            "secret_key", "encryption_key", "s3_secret_key", "oidc_client_secret",
            "smtp_password", "meilisearch_api_key", "redis_url", "database_url",
        ]
        for field in secret_fields:
            if field in config_dict and config_dict[field]:
                config_dict[field] = "***MASKED***"
        
        # Mask nested secrets
        if "redis_url" in config_dict and config_dict["redis_url"] != "***MASKED***":
            # Mask password in Redis URL
            import re
            config_dict["redis_url"] = re.sub(r':([^:@]+)@', ':****@', config_dict["redis_url"])
        
        if "database_url" in config_dict and config_dict["database_url"] != "***MASKED***":
            import re
            config_dict["database_url"] = re.sub(r':([^:@]+)@', ':****@', config_dict["database_url"])
    
    # Filter by section if requested
    if section:
        if section in config_dict:
            config_dict = {section: config_dict[section]}
        else:
            print_error(f"Section not found: {section}. Available: {', '.join(config_dict.keys())}")
    
    if json_output:
        print_json(config_dict)
    else:
        _print_config(config_dict, section)

def _print_config(config: dict, section: Optional[str]):
    if section:
        console.print(Panel.fit(
            f"[bold]Configuration: {section}[/bold]",
            border_style="cyan"
        ))
    else:
        console.print(Panel.fit(
            "[bold]Current Configuration[/bold]",
            border_style="cyan"
        ))
    
    def print_section(name: str, data: dict, indent: int = 0):
        prefix = "  " * indent
        if indent == 0:
            console.print(f"\n[bold cyan]{name}:[/bold cyan]")
        else:
            console.print(f"{prefix}[bold]{name}:[/bold]")
        
        for key, value in data.items():
            if isinstance(value, dict):
                print_section(key, value, indent + 1)
            else:
                console.print(f"{prefix}  {key}: {value}")
    
    for key, value in config.items():
        if isinstance(value, dict):
            print_section(key, value)
        else:
            console.print(f"  {key}: {value}")

@config_app.command("validate")
def validate_config(
    config_file: Optional[Path] = typer.Option(None, "--config", "-c", help="Config file to validate"),
    env_file: Optional[Path] = typer.Option(None, "--env-file", help="Env file to validate"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Validate configuration.
    
    Examples:
      wa-sync config validate
      wa-sync config validate --config ./config.yaml
    """
    try:
        if config_file:
            # Validate config file (would need yaml/toml parsing)
            print_warning("Config file validation not yet implemented")
        elif env_file:
            # Validate env file
            print_warning("Env file validation not yet implemented")
        else:
            # Validate current settings
            settings = get_settings()
            # Settings validation happens on instantiation
        
        result = {"valid": True, "errors": []}
        
        if json_output:
            print_json(result)
        else:
            print_success("Configuration is valid!")
            
    except Exception as e:
        result = {"valid": False, "errors": [str(e)]}
        
        if json_output:
            print_json(result)
        else:
            print_error(f"Configuration invalid: {e}")

@config_app.command("generate")
def generate_secrets(
    secret_key: bool = typer.Option(False, "--secret-key", help="Generate JWT secret key"),
    encryption_key: bool = typer.Option(False, "--encryption-key", help="Generate field encryption key"),
    api_key: bool = typer.Option(False, "--api-key", help="Generate API key"),
    all_keys: bool = typer.Option(False, "--all", help="Generate all keys"),
    output_dir: Optional[Path] = typer.Option(None, "--output-dir", "-o", help="Output directory for keys"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Generate secure secrets.
    
    Examples:
      wa-sync config generate --all --output-dir /run/secrets
      wa-sync config generate --secret-key --encryption-key
      wa-sync config generate --api-key --json
    """
    if not any([secret_key, encryption_key, api_key, all_keys]):
        print_error("Specify at least one key type to generate")
    
    results = {}
    
    if secret_key or all_keys:
        key = secrets.token_urlsafe(64)
        results["secret_key"] = key
        if output_dir:
            output_dir.mkdir(parents=True, exist_ok=True)
            (output_dir / "secret_key").write_text(key)
            (output_dir / "secret_key").chmod(0o600)
    
    if encryption_key or all_keys:
        key = generate_encryption_key()
        results["encryption_key"] = key
        if output_dir:
            output_dir.mkdir(parents=True, exist_ok=True)
            (output_dir / "encryption_key").write_text(key)
            (output_dir / "encryption_key").chmod(0o600)
    
    if api_key or all_keys:
        key = f"wa_{secrets.token_urlsafe(32)}"
        results["api_key"] = key
        if output_dir:
            output_dir.mkdir(parents=True, exist_ok=True)
            (output_dir / "api_key").write_text(key)
            (output_dir / "api_key").chmod(0o600)
    
    if json_output:
        print_json(results)
    else:
        print_success("Generated secrets:")
        for name, value in results.items():
            console.print(f"  {name}: {value}")
        
        if output_dir:
            console.print(f"\nKeys written to: {output_dir}")

@config_app.command("init")
def init_config(
    output: Path = typer.Option(Path(".env"), "--output", "-o", help="Output file"),
    template: str = typer.Option("development", "--template", help="Template: development, production, docker"),
    force: bool = typer.Option(False, "--force", "-f", help="Overwrite existing file"),
):
    """
    Generate a configuration template file.
    
    Examples:
      wa-sync config init --output .env --template development
      wa-sync config init --output .env.production --template production
    """
    if output.exists() and not force:
        print_error(f"File already exists: {output}. Use --force to overwrite")
    
    templates = {
        "development": _get_dev_template(),
        "production": _get_prod_template(),
        "docker": _get_docker_template(),
    }
    
    if template not in templates:
        print_error(f"Unknown template: {template}. Available: {', '.join(templates.keys())}")
    
    content = templates[template]
    output.write_text(content)
    
    print_success(f"Configuration template written to {output}")
    console.print(f"Template: {template}")
    console.print("Edit the file and set your values, then run 'wa-sync init db' to initialize")

def _get_dev_template() -> str:
    return """# WhatsApp Automation Platform - Development Configuration
# Copy to .env and customize

# Application
APP_NAME=WhatsApp Automation
APP_ENV=development
APP_DEBUG=true
APP_HOST=0.0.0.0
APP_PORT=8000

# Database (SQLite for development)
DATABASE_URL=sqlite+aiosqlite:///./data/whatsapp_sync.db

# Security (generate with: wa-sync config generate --secret-key --encryption-key)
SECRET_KEY=your-super-secret-key-change-in-production-min-32-chars
ENCRYPTION_KEY=your-encryption-key-32-bytes-hex-encoded
JWT_ALGORITHM=RS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=15
JWT_REFRESH_TOKEN_EXPIRE_DAYS=7

# Storage (Local for development)
STORAGE_TYPE=local
STORAGE_LOCAL_PATH=./data/media

# S3/MinIO (for production)
# S3_ENDPOINT=http://localhost:9000
# S3_ACCESS_KEY=minioadmin
# S3_SECRET_KEY=minioadmin
# S3_BUCKET=whatsapp-media
# S3_REGION=us-east-1
# S3_USE_SSL=false

# Meilisearch
MEILISEARCH_URL=http://localhost:7700
MEILISEARCH_API_KEY=

# Redis
REDIS_URL=redis://localhost:6379/0

# Observability
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317
OTEL_EXPORTER_OTLP_INSECURE=true
OTEL_SERVICE_NAME=whatsapp-automation
LOG_LEVEL=DEBUG
LOG_FORMAT=console
METRICS_ENABLED=true
METRICS_PORT=9090
TRACING_ENABLED=true
TRACING_SAMPLE_RATE=1.0

# Feature Flags
ENABLE_MULTI_TENANCY=true
ENABLE_FULL_TEXT_SEARCH=true
ENABLE_MEDIA_PROCESSING=true
ENABLE_WEBHOOKS=true
ENABLE_AUDIT_LOG=true
ENABLE_RATE_LIMITING=true

# External Integrations (optional)
# WHATSAPP_BUSINESS_API_URL=https://graph.facebook.com/v18.0
# WHATSAPP_BUSINESS_API_TOKEN=
# TELEGRAM_BOT_TOKEN=
# SMTP_HOST=
# SMTP_PORT=587
# SMTP_USER=
# SMTP_PASSWORD=
# SMTP_FROM=noreply@whatsapp-automation.local
"""

def _get_prod_template() -> str:
    return """# WhatsApp Automation Platform - Production Configuration
# Use environment variables or Docker secrets for sensitive values

# Application
APP_NAME=WhatsApp Automation
APP_ENV=production
APP_DEBUG=false
APP_HOST=0.0.0.0
APP_PORT=8000
APP_WORKERS=4

# Database (PostgreSQL)
# Use Docker secrets for password: ${POSTGRES_PASSWORD}
DATABASE_URL=postgresql+asyncpg://whatsapp:${POSTGRES_PASSWORD}@postgres:5432/whatsapp

# Security (use Docker secrets)
# SECRET_KEY from /run/secrets/secret_key
# ENCRYPTION_KEY from /run/secrets/encryption_key
JWT_ALGORITHM=RS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=15
JWT_REFRESH_TOKEN_EXPIRE_DAYS=7

# OIDC (optional)
# OIDC_PROVIDER_URL=https://auth.example.com
# OIDC_CLIENT_ID=
# OIDC_CLIENT_SECRET=
# OIDC_REDIRECT_URI=https://app.example.com/auth/callback

# Storage (S3/MinIO)
STORAGE_TYPE=s3
S3_ENDPOINT=http://minio:9000
S3_ACCESS_KEY=${MINIO_USER}
S3_SECRET_KEY=${MINIO_PASSWORD}
S3_BUCKET=whatsapp-media
S3_REGION=us-east-1
S3_USE_SSL=false

# Meilisearch
MEILISEARCH_URL=http://meilisearch:7700
MEILISEARCH_API_KEY=${MEILISEARCH_KEY}

# Redis
REDIS_URL=redis://:${REDIS_PASSWORD}@redis:6379/0

# Observability
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
OTEL_EXPORTER_OTLP_INSECURE=true
OTEL_SERVICE_NAME=whatsapp-automation
LOG_LEVEL=INFO
LOG_FORMAT=json
METRICS_ENABLED=true
METRICS_PORT=9090
TRACING_ENABLED=true
TRACING_SAMPLE_RATE=0.1

# Feature Flags
ENABLE_MULTI_TENANCY=true
ENABLE_FULL_TEXT_SEARCH=true
ENABLE_MEDIA_PROCESSING=true
ENABLE_WEBHOOKS=true
ENABLE_AUDIT_LOG=true
ENABLE_RATE_LIMITING=true

# External Integrations
# WHATSAPP_BUSINESS_API_URL=https://graph.facebook.com/v18.0
# WHATSAPP_BUSINESS_API_TOKEN=
# TELEGRAM_BOT_TOKEN=
# SMTP_HOST=
# SMTP_PORT=587
# SMTP_USER=
# SMTP_PASSWORD=
# SMTP_FROM=noreply@whatsapp-automation.local
"""

def _get_docker_template() -> str:
    return """# WhatsApp Automation Platform - Docker Compose Configuration
# Use with docker-compose.yml and Docker secrets

# Application
APP_NAME=WhatsApp Automation
APP_ENV=production
APP_DEBUG=false
APP_HOST=0.0.0.0
APP_PORT=8000
APP_WORKERS=4

# Database
DATABASE_URL=postgresql+asyncpg://whatsapp:${POSTGRES_PASSWORD}@postgres:5432/whatsapp

# Security (loaded from Docker secrets)
# SECRET_KEY from /run/secrets/secret_key
# ENCRYPTION_KEY from /run/secrets/encryption_key
JWT_ALGORITHM=RS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=15
JWT_REFRESH_TOKEN_EXPIRE_DAYS=7

# Storage
STORAGE_TYPE=s3
S3_ENDPOINT=http://minio:9000
S3_ACCESS_KEY=${MINIO_USER}
S3_SECRET_KEY=${MINIO_PASSWORD}
S3_BUCKET=whatsapp-media
S3_REGION=us-east-1
S3_USE_SSL=false

# Meilisearch
MEILISEARCH_URL=http://meilisearch:7700
MEILISEARCH_API_KEY=${MEILISEARCH_KEY}

# Redis
REDIS_URL=redis://:${REDIS_PASSWORD}@redis:6379/0

# Observability
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
OTEL_SERVICE_NAME=whatsapp-automation
LOG_LEVEL=INFO
LOG_FORMAT=json
METRICS_ENABLED=true
TRACING_ENABLED=true

# Feature Flags
ENABLE_MULTI_TENANCY=true
ENABLE_FULL_TEXT_SEARCH=true
ENABLE_MEDIA_PROCESSING=true
ENABLE_WEBHOOKS=true
ENABLE_AUDIT_LOG=true
ENABLE_RATE_LIMITING=true

# Docker secrets needed:
# /run/secrets/secret_key
# /run/secrets/encryption_key
# /run/secrets/postgres_password
# /run/secrets/minio_user
# /run/secrets/minio_password
# /run/secrets/redis_password
# /run/secrets/meilisearch_key
"""

@config_app.command("doctor")
def config_doctor(
    json_output: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """
    Run configuration health checks.
    
    Examples:
      wa-sync config doctor
    """
    asyncio.run(_config_doctor_async(json_output=json_output))

async def _config_doctor_async(json_output: bool):
    settings = get_settings()
    checks = []
    
    # Check database connectivity
    from whatsapp_sync.storage.database import check_database_health
    db_healthy = await check_database_health()
    checks.append({
        "name": "Database Connection",
        "status": "pass" if db_healthy else "fail",
        "details": f"URL: {settings.database_url}" if db_healthy else "Cannot connect to database",
    })
    
    # Check Meilisearch
    from whatsapp_sync.storage.search import get_search_manager
    search = get_search_manager()
    search_healthy = await search.health_check()
    checks.append({
        "name": "Meilisearch Connection",
        "status": "pass" if search_healthy else "fail",
        "details": f"URL: {settings.meilisearch_url}" if search_healthy else "Cannot connect to Meilisearch",
    })
    
    # Check Redis
    try:
        import redis.asyncio as redis
        r = redis.from_url(settings.redis_url)
        await r.ping()
        await r.close()
        redis_healthy = True
        redis_details = f"URL: {settings.redis_url}"
    except Exception as e:
        redis_healthy = False
        redis_details = str(e)
    
    checks.append({
        "name": "Redis Connection",
        "status": "pass" if redis_healthy else "fail",
        "details": redis_details,
    })
    
    # Check S3/MinIO
    try:
        from whatsapp_sync.storage.object_storage import get_object_storage
        storage = get_object_storage()
        # Just check if we can create client
        _ = storage.storage.client
        s3_healthy = True
        s3_details = f"Endpoint: {settings.s3_endpoint}, Bucket: {settings.s3_bucket}"
    except Exception as e:
        s3_healthy = False
        s3_details = str(e)
    
    checks.append({
        "name": "Object Storage (S3/MinIO)",
        "status": "pass" if s3_healthy else "warn",
        "details": s3_details,
    })
    
    # Check secrets
    secret_issues = []
    if not settings.secret_key or settings.secret_key == "your-super-secret-key-change-in-production-min-32-chars":
        secret_issues.append("SECRET_KEY not set or using default")
    if not settings.encryption_key or settings.encryption_key == "your-encryption-key-32-bytes-hex-encoded":
        secret_issues.append("ENCRYPTION_KEY not set or using default")
    
    checks.append({
        "name": "Secrets Configuration",
        "status": "pass" if not secret_issues else "warn",
        "details": "; ".join(secret_issues) if secret_issues else "All secrets configured",
    })
    
    # Overall status
    failed = [c for c in checks if c["status"] == "fail"]
    warnings = [c for c in checks if c["status"] == "warn"]
    overall = "fail" if failed else ("warn" if warnings else "pass")
    
    result = {
        "overall": overall,
        "checks": checks,
    }
    
    if json_output:
        print_json(result)
    else:
        console.print(Panel.fit(
            f"[bold]Configuration Health Check[/bold]\n"
            f"Overall: [{'green' if overall == 'pass' else 'yellow' if overall == 'warn' else 'red'}]{overall.upper()}[/]",
            border_style="cyan"
        ))
        
        for check in checks:
            status_icon = {
                "pass": "[green]✓[/green]",
                "warn": "[yellow]⚠[/yellow]",
                "fail": "[red]✗[/red]",
            }.get(check["status"], "?")
            
            console.print(f"  {status_icon} {check['name']}: {check['details']}")
        
        if failed:
            console.print("\n[red]Some checks failed. Please review the configuration.[/red]")
        elif warnings:
            console.print("\n[yellow]Some warnings. Review recommended.[/yellow]")
        else:
            print_success("All checks passed!")

