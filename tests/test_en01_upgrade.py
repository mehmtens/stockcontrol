"""EN-01: verify migration recovery on a persistent SQLite database."""
import sqlite3
from contextlib import closing

import pytest

from stockcontrol import db


def test_retry_failed_upgrade_preserves_existing_rows(tmp_path, monkeypatch):
    folder = tmp_path / "migrations"
    folder.mkdir()
    monkeypatch.setattr(db, "MIGRATIONS_DIR", folder)
    path = str(tmp_path / "upgrade.sqlite3")
    (folder / "V1__items.sql").write_text("CREATE TABLE item (id INTEGER PRIMARY KEY);")
    with closing(db.connect(path)) as conn:
        db.migrate(conn)
        conn.execute("INSERT INTO item VALUES (42)")
        conn.commit()

    upgrade = folder / "V2__stock.sql"
    change = "ALTER TABLE item ADD COLUMN stock INTEGER NOT NULL DEFAULT 0;"
    upgrade.write_text(change + " INSERT INTO missing VALUES (42);")
    with closing(db.connect(path)) as conn:
        with pytest.raises(sqlite3.OperationalError, match="missing"):
            db.migrate(conn)

    with closing(db.connect(path)) as conn:
        assert db.applied_versions(conn) == [1]
        assert tuple(conn.execute("SELECT * FROM item").fetchone()) == (42,)
        upgrade.write_text(change)
        db.migrate(conn)
        assert db.applied_versions(conn) == [1, 2]
        assert tuple(conn.execute("SELECT * FROM item").fetchone()) == (42, 0)
        assert db.migrate(conn) == []
