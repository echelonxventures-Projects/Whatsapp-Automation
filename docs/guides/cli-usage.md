# CLI Usage Guide

## Overview

The `whatsapp-sync` CLI is the primary interface for personal/professional use. It provides full access to the platform without requiring the API server.

## Installation

```bash
# From source
git clone https://github.com/echelonxventures-Projects/Whatsapp-Automation.git
cd WhatsApp-Automation
pip install -e ".[dev]"

# Or with pipx (recommended)
pipx install git+https://github.com/echelonxventures-Projects/Whatsapp-Automation.git
```

## Configuration

```bash
# Initialize configuration
whatsapp-sync config init --env production

# Validate configuration
whatsapp-sync config validate

# Show current config (secrets masked)
whatsapp-sync config show

# Generate secure secrets
whatsapp-sync config generate --secret-key --encryption-key --api-key
```

## Global Options

```bash
whatsapp-sync [OPTIONS] COMMAND [ARGS]...

Options:
  --tenant TEXT      Tenant ID, slug, or name (required for multi-tenant)
  --json             Output as JSON for scripting
  --verbose          Enable debug logging
  --config FILE      Path to config file
  --version          Show version and exit
  --help             Show this message and exit
```

## Quick Start

```bash
# 1. Initialize database and create tenant
whatsapp-sync init all --tenant my-company --name "My Company" --admin-email admin@example.com

# 2. Place WhatsApp exports in ./exports/
#    (Files should be named *_chat.txt or *.txt)

# 3. Sync all exports
whatsapp-sync sync all --tenant my-company --export-path ./exports

# 4. View statistics
whatsapp-sync stats overview --tenant my-company
```

## Commands Reference

### init - Initialization

```bash
# Initialize database schema
whatsapp-sync init db [--drop] [--create]

# Create new tenant with admin user
whatsapp-sync init tenant --name "Acme Corp" --slug acme --admin-email admin@acme.com --domain acme.example.com

# Create superuser
whatsapp-sync init superuser --email admin@example.com --password securepass

# Generate encryption key
whatsapp-sync init encryption-key

# Generate JWT secret key
whatsapp-sync init secret-key

# Complete setup in one command
whatsapp-sync init all --tenant my-company --name "My Company" --admin-email admin@example.com
```

### sync - Data Synchronization

```bash
# Sync all active subscriptions
whatsapp-sync sync all --tenant my-company

# Run specific subscription
whatsapp-sync sync subscription <subscription-id> --tenant my-company

# Manual one-time sync from export files
whatsapp-sync sync manual --export-path ./exports --tenant my-company --name "My Chat" --type individual

# View sync status/history
whatsapp-sync sync status --tenant my-company --limit 20

# Dry run (no database changes)
whatsapp-sync sync all --tenant my-company --dry-run
```

### stats - Statistics & Analytics

```bash
# Dashboard overview
whatsapp-sync stats overview --tenant my-company --days 30

# Contact breakdown
whatsapp-sync stats contacts --tenant my-company

# Chat statistics
whatsapp-sync stats chats --tenant my-company --type group --archived

# Message trends
whatsapp-sync stats messages --tenant my-company --days 7 --by-type

# Media analysis
whatsapp-sync stats media --tenant my-company --by-type --by-size

# Storage usage
whatsapp-sync stats storage --tenant my-company

# Ingestion pipeline performance
whatsapp-sync stats ingestion --tenant my-company --days 30
```

### search - Full-Text Search

```bash
# Search messages
whatsapp-sync search messages "meeting notes" --tenant my-company \
  --since 2024-01-01 --until 2024-12-31 \
  --chat <chat-id> --sender <sender-id> \
  --type text --from-me --limit 50

# Search chats
whatsapp-sync search chats "project alpha" --tenant my-company \
  --type group --archived false --pinned

# Search contacts
whatsapp-sync search contacts "john" --tenant my-company \
  --type individual --business

# Unified search across all entities
whatsapp-sync search unified "quarterly report" --tenant my-company \
  --types message,chat,contact --limit 20
```

### export - Data Export

```bash
# Export contacts to CSV
whatsapp-sync export contacts --tenant my-company --output contacts.csv --format csv

# Export chats with participants to JSON
whatsapp-sync export chats --tenant my-company --output chats.json --format json --include-participants

# Export messages with full detail
whatsapp-sync export messages --tenant my-company --output messages.json --format json \
  --chat <chat-id> --since 2024-01-01 --include-media --include-reactions

# Complete backup (all entities + manifest)
whatsapp-sync export all --tenant my-company --output-dir ./backup --format json
```

### ingestion - Ingestion Pipeline Management

