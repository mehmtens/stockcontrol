"""US-05: categories and subcategories (T-13)."""


def test_clerk_creates_a_category_with_name_and_description(clerk, data):
    response = clerk.post("/categories/new", {"name": "Dairy", "description": "Milk products"})
    assert response.status_code == 302
    page = clerk.get("/categories/").get_data(as_text=True)
    assert "Dairy" in page and "Milk products" in page
    row = data.conn.execute("SELECT created_by FROM category").fetchone()
    assert row["created_by"] == "C001"  # saved under the clerk's name


def test_name_is_required(clerk, data):
    response = clerk.post("/categories/new", {"name": "  ", "description": "kept"})
    page = response.get_data(as_text=True)
    assert response.status_code == 400
    assert "Name is required." in page and "kept" in page  # the typed description stays
    assert data.count("category") == 0


def test_cheese_can_be_placed_under_dairy(clerk, data):
    dairy = data.category("Dairy")
    clerk.post("/categories/new", {"name": "Cheese", "parent_id": str(dairy.category_id)})
    cheese = data.conn.execute("SELECT * FROM category WHERE name = 'Cheese'").fetchone()
    assert cheese["parent_id"] == dairy.category_id
    page = clerk.get("/categories/").get_data(as_text=True)
    table = page[page.index("<table"):]
    assert table.index("Dairy") < table.index("Cheese")  # the subcategory sits under its parent


def test_a_parent_that_would_create_a_loop_is_rejected(clerk, data):
    dairy = data.category("Dairy")
    cheese = data.category("Cheese", dairy.category_id)
    aged = data.category("Aged cheese", cheese.category_id)
    response = clerk.post(f"/categories/{dairy.category_id}/edit",
                          {"name": "Dairy", "parent_id": str(aged.category_id)})
    assert response.status_code == 400
    assert "would create a loop" in response.get_data(as_text=True)
    parent = data.conn.execute("SELECT parent_id FROM category WHERE category_id = ?",
                               (dairy.category_id,)).fetchone()[0]
    assert parent is None


def test_a_category_cannot_be_its_own_parent(clerk, data):
    dairy = data.category("Dairy")
    response = clerk.post(f"/categories/{dairy.category_id}/edit",
                          {"name": "Dairy", "parent_id": str(dairy.category_id)})
    assert "cannot be its own parent" in response.get_data(as_text=True)


def test_category_holding_products_cannot_be_deleted(clerk, data):
    dairy = data.category("Dairy")
    data.product(dairy, data.supplier())
    response = clerk.post(f"/categories/{dairy.category_id}/delete")
    assert response.status_code == 409
    assert "still holds 1 product" in response.get_data(as_text=True)
    assert data.count("category") == 1


def test_category_with_subcategories_cannot_be_deleted(clerk, data):
    dairy = data.category("Dairy")
    data.category("Cheese", dairy.category_id)
    assert clerk.post(f"/categories/{dairy.category_id}/delete").status_code == 409
    assert data.count("category") == 2


def test_empty_category_is_deleted(clerk, data):
    snacks = data.category("Snacks")
    assert clerk.post(f"/categories/{snacks.category_id}/delete").status_code == 302
    assert data.count("category") == 0
