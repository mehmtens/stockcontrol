"""US-20 and US-21 screens: receipt entry with the over-delivery question, and the saved
receipt with its batches (T-37, T-40)."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..auth import permission_required
from ..domain import Permission
from ..services import (GoodsReceiptService, OverDelivery, ProductService,
                        PurchaseOrderService, StorageLocationService)
from ..validation import RuleViolation, ValidationError
from . import service

bp = Blueprint("receipts", __name__)


@bp.route("/receipts/<int:receipt_id>")
@permission_required(Permission.VIEW_ORDERS)
def detail(receipt_id):
    return render_template("receipts/detail.html",
                           receipt=service(GoodsReceiptService).get(receipt_id))


def _form(order, values, errors, over_delivery=None, status=200):
    products = {p.product_id: p for p in service(ProductService).search()}
    return render_template("receipts/form.html", order=order, values=values, errors=errors,
                           rows=[(line, products[line.product_id]) for line in order.lines],
                           locations=service(StorageLocationService).all(),
                           over_delivery=over_delivery), status


@bp.route("/orders/<int:order_id>/receipts/new", methods=["GET", "POST"])
@permission_required(Permission.RECEIVE_GOODS)
def create(order_id):
    receipts = service(GoodsReceiptService)
    order = service(PurchaseOrderService).get(order_id)
    try:
        if request.method == "POST":
            receipt = receipts.record(order_id, request.form)
            flash(f"{receipt.receipt_number} saved with {len(receipt.lines)} batch(es).")
            return redirect(url_for(".detail", receipt_id=receipt.receipt_id))
        if not order.can_be_received():
            raise RuleViolation(f"{order.order_number} is {order.status.label.lower()}. Goods "
                                "can be received only for a sent or partially received order.")
    except ValidationError as error:
        return _form(order, request.form, error.errors, status=400)
    except OverDelivery as question:
        return _form(order, request.form, {}, question, status=409)
    except RuleViolation as error:
        flash(str(error), "error")
        order = service(PurchaseOrderService).get(order_id)
        return render_template("orders/detail.html", order=order,
                               receipts=receipts.for_order(order_id)), 409
    return _form(order, {"received_date": receipts.today.isoformat()}, {})
