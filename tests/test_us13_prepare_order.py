"""US-13: prepare a purchase order (T-29)."""
import pytest
from conftest import CLERK, TODAY

NEW = "/orders/new"


def test_order_is_saved_as_a_draft_with_number_date_and_clerk(clerk, data):
    p = data.purchasing()
    response = clerk.post(NEW, {"supplier_id": p.supplier_id, f"quantity_{p.milk}": "10",
                                f"unit_cost_{p.milk}": "27.50"})
    assert response.status_code == 302
    order = data.conn.execute("SELECT * FROM purchase_order").fetchone()
    assert (order["order_number"], order["order_date"], order["status"], order["prepared_by"]) \
        == (f"PO-{TODAY.year}-0001", TODAY.isoformat(), "DRAFT", CLERK)
    line = data.conn.execute("SELECT * FROM purchase_order_line").fetchone()
    assert (line["product_id"], line["quantity_ordered"], line["unit_cost_kurus"]) \
        == (p.milk, 10, 2750)


def test_order_numbers_count_up(data):
    p = data.purchasing()
    numbers = [data.order(p.supplier_id, {p.milk: "1"}).order_number for _ in range(3)]
    assert numbers == [f"PO-{TODAY.year}-{n:04d}" for n in (1, 2, 3)]


def test_form_offers_only_products_of_the_chosen_supplier(clerk, data):
    p = data.purchasing()
    page = clerk.get(f"{NEW}?supplier_id={p.supplier_id}").get_data(as_text=True)
    assert "Whole milk 1 L" in page and "Rice 2 kg" in page
    assert "Black tea 1 kg" not in page
    assert 'value="27.50"' in page  # the unit cost starts at the agreement's supply price


def test_product_without_an_agreement_with_the_supplier_is_rejected(clerk, data):
    p = data.purchasing()
    response = clerk.post(NEW, {"supplier_id": p.supplier_id, f"quantity_{p.milk}": "10",
                                f"quantity_{p.tea}": "5"})
    assert response.status_code == 400
    assert "no supply agreement" in response.get_data(as_text=True)
    assert data.count("purchase_order") == 0


@pytest.mark.parametrize("quantity, message", [
    ("0", "Quantity must be above zero."), ("-3", "Quantity must be 0 or more."),
    ("ten", "Quantity must be a number."), ("1.5", "whole number of pieces")])
def test_quantity_must_be_valid(clerk, data, quantity, message):
    p = data.purchasing()
    response = clerk.post(NEW, {"supplier_id": p.supplier_id, f"quantity_{p.milk}": quantity})
    assert response.status_code == 400
    assert message in response.get_data(as_text=True)
    assert data.count("purchase_order") == 0


def test_order_needs_at_least_one_line(clerk, data):
    p = data.purchasing()
    response = clerk.post(NEW, {"supplier_id": p.supplier_id})
    assert response.status_code == 400
    assert "Enter a quantity for at least one product." in response.get_data(as_text=True)


def test_unit_cost_starts_at_the_supply_price_and_can_be_changed(data):
    p = data.purchasing()
    order = data.order(p.supplier_id, {p.milk: "10", p.rice: "2"},
                       **{f"unit_cost_{p.rice}": "85.00"})
    assert [line.unit_cost_kurus for line in order.lines] == [2750, 8500]


def test_a_later_price_change_does_not_change_the_order(clerk, data):
    p = data.purchasing()
    order = data.order(p.supplier_id, {p.milk: "10"})
    clerk.post(f"/products/{p.milk}/agreements/{p.supplier_id}/edit",
               {"supplier_product_code": "EGE-M1L", "supply_price": "99.00",
                "lead_time_days": "2"})
    assert "275.00 TRY" in clerk.get(f"/orders/{order.order_id}").get_data(as_text=True)


def test_total_cost_is_calculated_and_a_typed_total_is_ignored(data):
    p = data.purchasing()
    order = data.order(p.supplier_id, {p.milk: "10", p.rice: "2"}, total_cost="1.00")
    assert order.total_cost_kurus == 10 * 2750 + 2 * 8990


def test_total_of_weighed_goods_is_rounded_to_whole_kurus(data):
    p = data.purchasing()
    with data.conn:
        data.conn.execute("UPDATE product SET unit_of_measure = 'kilogram'"
                          " WHERE product_id = ?", (p.rice,))
    order = data.order(p.supplier_id, {p.rice: "1.255"}, **{f"unit_cost_{p.rice}": "10.00"})
    assert order.total_cost_kurus == 1255


def test_expected_date_is_order_date_plus_the_longest_lead_time(data):
    p = data.purchasing()
    order = data.order(p.supplier_id, {p.milk: "10", p.rice: "2"})  # 2 and 5 days
    assert order.expected_delivery_date == TODAY.replace(day=TODAY.day + 5).isoformat()


def test_expected_date_can_be_changed_but_not_before_the_order_date(clerk, data):
    p = data.purchasing()
    assert data.order(p.supplier_id, {p.milk: "1"}, expected_delivery_date="2026-10-15") \
        .expected_delivery_date == "2026-10-15"
    form = {"supplier_id": p.supplier_id, f"quantity_{p.milk}": "1"}
    for wrong in ("2026-09-20", "2026-02-30", "tomorrow"):
        assert clerk.post(NEW, {**form, "expected_delivery_date": wrong}).status_code == 400


def test_clerk_edits_a_draft(clerk, data):
    p = data.purchasing()
    order = data.order(p.supplier_id, {p.milk: "10"})
    response = clerk.post(f"/orders/{order.order_id}/edit",
                          {"version": order.version, f"quantity_{p.rice}": "4"})
    assert response.status_code == 302
    line = data.conn.execute("SELECT * FROM purchase_order_line").fetchall()
    assert [(r["product_id"], r["quantity_ordered"]) for r in line] == [(p.rice, 4)]


def test_failed_edit_keeps_the_old_lines_and_the_typed_values(clerk, data):
    p = data.purchasing()
    order = data.order(p.supplier_id, {p.milk: "10"})
    response = clerk.post(f"/orders/{order.order_id}/edit",
                          {"version": order.version, f"quantity_{p.milk}": "12",
                           f"quantity_{p.rice}": "many"})
    page = response.get_data(as_text=True)
    assert response.status_code == 400
    assert 'value="12"' in page and 'value="many"' in page
    assert data.conn.execute("SELECT quantity_ordered FROM purchase_order_line"
                             ).fetchone()[0] == 10


def test_only_the_clerk_prepares_orders(manager, cashier, data):
    p = data.purchasing()
    form = {"supplier_id": p.supplier_id, f"quantity_{p.milk}": "10"}
    assert manager.post(NEW, form).status_code == 403
    assert cashier.post(NEW, form).status_code == 403
    assert cashier.get("/orders/").status_code == 403
    assert manager.get("/orders/").status_code == 200
    assert data.count("purchase_order") == 0


def test_edit_form_opens_with_the_saved_values(clerk, data):
    p = data.purchasing()
    order = data.order(p.supplier_id, {p.milk: "10"}, **{f"unit_cost_{p.milk}": "26.40"})
    page = clerk.get(f"/orders/{order.order_id}/edit").get_data(as_text=True)
    assert 'value="10"' in page and 'value="26.40"' in page
    assert order.expected_delivery_date in page
