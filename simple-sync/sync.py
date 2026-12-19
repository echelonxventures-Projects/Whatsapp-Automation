#!/usr/bin/env python3
"""
Simple WhatsApp Export → SQLite Sync
- Works offline (reads exported files)
- Works online (can push to server later)
- No dependencies beyond stdlib
"""
import sqlite3
import json
import zipfile
import re
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional

DB_PATH = Path("data/sync.db")
EXPORT_DIR = Path("exports")

# ─── Schema ──────────────────────────────────────────────────────
SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
    id          TEXT PRIMARY KEY,       -- phone@c.us
    name        TEXT,
    phone       TEXT,
    is_group    INTEGER DEFAULT 0,
    source      TEXT,                   -- 'whatsapp_export' | 'manual'
    created_at  INTEGER DEFAULT (strftime('%s','now'))
);

CREATE TABLE IF NOT EXISTS messages (
    id          TEXT PRIMARY KEY,       -- msg_id from export
    chat_id     TEXT NOT NULL,          -- phone@c.us or group@g.us
    sender_id   TEXT,                   -- phone@c.us
    sender_name TEXT,
    text        TEXT,
    timestamp   INTEGER NOT NULL,       -- unix seconds
    type        TEXT DEFAULT 'text',    -- text, image, document, etc.
    media_path  TEXT,                   -- local path if exported
    is_from_me  INTEGER DEFAULT 0,
    synced      INTEGER DEFAULT 0,      -- 0=local only, 1=pushed to server
    created_at  INTEGER DEFAULT (strftime('%s','now'))
);

