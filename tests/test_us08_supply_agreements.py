"""US-08: supply agreements (T-23)."""
import pytest


@pytest.fixture
def setup(data):
    category, first = data.category(), data.supplier()
    product = data.product(category, first)
    second = data.supplier("Aydın Gıda Ltd.", "9876543210")
    return product, first, second


TERMS = {"supplier_product_code": "AG-778", "supply_price": "26.90", "lead_time_days": "3"}


def test_a_second_supplier_is_added_and_both_pages_list_it(clerk, setup):
    product, first, second = setup
    response = clerk.post(f"/products/{product.product_id}/agreements",
                          {"supplier_id": str(second.supplier_id), **TERMS})
    assert response.status_code == 302
    product_page = clerk.get(f"/products/{product.product_id}").get_data(as_text=True)
    assert first.company_name in product_page and second.company_name in product_page
    assert "AG-778" in product_page and "3 days" in product_page
    supplier_page = clerk.get(f"/suppliers/{second.supplier_id}").get_data(as_text=True)
    assert product.name in supplier_page


def test_at_most_one_agreement_per_supplier_and_product(clerk, data, setup):
    product, first, _ = setup
    response = clerk.post(f"/products/{product.product_id}/agreements",
                          {"supplier_id": str(first.supplier_id), **TERMS})
    assert response.status_code == 400
    assert "already has an agreement" in response.get_data(as_text=True)
    assert data.count("supply_agreement") == 1


@pytest.mark.parametrize("field, value, message", [
    ("supply_price", "0", "Supply price must be above zero."),
    ("lead_time_days", "2.5", "Lead time must be a whole number."),
    ("lead_time_days", "-1", "Lead time must be 0 or more."),
    ("supplier_product_code", "", "Supplier&#39;s product code is required.")])
def test_terms_are_validated(clerk, setup, field, value, message):
    product, _, second = setup
    response = clerk.post(f"/products/{product.product_id}/agreements",
                          {"supplier_id": str(second.supplier_id), **TERMS, field: value})
    assert response.status_code == 400
    assert message in response.get_data(as_text=True)


def test_the_last_agreement_of_a_product_cannot_be_removed(clerk, data, setup):
    product, first, _ = setup
    response = clerk.post(f"/products/{product.product_id}/agreements/{first.supplier_id}/delete")
    assert response.status_code == 409
    assert "only supplier" in response.get_data(as_text=True)
    assert data.count("supply_agreement") == 1


def test_an_agreement_is_removed_while_another_remains(clerk, data, setup):
    product, first, second = setup
    clerk.post(f"/products/{product.product_id}/agreements",
               {"supplier_id": str(second.supplier_id), **TERMS})
    response = clerk.post(f"/products/{product.product_id}/agreements/{first.supplier_id}/delete")
    assert response.status_code == 302
    assert data.count("supply_agreement") == 1


def test_agreed_terms_can_be_changed(clerk, data, setup):
    product, first, _ = setup
    url = f"/products/{product.product_id}/agreements/{first.supplier_id}/edit"
    assert clerk.post(url, {**TERMS, "supply_price": "28.00"}).status_code == 302
    price = data.conn.execute("SELECT supply_price_kurus FROM supply_agreement").fetchone()[0]
    assert price == 2800
