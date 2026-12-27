"""US-13, US-14 and US-15: purchase orders and their life cycle (T-27, T-30, T-33)."""
from __future__ import annotations

import re
from datetime import date, timedelta

from ..domain import (OrderStatus, PurchaseOrder, PurchaseOrderLine, SupplyAgreement,
                      UnitOfMeasure, exact_quantity)
from ..validation import FormReader, NotFound, RuleViolation
from . import Service
from .agreements import SupplyAgreementService

_SELECT = """
SELECT o.*, s.company_name,
       p.first_name || ' ' || p.last_name AS prepared_by_name,
       m.first_name || ' ' || m.last_name AS approved_by_name,
       c.first_name || ' ' || c.last_name AS sent_by_name
FROM purchase_order o
JOIN supplier s ON s.supplier_id = o.supplier_id
JOIN employee p ON p.employee_id = o.prepared_by
LEFT JOIN employee m ON m.employee_id = o.approved_by
LEFT JOIN employee c ON c.employee_id = o.sent_by
"""

_SELECT_LINES = """
SELECT l.*, p.name AS product_name, p.product_code, p.unit_of_measure,
       COALESCE((SELECT SUM(r.quantity_received) FROM goods_receipt_line r
                 WHERE r.order_line_id = l.order_line_id), 0) AS quantity_received
FROM purchase_order_line l
JOIN product p ON p.product_id = l.product_id
"""

_LINE_FIELD = re.compile(r"quantity_([0-9]+)")


def _line(row) -> PurchaseOrderLine:
    return PurchaseOrderLine(order_line_id=row["order_line_id"], order_id=row["order_id"],
                             product_id=row["product_id"],
                             quantity_ordered=row["quantity_ordered"],
                             unit_cost_kurus=row["unit_cost_kurus"],
                             product_name=row["product_name"], product_code=row["product_code"],
                             unit_of_measure=UnitOfMeasure(row["unit_of_measure"]),
                             quantity_received=exact_quantity(row["quantity_received"]))


def _order(row, lines: list[PurchaseOrderLine]) -> PurchaseOrder:
    return PurchaseOrder(order_id=row["order_id"], order_number=row["order_number"],
                         supplier_id=row["supplier_id"], order_date=row["order_date"],
                         expected_delivery_date=row["expected_delivery_date"],
                         status=OrderStatus(row["status"]), version=row["version"],
                         prepared_by=row["prepared_by"], supplier_name=row["company_name"],
                         prepared_by_name=row["prepared_by_name"],
                         approved_by=row["approved_by"],
                         approved_by_name=row["approved_by_name"],
                         approved_at=row["approved_at"],
                         sent_by_name=row["sent_by_name"], sent_at=row["sent_at"], lines=lines)


