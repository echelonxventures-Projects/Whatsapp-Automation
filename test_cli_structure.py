#!/usr/bin/env python3
"""Test CLI structure without importing problematic modules"""

import ast
import sys
from pathlib import Path

cli_dir = Path("src/whatsapp_sync/cli")

# Check all expected files exist
expected_files = [
    "__init__.py",
    "main.py",
    "init.py",
    "sync.py",
    "stats.py",
    "search.py",
    "export.py",
    "ingestion.py",
    "tenant.py",
    "user.py",
    "config.py",
]

print("Checking CLI files...")
for f in expected_files:
    path = cli_dir / f
    if path.exists():
        print(f"  ✓ {f}")
    else:
        print(f"  ✗ {f} MISSING")

# Check main.py has the app
main_content = (cli_dir / "main.py").read_text()
if "app = typer.Typer" in main_content:
    print("  ✓ main.py has Typer app")
else:
    print("  ✗ main.py missing Typer app")

# Check all subcommand modules have Typer apps
subcommands = ["init", "sync", "stats", "search", "export", "ingestion", "tenant", "user", "config"]
for cmd in subcommands:
    content = (cli_dir / f"{cmd}.py").read_text()
    if f"{cmd}_app = typer.Typer" in content:
        print(f"  ✓ {cmd}.py has {cmd}_app")
    else:
        print(f"  ✗ {cmd}.py missing {cmd}_app")

# Check main.py imports all subcommands
for cmd in subcommands:
    if f"from whatsapp_sync.cli.{cmd} import {cmd}_app" in main_content:
        print(f"  ✓ main.py imports {cmd}_app")
    else:
        print(f"  ✗ main.py missing import for {cmd}_app")

# Check main.py adds all subcommands
for cmd in subcommands:
    if f'app.add_typer({cmd}_app, name="{cmd}"' in main_content:
        print(f"  ✓ main.py adds {cmd} subcommand")
    else:
        print(f"  ✗ main.py missing add_typer for {cmd}")

print("\nCLI structure validation complete!")
