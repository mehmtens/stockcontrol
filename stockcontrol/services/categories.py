"""US-05: categories and subcategories (T-11)."""
from __future__ import annotations

from ..domain import Category
from ..validation import FormReader, NotFound, RuleViolation
from . import Service

_SELECT = """
SELECT c.category_id, c.name, c.description, c.parent_id,
       (SELECT COUNT(*) FROM product p WHERE p.category_id = c.category_id) AS product_count,
       (SELECT COUNT(*) FROM category s WHERE s.parent_id = c.category_id) AS subcategory_count
FROM category c
"""


def _category(row) -> Category:
    return Category(category_id=row["category_id"], name=row["name"],
                    description=row["description"], parent_id=row["parent_id"],
                    product_count=row["product_count"],
                    subcategory_count=row["subcategory_count"])


class CategoryService(Service):
    def all(self) -> list[Category]:
        return [_category(r) for r in self.conn.execute(_SELECT + " ORDER BY c.name")]

    def tree(self) -> list[tuple[Category, int]]:
        """Categories in display order with their depth: each parent followed by its subcategories."""
        categories = self.all()
        children: dict[int | None, list[Category]] = {}
        for category in categories:
            children.setdefault(category.parent_id, []).append(category)
        ordered: list[tuple[Category, int]] = []

        def walk(parent_id: int | None, depth: int) -> None:
            for child in children.get(parent_id, []):
                ordered.append((child, depth))
                walk(child.category_id, depth + 1)

        walk(None, 0)
        return ordered

    def get(self, category_id: int) -> Category:
        row = self.conn.execute(_SELECT + " WHERE c.category_id = ?", (category_id,)).fetchone()
        if row is None:
            raise NotFound(f"Category {category_id} does not exist.")
        return _category(row)

    def ancestors(self, category_id: int) -> list[int]:
        """IDs from the category up to its root, the category itself first."""
        chain, current = [], category_id
        while current is not None and current not in chain:
            chain.append(current)
            row = self.conn.execute("SELECT parent_id FROM category WHERE category_id = ?",
                                    (current,)).fetchone()
            current = row["parent_id"] if row else None
        return chain

    def _read(self, data, category_id: int | None = None) -> dict:
        form = FormReader(data)
        values = {
            "name": form.text("name", "Name", required=True, max_len=60),
            "description": form.text("description", "Description", max_len=250),
            "parent_id": form.reference("parent_id", "Parent category",
                                        lambda i: self._exists("category", "category_id", i),
                                        required=False),
        }
        parent_id = values["parent_id"]
        if category_id is not None and parent_id is not None:
            if parent_id == category_id:
                form.add("parent_id", "A category cannot be its own parent.")
            elif category_id in self.ancestors(parent_id):
                form.add("parent_id", "This parent would create a loop: it is already "
                                      "a subcategory of this category.")
        form.raise_if_errors()
        return values

    def create(self, data) -> Category:
        values = self._read(data)
        with self.conn:
            cursor = self.conn.execute(
                "INSERT INTO category (name, description, parent_id, created_by)"
                " VALUES (?, ?, ?, ?)",
                (values["name"], values["description"], values["parent_id"], self.actor_id))
        return self.get(cursor.lastrowid)

    def update(self, category_id: int, data) -> Category:
        self.get(category_id)
        values = self._read(data, category_id)
        with self.conn:
            self.conn.execute(
                "UPDATE category SET name = ?, description = ?, parent_id = ?, updated_by = ?,"
                " updated_at = CURRENT_TIMESTAMP WHERE category_id = ?",
                (values["name"], values["description"], values["parent_id"], self.actor_id,
                 category_id))
        return self.get(category_id)

    def delete(self, category_id: int) -> None:
        category = self.get(category_id)
        if category.product_count:
            raise RuleViolation(f"“{category.name}” still holds {category.product_count} "
                                "product(s) and cannot be deleted.")
        if category.subcategory_count:
            raise RuleViolation(f"“{category.name}” still has {category.subcategory_count} "
                                "subcategory(ies) and cannot be deleted.")
        with self.conn:
            self.conn.execute("DELETE FROM category WHERE category_id = ?", (category_id,))
