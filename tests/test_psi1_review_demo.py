"""PSI 1 review checks (Homework 02 §10), run end to end through the screens."""
from conftest import product_form


def test_psi1_staff_sign_in_and_enter_purchasing_reference_data(clerk, cashier, data):
    # Staff sign in and create categories, suppliers, products, agreements and locations.
    clerk.post("/categories/new", {"name": "Dairy"})
    dairy_id = data.conn.execute("SELECT category_id FROM category").fetchone()[0]
    clerk.post("/categories/new", {"name": "Cheese", "parent_id": str(dairy_id)})
    clerk.post("/suppliers/new", {"company_name": "Ege Süt A.Ş.", "phone_number": "02565550101",
                                  "tax_number": "1234567890"})
    clerk.post("/suppliers/new", {"company_name": "Aydın Gıda Ltd.",
                                  "phone_number": "02565550202", "tax_number": "9876543210"})
    clerk.post("/locations/new", {"location_code": "CR-1", "name": "Dairy cold room",
                                  "location_type": "cold room", "capacity": "400"})
    response = clerk.post("/products/new", product_form(dairy_id, 1))
    assert response.status_code == 302
    clerk.post("/products/1/agreements", {"supplier_id": "2", "supplier_product_code": "AG-778",
                                          "supply_price": "26.90", "lead_time_days": "3"})
    assert [data.count(t) for t in ("category", "supplier", "storage_location", "product",
                                    "supply_agreement")] == [2, 2, 1, 1, 2]

    # The system rejects a duplicate barcode (R1).
    duplicate = {**product_form(dairy_id, 1), "product_code": "DAI-0002"}
    response = clerk.post("/products/new", duplicate)
    assert response.status_code == 400 and data.count("product") == 1

    # The system rejects a cashier's supplier-management request.
    assert cashier.post("/suppliers/new", {"company_name": "Nope Ltd."}).status_code == 403
    assert data.count("supplier") == 2
