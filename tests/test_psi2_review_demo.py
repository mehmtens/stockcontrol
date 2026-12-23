"""PSI 2 review checks (Homework 02 §10), run end to end through the screens."""
from conftest import TODAY


def _receive(clerk, order_id, line_id, quantity, note, **extra):
    return clerk.post(f"/orders/{order_id}/receipts/new", {
        "delivery_note_number": note, "received_date": TODAY.isoformat(),
        f"quantity_{line_id}": quantity, f"location_{line_id}": "1",
        f"expiration_date_{line_id}": "2026-10-10", **extra})


def _status(data, order_id):
    return data.conn.execute("SELECT status FROM purchase_order WHERE order_id = ?",
                             (order_id,)).fetchone()[0]


def test_psi2_order_approve_dispatch_receive_and_see_the_batches(clerk, manager, data):
    p = data.purchasing()
    data.location("CR-1")
    for order_id in (1, 2):  # prepare, approve and dispatch two orders for 10
        assert clerk.post("/orders/new", {"supplier_id": p.supplier_id,
                                          f"quantity_{p.milk}": "10"}).status_code == 302
        assert manager.post(f"/orders/{order_id}/approve", {"version": "1"}).status_code == 302
        assert clerk.post(f"/orders/{order_id}/send", {"version": "2"}).status_code == 302

    # Receive 4 and then 6: Partially Received, then Closed; the two batches total 10.
    assert _receive(clerk, 1, 1, "4", "DN-1").status_code == 302
    assert _status(data, 1) == "PARTIALLY_RECEIVED"
    assert _receive(clerk, 1, 1, "6", "DN-2").status_code == 302
    assert _status(data, 1) == "CLOSED"
    page = manager.get("/stock/?q=8690000000017").get_data(as_text=True)
    assert "<b>10</b> piece on hand" in page
    assert f"B-{TODAY.year}-0001-01" in page and f"B-{TODAY.year}-0002-01" in page

    # 12 received against 10: explicit confirmation and an accurate stock balance.
    assert _receive(clerk, 2, 2, "12", "DN-3").status_code == 409
    assert "<b>10</b> piece on hand" in clerk.get("/stock/?q=milk").get_data(as_text=True)
    assert _receive(clerk, 2, 2, "12", "DN-3", confirmed_excess="2:2").status_code == 302
    assert _status(data, 2) == "CLOSED"
    assert "<b>22</b> piece on hand" in clerk.get("/stock/?q=milk").get_data(as_text=True)
