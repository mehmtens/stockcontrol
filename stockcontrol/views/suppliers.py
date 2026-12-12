"""US-07 screens: supplier list, form and the supplier's products (T-15, T-22)."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..auth import permission_required
from ..domain import Permission
from ..services import SupplierService, SupplyAgreementService
from ..validation import RuleViolation, ValidationError
from . import service

bp = Blueprint("suppliers", __name__, url_prefix="/suppliers")
VIEW, MANAGE = Permission.VIEW_REFERENCE_DATA, Permission.MANAGE_REFERENCE_DATA
FIELDS = ("company_name", "contact_person", "phone_number", "email", "address", "tax_number")


@bp.route("/")
@permission_required(VIEW)
def index():
    return render_template("suppliers/list.html", suppliers=service(SupplierService).all())


@bp.route("/<int:supplier_id>")
@permission_required(VIEW)
def detail(supplier_id):
    supplier = service(SupplierService).get(supplier_id)
    agreements = service(SupplyAgreementService).for_supplier(supplier_id)
    return render_template("suppliers/detail.html", supplier=supplier, agreements=agreements)


@bp.route("/new", methods=["GET", "POST"])
@permission_required(MANAGE)
def create():
    if request.method == "POST":
        try:
            supplier = service(SupplierService).create(request.form)
            flash(f"Supplier “{supplier.company_name}” saved.")
            return redirect(url_for(".detail", supplier_id=supplier.supplier_id))
        except ValidationError as error:
            return render_template("suppliers/form.html", values=request.form,
                                   errors=error.errors, supplier=None), 400
    return render_template("suppliers/form.html", values={}, errors={}, supplier=None)


@bp.route("/<int:supplier_id>/edit", methods=["GET", "POST"])
@permission_required(MANAGE)
def edit(supplier_id):
    suppliers = service(SupplierService)
    supplier = suppliers.get(supplier_id)
    if request.method == "POST":
        try:
            suppliers.update(supplier_id, request.form)
            flash("Supplier updated.")
            return redirect(url_for(".detail", supplier_id=supplier_id))
        except ValidationError as error:
            return render_template("suppliers/form.html", values=request.form,
                                   errors=error.errors, supplier=supplier), 400
    values = {name: getattr(supplier, name) or "" for name in FIELDS}
    return render_template("suppliers/form.html", values=values, errors={}, supplier=supplier)


@bp.route("/<int:supplier_id>/delete", methods=["POST"])
@permission_required(MANAGE)
def delete(supplier_id):
    try:
        service(SupplierService).delete(supplier_id)
        flash("Supplier deleted.")
    except RuleViolation as error:
        flash(str(error), "error")
        supplier = service(SupplierService).get(supplier_id)
        agreements = service(SupplyAgreementService).for_supplier(supplier_id)
        return render_template("suppliers/detail.html", supplier=supplier,
                               agreements=agreements), 409
    return redirect(url_for(".index"))
