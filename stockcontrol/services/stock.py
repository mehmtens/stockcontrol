"""US-10: stock by product and batch (T-42)."""
from __future__ import annotations

from ..domain import ProductStock, StockBatch
from . import Service
from .products import ProductService

_SELECT = """
SELECT b.*, l.location_code
FROM stock_batch b
JOIN storage_location l ON l.location_id = b.location_id
WHERE b.product_id = ? AND b.remaining_quantity > 0
ORDER BY b.expiration_date IS NULL, b.expiration_date, b.batch_id
"""


class StockService(Service):
    def search(self, term: str) -> list[ProductStock]:
        """Products found by barcode, code or name, each with the batches that hold its stock."""
        if not (term or "").strip():
            return []
        products = ProductService(self.conn).search(term)
        return [ProductStock(product, self.batches(product.product_id)) for product in products]

    def batches(self, product_id: int) -> list[StockBatch]:
        """Batches with stock left: earliest expiry first, batches without a date last."""
        return [StockBatch(batch_id=r["batch_id"], batch_number=r["batch_number"],
                           product_id=r["product_id"], location_id=r["location_id"],
                           receipt_line_id=r["receipt_line_id"],
                           expiration_date=r["expiration_date"],
                           remaining_quantity=r["remaining_quantity"],
                           location_code=r["location_code"])
                for r in self.conn.execute(_SELECT, (product_id,))]
