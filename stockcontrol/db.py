"""SQLite connection and versioned migrations (EN-01, T-04).

Migrations live in stockcontrol/migrations as V<n>__<name>.sql. Each file runs
once, inside one transaction, and is recorded in the schema_version table.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import click
from flask import Flask, current_app, g

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
MIGRATION_FILE = re.compile(r"^V(\d+)__([a-z0-9_]+)\.sql$")


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_error: BaseException | None = None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def migration_files() -> list[tuple[int, str, Path]]:
    found = []
    for path in MIGRATIONS_DIR.iterdir():
        match = MIGRATION_FILE.match(path.name)
        if match:
            found.append((int(match.group(1)), match.group(2), path))
    return sorted(found)


def applied_versions(conn: sqlite3.Connection) -> list[int]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_version ("
        " version INTEGER PRIMARY KEY, name TEXT NOT NULL,"
        " applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
    conn.commit()
    return [row[0] for row in conn.execute("SELECT version FROM schema_version ORDER BY version")]


def migrate(conn: sqlite3.Connection) -> list[str]:
    """Apply every migration that is not yet recorded. Returns the applied file names."""
    done = set(applied_versions(conn))
    applied = []
    for version, name, path in migration_files():
        if version in done:
            continue
        script = (f"BEGIN;\n{path.read_text(encoding='utf-8')}\n"
                  f"INSERT INTO schema_version (version, name) VALUES ({version}, '{name}');\n"
                  "COMMIT;")
        try:
            conn.executescript(script)
        except sqlite3.Error:
            conn.rollback()
            raise
        applied.append(path.name)
    return applied


@click.command("migrate")
def migrate_command() -> None:
    """Apply pending database migrations."""
    applied = migrate(get_db())
    click.echo("Applied: " + ", ".join(applied) if applied else "Database is up to date.")


def init_app(app: Flask) -> None:
    app.teardown_appcontext(close_db)
    app.cli.add_command(migrate_command)
