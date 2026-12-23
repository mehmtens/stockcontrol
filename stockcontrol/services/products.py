"""US-06: products (T-17) and atomic creation with the first supply agreement (T-21)."""
from __future__ import annotations

import sqlite3

from ..domain import VAT_RATES, Product, UnitOfMeasure, exact_quantity
from ..validation import FormReader, NotFound, ValidationError
from . import Service
from .agreements import SupplyAgreementService, read_terms

# quantity_on_hand is derived from the product's batches and never stored (HW01 §2.2).
_SELECT = """
SELECT p.*, c.name AS category_name,
       COALESCE((SELECT SUM(b.remaining_quantity) FROM stock_batch b
                 WHERE b.product_id = p.product_id), 0) AS quantity_on_hand
FROM product p JOIN category c ON c.category_id = p.category_id
"""

PRODUCT_CODE_PATTERN = r"[A-Za-z0-9\-]{2,20}"
BARCODE_PATTERN = r"\d{8,14}"  # EAN-8, UPC-A, EAN-13 or GTIN-14

_DUPLICATE_MESSAGES = {
    "product_code": "Another product already has this product code.",
    "barcode": "Another product already has this barcode.",
}


def _product(row) -> Product:
    return Product(product_id=row["product_id"], product_code=row["product_code"],
                   barcode=row["barcode"], name=row["name"], brand=row["brand"],
                   unit_of_measure=UnitOfMeasure(row["unit_of_measure"]),
                   unit_price_kurus=row["unit_price_kurus"], vat_rate=row["vat_rate"],
                   reorder_level=row["reorder_level"], is_perishable=bool(row["is_perishable"]),
                   category_id=row["category_id"], category_name=row["category_name"],
                   quantity_on_hand=exact_quantity(row["quantity_on_hand"]))


class ProductService(Service):
    def search(self, term: str = "") -> list[Product]:
        """Find products by exact barcode or code, or by part of the name."""
        term = (term or "").strip()
        if not term:
            rows = self.conn.execute(_SELECT + " ORDER BY p.name")
        else:
            rows = self.conn.execute(
                _SELECT + " WHERE p.barcode = ? OR p.product_code = ? OR p.name LIKE ?"
                " ORDER BY p.name", (term, term.upper(), f"%{term}%"))
        return [_product(r) for r in rows]

    def get(self, product_id: int) -> Product:
        row = self.conn.execute(_SELECT + " WHERE p.product_id = ?", (product_id,)).fetchone()
        if row is None:
            raise NotFound(f"Product {product_id} does not exist.")
        return _product(row)

    def _read(self, form: FormReader, product_id: int | None = None) -> dict:
        values = {
            "product_code": form.text("product_code", "Product code", required=True,
                                      max_len=20, pattern=PRODUCT_CODE_PATTERN,
                                      pattern_message="Use 2 to 20 letters, digits or hyphens."),
            "barcode": form.text("barcode", "Barcode", required=True, max_len=14,
                                 pattern=BARCODE_PATTERN,
                                 pattern_message="A barcode has 8 to 14 digits."),
            "name": form.text("name", "Name", required=True, max_len=100),
            "brand": form.text("brand", "Brand", max_len=60),
            "category_id": form.reference("category_id", "Category",
                                          lambda i: self._exists("category", "category_id", i)),
            "unit_of_measure": form.choice("unit_of_measure", "Unit",
                                           [u.value for u in UnitOfMeasure]),
            "unit_price_kurus": form.money_kurus("unit_price", "Selling price"),
            "vat_rate": form.choice("vat_rate", "VAT rate", [str(r) for r in VAT_RATES]),
            "reorder_level": form.quantity("reorder_level", "Reorder level", minimum=0),
            "is_perishable": form.flag("is_perishable"),
        }
        if values["product_code"]:
            values["product_code"] = values["product_code"].upper()
        for column in ("product_code", "barcode"):  # R1: checked before saving
            if values[column]:
                row = self.conn.execute(f"SELECT product_id FROM product WHERE {column} = ?",
                                        (values[column],)).fetchone()
                if row and row["product_id"] != product_id:
                    form.add(column, _DUPLICATE_MESSAGES[column])
        if values["vat_rate"] is not None:
            values["vat_rate"] = int(values["vat_rate"])
        return values

    def create(self, data) -> Product:
        """Save a product together with its first supply agreement, or save nothing."""
        form = FormReader(data)
        values = self._read(form)
        supplier_id = form.reference("supplier_id", "Supplier",
                                     lambda i: self._exists("supplier", "supplier_id", i))
        terms = read_terms(form)
        form.raise_if_errors()
        try:
            with self.conn:  # one transaction: product and agreement, or neither
                cursor = self.conn.execute(
                    "INSERT INTO product (product_code, barcode, name, brand, unit_of_measure,"
                    " unit_price_kurus, vat_rate, reorder_level, is_perishable, category_id,"
                    " created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (values["product_code"], values["barcode"], values["name"], values["brand"],
                     values["unit_of_measure"], values["unit_price_kurus"], values["vat_rate"],
                     values["reorder_level"], int(values["is_perishable"]),
                     values["category_id"], self.actor_id))
                product_id = cursor.lastrowid
                SupplyAgreementService(self.conn, self.actor_id).insert(
                    supplier_id, product_id, terms)
        except sqlite3.IntegrityError as error:
            raise self._duplicate_error(error)
        return self.get(product_id)

    def update(self, product_id: int, data) -> Product:
        """Change the product's own fields. Its agreements are edited separately (US-08).
        A new selling price applies from now on; sale lines copy the price (R9, Sprint 3)."""
        self.get(product_id)
        form = FormReader(data)
        values = self._read(form, product_id)
        form.raise_if_errors()
        try:
            with self.conn:
                self.conn.execute(
                    "UPDATE product SET product_code = ?, barcode = ?, name = ?, brand = ?,"
                    " unit_of_measure = ?, unit_price_kurus = ?, vat_rate = ?, reorder_level = ?,"
                    " is_perishable = ?, category_id = ?, updated_by = ?,"
                    " updated_at = CURRENT_TIMESTAMP WHERE product_id = ?",
                    (values["product_code"], values["barcode"], values["name"], values["brand"],
                     values["unit_of_measure"], values["unit_price_kurus"], values["vat_rate"],
                     values["reorder_level"], int(values["is_perishable"]),
                     values["category_id"], self.actor_id, product_id))
        except sqlite3.IntegrityError as error:
            raise self._duplicate_error(error)
        return self.get(product_id)

    @staticmethod
    def _duplicate_error(error: sqlite3.IntegrityError) -> ValidationError:
        message = str(error)
        for column, text in _DUPLICATE_MESSAGES.items():
            if f"product.{column}" in message:
                return ValidationError({column: text})
        return ValidationError({"_form": "The product could not be saved. Check the fields "
                                         "and try again."})
