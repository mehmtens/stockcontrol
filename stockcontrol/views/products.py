"""US-06 and US-08 screens: product list and form (T-18, T-19), the product's suppliers
and the agreement editor (T-22)."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..auth import permission_required
from ..domain import VAT_RATES, Permission, UnitOfMeasure
from ..services import (CategoryService, ProductService, SupplierService,
                        SupplyAgreementService)
from ..validation import RuleViolation, ValidationError
from . import service

bp = Blueprint("products", __name__, url_prefix="/products")
VIEW, MANAGE = Permission.VIEW_REFERENCE_DATA, Permission.MANAGE_REFERENCE_DATA


def _choices():
    return {"categories": service(CategoryService).tree(),
            "suppliers": service(SupplierService).all(),
            "units": [u.value for u in UnitOfMeasure], "vat_rates": VAT_RATES}


@bp.route("/")
@permission_required(VIEW)
def index():
    term = request.args.get("q", "")
    products = service(ProductService).search(term)
    return render_template("products/list.html", products=products, term=term)


@bp.route("/<int:product_id>")
@permission_required(VIEW)
def detail(product_id):
    return _detail(product_id)


def _detail(product_id, errors=None, values=None, status=200):
    product = service(ProductService).get(product_id)
    agreements = service(SupplyAgreementService).for_product(product_id)
    linked = {a.supplier_id for a in agreements}
    others = [s for s in service(SupplierService).all() if s.supplier_id not in linked]
    return render_template("products/detail.html", product=product, agreements=agreements,
                           other_suppliers=others, errors=errors or {},
                           values=values or {}), status


@bp.route("/new", methods=["GET", "POST"])
@permission_required(MANAGE)
def create():
    if request.method == "POST":
        try:
            product = service(ProductService).create(request.form)
            flash(f"Product “{product.name}” saved with its first supplier.")
            return redirect(url_for(".detail", product_id=product.product_id))
        except ValidationError as error:
            return render_template("products/form.html", values=request.form,
                                   errors=error.errors, product=None, **_choices()), 400
    values = {"unit_of_measure": "piece", "vat_rate": "1", "reorder_level": "0"}
    return render_template("products/form.html", values=values, errors={}, product=None,
                           **_choices())


@bp.route("/<int:product_id>/edit", methods=["GET", "POST"])
@permission_required(MANAGE)
def edit(product_id):
    products = service(ProductService)
    product = products.get(product_id)
    if request.method == "POST":
        try:
            products.update(product_id, request.form)
            flash("Product updated.")
            return redirect(url_for(".detail", product_id=product_id))
        except ValidationError as error:
            return render_template("products/form.html", values=request.form,
                                   errors=error.errors, product=product, **_choices()), 400
    values = {"product_code": product.product_code, "barcode": product.barcode,
              "name": product.name, "brand": product.brand or "",
              "category_id": str(product.category_id),
              "unit_of_measure": product.unit_of_measure.value,
              "unit_price": f"{product.unit_price}", "vat_rate": str(product.vat_rate),
              "reorder_level": f"{product.reorder_level:g}",
              "is_perishable": "1" if product.is_perishable else ""}
    return render_template("products/form.html", values=values, errors={}, product=product,
                           **_choices())


@bp.route("/<int:product_id>/agreements", methods=["POST"])
@permission_required(MANAGE)
def add_agreement(product_id):
    try:
        agreement = service(SupplyAgreementService).add(product_id, request.form)
        flash(f"{agreement.supplier_name} now supplies this product.")
    except ValidationError as error:
        return _detail(product_id, errors=error.errors, values=request.form, status=400)
    return redirect(url_for(".detail", product_id=product_id))


@bp.route("/<int:product_id>/agreements/<int:supplier_id>/edit", methods=["GET", "POST"])
@permission_required(MANAGE)
def edit_agreement(product_id, supplier_id):
    agreements = service(SupplyAgreementService)
    agreement = agreements.get(supplier_id, product_id)
    if request.method == "POST":
        try:
            agreements.update(supplier_id, product_id, request.form)
            flash("Supply agreement updated.")
            return redirect(url_for(".detail", product_id=product_id))
        except ValidationError as error:
            return render_template("products/agreement_form.html", agreement=agreement,
                                   values=request.form, errors=error.errors), 400
    values = {"supplier_product_code": agreement.supplier_product_code,
              "supply_price": f"{agreement.supply_price}",
              "lead_time_days": str(agreement.lead_time_days)}
    return render_template("products/agreement_form.html", agreement=agreement, values=values,
                           errors={})


@bp.route("/<int:product_id>/agreements/<int:supplier_id>/delete", methods=["POST"])
@permission_required(MANAGE)
def remove_agreement(product_id, supplier_id):
    try:
        service(SupplyAgreementService).remove(supplier_id, product_id)
        flash("Supply agreement removed.")
    except RuleViolation as error:
        flash(str(error), "error")
        return _detail(product_id, status=409)
    return redirect(url_for(".detail", product_id=product_id))
