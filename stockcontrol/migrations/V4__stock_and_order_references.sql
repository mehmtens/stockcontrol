-- Minimal StockBatch and PurchaseOrder tables.
-- Sprint 1 only reads them: quantityOnHand is the sum of a product's batches (US-06),
-- a supplier with purchase orders cannot be deleted (US-07), and a location that still
-- stores stock cannot be deleted (US-09). Sprint 2 adds their remaining columns and
-- the order lines, receipts and receipt lines in new migrations (T-27, T-36, T-39).

CREATE TABLE stock_batch (
    batch_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_number       TEXT NOT NULL UNIQUE,
    product_id         INTEGER NOT NULL REFERENCES product (product_id),
    location_id        INTEGER NOT NULL REFERENCES storage_location (location_id),
    expiration_date    TEXT,
    remaining_quantity REAL NOT NULL CHECK (remaining_quantity >= 0)          -- R3
);

CREATE TABLE purchase_order (
    order_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    order_number TEXT NOT NULL UNIQUE,
    supplier_id  INTEGER NOT NULL REFERENCES supplier (supplier_id),
    order_date   TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'DRAFT'
);

CREATE INDEX idx_batch_product ON stock_batch (product_id);
CREATE INDEX idx_batch_location ON stock_batch (location_id);
CREATE INDEX idx_order_supplier ON purchase_order (supplier_id);
