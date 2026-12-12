"""US-06: products (T-20) and their atomic creation with a first supply agreement (T-23)."""
import pytest

from stockcontrol.services.agreements import SupplyAgreementService
from conftest import product_form


@pytest.fixture
def refs(data):
    return data.category("Dairy"), data.supplier()


def form(refs, **overrides):
    category, supplier = refs
    return {**product_form(category.category_id, supplier.supplier_id), **overrides}


def test_clerk_adds_a_product_with_its_first_supplier(clerk, data, refs):
    response = clerk.post("/products/new", form(refs))
    assert response.status_code == 302
    product = data.conn.execute("SELECT * FROM product").fetchone()
    assert (product["product_code"], product["barcode"], product["unit_price_kurus"],
            product["vat_rate"], product["is_perishable"]) == ("DAI-0001", "8690000000017",
                                                               3490, 1, 1)
    agreement = data.conn.execute("SELECT * FROM supply_agreement").fetchone()
    assert agreement["product_id"] == product["product_id"]
    assert agreement["supply_price_kurus"] == 2750


@pytest.mark.parametrize("field, message", [
    ("barcode", "Another product already has this barcode."),
    ("product_code", "Another product already has this product code.")])
def test_duplicate_code_or_barcode_is_rejected_before_saving(clerk, data, refs, field, message):
    data.product(*refs)
    other = form(refs, product_code="DAI-0002", barcode="8690000000024", name="Ayran 1 L")
    other[field] = form(refs)[field]
    response = clerk.post("/products/new", other)
    assert response.status_code == 400
    assert message in response.get_data(as_text=True)
    assert data.count("product") == 1


def test_every_product_needs_a_category_and_a_valid_unit(clerk, data, refs):
    response = clerk.post("/products/new", form(refs, category_id="", unit_of_measure="box"))
    page = response.get_data(as_text=True)
    assert "Choose a category." in page
    assert "piece, kilogram, litre" in page
    assert data.count("product") == 0


@pytest.mark.parametrize("price, message", [("0", "above zero"), ("-5", "above zero"),
                                            ("abc", "must be a number"),
                                            ("1.999", "at most two decimals")])
def test_selling_price_must_be_above_zero(clerk, refs, price, message):
    response = clerk.post("/products/new", form(refs, unit_price=price))
    assert response.status_code == 400
    assert message in response.get_data(as_text=True)


def test_reorder_level_is_zero_or_more(clerk, data, refs):
    assert clerk.post("/products/new", form(refs, reorder_level="-1")).status_code == 400
    assert clerk.post("/products/new", form(refs, reorder_level="0")).status_code == 302


def test_product_without_a_supplier_is_not_saved(clerk, data, refs):
    response = clerk.post("/products/new", form(refs, supplier_id="", supply_price=""))
    page = response.get_data(as_text=True)
    assert "Choose a supplier." in page and "Supply price is required." in page
    assert data.count("product") == 0 and data.count("supply_agreement") == 0


def test_product_and_agreement_are_saved_together_or_not_at_all(clerk, data, refs, monkeypatch):
    def fail(*_args):
        raise RuntimeError("database went away")
    monkeypatch.setattr(SupplyAgreementService, "insert", fail)
    with pytest.raises(RuntimeError):
        clerk.post("/products/new", form(refs))
    assert data.count("product") == 0


def test_quantity_on_hand_is_the_sum_of_batches_and_cannot_be_typed(clerk, data, refs):
    product = data.product(*refs)
    location = data.location()
    data.batch(product.product_id, location.location_id, 10, "B-1")
    data.batch(product.product_id, location.location_id, 6.5, "B-2")
    edit = form(refs, quantity_on_hand="999")
    assert clerk.post(f"/products/{product.product_id}/edit", edit).status_code == 302
    page = clerk.get(f"/products/{product.product_id}").get_data(as_text=True)
    assert "<b>16.5</b>" in page


def test_valid_inputs_are_kept_when_saving_fails(clerk, refs):
    response = clerk.post("/products/new", form(refs, unit_price="0", name="Süzme peynir"))
    page = response.get_data(as_text=True)
    assert 'value="Süzme peynir"' in page and 'value="8690000000017"' in page


def test_new_selling_price_is_saved_for_future_sales(clerk, data, refs):
    product = data.product(*refs)
    clerk.post(f"/products/{product.product_id}/edit", form(refs, unit_price="36.50"))
    price = data.conn.execute("SELECT unit_price_kurus FROM product").fetchone()[0]
    assert price == 3650


def test_products_are_found_by_barcode_code_or_name(clerk, data, refs):
    data.product(*refs)
    for term in ("8690000000017", "dai-0001", "milk"):
        assert "Whole milk 1 L" in clerk.get(f"/products/?q={term}").get_data(as_text=True)
    page = clerk.get("/products/?q=0000000000000").get_data(as_text=True)
    assert "No product matches" in page


def test_barcode_field_is_ready_for_a_scanner(clerk, refs):
    page = clerk.get("/products/new").get_data(as_text=True)
    assert 'id="barcode"' in page and "data-scanner" in page and 'inputmode="numeric"' in page
