# Simple WhatsApp Sync — Offline-First, Zero Dependencies

A single Python file (`sync.py`) that:
- **Reads WhatsApp chat exports** (`_chat.txt` files)
- **Stores in local SQLite** (`data/sync.db`)
- **Works 100% offline** — no internet needed
- **Exports to JSON** for backup or server push when online
- **Zero dependencies** — only Python stdlib

---

## Quick Start

```bash
# 1. Initialize
python sync.py init

# 2. Export chats from WhatsApp
#    WhatsApp → Chat → More → Export Chat → Without Media
#    Save .txt files to `exports/` folder

# 3. Sync
python sync.py sync

# 4. View stats
python sync.py stats
```

---

## Commands

| Command | Description |
|---------|-------------|
| `python sync.py init` | Create database |
| `python sync.py sync` | Import all exports from `exports/` |
| `python sync.py stats` | Show message/chat counts |
| `python sync.py export -o backup.json` | Export everything to JSON |

---

## Folder Structure

```
simple-sync/
├── sync.py          # The entire app (single file)
├── exports/         # Put WhatsApp _chat.txt files here
│   ├── Chat1_chat.txt
│   └── Group_chat.txt
└── data/
    └── sync.db      # SQLite database (created automatically)
```

---

## How It Works

### Offline (Always)
1. Export chats from WhatsApp (More → Export Chat → Without Media)
2. Drop `.txt` files in `exports/`
3. Run `python sync.py sync`
4. Data stored in local `data/sync.db`

### Online (Optional)
```bash
# Export to JSON for backup or API push
python sync.py export -o backup.json
```
The JSON can be uploaded to any server, sent via email, or synced via rsync/scp/syncthing.

---

## Database Schema

```sql
contacts:
  id (PK)       -- phone@c.us or group@g.us
  name
  phone
  is_group
  source
  created_at

messages:
  id (PK)       -- chat_timestamp_linenum
  chat_id (FK)  -- references contacts.id
  sender_id
  sender_name
  text
  timestamp
  type          -- text, image, document, etc.
  media_path
  is_from_me
  synced        -- 0=local only, 1=pushed to server
  created_at
```

---

## Add More Sources (Optional)

The same pattern works for any app:
- **Telegram** → Export JSON → parse → same tables
- **Signal** → Export → parse → same tables
- **Email** → Export → parse → same tables
- **Files** → Drop in `exports/` → manual entry

Just add another parser function and call it from `sync_exports()`.

---

## Requirements

- Python 3.8+
- No pip packages needed

---

## Why This Is The Simplest Solution

| Approach | Complexity | Offline | Dependencies |
|----------|------------|---------|--------------|
| **This (export + SQLite)** | ⭐ Single file | ✅ | None |
| WhatsApp Web automation | ⭐⭐⭐⭐ Browser + CDP | ⚠️ Partial | puppeteer, chrome |
| WhatsApp Business API | ⭐⭐⭐⭐⭐ Business verification | ❌ | Meta approval |
| Android msgstore.db | ⭐⭐⭐ Root/backup + SQLCipher | ✅ | adb, java, sqlcipher |
| Full UMIRP platform | ⭐⭐⭐⭐⭐⭐ Microservices | ✅ | Many |

**This gives you 80% of value with 1% of effort.**