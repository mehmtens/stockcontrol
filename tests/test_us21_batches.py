"""US-21: create a batch for every received line (T-41)."""
import sqlite3
import threading

import pytest
from conftest import CLERK, TODAY
from test_us20_goods_receipt import form, receive, status

from stockcontrol import db
from stockcontrol.services import GoodsReceiptService
from stockcontrol.validation import ValidationError


@pytest.fixture
def order(data):
    """A sent order with a perishable line (milk) and a line that does not expire (rice)."""
    p = data.purchasing()
    data.location("CR-1")
    data.location("WH-1", "warehouse")
    return data.send(data.order(p.supplier_id, {p.milk: "10", p.rice: "5"}))


def test_every_received_line_creates_one_batch(clerk, data, order):
    milk, rice = order.lines
    receive(clerk, order, "10", "5", **{f"location_{rice.order_line_id}": "2",
                                        f"expiration_date_{rice.order_line_id}": ""})
    rows = data.conn.execute(
        "SELECT b.*, l.order_line_id FROM stock_batch b"
        " JOIN goods_receipt_line l USING (receipt_line_id) ORDER BY batch_id").fetchall()
    assert [(r["batch_number"], r["order_line_id"], r["product_id"], r["location_id"],
             r["expiration_date"], r["remaining_quantity"]) for r in rows] == [
        (f"B-{TODAY.year}-0001-01", milk.order_line_id, milk.product_id, 1, "2026-10-10", 10),
        (f"B-{TODAY.year}-0001-02", rice.order_line_id, rice.product_id, 2, None, 5)]


def test_two_deliveries_of_one_product_stay_separate_batches(clerk, data, order):
    milk = order.lines[0]
    receive(clerk, order, "4")
    receive(clerk, order, "6", note="DN-2",
            **{f"expiration_date_{milk.order_line_id}": "2026-10-20"})
    rows = data.conn.execute("SELECT batch_number, expiration_date, remaining_quantity"
                             " FROM stock_batch ORDER BY batch_id").fetchall()
    assert [tuple(r) for r in rows] == [(f"B-{TODAY.year}-0001-01", "2026-10-10", 4),
                                        (f"B-{TODAY.year}-0002-01", "2026-10-20", 6)]


def test_perishable_product_needs_an_expiration_date(clerk, data, order):
    milk = order.lines[0]
    response = receive(clerk, order, "10", **{f"expiration_date_{milk.order_line_id}": ""})
    assert response.status_code == 400
    assert "Expiration date is required." in response.get_data(as_text=True)
    assert data.count("stock_batch") == 0


def test_goods_that_had_already_expired_are_rejected(clerk, data, order):
    milk = order.lines[0]
    response = receive(clerk, order, "10",
                       **{f"expiration_date_{milk.order_line_id}": "2026-09-20"})
    assert response.status_code == 400
    assert data.count("stock_batch") == 0


@pytest.mark.parametrize("location", ["", "99"])
def test_storage_location_is_required_and_must_exist(clerk, data, order, location):
    milk = order.lines[0]
    response = receive(clerk, order, "10", **{f"location_{milk.order_line_id}": location})
    assert response.status_code == 400
    assert data.count("goods_receipt") == 0


def test_archived_location_is_not_accepted(clerk, data, order):
    with data.conn:
        data.conn.execute("UPDATE storage_location SET is_active = 0 WHERE location_id = 1")
    assert receive(clerk, order, "10").status_code == 400


def test_one_invalid_line_saves_nothing(clerk, data, order):
    assert receive(clerk, order, "10", "wrong").status_code == 400
    assert (data.count("goods_receipt"), data.count("stock_batch"), status(data)) \
        == (0, 0, "SENT")


def test_failure_in_the_last_step_rolls_everything_back(data, order, monkeypatch):
    def fail(*_args):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(GoodsReceiptService, "_update_order_status", fail)
    with pytest.raises(sqlite3.OperationalError):
        GoodsReceiptService(data.conn, CLERK, TODAY).record(order.order_id, form(order, "10"))
    assert [data.count(t) for t in ("goods_receipt", "goods_receipt_line", "stock_batch")] \
        == [0, 0, 0]
    assert status(data) == "SENT"


def test_two_clerks_saving_the_same_delivery_record_it_once(app, data, order):
    """Both forms are sent at the same moment; the second sees the first one's receipt."""
    barrier, outcomes = threading.Barrier(2), []

    def save():
        conn = db.connect(app.config["DATABASE"])
        try:
            barrier.wait()
            GoodsReceiptService(conn, CLERK, TODAY).record(order.order_id, form(order, "10"))
            outcomes.append("saved")
        except ValidationError:
            outcomes.append("refused")
        finally:
            conn.close()

    threads = [threading.Thread(target=save) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["refused", "saved"]
    assert data.count("stock_batch") == 1


def test_quantity_on_hand_grows_with_the_batches(clerk, data, order):
    receive(clerk, order, "4")
    receive(clerk, order, "6", note="DN-2")
    page = clerk.get(f"/products/{order.lines[0].product_id}").get_data(as_text=True)
    assert "<b>10</b>" in page
