"""EN-01: versioned migrations and an isolated test database (T-02, T-04)."""
import sqlite3

import pytest

from stockcontrol import db


def test_all_migrations_are_applied_in_order(conn):
    versions = [r[0] for r in conn.execute("SELECT version FROM schema_version ORDER BY version")]
    assert versions == [1, 2, 3, 4, 5, 6]


def test_running_migrations_again_changes_nothing(conn):
    assert db.migrate(conn) == []


def test_a_failing_migration_is_rolled_back_and_not_recorded(tmp_path, monkeypatch):
    folder = tmp_path / "migrations"
    folder.mkdir()
    (folder / "V1__good.sql").write_text("CREATE TABLE a (id INTEGER);")
    (folder / "V2__bad.sql").write_text("CREATE TABLE b (id INTEGER); INSERT INTO missing VALUES (1);")
    monkeypatch.setattr(db, "MIGRATIONS_DIR", folder)
    conn = db.connect(str(tmp_path / "x.sqlite3"))
    with pytest.raises(sqlite3.OperationalError):
        db.migrate(conn)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "a" in tables and "b" not in tables
    assert db.applied_versions(conn) == [1]


def test_foreign_keys_are_enforced(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO category (name, created_by) VALUES ('Dairy', 'NOBODY')")


def test_each_test_starts_with_an_empty_catalog(data):
    assert data.count("product") == 0
    assert data.count("employee") == 3
