"""US-20 and US-21: goods receipts and the batch every received line creates (T-36, T-39)."""
from __future__ import annotations

import re

from ..domain import (GoodsReceipt, GoodsReceiptLine, OrderStatus, PurchaseOrder,
                      PurchaseOrderLine, StockBatch, UnitOfMeasure, exact_quantity)
from ..validation import FormReader, NotFound, RuleViolation
from . import Service
from .orders import PurchaseOrderService

_SELECT = """
SELECT r.*, o.order_number, s.company_name,
       e.first_name || ' ' || e.last_name AS recorded_by_name
FROM goods_receipt r
JOIN purchase_order o ON o.order_id = r.order_id
JOIN supplier s ON s.supplier_id = o.supplier_id
JOIN employee e ON e.employee_id = r.recorded_by
"""

_SELECT_LINES = """
SELECT l.*, p.name AS product_name, p.unit_of_measure,
       b.batch_id, b.batch_number, b.product_id, b.location_id, b.expiration_date,
       b.remaining_quantity, sl.location_code
FROM goods_receipt_line l
JOIN stock_batch b ON b.receipt_line_id = l.receipt_line_id
JOIN product p ON p.product_id = b.product_id
JOIN storage_location sl ON sl.location_id = b.location_id
"""

_LINE_FIELD = re.compile(r"quantity_([0-9]+)")


class OverDelivery(RuleViolation):
    """More arrived than was outstanding. The clerk must confirm exactly this excess."""

    def __init__(self, excess: dict[int, float]):
        self.excess = excess  # order_line_id -> units above the outstanding quantity
        super().__init__("The delivery is larger than the outstanding quantity. "
                         "Check the excess and confirm it to save the receipt.")

    @property
    def confirmation(self) -> str:
        return ";".join(f"{line_id}:{units:g}" for line_id, units in sorted(self.excess.items()))


def _line(row) -> GoodsReceiptLine:
    batch = StockBatch(batch_id=row["batch_id"], batch_number=row["batch_number"],
                       product_id=row["product_id"], location_id=row["location_id"],
                       receipt_line_id=row["receipt_line_id"],
                       expiration_date=row["expiration_date"],
                       remaining_quantity=row["remaining_quantity"],
                       location_code=row["location_code"])
    return GoodsReceiptLine(receipt_line_id=row["receipt_line_id"],
                            receipt_id=row["receipt_id"], order_line_id=row["order_line_id"],
                            quantity_received=row["quantity_received"],
                            unit_cost_kurus=row["unit_cost_kurus"], batch=batch,
                            product_name=row["product_name"],
                            unit_of_measure=UnitOfMeasure(row["unit_of_measure"]))


def _receipt(row, lines: list[GoodsReceiptLine]) -> GoodsReceipt:
    return GoodsReceipt(receipt_id=row["receipt_id"], receipt_number=row["receipt_number"],
                        order_id=row["order_id"], received_date=row["received_date"],
                        delivery_note_number=row["delivery_note_number"],
                        recorded_by=row["recorded_by"], order_number=row["order_number"],
                        supplier_name=row["company_name"],
                        recorded_by_name=row["recorded_by_name"], lines=lines)


