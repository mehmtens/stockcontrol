"""US-14: approve or cancel a purchase order (T-32)."""
import sqlite3

import pytest
from conftest import MANAGER


@pytest.fixture
def order(data):
    p = data.purchasing()
    return data.order(p.supplier_id, {p.milk: "10"})


def _row(data):
    return data.conn.execute("SELECT * FROM purchase_order").fetchone()


def test_manager_approves_a_draft_and_is_recorded(manager, data, order):
    response = manager.post(f"/orders/{order.order_id}/approve", {"version": order.version})
    assert response.status_code == 302
    row = _row(data)
    assert (row["status"], row["approved_by"]) == ("APPROVED", MANAGER)
    assert row["approved_at"]


@pytest.mark.parametrize("action", ["approve", "cancel"])
def test_server_rejects_other_roles(clerk, cashier, data, order, action):
    form = {"version": order.version, "confirmed": "1"}
    assert clerk.post(f"/orders/{order.order_id}/{action}", form).status_code == 403
    assert cashier.post(f"/orders/{order.order_id}/{action}", form).status_code == 403
    assert _row(data)["status"] == "DRAFT"


def test_approved_lines_can_no_longer_be_edited(clerk, data, order):
    data.approve(order)
    url = f"/orders/{order.order_id}/edit"
    assert clerk.get(url).status_code == 409
    product_id = order.lines[0].product_id
    response = clerk.post(url, {"version": "2", f"quantity_{product_id}": "99"})
    assert response.status_code == 409
    assert "can no longer be edited" in response.get_data(as_text=True)
    assert data.conn.execute("SELECT quantity_ordered FROM purchase_order_line"
                             ).fetchone()[0] == 10


def test_an_order_is_approved_only_once(manager, data, order):
    data.approve(order)
    response = manager.post(f"/orders/{order.order_id}/approve", {"version": "2"})
    assert response.status_code == 409
    assert "Only a draft order can be approved." in response.get_data(as_text=True)


def test_manager_cannot_approve_a_version_he_has_not_seen(clerk, manager, data, order):
    product_id = order.lines[0].product_id  # the clerk edits while the manager reads
    clerk.post(f"/orders/{order.order_id}/edit",
               {"version": order.version, f"quantity_{product_id}": "500"})
    response = manager.post(f"/orders/{order.order_id}/approve", {"version": order.version})
    assert response.status_code == 409
    assert "changed after you opened it" in response.get_data(as_text=True)
    assert _row(data)["status"] == "DRAFT"


def test_approval_checks_the_supply_agreements_again(clerk, manager, data, order):
    product_id = order.lines[0].product_id
    clerk.post(f"/products/{product_id}/agreements", {
        "supplier_id": "2", "supplier_product_code": "AG-1", "supply_price": "26.00",
        "lead_time_days": "1"})
    clerk.post(f"/products/{product_id}/agreements/{order.supplier_id}/delete")
    response = manager.post(f"/orders/{order.order_id}/approve", {"version": order.version})
    assert response.status_code == 409
    assert "no longer has a supply agreement" in response.get_data(as_text=True)


def test_cancelling_asks_for_confirmation(manager, data, order):
    url = f"/orders/{order.order_id}/cancel"
    assert "Yes, cancel the order" in manager.get(url).get_data(as_text=True)
    assert manager.post(url, {"version": order.version}).status_code == 200  # asks again
    assert _row(data)["status"] == "DRAFT"
    assert manager.post(url, {"version": order.version, "confirmed": "1"}).status_code == 302
    assert (_row(data)["status"], _row(data)["cancelled_by"]) == ("CANCELLED", MANAGER)


def test_an_approved_order_can_be_cancelled_and_stays_cancelled(manager, data, order):
    data.approve(order)
    url = f"/orders/{order.order_id}"
    assert manager.post(f"{url}/cancel", {"version": "2", "confirmed": "1"}).status_code == 302
    assert manager.post(f"{url}/approve", {"version": "3"}).status_code == 409
    assert manager.post(f"{url}/cancel", {"version": "3", "confirmed": "1"}).status_code == 409
    assert _row(data)["status"] == "CANCELLED"


def test_database_refuses_an_approved_order_without_an_approver(data, order):
    with pytest.raises(sqlite3.IntegrityError):
        data.conn.execute("UPDATE purchase_order SET status = 'APPROVED'")
    data.conn.rollback()
