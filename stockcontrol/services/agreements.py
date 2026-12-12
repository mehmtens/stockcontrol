"""US-08: supply agreements, the association class between Supplier and Product (T-21)."""
from __future__ import annotations

import sqlite3

from ..domain import SupplyAgreement
from ..validation import FormReader, NotFound, RuleViolation, ValidationError
from . import Service

_SELECT = """
SELECT a.*, s.company_name, p.name AS product_name, p.product_code
FROM supply_agreement a
JOIN supplier s ON s.supplier_id = a.supplier_id
JOIN product p ON p.product_id = a.product_id
"""


def _agreement(row) -> SupplyAgreement:
    return SupplyAgreement(supplier_id=row["supplier_id"], product_id=row["product_id"],
                           supplier_product_code=row["supplier_product_code"],
                           supply_price_kurus=row["supply_price_kurus"],
                           lead_time_days=row["lead_time_days"],
                           supplier_name=row["company_name"], product_name=row["product_name"],
                           product_code=row["product_code"])


def read_terms(form: FormReader) -> dict:
    """The three agreed terms, shared by the agreement form and the new-product form."""
    return {
        "supplier_product_code": form.text("supplier_product_code", "Supplier's product code",
                                           required=True, max_len=40),
        "supply_price_kurus": form.money_kurus("supply_price", "Supply price"),
        "lead_time_days": form.whole_number("lead_time_days", "Lead time", minimum=0),
    }


class SupplyAgreementService(Service):
    def for_product(self, product_id: int) -> list[SupplyAgreement]:
        rows = self.conn.execute(_SELECT + " WHERE a.product_id = ? ORDER BY s.company_name",
                                 (product_id,))
        return [_agreement(r) for r in rows]

    def for_supplier(self, supplier_id: int) -> list[SupplyAgreement]:
        rows = self.conn.execute(_SELECT + " WHERE a.supplier_id = ? ORDER BY p.name",
                                 (supplier_id,))
        return [_agreement(r) for r in rows]

    def get(self, supplier_id: int, product_id: int) -> SupplyAgreement:
        row = self.conn.execute(_SELECT + " WHERE a.supplier_id = ? AND a.product_id = ?",
                                (supplier_id, product_id)).fetchone()
        if row is None:
            raise NotFound("This supply agreement does not exist.")
        return _agreement(row)

    def exists(self, supplier_id: int, product_id: int) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM supply_agreement WHERE supplier_id = ? AND product_id = ?",
            (supplier_id, product_id)).fetchone() is not None

    def add(self, product_id: int, data) -> SupplyAgreement:
        if not self._exists("product", "product_id", product_id):
            raise NotFound(f"Product {product_id} does not exist.")
        form = FormReader(data)
        supplier_id = form.reference("supplier_id", "Supplier",
                                     lambda i: self._exists("supplier", "supplier_id", i))
        terms = read_terms(form)
        if supplier_id and self.exists(supplier_id, product_id):
            form.add("supplier_id", "This supplier already has an agreement for this product.")
        form.raise_if_errors()
        try:
            with self.conn:
                self.insert(supplier_id, product_id, terms)
        except sqlite3.IntegrityError:
            raise ValidationError(
                {"supplier_id": "This supplier already has an agreement for this product."})
        return self.get(supplier_id, product_id)

    def insert(self, supplier_id: int, product_id: int, terms: dict) -> None:
        """Insert without committing, so a caller can make it part of a larger transaction."""
        self.conn.execute(
            "INSERT INTO supply_agreement (supplier_id, product_id, supplier_product_code,"
            " supply_price_kurus, lead_time_days, created_by) VALUES (?, ?, ?, ?, ?, ?)",
            (supplier_id, product_id, terms["supplier_product_code"],
             terms["supply_price_kurus"], terms["lead_time_days"], self.actor_id))

    def update(self, supplier_id: int, product_id: int, data) -> SupplyAgreement:
        self.get(supplier_id, product_id)
        form = FormReader(data)
        terms = read_terms(form)
        form.raise_if_errors()
        with self.conn:
            self.conn.execute(
                "UPDATE supply_agreement SET supplier_product_code = ?, supply_price_kurus = ?,"
                " lead_time_days = ?, updated_by = ?, updated_at = CURRENT_TIMESTAMP"
                " WHERE supplier_id = ? AND product_id = ?",
                (terms["supplier_product_code"], terms["supply_price_kurus"],
                 terms["lead_time_days"], self.actor_id, supplier_id, product_id))
        return self.get(supplier_id, product_id)

    def remove(self, supplier_id: int, product_id: int) -> None:
        agreement = self.get(supplier_id, product_id)
        with self.conn:
            count = self.conn.execute(
                "SELECT COUNT(*) FROM supply_agreement WHERE product_id = ?",
                (product_id,)).fetchone()[0]
            if count <= 1:
                raise RuleViolation(f"{agreement.supplier_name} is the only supplier of "
                                    f"{agreement.product_name}. Add another supplier before "
                                    "removing this agreement.")
            self.conn.execute(
                "DELETE FROM supply_agreement WHERE supplier_id = ? AND product_id = ?",
                (supplier_id, product_id))
