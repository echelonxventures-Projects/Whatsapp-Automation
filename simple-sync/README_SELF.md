# Simplest WhatsApp Sync: Message Yourself

**One file. One command. No setup.**

---

## The Workflow (30 seconds)

```
┌─────────────────────────────────────────────────────────────┐
│  1. Open WhatsApp → "Message Yourself" chat                 │
│  2. Send any file (or just text) to yourself               │
│  3. WhatsApp → Chat → More → Export Chat → Without Media   │
│  4. Save as exports/_chat.txt                              │
│  5. Run: python sync_self.py sync                          │
└─────────────────────────────────────────────────────────────┘
```

That's it. Your messages are now in a local SQLite database.

---

## Why This Is The Absolute Minimum

| Step | Traditional Export | Message Yourself |
|------|-------------------|------------------|
| Select chats | Multiple | Always just one |
| Find files | Hunt through folders | Always `exports/_chat.txt` |
| Parse logic | Handle groups, names, media | Single chat, known format |
| Identity | Phone numbers, groups | Just "self@c.us" |

---

## Commands

```bash
python sync_self.py init     # One-time setup
python sync_self.py sync     # After each export
python sync_self.py stats    # See counts
python sync_self.py export -o backup.json  # For backup/server
```

---

## What Gets Stored

```
data/sync.db
├── contacts:  "self@c.us"  (your Message Yourself chat)
└── messages:  Every message you sent to yourself
    ├── text content
    ├── timestamp
    ├── sender (always you)
    └── synced flag (for later push)
```

---

## Use Cases

- **Quick notes** → Send to self → Searchable locally
- **File transfer** → Send photo/document to self → Extract later
- **Cross-device** → Export JSON → Push to server → Pull on other device
- **Backup** → Daily export → `sync_self.py sync` → `export` → cloud

---

## Next Level (When You Need It)

When you want more, just replace `sync_self.py` with `sync.py`:
- Multiple chats
- Groups
- Contacts
- Media support
- Same database, same commands