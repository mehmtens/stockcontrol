"""Shared fixtures (T-02): every test gets its own temporary database, migrated and seeded
with one account per role, and a fake clock for the idle-timeout tests."""
from __future__ import annotations

import secrets
from typing import NamedTuple

import pytest

from stockcontrol import create_app
from stockcontrol.db import get_db
from stockcontrol.services import (CategoryService, ProductService, PurchaseOrderService,
                                   StorageLocationService, SupplierService, store_date)
from stockcontrol.services.auth import SEED_ACCOUNTS, seed_accounts

PASSWORDS = {employee_id: password for employee_id, _f, _l, _r, password in SEED_ACCOUNTS}
CLERK, MANAGER, CASHIER = "C001", "M001", "K001"
START = 1_790_000_000.0
TODAY = store_date(START)  # the calendar day of the fake clock: 2026-09-21


class FakeClock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> float:
        return self.now

    def advance(self, minutes: float) -> None:
        self.now += minutes * 60


class Browser:
    """A test client that sends the session's CSRF token with every form, like a real page."""

    def __init__(self, client) -> None:
        self.client = client

    def token(self) -> str:
        with self.client.session_transaction() as session:
            session.setdefault("csrf_token", secrets.token_urlsafe(16))
            return session["csrf_token"]

    def get(self, url: str, **kwargs):
        return self.client.get(url, **kwargs)

    def post(self, url: str, data: dict | None = None, **kwargs):
        form = {"csrf_token": self.token(), **(data or {})}
        return self.client.post(url, data=form, **kwargs)

    def login(self, employee_id: str, password: str | None = None):
        return self.post("/login", {"employee_id": employee_id,
                                    "password": password or PASSWORDS[employee_id]})


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def app(tmp_path, clock):
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret",
                      "DATABASE": str(tmp_path / "test.sqlite3"), "CLOCK": clock})
    with app.app_context():
        seed_accounts(get_db())
    return app


@pytest.fixture
def conn(app):
    with app.app_context():
        yield get_db()


def _browser(app, employee_id: str | None) -> Browser:
    browser = Browser(app.test_client())
    if employee_id:
        assert browser.login(employee_id).status_code == 302
    return browser


@pytest.fixture
def anonymous(app) -> Browser:
    return _browser(app, None)


@pytest.fixture
def clerk(app) -> Browser:
    return _browser(app, CLERK)


@pytest.fixture
def manager(app) -> Browser:
    return _browser(app, MANAGER)


@pytest.fixture
def cashier(app) -> Browser:
    return _browser(app, CASHIER)


# ---- Test data built directly through the services, acting as the seeded clerk ----

class Purchasing(NamedTuple):
    supplier_id: int
    milk: int
    rice: int
    tea: int


