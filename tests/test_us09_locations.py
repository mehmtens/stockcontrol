"""US-09: storage locations (T-26)."""
import pytest

FORM = {"location_code": "cr-1", "name": "Dairy cold room", "location_type": "cold room",
        "capacity": "400"}


def test_clerk_records_a_location_and_its_code_is_normalised(clerk, data):
    assert clerk.post("/locations/new", FORM).status_code == 302
    row = data.conn.execute("SELECT * FROM storage_location").fetchone()
    assert (row["location_code"], row["location_type"], row["capacity"]) == ("CR-1",
                                                                               "cold room", 400)


def test_location_code_is_unique(clerk, data):
    data.location("CR-1")
    response = clerk.post("/locations/new", FORM)
    assert response.status_code == 400
    assert "Another location already has this code." in response.get_data(as_text=True)


def test_type_is_shelf_area_warehouse_or_cold_room(clerk):
    response = clerk.post("/locations/new", {**FORM, "location_type": "freezer"})
    assert "shelf area, warehouse, cold room" in response.get_data(as_text=True)


@pytest.mark.parametrize("capacity, message", [("0", "Capacity must be above zero."),
                                               ("-5", "Capacity must be above zero."),
                                               ("2.5", "Capacity must be a whole number.")])
def test_capacity_is_above_zero(clerk, capacity, message):
    response = clerk.post("/locations/new", {**FORM, "capacity": capacity})
    assert response.status_code == 400
    assert message in response.get_data(as_text=True)


def test_location_that_still_stores_stock_cannot_be_deleted(clerk, data):
    location = data.location()
    product = data.product(data.category(), data.supplier())
    data.batch(product.product_id, location.location_id, 12)
    response = clerk.post(f"/locations/{location.location_id}/delete")
    assert response.status_code == 409
    assert "still stores 12 unit(s)" in response.get_data(as_text=True)


def test_location_with_only_emptied_batches_is_archived(clerk, data):
    location = data.location()
    product = data.product(data.category(), data.supplier())
    data.batch(product.product_id, location.location_id, 0)
    assert clerk.post(f"/locations/{location.location_id}/delete").status_code == 302
    row = data.conn.execute("SELECT is_active FROM storage_location").fetchone()
    assert row["is_active"] == 0
    assert "CR-1" not in clerk.get("/locations/").get_data(as_text=True)


def test_unused_location_is_deleted(clerk, data):
    location = data.location()
    assert clerk.post(f"/locations/{location.location_id}/delete").status_code == 302
    assert data.count("storage_location") == 0
