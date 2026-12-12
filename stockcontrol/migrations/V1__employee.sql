-- EN-01 / T-04: initial employee table (HW01 §2.1). One role per employee (US-01).
CREATE TABLE employee (
    employee_id   TEXT PRIMARY KEY,
    first_name    TEXT NOT NULL,
    last_name     TEXT NOT NULL,
    phone_number  TEXT,
    hire_date     TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('STORE_MANAGER', 'STOCK_CLERK', 'CASHIER')),
    password_hash TEXT NOT NULL,
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);