class Data:
    def __init__(self, conn) -> None:
        self.conn = conn

    def category(self, name: str = "Dairy", parent_id: int | None = None):
        return CategoryService(self.conn, CLERK).create(
            {"name": name, "description": f"{name} products",
             "parent_id": str(parent_id or "")})

    def supplier(self, name: str = "Ege Süt A.Ş.", tax_number: str = "1234567890"):
        return SupplierService(self.conn, CLERK).create(
            {"company_name": name, "contact_person": "Ayşe Demir",
             "phone_number": "+90 256 555 01 01", "email": "orders@egesut.example",
             "address": "Efeler, Aydın", "tax_number": tax_number})

    def product(self, category, supplier, **overrides):
        form = {**product_form(category.category_id, supplier.supplier_id), **overrides}
        return ProductService(self.conn, CLERK).create(form)

    def location(self, code: str = "CR-1", location_type: str = "cold room"):
        return StorageLocationService(self.conn, CLERK).create(
            {"location_code": code, "name": f"Location {code}", "location_type": location_type,
             "capacity": "500"})

    def batch(self, product_id: int, location_id: int, quantity: float, number: str = "B-1",
              expiry: str | None = "2026-12-31"):
        """A batch with a given remaining quantity, behind a closed order and its receipt."""
        supplier_id, cost = self.conn.execute(
            "SELECT supplier_id, supply_price_kurus FROM supply_agreement WHERE product_id = ?",
            (product_id,)).fetchone()
        with self.conn:
            order_id = self.conn.execute(
                "INSERT INTO purchase_order (order_number, supplier_id, order_date,"
                " expected_delivery_date, status, prepared_by, approved_by, sent_by)"
                " VALUES (?, ?, '2026-09-01', '2026-09-03', 'CLOSED', ?, ?, ?)",
                (f"PO-{number}", supplier_id, CLERK, MANAGER, CLERK)).lastrowid
            line_id = self.conn.execute(
                "INSERT INTO purchase_order_line (order_id, product_id, quantity_ordered,"
                " unit_cost_kurus) VALUES (?, ?, ?, ?)",
                (order_id, product_id, quantity or 1, cost)).lastrowid
            receipt_id = self.conn.execute(
                "INSERT INTO goods_receipt (receipt_number, order_id, received_date,"
                " delivery_note_number, recorded_by) VALUES (?, ?, '2026-09-03', 'DN', ?)",
                (f"GR-{number}", order_id, CLERK)).lastrowid
            receipt_line_id = self.conn.execute(
                "INSERT INTO goods_receipt_line (receipt_id, order_line_id, quantity_received,"
                " unit_cost_kurus) VALUES (?, ?, ?, ?)",
                (receipt_id, line_id, quantity or 1, cost)).lastrowid
            self.conn.execute(
                "INSERT INTO stock_batch (batch_number, product_id, location_id,"
                " receipt_line_id, expiration_date, remaining_quantity)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (number, product_id, location_id, receipt_line_id, expiry, quantity))

    def purchase_order(self, supplier_id: int, number: str = "PO-0001"):
        with self.conn:
            self.conn.execute(
                "INSERT INTO purchase_order (order_number, supplier_id, order_date,"
                " expected_delivery_date, prepared_by)"
                " VALUES (?, ?, '2026-11-20', '2026-11-22', ?)", (number, supplier_id, CLERK))

    def purchasing(self) -> "Purchasing":
        """Milk (perishable, 27.50, 2 days) and rice (89.90, 5 days) from one supplier, and
        tea from another supplier."""
        category, supplier = self.category(), self.supplier()
        other = self.supplier("Aydın Gıda Ltd.", "9876543210")
        milk = self.product(category, supplier)
        rice = self.product(category, supplier, product_code="DRY-0001", barcode="8690000000024",
                            name="Rice 2 kg", is_perishable="", supply_price="89.90",
                            lead_time_days="5")
        tea = self.product(category, other, product_code="DRY-0002", barcode="8690000000031",
                           name="Black tea 1 kg", is_perishable="", supply_price="150.00")
        return Purchasing(supplier.supplier_id, milk.product_id, rice.product_id, tea.product_id)

    def order(self, supplier_id: int, quantities: dict[int, str], **fields):
        """A Draft order prepared by the clerk."""
        form = {f"quantity_{product_id}": q for product_id, q in quantities.items()}
        return PurchaseOrderService(self.conn, CLERK, TODAY).create(supplier_id,
                                                                    {**form, **fields})

    def approve(self, order):
        return PurchaseOrderService(self.conn, MANAGER, TODAY).approve(
            order.order_id, {"version": str(order.version)})

    def send(self, order):
        """Approve the draft and mark it as sent."""
        order = self.approve(order)
        return PurchaseOrderService(self.conn, CLERK, TODAY).mark_sent(
            order.order_id, {"version": str(order.version)})

    def count(self, table: str) -> int:
        return self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def product_form(category_id: int, supplier_id: int) -> dict:
    return {"product_code": "DAI-0001", "barcode": "8690000000017", "name": "Whole milk 1 L",
            "brand": "Ege", "category_id": str(category_id), "unit_of_measure": "piece",
            "unit_price": "34.90", "vat_rate": "1", "reorder_level": "24",
            "is_perishable": "1", "supplier_id": str(supplier_id),
            "supplier_product_code": "EGE-M1L", "supply_price": "27.50", "lead_time_days": "2"}


@pytest.fixture
def data(conn) -> Data:
    return Data(conn)
