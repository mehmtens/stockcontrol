"""US-20: record a goods receipt (T-38)."""
import pytest
from conftest import CLERK, TODAY


@pytest.fixture
def sent(data):
    """A sent order for 10 pieces of milk, and a cold room to put them in."""
    p = data.purchasing()
    data.location("CR-1")
    return data.send(data.order(p.supplier_id, {p.milk: "10"}))


def form(order, *quantities, note="DN-1", **extra) -> dict:
    values = {"delivery_note_number": note, "received_date": TODAY.isoformat()}
    for line, quantity in zip(order.lines, quantities):
        values.update({f"quantity_{line.order_line_id}": quantity,
                       f"location_{line.order_line_id}": "1",
                       f"expiration_date_{line.order_line_id}": "2026-10-10"})
    return {**values, **extra}


def receive(browser, order, *quantities, **extra):
    return browser.post(f"/orders/{order.order_id}/receipts/new",
                        form(order, *quantities, **extra))


def status(data) -> str:
    return data.conn.execute("SELECT status FROM purchase_order").fetchone()[0]


def test_receipt_stores_number_date_delivery_note_clerk_and_copied_cost(clerk, data, sent):
    assert receive(clerk, sent, "10").status_code == 302
    receipt = data.conn.execute("SELECT * FROM goods_receipt").fetchone()
    assert (receipt["receipt_number"], receipt["received_date"],
            receipt["delivery_note_number"], receipt["recorded_by"]) \
        == (f"GR-{TODAY.year}-0001", TODAY.isoformat(), "DN-1", CLERK)
    line = data.conn.execute("SELECT * FROM goods_receipt_line").fetchone()
    assert (line["order_line_id"], line["quantity_received"], line["unit_cost_kurus"]) \
        == (sent.lines[0].order_line_id, 10, 2750)


@pytest.mark.parametrize("step", ["draft", "approved"])
def test_goods_cannot_be_received_before_the_order_is_sent(clerk, data, step):
    p = data.purchasing()
    data.location()
    order = data.order(p.supplier_id, {p.milk: "10"})
    if step == "approved":
        data.approve(order)
    assert clerk.get(f"/orders/{order.order_id}/receipts/new").status_code == 409
    assert receive(clerk, order, "10").status_code == 409
    assert data.count("goods_receipt") == 0


def test_partial_delivery_then_the_rest_closes_the_order(clerk, data, sent):
    receive(clerk, sent, "4")
    assert status(data) == "PARTIALLY_RECEIVED"
    receive(clerk, sent, "6", note="DN-2")
    assert status(data) == "CLOSED"
    assert receive(clerk, sent, "1", note="DN-3").status_code == 409  # closed is closed
    assert data.count("goods_receipt") == 2


def test_order_closes_only_when_every_line_is_complete(clerk, data):
    p = data.purchasing()
    data.location()
    order = data.send(data.order(p.supplier_id, {p.milk: "10", p.rice: "5"}))
    receive(clerk, order, "10", "")
    assert status(data) == "PARTIALLY_RECEIVED"
    receive(clerk, order, "", "5", note="DN-2")
    assert status(data) == "CLOSED"


def test_over_delivery_shows_the_excess_and_saves_nothing(clerk, data, sent):
    response = receive(clerk, sent, "12")
    page = response.get_data(as_text=True)
    assert response.status_code == 409
    assert "10 outstanding, 2 over" in page
    assert 'value="12"' in page  # the typed quantity is kept
    assert (data.count("goods_receipt"), data.count("stock_batch"), status(data)) \
        == (0, 0, "SENT")


def test_confirmed_over_delivery_of_12_against_10_is_saved_in_full(clerk, data, sent):
    line_id = sent.lines[0].order_line_id
    assert receive(clerk, sent, "12", confirmed_excess=f"{line_id}:2").status_code == 302
    assert data.conn.execute("SELECT remaining_quantity FROM stock_batch").fetchone()[0] == 12
    assert status(data) == "CLOSED"
    page = clerk.get(f"/orders/{sent.order_id}").get_data(as_text=True)
    assert '<td class="num">12</td>\n      <td class="num">0</td>' in page  # none outstanding


def test_confirmation_counts_only_for_the_excess_that_was_shown(clerk, data, sent):
    line_id = sent.lines[0].order_line_id
    assert receive(clerk, sent, "20", confirmed_excess=f"{line_id}:2").status_code == 409
    assert data.count("goods_receipt") == 0


@pytest.mark.parametrize("quantity", ["0", "-1", "2.5", "x"])
def test_received_quantity_must_be_valid(clerk, data, sent, quantity):
    assert receive(clerk, sent, quantity).status_code == 400
    assert data.count("goods_receipt") == 0


def test_line_of_another_order_is_rejected(clerk, data, sent):
    p = sent.lines[0].product_id
    other = data.send(data.order(sent.supplier_id, {p: "3"}))
    assert receive(clerk, sent, "1", **{f"quantity_{other.lines[0].order_line_id}": "3"}) \
        .status_code == 400
    assert data.count("goods_receipt") == 0


def test_delivery_note_and_date_are_checked(clerk, data, sent):
    assert "Delivery note number is required." in \
        receive(clerk, sent, "4", note="").get_data(as_text=True)
    for wrong in ("2026-09-22", "2026-09-20", ""):  # future, before the order, missing
        assert receive(clerk, sent, "4", received_date=wrong).status_code == 400
    assert data.count("goods_receipt") == 0


def test_the_same_delivery_note_is_not_recorded_twice(clerk, data, sent):
    receive(clerk, sent, "4")
    response = receive(clerk, sent, "4")  # the form was sent twice
    assert response.status_code == 400
    assert "already recorded for the order" in response.get_data(as_text=True)
    assert data.count("stock_batch") == 1


def test_only_the_clerk_records_receipts(manager, cashier, data, sent):
    assert receive(manager, sent, "10").status_code == 403
    assert receive(cashier, sent, "10").status_code == 403
    assert data.count("goods_receipt") == 0
