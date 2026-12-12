"""US-07: suppliers (T-16)."""
import pytest

FORM = {"company_name": "Ege Süt A.Ş.", "contact_person": "Ayşe Demir",
        "phone_number": "+90 256 555 01 01", "email": "orders@egesut.example",
        "address": "Efeler, Aydın", "tax_number": "1234567890"}


def test_clerk_records_a_supplier_with_all_fields(clerk, data):
    response = clerk.post("/suppliers/new", FORM)
    assert response.status_code == 302
    row = data.conn.execute("SELECT * FROM supplier").fetchone()
    assert {k: row[k] for k in FORM} == FORM


def test_company_name_phone_and_tax_number_are_required(clerk, data):
    response = clerk.post("/suppliers/new", {"contact_person": "Ayşe Demir"})
    page = response.get_data(as_text=True)
    assert response.status_code == 400
    for message in ("Company name is required.", "Phone number is required.",
                    "Tax number is required."):
        assert message in page
    assert "Ayşe Demir" in page
    assert data.count("supplier") == 0


def test_tax_number_is_unique(clerk, data):
    data.supplier(tax_number="1234567890")
    response = clerk.post("/suppliers/new", {**FORM, "company_name": "Other Ltd."})
    assert response.status_code == 400
    assert "already has this tax number" in response.get_data(as_text=True)


def test_editing_a_supplier_keeps_its_own_tax_number(clerk, data):
    supplier = data.supplier()
    response = clerk.post(f"/suppliers/{supplier.supplier_id}/edit",
                          {**FORM, "contact_person": "Mehmet Yılmaz"})
    assert response.status_code == 302


@pytest.mark.parametrize("email", ["orders", "orders@", "orders@egesut", "a b@c.com"])
def test_email_must_have_a_valid_format(clerk, email):
    response = clerk.post("/suppliers/new", {**FORM, "email": email})
    assert response.status_code == 400
    assert "valid e-mail address" in response.get_data(as_text=True)


def test_supplier_with_purchase_orders_cannot_be_deleted(clerk, data):
    supplier = data.supplier()
    data.purchase_order(supplier.supplier_id)
    response = clerk.post(f"/suppliers/{supplier.supplier_id}/delete")
    assert response.status_code == 409
    assert "already has purchase orders" in response.get_data(as_text=True)
    assert data.count("supplier") == 1


def test_supplier_that_still_supplies_products_cannot_be_deleted(clerk, data):
    supplier = data.supplier()
    data.product(data.category(), supplier)
    assert clerk.post(f"/suppliers/{supplier.supplier_id}/delete").status_code == 409


def test_unused_supplier_is_deleted(clerk, data):
    supplier = data.supplier()
    assert clerk.post(f"/suppliers/{supplier.supplier_id}/delete").status_code == 302
    assert data.count("supplier") == 0
