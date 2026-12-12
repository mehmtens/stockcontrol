"""Application services: one per Sprint 1 story. Each service checks the business
rules on the server and writes inside one transaction."""
from __future__ import annotations

import sqlite3


class Service:
    def __init__(self, conn: sqlite3.Connection, actor_id: str | None = None):
        self.conn = conn
        self.actor_id = actor_id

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

__all__ = ["Service", "AuthService", "CategoryService", "SupplierService", "ProductService",
           "SupplyAgreementService", "StorageLocationService"]
