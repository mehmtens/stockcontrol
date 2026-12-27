-- US-20, US-21 / T-36, T-39: goods receipts, their lines and the batch each line creates.

CREATE TABLE goods_receipt (
    receipt_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_number       TEXT NOT NULL UNIQUE,
    order_id             INTEGER NOT NULL REFERENCES purchase_order (order_id),
    received_date        TEXT NOT NULL,
    delivery_note_number TEXT NOT NULL,
    recorded_by          TEXT NOT NULL REFERENCES employee (employee_id),
    created_at           TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (order_id, delivery_note_number)  -- the same delivery is not recorded twice
);

CREATE TABLE goods_receipt_line (
    receipt_line_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_id        INTEGER NOT NULL REFERENCES goods_receipt (receipt_id),
    order_line_id     INTEGER NOT NULL REFERENCES purchase_order_line (order_line_id),
    quantity_received REAL NOT NULL CHECK (quantity_received > 0),
    unit_cost_kurus   INTEGER NOT NULL CHECK (unit_cost_kurus > 0),
    UNIQUE (receipt_id, order_line_id)
);

-- Every batch is created by exactly one receipt line (HW01 §2.6). The table is rebuilt for
-- the same reason as purchase_order in V5: a hand-typed batch without a receipt line stops
-- the migration, which is then rolled back.
CREATE TABLE stock_batch_new (
    batch_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_number       TEXT NOT NULL UNIQUE,
    product_id         INTEGER NOT NULL REFERENCES product (product_id),
    location_id        INTEGER NOT NULL REFERENCES storage_location (location_id),
    receipt_line_id    INTEGER NOT NULL UNIQUE REFERENCES goods_receipt_line (receipt_line_id),
    expiration_date    TEXT,
    remaining_quantity REAL NOT NULL CHECK (remaining_quantity >= 0)          -- R3
);

INSERT INTO stock_batch_new (batch_id, batch_number, product_id, location_id,
                             receipt_line_id, expiration_date, remaining_quantity)
SELECT batch_id, batch_number, product_id, location_id, NULL, expiration_date,
       remaining_quantity
FROM stock_batch;

DROP TABLE stock_batch;
ALTER TABLE stock_batch_new RENAME TO stock_batch;

CREATE INDEX idx_batch_product ON stock_batch (product_id);
CREATE INDEX idx_batch_location ON stock_batch (location_id);
CREATE INDEX idx_receipt_order ON goods_receipt (order_id);
CREATE INDEX idx_receipt_line_order_line ON goods_receipt_line (order_line_id);
