"""Application services. Each service checks the business rules on the server and
writes inside one transaction."""
from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

STORE_TIME_ZONE = timezone(timedelta(hours=3))  # Türkiye, no daylight saving time


def store_date(timestamp: float) -> date:
    """The calendar day in the store, wherever the server runs."""
    return datetime.fromtimestamp(timestamp, STORE_TIME_ZONE).date()


class Service:
    def __init__(self, conn: sqlite3.Connection, actor_id: str | None = None,
                 today: date | None = None):
        self.conn = conn
        self.actor_id = actor_id
        self.today = today or store_date(time.time())

    @contextmanager
    def _transaction(self):
        """Take the write lock first, so what is checked cannot change before it is saved."""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.conn.rollback()
            raise
        self.conn.commit()

    def _next_number(self, prefix: str, table: str, column: str) -> str:
        """PO-2026-0001, PO-2026-0002, ... Call it inside a transaction."""
        start = f"{prefix}-{self.today.year}-"
        last = self.conn.execute(
            f"SELECT MAX(CAST(substr({column}, ?) AS INTEGER)) FROM {table}"
            f" WHERE {column} LIKE ?", (len(start) + 1, start + "%")).fetchone()[0]
        return f"{start}{(last or 0) + 1:04d}"

    def _exists(self, table: str, key: str, value: int) -> bool:
        # table and key are fixed names chosen by the services, never user input
        row = self.conn.execute(f"SELECT 1 FROM {table} WHERE {key} = ?", (value,)).fetchone()
        return row is not None


from .auth import AuthService  # noqa: E402
from .categories import CategoryService  # noqa: E402
from .suppliers import SupplierService  # noqa: E402
from .products import ProductService  # noqa: E402
from .agreements import SupplyAgreementService  # noqa: E402
from .locations import StorageLocationService  # noqa: E402
from .orders import PurchaseOrderService  # noqa: E402
from .receipts import GoodsReceiptService, OverDelivery  # noqa: E402
from .stock import StockService  # noqa: E402

__all__ = ["Service", "AuthService", "CategoryService", "SupplierService", "ProductService",
           "SupplyAgreementService", "StorageLocationService", "PurchaseOrderService",
           "GoodsReceiptService", "OverDelivery", "StockService"]
