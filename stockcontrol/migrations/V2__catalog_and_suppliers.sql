-- US-05, US-06, US-07, US-08: categories, products, suppliers and supply agreements.
-- Every table records who created and last changed a row (Definition of Done).

CREATE TABLE category (
    category_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL CHECK (length(trim(name)) > 0),
    description TEXT,
    parent_id   INTEGER REFERENCES category (category_id),
    created_by  TEXT NOT NULL REFERENCES employee (employee_id),
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by  TEXT REFERENCES employee (employee_id),
    updated_at  TEXT,
    CHECK (parent_id IS NULL OR parent_id <> category_id)
);

CREATE TABLE supplier (
    supplier_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name   TEXT NOT NULL,
    contact_person TEXT,
    phone_number   TEXT NOT NULL,
    email          TEXT,
    address        TEXT,
    tax_number     TEXT NOT NULL UNIQUE,
    created_by     TEXT NOT NULL REFERENCES employee (employee_id),
    created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by     TEXT REFERENCES employee (employee_id),
    updated_at     TEXT
);

CREATE TABLE product (
    product_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    product_code     TEXT NOT NULL UNIQUE,                               -- R1
    barcode          TEXT NOT NULL UNIQUE,                               -- R1
    name             TEXT NOT NULL,
    brand            TEXT,
    unit_of_measure  TEXT NOT NULL CHECK (unit_of_measure IN ('piece', 'kilogram', 'litre')),
    unit_price_kurus INTEGER NOT NULL CHECK (unit_price_kurus > 0),
    vat_rate         INTEGER NOT NULL CHECK (vat_rate IN (0, 1, 10, 20)),
    reorder_level    REAL NOT NULL CHECK (reorder_level >= 0),
    is_perishable    INTEGER NOT NULL CHECK (is_perishable IN (0, 1)),
    category_id      INTEGER NOT NULL REFERENCES category (category_id),
    created_by       TEXT NOT NULL REFERENCES employee (employee_id),
    created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by       TEXT REFERENCES employee (employee_id),
    updated_at       TEXT
);

-- Association class between Supplier and Product: one row per pair.
CREATE TABLE supply_agreement (
    supplier_id           INTEGER NOT NULL REFERENCES supplier (supplier_id),
    product_id            INTEGER NOT NULL REFERENCES product (product_id),
    supplier_product_code TEXT NOT NULL,
    supply_price_kurus    INTEGER NOT NULL CHECK (supply_price_kurus > 0),
    lead_time_days        INTEGER NOT NULL CHECK (lead_time_days >= 0),
    created_by            TEXT NOT NULL REFERENCES employee (employee_id),
    created_at            TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by            TEXT REFERENCES employee (employee_id),
    updated_at            TEXT,
    PRIMARY KEY (supplier_id, product_id)
);

CREATE INDEX idx_product_category ON product (category_id);
CREATE INDEX idx_category_parent ON category (parent_id);
CREATE INDEX idx_agreement_product ON supply_agreement (product_id);
