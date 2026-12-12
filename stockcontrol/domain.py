"""Domain classes of the Sprint 1 increment.

Each class refines a conceptual class of the Homework 01 domain model
(Employee, Category, Product, Supplier, SupplyAgreement, StorageLocation).
StockBatch is read here only to derive Product.quantity_on_hand; batches are
created by goods receipts in Sprint 2 (US-21).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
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


# Server-side permission table (US-01, T-07). A role gets nothing it is not given here.
ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.STORE_MANAGER: frozenset({Permission.VIEW_REFERENCE_DATA}),
    Role.STOCK_CLERK: frozenset({Permission.VIEW_REFERENCE_DATA,
                                 Permission.MANAGE_REFERENCE_DATA}),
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


VAT_RATES = (0, 1, 10, 20)  # percent


def kurus_to_money(kurus: int) -> Decimal:
    return (Decimal(kurus) / 100).quantize(Decimal("0.01"))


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