CREATE INDEX IF NOT EXISTS idx_messages_chat_time ON messages(chat_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_messages_synced ON messages(synced);
"""

# ─── WhatsApp Export Parsing ─────────────────────────────────────
# Format: [DD/MM/YYYY, HH:MM:SS] Name: Message
# Or: [DD/MM/YY, HH:MM:SS] Name: Message
MSG_PATTERN = re.compile(
    r'^\[(\d{1,2}/\d{1,2}/\d{2,4}),\s*(\d{1,2}:\d{2}:\d{2})\]\s+([^:]+):\s*(.*)$'
)

def parse_timestamp(date_str: str, time_str: str) -> int:
    """Convert DD/MM/YYYY HH:MM:SS to unix timestamp"""
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%y %H:%M:%S"):
        try:
            return int(datetime.strptime(f"{date_str} {time_str}", fmt).timestamp())
        except ValueError:
            continue
    return int(datetime.now().timestamp())

def extract_chat_id(filepath: Path) -> str:
    """Extract chat identifier from filename"""
    name = filepath.stem
    # _chat.txt or group name
    if name.endswith("_chat"):
        name = name[:-5]
    # Sanitize
    name = re.sub(r'[^\w\-_]', '_', name)
    return f"{name}@c.us" if not name.endswith("@g.us") else name

def parse_export_file(filepath: Path) -> list[dict]:
    """Parse a single _chat.txt file"""
    chat_id = extract_chat_id(filepath)
    messages = []

    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        current_msg = None
        for line_num, line in enumerate(f, 1):
            line = line.rstrip('\n')
            match = MSG_PATTERN.match(line)

            if match:
                # Save previous message
                if current_msg:
                    messages.append(current_msg)

                date_str, time_str, sender, text = match.groups()
                ts = parse_timestamp(date_str, time_str)

                current_msg = {
                    "id": f"{chat_id}_{ts}_{line_num}",
                    "chat_id": chat_id,
                    "sender_name": sender.strip(),
                    "sender_id": f"{sender.strip().replace(' ', '').lower()}@c.us",
                    "text": text.strip(),
                    "timestamp": ts,
                    "type": "text",
                    "is_from_me": 0
                }
            elif current_msg and line.strip():
                # Continuation of previous message
                current_msg["text"] += "\n" + line.strip()

        if current_msg:
            messages.append(current_msg)

    return messages

def find_export_files() -> list[Path]:
    """Find all WhatsApp export files"""
    files = []
    if EXPORT_DIR.exists():
        files.extend(EXPORT_DIR.glob("*_chat.txt"))
        files.extend(EXPORT_DIR.glob("*.txt"))
    return files

# ─── Database Operations ─────────────────────────────────────────
def get_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn

def import_messages(conn: sqlite3.Connection, messages: list[dict], chat_id: str) -> int:
    """Insert messages, return count of new messages"""
    count = 0
    for msg in messages:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO messages
                (id, chat_id, sender_id, sender_name, text, timestamp, type, is_from_me)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                msg["id"], msg["chat_id"], msg["sender_id"], msg["sender_name"],
                msg["text"], msg["timestamp"], msg["type"], msg["is_from_me"]
            ))
            if conn.total_changes > count:
                count += 1
        except sqlite3.Error as e:
            print(f"  ⚠️  Failed to insert message: {e}", file=sys.stderr)
    return count

def upsert_contact(conn: sqlite3.Connection, chat_id: str, name: str, is_group: bool = False):
    conn.execute("""
        INSERT OR REPLACE INTO contacts (id, name, phone, is_group, source)
        VALUES (?, ?, ?, ?, 'whatsapp_export')
    """, (chat_id, name, chat_id.split('@')[0], 1 if is_group else 0))

# ─── Main Sync Logic ─────────────────────────────────────────────
def sync_exports() -> dict:
    """Main sync function - returns stats"""
    conn = get_db()
    export_files = find_export_files()

    if not export_files:
        return {"error": f"No export files found in {EXPORT_DIR}. Place _chat.txt files there."}

    stats = {"chats": 0, "messages": 0, "contacts": 0, "files": len(export_files)}

    for filepath in export_files:
        print(f"📄 Processing {filepath.name}...")
        messages = parse_export_file(filepath)

        if not messages:
            print(f"  ⚠️  No messages parsed")
            continue

        chat_id = messages[0]["chat_id"]
        chat_name = filepath.stem.replace("_chat", "")
        is_group = "@g.us" in chat_id or len(set(m["sender_id"] for m in messages)) > 2

        upsert_contact(conn, chat_id, chat_name, is_group)
        new_count = import_messages(conn, messages, chat_id)

        conn.commit()
        stats["chats"] += 1
        stats["messages"] += new_count
        stats["contacts"] += 1
        print(f"  ✅ {new_count} new messages, chat: {chat_name}")

    conn.close()
    return stats

def show_stats():
    """Display database statistics"""
    conn = get_db()
    chats = conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
    msgs = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    synced = conn.execute("SELECT COUNT(*) FROM messages WHERE synced=1").fetchone()[0]
    unsynced = msgs - synced

    print(f"\n📊 Database Stats:")
    print(f"   Chats/Contacts: {chats}")
    print(f"   Total Messages: {msgs}")
    print(f"   Synced:         {synced}")
    print(f"   Pending Sync:   {unsynced}")
    conn.close()

def export_json(output: Path):
    """Export all data to JSON (for backup or server push)"""
    conn = get_db()
    contacts = [dict(row) for row in conn.execute("SELECT * FROM contacts")]
    messages = [dict(row) for row in conn.execute("SELECT * FROM messages ORDER BY timestamp")]
    conn.close()

    data = {
        "exported_at": int(datetime.now().timestamp()),
        "contacts": contacts,
        "messages": messages
    }

    output.write_text(json.dumps(data, indent=2))
    print(f"📦 Exported to {output} ({len(messages)} messages)")

# ─── CLI ─────────────────────────────────────────────────────────
def main():
    import argparse
    parser = argparse.ArgumentParser(description="Simple WhatsApp Export → SQLite Sync")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("sync", help="Import all exports from exports/ folder")
    sub.add_parser("stats", help="Show database statistics")
    sub.add_parser("init", help="Initialize database")

    exp = sub.add_parser("export", help="Export database to JSON")
    exp.add_argument("-o", "--output", default="backup.json", help="Output file")

    args = parser.parse_args()

    if args.cmd == "init":
        get_db().close()
        print("✅ Database initialized at", DB_PATH)

    elif args.cmd == "sync":
        result = sync_exports()
        if "error" in result:
            print(f"❌ {result['error']}")
            sys.exit(1)
        print(f"\n✅ Sync complete: {result['chats']} chats, {result['messages']} new messages from {result['files']} files")

    elif args.cmd == "stats":
        show_stats()

    elif args.cmd == "export":
        export_json(Path(args.output))

if __name__ == "__main__":
    main()