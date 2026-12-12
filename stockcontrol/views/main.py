"""Role-specific home menu (T-08)."""
from flask import Blueprint, render_template

from ..auth import login_required

bp = Blueprint("main", __name__)


@bp.route("/")
@login_required
def home():
    return render_template("home.html")
