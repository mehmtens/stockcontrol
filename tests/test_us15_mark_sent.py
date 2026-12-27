"""US-15: mark an order as sent (T-35)."""
import pytest
from conftest import CLERK


@pytest.fixture
def order(data):
    p = data.purchasing()
    return data.order(p.supplier_id, {p.milk: "10"})


def _row(data):
    return data.conn.execute("SELECT * FROM purchase_order").fetchone()


def test_clerk_marks_an_approved_order_as_sent(clerk, data, order):
    data.approve(order)
    response = clerk.post(f"/orders/{order.order_id}/send", {"version": "2"})
    assert response.status_code == 302
    assert (_row(data)["status"], _row(data)["sent_by"]) == ("SENT", CLERK)
    assert _row(data)["sent_at"]


def test_a_draft_order_cannot_be_sent(clerk, data, order):
    response = clerk.post(f"/orders/{order.order_id}/send", {"version": "1"})
    assert response.status_code == 409
    assert "Only an approved order can be marked as sent." in response.get_data(as_text=True)
    assert _row(data)["status"] == "DRAFT"


def test_a_sent_order_cannot_be_cancelled(manager, data, order):
    data.send(order)
    url = f"/orders/{order.order_id}/cancel"
    assert manager.get(url).status_code == 409
    assert manager.post(url, {"version": "3", "confirmed": "1"}).status_code == 409
    assert _row(data)["status"] == "SENT"


def test_a_sent_order_cannot_be_sent_again(clerk, data, order):
    data.send(order)
    assert clerk.post(f"/orders/{order.order_id}/send", {"version": "3"}).status_code == 409


def test_only_the_clerk_marks_an_order_as_sent(manager, cashier, data, order):
    data.approve(order)
    for browser in (manager, cashier):
        assert browser.post(f"/orders/{order.order_id}/send",
                            {"version": "2"}).status_code == 403
    assert _row(data)["status"] == "APPROVED"
