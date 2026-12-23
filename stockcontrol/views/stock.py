"""US-10 screen: find a product and see its batches (T-43)."""
from flask import Blueprint, render_template, request

from ..auth import permission_required
from ..domain import Permission
from ..services import StockService
from . import service

bp = Blueprint("stock", __name__, url_prefix="/stock")


@bp.route("/")
@permission_required(Permission.VIEW_STOCK)
def index():
    term = request.args.get("q", "").strip()
    stock = service(StockService)
    return render_template("stock/list.html", results=stock.search(term), term=term,
                           today=stock.today)
