-- US-09: storage locations (shelf areas, warehouses, cold rooms).
CREATE TABLE storage_location (
    location_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    location_code TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL,
    location_type TEXT NOT NULL CHECK (location_type IN ('shelf area', 'warehouse', 'cold room')),
    capacity      INTEGER NOT NULL CHECK (capacity > 0),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_by    TEXT NOT NULL REFERENCES employee (employee_id),
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by    TEXT REFERENCES employee (employee_id),
    updated_at    TEXT
);
