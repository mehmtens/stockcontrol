"""US-10: view stock by product (T-44)."""
import pytest

BARCODE = "8690000000017"  # milk; today is 2026-09-21


@pytest.fixture
def stocked(data):
    p = data.purchasing()
    data.location("CR-1")
    data.location("SH-A1", "shelf area")
    data.batch(p.milk, 1, 8, "B-LATE", expiry="2026-10-20")
    data.batch(p.milk, 2, 5, "B-SOON", expiry="2026-09-25")
    data.batch(p.milk, 1, 2, "B-OLD", expiry="2026-09-20")
    data.batch(p.milk, 1, 0, "B-EMPTY", expiry="2026-09-22")
    return p


def _page(browser, term) -> str:
    response = browser.get("/stock/", query_string={"q": term})
    assert response.status_code == 200
    return response.get_data(as_text=True)


@pytest.mark.parametrize("term", [BARCODE, "DAI-0001", "dai-0001", "milk", f" {BARCODE} "])
def test_product_is_found_by_barcode_code_or_name(clerk, stocked, term):
    page = _page(clerk, term)
    assert "Whole milk 1 L" in page and "Rice 2 kg" not in page


def test_batches_show_number_location_quantity_and_earliest_expiry_first(clerk, stocked):
    page = _page(clerk, BARCODE)
    assert page.index("B-OLD") < page.index("B-SOON") < page.index("B-LATE")
    row = page[page.index("B-SOON"):page.index("B-LATE")]
    assert "SH-A1" in row and '<td class="num">5</td>' in row and "2026-09-25" in row
    assert "B-EMPTY" not in page


def test_expired_batches_are_marked(clerk, stocked):
    page = _page(clerk, BARCODE)
    old_row = page[page.index("B-OLD"):page.index("B-SOON")]
    assert '<span class="tag expired">expired</span>' in old_row
    assert "2 expired</span>" in page  # the total next to the quantity on hand
    assert page.count('expired</span>') == 2


def test_a_batch_can_still_be_sold_on_its_expiration_date(clerk, data):
    p = data.purchasing()
    data.location()
    data.batch(p.milk, 1, 5, "B-TODAY", expiry="2026-09-21")
    assert 'expired</span>' not in _page(clerk, BARCODE)


def test_batches_without_an_expiration_date_come_last(clerk, data):
    p = data.purchasing()
    data.location()
    data.batch(p.rice, 1, 5, "B-NODATE", expiry=None)
    data.batch(p.rice, 1, 5, "B-DATED", expiry="2027-01-01")
    page = _page(clerk, "rice")
    assert page.index("B-DATED") < page.index("B-NODATE")


def test_quantity_on_hand_is_the_sum_of_the_remaining_quantities(clerk, stocked):
    assert "<b>15</b> piece on hand" in _page(clerk, BARCODE)
    assert "<b>15</b>" in clerk.get(f"/products/{stocked.milk}").get_data(as_text=True)


def test_decimal_quantities_add_up_exactly(clerk, data):
    p = data.purchasing()
    data.location()
    data.batch(p.rice, 1, 0.1, "B-1")
    data.batch(p.rice, 1, 0.2, "B-2")
    from stockcontrol.services import ProductService, StockService
    assert StockService(data.conn).search("rice")[0].quantity_on_hand == 0.3
    assert ProductService(data.conn).get(p.rice).quantity_on_hand == 0.3


def test_search_without_a_result_shows_a_clear_message(clerk, stocked):
    assert "No product matches “0000000000000”." in _page(clerk, "0000000000000")


def test_product_without_stock_says_so(clerk, stocked):
    page = _page(clerk, "rice")
    assert "<b>0</b> piece on hand" in page
    assert "No batch of this product is in stock." in page


def test_clerk_and_manager_may_look_but_not_the_cashier(manager, cashier, stocked):
    assert "B-SOON" in _page(manager, BARCODE)
    assert cashier.get("/stock/").status_code == 403