class GoodsReceiptService(Service):
    def for_order(self, order_id: int) -> list[GoodsReceipt]:
        rows = self.conn.execute(_SELECT + " WHERE r.order_id = ? ORDER BY r.receipt_id",
                                 (order_id,)).fetchall()
        return [_receipt(r, self._lines(r["receipt_id"])) for r in rows]

    def get(self, receipt_id: int) -> GoodsReceipt:
        row = self.conn.execute(_SELECT + " WHERE r.receipt_id = ?", (receipt_id,)).fetchone()
        if row is None:
            raise NotFound(f"Goods receipt {receipt_id} does not exist.")
        return _receipt(row, self._lines(receipt_id))

    def _lines(self, receipt_id: int) -> list[GoodsReceiptLine]:
        rows = self.conn.execute(
            _SELECT_LINES + " WHERE l.receipt_id = ? ORDER BY l.receipt_line_id", (receipt_id,))
        return [_line(r) for r in rows]

    def record(self, order_id: int, data) -> GoodsReceipt:
        """Save the receipt, its lines, one batch per line and the new order status in one
        transaction, or save nothing."""
        with self._transaction():
            order = PurchaseOrderService(self.conn).get(order_id)
            if not order.can_be_received():
                raise RuleViolation(f"{order.order_number} is {order.status.label.lower()}. "
                                    "Goods can be received only for a sent or partially "
                                    "received order.")
            header, received = self._read(data, order)
            excess = {line.order_line_id: exact_quantity(quantity - line.outstanding_quantity)
                      for line, quantity, _location, _expiry in received
                      if quantity > line.outstanding_quantity}
            if excess:
                question = OverDelivery(excess)
                if data.get("confirmed_excess") != question.confirmation:
                    raise question
            receipt_id = self._insert(order, header, received)
            self._update_order_status(order, received)
        return self.get(receipt_id)

    def _read(self, data, order: PurchaseOrder):
        form = FormReader(data)
        header = {"delivery_note_number": form.text("delivery_note_number",
                                                    "Delivery note number", required=True,
                                                    max_len=40),
                  "received_date": form.iso_date("received_date", "Received date")}
        received_date = header["received_date"]
        if received_date and received_date > self.today.isoformat():
            form.add("received_date", "Received date cannot be in the future.")
        if received_date and received_date < order.order_date:
            form.add("received_date", "Received date cannot be before the order date.")
        if header["delivery_note_number"] and self.conn.execute(
                "SELECT 1 FROM goods_receipt WHERE order_id = ? AND delivery_note_number = ?",
                (order.order_id, header["delivery_note_number"])).fetchone():
            form.add("delivery_note_number",
                     "This delivery note is already recorded for the order.")
        by_id = {line.order_line_id: line for line in order.lines}
        received = []
        for name in data:
            match = _LINE_FIELD.fullmatch(name)
            if not match or not (data.get(name) or "").strip():
                continue
            line = by_id.get(int(match.group(1)))
            if line is None:
                form.add("_form", "A received line does not belong to this order.")
                continue
            received.append((line, *self._read_line(form, name, line, received_date)))
        if not received and not form.errors:
            form.add("_form", "Enter the received quantity of at least one line.")
        form.raise_if_errors()
        return header, received

    def _read_line(self, form: FormReader, name: str, line: PurchaseOrderLine,
                   received_date: str | None):
        """Quantity, storage location and expiration date of one received line (US-21)."""
        quantity = form.positive_quantity(name, "Quantity",
                                          whole=line.unit_of_measure is UnitOfMeasure.PIECE)
        location_id = form.reference(f"location_{line.order_line_id}", "Storage location",
                                     self._is_active_location)
        expiry_field = f"expiration_date_{line.order_line_id}"
        perishable = self.conn.execute("SELECT is_perishable FROM product WHERE product_id = ?",
                                       (line.product_id,)).fetchone()[0]
        expiry = form.iso_date(expiry_field, "Expiration date", required=bool(perishable))  # R2
        if expiry and received_date and expiry < received_date:
            form.add(expiry_field, "The goods had already expired when they arrived.")
        return quantity, location_id, expiry

    def _is_active_location(self, location_id: int) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM storage_location WHERE location_id = ? AND is_active = 1",
            (location_id,)).fetchone() is not None

    def _insert(self, order: PurchaseOrder, header: dict, received) -> int:
        number = self._next_number("GR", "goods_receipt", "receipt_number")
        receipt_id = self.conn.execute(
            "INSERT INTO goods_receipt (receipt_number, order_id, received_date,"
            " delivery_note_number, recorded_by) VALUES (?, ?, ?, ?, ?)",
            (number, order.order_id, header["received_date"], header["delivery_note_number"],
             self.actor_id)).lastrowid
        for position, (line, quantity, location_id, expiry) in enumerate(received, start=1):
            receipt_line_id = self.conn.execute(
                "INSERT INTO goods_receipt_line (receipt_id, order_line_id, quantity_received,"
                " unit_cost_kurus) VALUES (?, ?, ?, ?)",
                (receipt_id, line.order_line_id, quantity, line.unit_cost_kurus)).lastrowid
            self._create_batch(number.replace("GR", "B", 1) + f"-{position:02d}", line,
                               receipt_line_id, quantity, location_id, expiry)
        return receipt_id

    def _create_batch(self, batch_number: str, line: PurchaseOrderLine, receipt_line_id: int,
                      quantity: float, location_id: int, expiry: str | None) -> None:
        """One received line creates one batch that starts at the received quantity (US-21)."""
        self.conn.execute(
            "INSERT INTO stock_batch (batch_number, product_id, location_id, receipt_line_id,"
            " expiration_date, remaining_quantity) VALUES (?, ?, ?, ?, ?, ?)",
            (batch_number, line.product_id, location_id, receipt_line_id, expiry, quantity))

    def _update_order_status(self, order: PurchaseOrder, received) -> None:
        """R8: Closed when every line has at least its ordered quantity."""
        arrived = {line.order_line_id: quantity for line, quantity, _l, _e in received}
        complete = all(arrived.get(line.order_line_id, 0) >= line.outstanding_quantity
                       for line in order.lines)
        status = OrderStatus.CLOSED if complete else OrderStatus.PARTIALLY_RECEIVED
        self.conn.execute(
            "UPDATE purchase_order SET status = ?, version = version + 1 WHERE order_id = ?",
            (status.value, order.order_id))
