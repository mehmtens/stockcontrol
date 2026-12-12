"""US-09: storage locations (T-24)."""
from __future__ import annotations

import sqlite3

from ..domain import LocationType, StorageLocation
from ..validation import FormReader, NotFound, RuleViolation, ValidationError
from . import Service

_SELECT = """
SELECT l.*,
       COALESCE((SELECT SUM(b.remaining_quantity) FROM stock_batch b
                 WHERE b.location_id = l.location_id), 0) AS stocked_quantity,
       (SELECT COUNT(*) FROM stock_batch b WHERE b.location_id = l.location_id) AS batch_count
FROM storage_location l
"""

LOCATION_CODE_PATTERN = r"[A-Za-z0-9\-]{2,12}"


def _location(row) -> StorageLocation:
    return StorageLocation(location_id=row["location_id"], location_code=row["location_code"],
                           name=row["name"], location_type=LocationType(row["location_type"]),
                           capacity=row["capacity"], is_active=bool(row["is_active"]),
                           stocked_quantity=row["stocked_quantity"],
                           batch_count=row["batch_count"])


class StorageLocationService(Service):
    def all(self) -> list[StorageLocation]:
        rows = self.conn.execute(_SELECT + " WHERE l.is_active = 1 ORDER BY l.location_code")
        return [_location(r) for r in rows]

    def get(self, location_id: int) -> StorageLocation:
        row = self.conn.execute(_SELECT + " WHERE l.location_id = ? AND l.is_active = 1",
                                (location_id,)).fetchone()
        if row is None:
            raise NotFound(f"Storage location {location_id} does not exist.")
        return _location(row)

    def _read(self, data, location_id: int | None = None) -> dict:
        form = FormReader(data)
        values = {
            "location_code": form.text("location_code", "Location code", required=True,
                                       max_len=12, pattern=LOCATION_CODE_PATTERN,
                                       pattern_message="Use 2 to 12 letters, digits or hyphens."),
            "name": form.text("name", "Name", required=True, max_len=80),
            "location_type": form.choice("location_type", "Location type",
                                         [t.value for t in LocationType]),
            "capacity": form.whole_number("capacity", "Capacity", minimum=1),
        }
        if values["location_code"]:
            values["location_code"] = values["location_code"].upper()
            row = self.conn.execute(
                "SELECT location_id FROM storage_location WHERE location_code = ?",
                (values["location_code"],)).fetchone()
            if row and row["location_id"] != location_id:
                form.add("location_code", "Another location already has this code.")
        form.raise_if_errors()
        return values

    def create(self, data) -> StorageLocation:
        v = self._read(data)
        try:
            with self.conn:
                cursor = self.conn.execute(
                    "INSERT INTO storage_location (location_code, name, location_type, capacity,"
                    " created_by) VALUES (?, ?, ?, ?, ?)",
                    (v["location_code"], v["name"], v["location_type"], v["capacity"],
                     self.actor_id))
        except sqlite3.IntegrityError:
            raise ValidationError({"location_code": "Another location already has this code."})
        return self.get(cursor.lastrowid)

    def update(self, location_id: int, data) -> StorageLocation:
        self.get(location_id)
        v = self._read(data, location_id)
        try:
            with self.conn:
                self.conn.execute(
                    "UPDATE storage_location SET location_code = ?, name = ?, location_type = ?,"
                    " capacity = ?, updated_by = ?, updated_at = CURRENT_TIMESTAMP"
                    " WHERE location_id = ?",
                    (v["location_code"], v["name"], v["location_type"], v["capacity"],
                     self.actor_id, location_id))
        except sqlite3.IntegrityError:
            raise ValidationError({"location_code": "Another location already has this code."})
        return self.get(location_id)

    def delete(self, location_id: int) -> str:
        """Delete an empty location. Returns 'deleted', or 'archived' when emptied batches
        still refer to it, so their history keeps its location."""
        location = self.get(location_id)
        if not location.can_be_deleted():
            raise RuleViolation(f"{location.location_code} still stores "
                                f"{location.stocked_quantity:g} unit(s) and cannot be deleted.")
        with self.conn:
            if location.batch_count:
                self.conn.execute(
                    "UPDATE storage_location SET is_active = 0, updated_by = ?,"
                    " updated_at = CURRENT_TIMESTAMP WHERE location_id = ?",
                    (self.actor_id, location_id))
                return "archived"
            self.conn.execute("DELETE FROM storage_location WHERE location_id = ?",
                              (location_id,))
        return "deleted"
