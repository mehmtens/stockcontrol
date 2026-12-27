"""EN-01: a Sprint 1 database is upgraded to Sprint 2 without losing data (V5, V6)."""
import shutil
import sqlite3

import pytest

from stockcontrol import db
from stockcontrol.services.auth import seed_accounts


@pytest.fixture
def sprint1(tmp_path, monkeypatch):
    """A database that stopped at V4, with one supplier in it."""
    old = tmp_path / "sprint1"
    old.mkdir()
    for version, _name, path in db.migration_files():
        if version <= 4:
            shutil.copy(path, old)
    conn = db.connect(str(tmp_path / "old.sqlite3"))
    with monkeypatch.context() as patch:
        patch.setattr(db, "MIGRATIONS_DIR", old)
        db.migrate(conn)
    seed_accounts(conn)
    with conn:
        conn.execute("INSERT INTO supplier (company_name, phone_number, tax_number, created_by)"
                     " VALUES ('Ege Süt A.Ş.', '02565550101', '1234567890', 'C001')")
    yield conn
    conn.close()


def test_upgrade_keeps_the_reference_data(sprint1):
    db.migrate(sprint1)
    assert db.applied_versions(sprint1) == [1, 2, 3, 4, 5, 6]
    assert sprint1.execute("SELECT company_name FROM supplier").fetchone()[0] == "Ege Süt A.Ş."
    assert sprint1.execute("PRAGMA foreign_key_check").fetchall() == []


def test_hand_typed_order_stops_the_upgrade_and_is_not_lost(sprint1):
    with sprint1:
        sprint1.execute("INSERT INTO purchase_order (order_number, supplier_id, order_date)"
                        " VALUES ('X-1', 1, '2026-11-20')")
    with pytest.raises(sqlite3.IntegrityError):
        db.migrate(sprint1)
    assert db.applied_versions(sprint1) == [1, 2, 3, 4]
    assert sprint1.execute("SELECT order_number FROM purchase_order").fetchone()[0] == "X-1"
