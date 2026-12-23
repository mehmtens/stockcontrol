"""Screens of the increment: one module per area, with the shared error pages and filters."""
from __future__ import annotations

from flask import Flask, g, render_template

from ..auth import now
from ..db import get_db
from ..services import store_date
from ..validation import NotFound


def service(cls):
    """Build a service for the current request, acting as the signed-in employee."""
    actor = g.employee.employee_id if getattr(g, "employee", None) else None
    return cls(get_db(), actor, store_date(now()))


def register_blueprints(app: Flask) -> None:
    from . import categories, locations, main, orders, products, suppliers

    for module in (main, categories, suppliers, products, locations, orders):
        app.register_blueprint(module.bp)

    @app.errorhandler(NotFound)
    def not_found(error):
        return render_template("error.html", code=404, message=str(error)), 404

    @app.errorhandler(404)
    def page_not_found(_error):
        return render_template("error.html", code=404, message="This page does not exist."), 404

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("error.html", code=403,
                               message="Your role does not allow this action."), 403

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", code=400, message=error.description), 400

    @app.template_filter("money")
    def money(kurus: int) -> str:
        return f"{kurus / 100:,.2f} TRY"

    @app.template_filter("qty")
    def qty(value: float) -> str:
        return f"{value:g}"
