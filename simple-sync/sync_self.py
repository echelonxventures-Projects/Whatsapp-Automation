#!/usr/bin/env python3
"""
Simplest WhatsApp Sync: Message Yourself a File
- Send any file to your own number (WhatsApp "Message Yourself")
- Script reads it from the export
- One command syncs everything
"""
import sqlite3
import json
import re
import sys
from pathlib import Path
from datetime import datetime

DB_PATH = Path("data/sync.db")
EXPORT_DIR = Path("exports")

SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
    id TEXT PRIMARY KEY, name TEXT, phone TEXT, is_group INTEGER DEFAULT 0,
    source TEXT, created_at INTEGER DEFAULT (strftime('%s','now'))
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY, chat_id TEXT NOT NULL, sender_id TEXT, sender_name TEXT,
    text TEXT, timestamp INTEGER NOT NULL, type TEXT DEFAULT 'text',
    media_path TEXT, is_from_me INTEGER DEFAULT 0, synced INTEGER DEFAULT 0,
    created_at INTEGER DEFAULT (strftime('%s','now'))
);
CREATE INDEX IF NOT EXISTS idx_messages_chat_time ON messages(chat_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_messages_synced ON messages(synced);
"""

# WhatsApp export format: [DD/MM/YYYY, HH:MM:SS] Name: Message
MSG_PATTERN = re.compile(r'^\[(\d{1,2}/\d{1,2}/\d{2,4}),\s*(\d{1,2}:\d{2}:\d{2})\]\s+([^:]+):\s*(.*)$')

def parse_ts(date_str, time_str):
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%y %H:%M:%S"):
        try:
            return int(datetime.strptime(f"{date_str} {time_str}", fmt).timestamp())
        except: pass
    return int(datetime.now().timestamp())

def get_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn

def find_latest_export():
    """Find the most recent _chat.txt (your Message Yourself chat)"""
    files = list(EXPORT_DIR.glob("*_chat.txt")) + list(EXPORT_DIR.glob("*.txt"))
    if not files:
        return None
    return max(files, key=lambda f: f.stat().st_mtime)

def parse_file(filepath):
    chat_id = "self@c.us"  # Your "Message Yourself" chat
    messages = []
    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        current = None
        for line_num, line in enumerate(f, 1):
            line = line.rstrip('\n')
            m = MSG_PATTERN.match(line)
            if m:
                if current: messages.append(current)
                date_str, time_str, sender, text = m.groups()
                current = {
                    "id": f"{chat_id}_{parse_ts(date_str, time_str)}_{line_num}",
                    "chat_id": chat_id, "sender_name": sender.strip(),
                    "sender_id": f"{sender.strip().replace(' ', '').lower()}@c.us",
                    "text": text.strip(), "timestamp": parse_ts(date_str, time_str),
                    "type": "text", "is_from_me": 1 if "you" in sender.lower() else 0
                }
            elif current and line.strip():
                current["text"] += "\n" + line.strip()
        if current: messages.append(current)
    return messages

def sync():
    conn = get_db()
    filepath = find_latest_export()
    if not filepath:
        print("❌ No export found in exports/")
        print("   1. WhatsApp → Message Yourself → Export Chat → Without Media")
        print("   2. Save to exports/")
        return

    print(f"📄 Reading {filepath.name}...")
    messages = parse_file(filepath)
    if not messages:
        print("⚠️  No messages parsed")
        return

    # Upsert self contact
    conn.execute("INSERT OR REPLACE INTO contacts (id, name, phone, is_group, source) VALUES (?,?,?,0,'self_message')",
                 ("self@c.us", "Me (Message Yourself)", "self",))

    # Insert messages
    new_count = 0
    for msg in messages:
        cur = conn.execute("INSERT OR IGNORE INTO messages (id, chat_id, sender_id, sender_name, text, timestamp, type, is_from_me) VALUES (?,?,?,?,?,?,?,?)",
            (msg["id"], msg["chat_id"], msg["sender_id"], msg["sender_name"], msg["text"], msg["timestamp"], msg["type"], msg["is_from_me"]))
        if cur.rowcount: new_count += 1

    conn.commit()
    conn.close()
    print(f"✅ Synced {new_count} new messages from {filepath.name}")

def stats():
    conn = get_db()
    c = conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
    m = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    s = conn.execute("SELECT COUNT(*) FROM messages WHERE synced=1").fetchone()[0]
    print(f"Chats: {c} | Messages: {m} | Synced: {s} | Pending: {m-s}")
    conn.close()

def export_json(out):
    conn = get_db()
    data = {
        "contacts": [dict(r) for r in conn.execute("SELECT * FROM contacts")],
        "messages": [dict(r) for r in conn.execute("SELECT * FROM messages ORDER BY timestamp")]
    }
    conn.close()
    Path(out).write_text(json.dumps(data, indent=2))
    print(f"📦 Exported to {out}")

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync")
    sub.add_parser("stats")
    sub.add_parser("init")
    e = sub.add_parser("export"); e.add_argument("-o", default="backup.json")
    args = p.parse_args()

    if args.cmd == "init": get_db().close(); print("✅ DB ready")
    elif args.cmd == "sync": sync()
    elif args.cmd == "stats": stats()
    elif args.cmd == "export": export_json(args.o)