```bash
# List available connectors
whatsapp-sync ingestion connector list --tenant my-company

# Create WhatsApp Export connector
whatsapp-sync ingestion connector create \
  --tenant my-company \
  --name "WhatsApp Export" \
  --type whatsapp_export \
  --export-path ./exports \
  --media-path ./exports/media

# Create WhatsApp Business API connector
whatsapp-sync ingestion connector create \
  --tenant my-company \
  --name "WhatsApp Business" \
  --type whatsapp_business_api \
  --api-url https://graph.facebook.com/v18.0 \
  --api-token <token>

# List subscriptions
whatsapp-sync ingestion subscription list --tenant my-company

# Create subscription
whatsapp-sync ingestion subscription create \
  --tenant my-company \
  --name "Daily Sync" \
  --connector <connector-id> \
  --schedule "0 2 * * *" \
  --timezone UTC \
  --selection '{"include_groups": true}' \
  --filters '{"date_from": "2024-01-01"}'

# Run subscription manually
whatsapp-sync ingestion subscription run <subscription-id> --tenant my-company

# Pause/resume subscription
whatsapp-sync ingestion subscription pause <subscription-id> --tenant my-company
whatsapp-sync ingestion subscription resume <subscription-id> --tenant my-company

# View job status
whatsapp-sync ingestion job list --tenant my-company --status running --limit 10

# Cancel running job
whatsapp-sync ingestion job cancel <job-id> --tenant my-company
```

### tenant - Tenant Management (Superadmin)

```bash
# List all tenants
whatsapp-sync tenant list

# Create tenant with admin
whatsapp-sync tenant create --name "New Corp" --slug newcorp --admin-email admin@newcorp.com --plan professional

# View tenant details
whatsapp-sync tenant get <tenant-id>

# Update tenant
whatsapp-sync tenant update <tenant-id> --name "Updated Name" --domain new.example.com --active

# Deactivate tenant (soft delete)
whatsapp-sync tenant delete <tenant-id>

# View tenant statistics
whatsapp-sync tenant stats <tenant-id>
```

### user - User Management

```bash
# List users in tenant
whatsapp-sync user list --tenant my-company

# Create user
whatsapp-sync user create --tenant my-company --email user@company.com --username user --password securepass --role analyst --full-name "John Doe"

# View user details
whatsapp-sync user get <user-id> --tenant my-company

# Update user
whatsapp-sync user update <user-id> --tenant my-company --email new@company.com --role manager --active

# Change password
whatsapp-sync user password <user-id> --tenant my-company --current-password oldpass --new-password newpass

# Delete user (soft)
whatsapp-sync user delete <user-id> --tenant my-company

# API Key management
whatsapp-sync user apikey-create <user-id> --tenant my-company --name "CI/CD" --scopes read,write --days 365
whatsapp-sync user apikey-list <user-id> --tenant my-company
whatsapp-sync user apikey-delete <user-id> <key-id> --tenant my-company
```

## Output Formats

### Table (Default)
Human-readable tables with colors and formatting.

### JSON (--json)
```json
{
  "contacts": [
    {
      "id": "uuid",
      "wa_id": "1234567890@c.us",
      "name": "John Doe",
      "phone_normalized": "+1234567890",
      "contact_type": "individual"
    }
  ],
  "total": 150,
  "limit": 20,
  "offset": 0
}
```

## Automation Examples

### Daily Sync Cron Job
```bash
# Add to crontab
0 3 * * * /usr/local/bin/whatsapp-sync sync all --tenant my-company --export-path /data/exports >> /var/log/whatsapp-sync.log 2>&1
```

### Backup Script
```bash
#!/bin/bash
DATE=$(date +%Y%m%d)
whatsapp-sync export all --tenant my-company --output-dir /backups/$DATE --format json
# Upload to S3
aws s3 sync /backups/$DATE s3://my-backups/whatsapp/$DATE/
# Cleanup old backups
find /backups -type d -mtime +30 -exec rm -rf {} \;
```

### Health Check Script
```bash
#!/bin/bash
if whatsapp-sync config validate --tenant my-company --json | jq -e '.valid' > /dev/null; then
  echo "OK"
  exit 0
else
  echo "FAIL"
  exit 1
fi
```

## Troubleshooting

### Common Issues

| Issue | Solution |
|-------|----------|
| "No tenant found" | Use `--tenant` flag or set `DEFAULT_TENANT` env var |
| "Database locked" | Ensure no other sync running; check for stale locks |
| "Export path not found" | Verify `--export-path` exists and has `_chat.txt` files |
| "Meilisearch connection failed" | Check `MEILISEARCH_URL` and `MEILISEARCH_API_KEY` |
| "Permission denied" | Verify user has required role/permissions |

### Debug Mode
```bash
whatsapp-sync --verbose sync all --tenant my-company 2>&1 | tee sync.log
```

## Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | General error |
| 2 | Invalid arguments |
| 3 | Configuration error |
| 4 | Database error |
| 5 | Permission denied |
| 6 | Not found |
| 7 | Timeout |