class PurchaseOrderService(Service):
    def all(self) -> list[PurchaseOrder]:
        lines: dict[int, list[PurchaseOrderLine]] = {}
        for row in self.conn.execute(_SELECT_LINES + " ORDER BY l.order_line_id"):
            lines.setdefault(row["order_id"], []).append(_line(row))
        rows = self.conn.execute(_SELECT + " ORDER BY o.order_id DESC")
        return [_order(r, lines.get(r["order_id"], [])) for r in rows]

    def get(self, order_id: int) -> PurchaseOrder:
        row = self.conn.execute(_SELECT + " WHERE o.order_id = ?", (order_id,)).fetchone()
        if row is None:
            raise NotFound(f"Purchase order {order_id} does not exist.")
        lines = self.conn.execute(
            _SELECT_LINES + " WHERE l.order_id = ? ORDER BY l.order_line_id", (order_id,))
        return _order(row, [_line(r) for r in lines])

    def _read(self, data, agreements: list[SupplyAgreement], order_date: date) -> dict:
        """One line for every product that has a quantity. R6: only the supplier's products."""
        form = FormReader(data)
        by_product = {a.product_id: a for a in agreements}
        units = dict(self.conn.execute("SELECT product_id, unit_of_measure FROM product"))
        lines = []
        for name in data:
            match = _LINE_FIELD.fullmatch(name)
            if not match or not (data.get(name) or "").strip():
                continue
            agreement = by_product.get(int(match.group(1)))
            if agreement is None:
                form.add("_form", "The chosen supplier has no supply agreement for one of the "
                                  "products (R6).")
                continue
            quantity = form.positive_quantity(
                name, "Quantity",
                whole=units[agreement.product_id] == UnitOfMeasure.PIECE.value)
            cost_field = f"unit_cost_{agreement.product_id}"
            cost = agreement.supply_price_kurus  # filled in from the agreement
            if (data.get(cost_field) or "").strip():
                cost = form.money_kurus(cost_field, "Unit cost")
            lines.append((agreement, quantity, cost))
        if not lines and not form.errors:
            form.add("_form", "Enter a quantity for at least one product.")
        expected = form.iso_date("expected_delivery_date", "Expected delivery date",
                                 required=False)
        if expected is None and "expected_delivery_date" not in form.errors and lines:
            longest = max(agreement.lead_time_days for agreement, _q, _c in lines)
            try:
                expected = (order_date + timedelta(days=longest)).isoformat()
            except OverflowError:
                form.add("expected_delivery_date", "Enter the expected delivery date.")
        if expected and expected < order_date.isoformat():
            form.add("expected_delivery_date",
                     "Expected delivery date cannot be before the order date.")
        form.raise_if_errors()
        return {"expected_delivery_date": expected,
                "lines": [(a.product_id, quantity, cost) for a, quantity, cost in lines]}

    def _insert_lines(self, order_id: int, lines) -> None:
        self.conn.executemany(
            "INSERT INTO purchase_order_line (order_id, product_id, quantity_ordered,"
            " unit_cost_kurus) VALUES (?, ?, ?, ?)", [(order_id, *line) for line in lines])

    def create(self, supplier_id: int, data) -> PurchaseOrder:
        """Save the order and its lines as a Draft, or save nothing."""
        if not self._exists("supplier", "supplier_id", supplier_id):
            raise NotFound(f"Supplier {supplier_id} does not exist.")
        with self._transaction():
            agreements = SupplyAgreementService(self.conn).for_supplier(supplier_id)
            v = self._read(data, agreements, self.today)
            cursor = self.conn.execute(
                "INSERT INTO purchase_order (order_number, supplier_id, order_date,"
                " expected_delivery_date, prepared_by) VALUES (?, ?, ?, ?, ?)",
                (self._next_number("PO", "purchase_order", "order_number"), supplier_id,
                 self.today.isoformat(), v["expected_delivery_date"], self.actor_id))
            self._insert_lines(cursor.lastrowid, v["lines"])
        return self.get(cursor.lastrowid)

    def update(self, order_id: int, data) -> PurchaseOrder:
        """Replace the lines of a Draft. The supplier, number, date and clerk stay."""
        with self._transaction():
            order = self.get(order_id)
            if not order.can_be_edited():
                raise RuleViolation(f"{order.order_number} is {order.status.label.lower()}: its "
                                    "lines, quantities and unit costs can no longer be edited.")
            self._check_version(order, data)
            agreements = SupplyAgreementService(self.conn).for_supplier(order.supplier_id)
            v = self._read(data, agreements, date.fromisoformat(order.order_date))
            self.conn.execute("DELETE FROM purchase_order_line WHERE order_id = ?", (order_id,))
            self._insert_lines(order_id, v["lines"])
            self.conn.execute(
                "UPDATE purchase_order SET expected_delivery_date = ?, version = version + 1,"
                " updated_by = ?, updated_at = CURRENT_TIMESTAMP WHERE order_id = ?",
                (v["expected_delivery_date"], self.actor_id, order_id))
        return self.get(order_id)

    @staticmethod
    def _check_version(order: PurchaseOrder, data) -> None:
        """Refuse a decision that was made on an older copy of the order."""
        if (data.get("version") or "") != str(order.version):
            raise RuleViolation(f"{order.order_number} changed after you opened it. Check the "
                                "current version and try again.")

    def approve(self, order_id: int, data) -> PurchaseOrder:
        """Draft -> Approved. Records the manager as the order's only approver (R7)."""
        with self._transaction():
            order = self.get(order_id)
            if not order.can_be_approved():
                raise RuleViolation(f"{order.order_number} is {order.status.label.lower()}. "
                                    "Only a draft order can be approved.")
            self._check_version(order, data)
            agreements = SupplyAgreementService(self.conn)
            for line in order.lines:  # an agreement may have been removed since the draft (R6)
                if not agreements.exists(order.supplier_id, line.product_id):
                    raise RuleViolation(f"{order.supplier_name} no longer has a supply agreement "
                                        f"for {line.product_name}. The clerk must change the "
                                        "draft first.")
            self.conn.execute(
                "UPDATE purchase_order SET status = 'APPROVED', approved_by = ?,"
                " approved_at = CURRENT_TIMESTAMP, version = version + 1 WHERE order_id = ?",
                (self.actor_id, order_id))
        return self.get(order_id)

    def cancel(self, order_id: int, data) -> PurchaseOrder:
        """Draft or Approved -> Cancelled, which is final."""
        with self._transaction():
            order = self.get(order_id)
            if not order.can_be_cancelled():
                raise RuleViolation(f"{order.order_number} is {order.status.label.lower()}. "
                                    "Only a draft or approved order can be cancelled.")
            self._check_version(order, data)
            self.conn.execute(
                "UPDATE purchase_order SET status = 'CANCELLED', cancelled_by = ?,"
                " cancelled_at = CURRENT_TIMESTAMP, version = version + 1 WHERE order_id = ?",
                (self.actor_id, order_id))
        return self.get(order_id)

    def mark_sent(self, order_id: int, data) -> PurchaseOrder:
        """Approved -> Sent, after the clerk passed the order to the supplier (R7)."""
        with self._transaction():
            order = self.get(order_id)
            if not order.can_be_sent():
                raise RuleViolation(f"{order.order_number} is {order.status.label.lower()}. "
                                    "Only an approved order can be marked as sent.")
            self._check_version(order, data)
            self.conn.execute(
                "UPDATE purchase_order SET status = 'SENT', sent_by = ?,"
                " sent_at = CURRENT_TIMESTAMP, version = version + 1 WHERE order_id = ?",
                (self.actor_id, order_id))
        return self.get(order_id)
