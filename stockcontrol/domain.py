"""Domain classes of the increment (Sprint 1 and Sprint 2).

Each class refines a conceptual class of the Homework 01 domain model. The objects are
read-only snapshots: they answer questions about themselves, and only services change data.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum


class Role(str, Enum):
    """Every Employee is exactly one of three kinds (HW01 §2.1)."""

    STORE_MANAGER = "STORE_MANAGER"
    STOCK_CLERK = "STOCK_CLERK"
    CASHIER = "CASHIER"

    @property
    def label(self) -> str:
        return {"STORE_MANAGER": "Store Manager", "STOCK_CLERK": "Stock Clerk",
                "CASHIER": "Cashier"}[self.value]


class Permission(str, Enum):
    VIEW_REFERENCE_DATA = "view_reference_data"
    MANAGE_REFERENCE_DATA = "manage_reference_data"
    VIEW_ORDERS = "view_orders"
    PREPARE_ORDERS = "prepare_orders"
    APPROVE_ORDERS = "approve_orders"
    RECEIVE_GOODS = "receive_goods"
    VIEW_STOCK = "view_stock"


# Server-side permission table (US-01, T-07). A role gets nothing it is not given here.
ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.STORE_MANAGER: frozenset({Permission.VIEW_REFERENCE_DATA,
                                   Permission.VIEW_ORDERS,
                                   Permission.APPROVE_ORDERS,
                                   Permission.VIEW_STOCK}),
    Role.STOCK_CLERK: frozenset({Permission.VIEW_REFERENCE_DATA,
                                 Permission.MANAGE_REFERENCE_DATA,
                                 Permission.VIEW_ORDERS,
                                 Permission.PREPARE_ORDERS,
                                 Permission.RECEIVE_GOODS,
                                 Permission.VIEW_STOCK}),
    Role.CASHIER: frozenset(),
}


class UnitOfMeasure(str, Enum):
    PIECE = "piece"
    KILOGRAM = "kilogram"
    LITRE = "litre"


class LocationType(str, Enum):
    SHELF_AREA = "shelf area"
    WAREHOUSE = "warehouse"
    COLD_ROOM = "cold room"


class OrderStatus(str, Enum):
    """Life cycle of a purchase order (HW01 §2.5)."""

    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    SENT = "SENT"
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").capitalize()


VAT_RATES = (0, 1, 10, 20)  # percent


def kurus_to_money(kurus: int) -> Decimal:
    return (Decimal(kurus) / 100).quantize(Decimal("0.01"))


def exact_quantity(value: float) -> float:
    """Quantities have at most three decimals. Rounding every sum and difference keeps
    0.1 kg + 0.2 kg equal to 0.3 kg."""
    return round(value, 3)


@dataclass
class Employee:
    employee_id: str
    first_name: str
    last_name: str
    phone_number: str | None
    hire_date: str
    role: Role
    is_active: bool = True

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    def can(self, permission: Permission) -> bool:
        return self.is_active and permission in ROLE_PERMISSIONS[self.role]


@dataclass
class Category:
    category_id: int
    name: str
    description: str | None
    parent_id: int | None = None
    product_count: int = 0
    subcategory_count: int = 0

    def can_be_deleted(self) -> bool:
        return self.product_count == 0 and self.subcategory_count == 0


@dataclass
class Supplier:
    supplier_id: int
    company_name: str
    contact_person: str | None
    phone_number: str
    email: str | None
    address: str | None
    tax_number: str
    purchase_order_count: int = 0
    agreement_count: int = 0

    def can_be_deleted(self) -> bool:
        return self.purchase_order_count == 0 and self.agreement_count == 0


@dataclass
class Product:
    product_id: int
    product_code: str
    barcode: str
    name: str
    brand: str | None
    unit_of_measure: UnitOfMeasure
    unit_price_kurus: int
    vat_rate: int
    reorder_level: float
    is_perishable: bool
    category_id: int
    category_name: str = ""
    quantity_on_hand: float = 0.0  # derived: sum of remainingQuantity of its batches

    @property
    def unit_price(self) -> Decimal:
        return kurus_to_money(self.unit_price_kurus)

    def is_at_or_below_reorder_level(self) -> bool:
        return self.quantity_on_hand <= self.reorder_level


@dataclass
class SupplyAgreement:
    """Association class between Supplier and Product (HW01 §2.3)."""

    supplier_id: int
    product_id: int
    supplier_product_code: str
    supply_price_kurus: int
    lead_time_days: int
    supplier_name: str = ""
    product_name: str = ""
    product_code: str = ""

    @property
    def supply_price(self) -> Decimal:
        return kurus_to_money(self.supply_price_kurus)


@dataclass
class StorageLocation:
    location_id: int
    location_code: str
    name: str
    location_type: LocationType
    capacity: int
    is_active: bool = True
    stocked_quantity: float = 0.0
    batch_count: int = 0

    def can_be_deleted(self) -> bool:
        return self.stocked_quantity == 0


@dataclass
class PurchaseOrderLine:
    order_line_id: int
    order_id: int
    product_id: int
    quantity_ordered: float
    unit_cost_kurus: int
    product_name: str = ""
    product_code: str = ""
    unit_of_measure: UnitOfMeasure = UnitOfMeasure.PIECE
    quantity_received: float = 0.0  # derived: sum of its receipt lines

    @property
    def outstanding_quantity(self) -> float:
        """Ordered minus received so far, never below zero (US-20)."""
        return max(0.0, exact_quantity(self.quantity_ordered - self.quantity_received))

    @property
    def line_total_kurus(self) -> int:
        total = Decimal(str(self.quantity_ordered)) * self.unit_cost_kurus
        return int(total.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass
class PurchaseOrder:
    order_id: int
    order_number: str
    supplier_id: int
    order_date: str
    expected_delivery_date: str
    status: OrderStatus
    version: int
    prepared_by: str
    supplier_name: str = ""
    prepared_by_name: str = ""
    approved_by: str | None = None
    approved_by_name: str | None = None
    approved_at: str | None = None
    sent_by_name: str | None = None
    sent_at: str | None = None
    lines: list[PurchaseOrderLine] = field(default_factory=list)

    @property
    def total_cost_kurus(self) -> int:
        """Derived from the lines and never stored (HW01 §2.5)."""
        return sum(line.line_total_kurus for line in self.lines)

    def can_be_edited(self) -> bool:
        return self.status is OrderStatus.DRAFT

    def can_be_approved(self) -> bool:
        return self.status is OrderStatus.DRAFT

    def can_be_cancelled(self) -> bool:
        return self.status in (OrderStatus.DRAFT, OrderStatus.APPROVED)

    def can_be_sent(self) -> bool:
        return self.status is OrderStatus.APPROVED

    def can_be_received(self) -> bool:
        return self.status in (OrderStatus.SENT, OrderStatus.PARTIALLY_RECEIVED)


@dataclass
class StockBatch:
    """Units of one product that arrived together (HW01 §2.4)."""

    batch_id: int
    batch_number: str
    product_id: int
    location_id: int
    receipt_line_id: int
    expiration_date: str | None
    remaining_quantity: float
    location_code: str = ""

    def is_expired(self, today: date) -> bool:
        """Expired means past the expiration date; the date itself is still a selling day."""
        return self.expiration_date is not None and self.expiration_date < today.isoformat()


@dataclass
class GoodsReceiptLine:
    receipt_line_id: int
    receipt_id: int
    order_line_id: int
    quantity_received: float
    unit_cost_kurus: int  # copied from the order line
    batch: StockBatch  # every line creates exactly one batch
    product_name: str = ""
    unit_of_measure: UnitOfMeasure = UnitOfMeasure.PIECE


@dataclass
class GoodsReceipt:
    receipt_id: int
    receipt_number: str
    order_id: int
    received_date: str
    delivery_note_number: str
    recorded_by: str
    order_number: str = ""
    supplier_name: str = ""
    recorded_by_name: str = ""
    lines: list[GoodsReceiptLine] = field(default_factory=list)


@dataclass
class ProductStock:
    """The answer to "what is in stock and where" for one product (US-10)."""

    product: Product
    batches: list[StockBatch]

    @property
    def quantity_on_hand(self) -> float:
        return exact_quantity(sum(b.remaining_quantity for b in self.batches))

    def expired_quantity(self, today: date) -> float:
        return exact_quantity(sum(b.remaining_quantity for b in self.batches
                                  if b.is_expired(today)))
