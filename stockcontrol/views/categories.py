"""US-05 screens: category tree and form (T-12)."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..auth import permission_required
from ..domain import Permission
from ..services import CategoryService
from ..validation import RuleViolation, ValidationError
from . import service

bp = Blueprint("categories", __name__, url_prefix="/categories")
VIEW, MANAGE = Permission.VIEW_REFERENCE_DATA, Permission.MANAGE_REFERENCE_DATA


@bp.route("/")
@permission_required(VIEW)
def index():
    return render_template("categories/list.html", tree=service(CategoryService).tree())


def _form(values, errors, category=None, status=200):
    categories = service(CategoryService)
    blocked = set(categories_below(categories, category.category_id)) if category else set()
    parents = [(c, d) for c, d in categories.tree() if c.category_id not in blocked]
    return render_template("categories/form.html", values=values, errors=errors,
                           category=category, parents=parents), status


def categories_below(categories: CategoryService, category_id: int) -> list[int]:
    """The category and all its subcategories: none of them can become its parent."""
    return [c.category_id for c, _ in categories.tree()
            if category_id in categories.ancestors(c.category_id)]


@bp.route("/new", methods=["GET", "POST"])
@permission_required(MANAGE)
def create():
    if request.method == "POST":
        try:
            category = service(CategoryService).create(request.form)
            flash(f"Category “{category.name}” saved.")
            return redirect(url_for(".index"))
        except ValidationError as error:
            return _form(request.form, error.errors, status=400)
    return _form({"parent_id": request.args.get("parent_id", "")}, {})


@bp.route("/<int:category_id>/edit", methods=["GET", "POST"])
@permission_required(MANAGE)
def edit(category_id):
    categories = service(CategoryService)
    category = categories.get(category_id)
    if request.method == "POST":
        try:
            categories.update(category_id, request.form)
            flash("Category updated.")
            return redirect(url_for(".index"))
        except ValidationError as error:
            return _form(request.form, error.errors, category, status=400)
    values = {"name": category.name, "description": category.description or "",
              "parent_id": str(category.parent_id or "")}
    return _form(values, {}, category)


@bp.route("/<int:category_id>/delete", methods=["POST"])
@permission_required(MANAGE)
def delete(category_id):
    try:
        service(CategoryService).delete(category_id)
        flash("Category deleted.")
    except RuleViolation as error:
        flash(str(error), "error")
        return render_template("categories/list.html",
                               tree=service(CategoryService).tree()), 409
    return redirect(url_for(".index"))
