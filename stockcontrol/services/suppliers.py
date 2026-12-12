"""US-07: suppliers (T-14)."""
from __future__ import annotations

import sqlite3

from ..domain import Supplier
from ..validation import EMAIL_PATTERN, FormReader, NotFound, RuleViolation, ValidationError
from . import Service

_SELECT = """
SELECT s.*,
       (SELECT COUNT(*) FROM purchase_order o WHERE o.supplier_id = s.supplier_id) AS po_count,
       (SELECT COUNT(*) FROM supply_agreement a WHERE a.supplier_id = s.supplier_id) AS sa_count
FROM supplier s
"""

PHONE_PATTERN = r"\+?[0-9 ()\-]{7,20}"
TAX_NUMBER_PATTERN = r"\d{10,11}"  # VKN (10 digits) or TCKN (11 digits)


def _supplier(row) -> Supplier:
    return Supplier(supplier_id=row["supplier_id"], company_name=row["company_name"],
                    contact_person=row["contact_person"], phone_number=row["phone_number"],
                    email=row["email"], address=row["address"], tax_number=row["tax_number"],
                    purchase_order_count=row["po_count"], agreement_count=row["sa_count"])


class SupplierService(Service):
    def all(self) -> list[Supplier]:
        return [_supplier(r) for r in self.conn.execute(_SELECT + " ORDER BY s.company_name")]

    def get(self, supplier_id: int) -> Supplier:
        row = self.conn.execute(_SELECT + " WHERE s.supplier_id = ?", (supplier_id,)).fetchone()
        if row is None:
            raise NotFound(f"Supplier {supplier_id} does not exist.")
        return _supplier(row)

    def _read(self, data, supplier_id: int | None = None) -> dict:
        form = FormReader(data)
        values = {
            "company_name": form.text("company_name", "Company name", required=True, max_len=100),
            "contact_person": form.text("contact_person", "Contact person", max_len=80),
            "phone_number": form.text("phone_number", "Phone number", required=True, max_len=20,
                                      pattern=PHONE_PATTERN,
                                      pattern_message="Enter a phone number of 7 to 20 digits."),
            "email": form.text("email", "E-mail", max_len=120, pattern=EMAIL_PATTERN,
                               pattern_message="Enter a valid e-mail address, such as "
                                               "orders@example.com."),
            "address": form.text("address", "Address", max_len=250),
            "tax_number": form.text("tax_number", "Tax number", required=True, max_len=11,
                                    pattern=TAX_NUMBER_PATTERN,
                                    pattern_message="A tax number has 10 or 11 digits."),
        }
        if values["tax_number"]:
            row = self.conn.execute("SELECT supplier_id FROM supplier WHERE tax_number = ?",
                                    (values["tax_number"],)).fetchone()
            if row and row["supplier_id"] != supplier_id:
                form.add("tax_number", "Another supplier already has this tax number.")
        form.raise_if_errors()
        return values

    def create(self, data) -> Supplier:
        v = self._read(data)
        try:
            with self.conn:
                cursor = self.conn.execute(
                    "INSERT INTO supplier (company_name, contact_person, phone_number, email,"
                    " address, tax_number, created_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (v["company_name"], v["contact_person"], v["phone_number"], v["email"],
                     v["address"], v["tax_number"], self.actor_id))
        except sqlite3.IntegrityError:  # a parallel save took the tax number first
            raise ValidationError({"tax_number": "Another supplier already has this tax number."})
        return self.get(cursor.lastrowid)

    def update(self, supplier_id: int, data) -> Supplier:
        self.get(supplier_id)
        v = self._read(data, supplier_id)
        try:
            with self.conn:
                self.conn.execute(
                    "UPDATE supplier SET company_name = ?, contact_person = ?, phone_number = ?,"
                    " email = ?, address = ?, tax_number = ?, updated_by = ?,"
                    " updated_at = CURRENT_TIMESTAMP WHERE supplier_id = ?",
                    (v["company_name"], v["contact_person"], v["phone_number"], v["email"],
                     v["address"], v["tax_number"], self.actor_id, supplier_id))
        except sqlite3.IntegrityError:
            raise ValidationError({"tax_number": "Another supplier already has this tax number."})
        return self.get(supplier_id)

    def delete(self, supplier_id: int) -> None:
        supplier = self.get(supplier_id)
        if supplier.purchase_order_count:
            raise RuleViolation(f"{supplier.company_name} already has purchase orders "
                                "and cannot be deleted.")
        if supplier.agreement_count:
            raise RuleViolation(f"{supplier.company_name} still supplies "
                                f"{supplier.agreement_count} product(s). Remove its supply "
                                "agreements first.")
        with self.conn:
            self.conn.execute("DELETE FROM supplier WHERE supplier_id = ?", (supplier_id,))
