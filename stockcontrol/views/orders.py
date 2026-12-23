"""US-13, US-14 and US-15 screens: order list, draft form, order page, the manager's
decision and dispatch (T-28, T-31, T-34)."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..auth import permission_required
from ..domain import Permission
from ..services import (GoodsReceiptService, ProductService, PurchaseOrderService, SupplierService,
                        SupplyAgreementService)
from ..validation import NotFound, RuleViolation, ValidationError
from . import service

bp = Blueprint("orders", __name__, url_prefix="/orders")
VIEW, PREPARE = Permission.VIEW_ORDERS, Permission.PREPARE_ORDERS
APPROVE = Permission.APPROVE_ORDERS


@bp.route("/")
@permission_required(VIEW)
def index():
    return render_template("orders/list.html", orders=service(PurchaseOrderService).all())


@bp.route("/<int:order_id>")
@permission_required(VIEW)
def detail(order_id):
    return _detail(order_id)


def _detail(order_id, status=200):
    order = service(PurchaseOrderService).get(order_id)
    return render_template("orders/detail.html", order=order,
                           receipts=service(GoodsReceiptService).for_order(order_id)), status


def _form(supplier, values, errors, order=None, status=200):
    """The supplier's own products are the only ones on the form (R6)."""
    orders = service(PurchaseOrderService)
    products = {p.product_id: p for p in service(ProductService).search()}
    rows = [(a, products[a.product_id])
            for a in service(SupplyAgreementService).for_supplier(supplier.supplier_id)]
    order_date = order.order_date if order else orders.today.isoformat()
    return render_template("orders/form.html", supplier=supplier, rows=rows, values=values,
                           errors=errors, order=order, order_date=order_date), status


@bp.route("/new", methods=["GET", "POST"])
@permission_required(PREPARE)
def create():
    suppliers = service(SupplierService)
    chosen = request.values.get("supplier_id", "")
    if not chosen.isdecimal():
        return render_template("orders/choose_supplier.html",
                               suppliers=[s for s in suppliers.all() if s.agreement_count])
    supplier = suppliers.get(int(chosen))
    if request.method == "POST":
        try:
            order = service(PurchaseOrderService).create(supplier.supplier_id, request.form)
            flash(f"{order.order_number} saved as a draft.")
            return redirect(url_for(".detail", order_id=order.order_id))
        except ValidationError as error:
            return _form(supplier, request.form, error.errors, status=400)
    return _form(supplier, {}, {})


@bp.route("/<int:order_id>/edit", methods=["GET", "POST"])
@permission_required(PREPARE)
def edit(order_id):
    orders = service(PurchaseOrderService)
    order = orders.get(order_id)
    supplier = service(SupplierService).get(order.supplier_id)
    try:
        if request.method == "POST":
            orders.update(order_id, request.form)
            flash(f"{order.order_number} updated.")
            return redirect(url_for(".detail", order_id=order_id))
        if not order.can_be_edited():
            raise RuleViolation(f"{order.order_number} is {order.status.label.lower()} and can "
                                "no longer be edited.")
    except ValidationError as error:
        return _form(supplier, request.form, error.errors, order, status=400)
    except RuleViolation as error:
        flash(str(error), "error")
        return _detail(order_id, status=409)
    values = {"expected_delivery_date": order.expected_delivery_date}
    for line in order.lines:
        values[f"quantity_{line.product_id}"] = f"{line.quantity_ordered:g}"
        values[f"unit_cost_{line.product_id}"] = f"{line.unit_cost_kurus / 100:.2f}"
    return _form(supplier, values, {}, order)


def _change_status(order_id, operation, message):
    """Run one life-cycle step and show the order again, with the reason if it is refused."""
    try:
        order = operation(order_id, request.form)
        flash(f"{order.order_number} {message}")
    except RuleViolation as error:
        flash(str(error), "error")
        return _detail(order_id, status=409)
    return redirect(url_for(".detail", order_id=order_id))


@bp.route("/<int:order_id>/approve", methods=["POST"])
@permission_required(APPROVE)
def approve(order_id):
    return _change_status(order_id, service(PurchaseOrderService).approve, "approved.")


@bp.route("/<int:order_id>/cancel", methods=["GET", "POST"])
@permission_required(APPROVE)
def cancel(order_id):
    """GET asks for confirmation; only the confirmed form cancels the order."""
    orders = service(PurchaseOrderService)
    if request.method == "POST" and request.form.get("confirmed") == "1":
        return _change_status(order_id, orders.cancel, "cancelled.")
    order = orders.get(order_id)
    if not order.can_be_cancelled():
        flash(f"{order.order_number} is {order.status.label.lower()} and cannot be cancelled.",
              "error")
        return _detail(order_id, status=409)
    return render_template("orders/cancel.html", order=order)


@bp.route("/<int:order_id>/send", methods=["POST"])
@permission_required(PREPARE)
def send(order_id):
    return _change_status(order_id, service(PurchaseOrderService).mark_sent, "marked as sent.")
