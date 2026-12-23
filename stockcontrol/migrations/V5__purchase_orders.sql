-- US-13, US-14, US-15 / T-27, T-30, T-33: complete purchase_order and add its lines.
-- Sprint 1 had no screen that creates orders, so the table is empty. It is rebuilt because
-- SQLite cannot add NOT NULL or CHECK constraints to an existing table. A row that was typed
-- in by hand has no preparing clerk; the copy then fails and the migration is rolled back,
-- so no row is ever lost silently.

CREATE TABLE purchase_order_new (
    order_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    order_number           TEXT NOT NULL UNIQUE,
    supplier_id            INTEGER NOT NULL REFERENCES supplier (supplier_id),
    order_date             TEXT NOT NULL,
    expected_delivery_date TEXT NOT NULL,
    status                 TEXT NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT', 'APPROVED', 'SENT', 'PARTIALLY_RECEIVED', 'CLOSED',
                          'CANCELLED')),
    version                INTEGER NOT NULL DEFAULT 1,  -- grows with every change of the order
    prepared_by            TEXT NOT NULL REFERENCES employee (employee_id),
    created_at             TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by             TEXT REFERENCES employee (employee_id),
    updated_at             TEXT,
    approved_by            TEXT REFERENCES employee (employee_id),
    approved_at            TEXT,
    cancelled_by           TEXT REFERENCES employee (employee_id),
    cancelled_at           TEXT,
    sent_by                TEXT REFERENCES employee (employee_id),
    sent_at                TEXT,
    CHECK (expected_delivery_date >= order_date),
    -- R7: no order goes past Draft without a manager, and none is received before dispatch.
    CHECK (status IN ('DRAFT', 'CANCELLED') OR approved_by IS NOT NULL),
    CHECK (status IN ('DRAFT', 'APPROVED', 'CANCELLED') OR sent_by IS NOT NULL)
);

INSERT INTO purchase_order_new (order_id, order_number, supplier_id, order_date,
                                expected_delivery_date, status, prepared_by)
SELECT order_id, order_number, supplier_id, order_date, order_date, status, NULL
FROM purchase_order;

DROP TABLE purchase_order;
ALTER TABLE purchase_order_new RENAME TO purchase_order;

CREATE TABLE purchase_order_line (
    order_line_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id         INTEGER NOT NULL REFERENCES purchase_order (order_id),
    product_id       INTEGER NOT NULL REFERENCES product (product_id),
    quantity_ordered REAL NOT NULL CHECK (quantity_ordered > 0),
    unit_cost_kurus  INTEGER NOT NULL CHECK (unit_cost_kurus > 0),  -- copied, never looked up
    UNIQUE (order_id, product_id)
);

CREATE INDEX idx_order_supplier ON purchase_order (supplier_id);
CREATE INDEX idx_order_status ON purchase_order (status);
CREATE INDEX idx_order_line_product ON purchase_order_line (product_id);
