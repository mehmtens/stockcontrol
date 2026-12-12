"""US-01 web layer: sign-in, sign-out, 30-minute idle expiry (T-06), server-side
permission checks (T-07) and a CSRF token on every form."""
from __future__ import annotations

import functools
import secrets
import time

from flask import (Blueprint, Flask, abort, current_app, flash, g, redirect, render_template,
                   request, session, url_for)

from .db import get_db
from .domain import Permission
from .services import AuthService

bp = Blueprint("auth", __name__)


def _now() -> float:
    return current_app.config.get("CLOCK", time.time)()


def load_session() -> None:
    """Runs before every request: ends idle sessions and loads the signed-in employee."""
    g.employee = None
    employee_id = session.get("employee_id")
    if employee_id is None:
        return
    timeout = current_app.config["IDLE_TIMEOUT"].total_seconds()
    if _now() - session.get("last_seen", 0) > timeout:
        session.clear()
        g.session_expired = True
        return
    employee = AuthService(get_db()).find(employee_id)
    if employee is None or not employee.is_active:
        session.clear()
        return
    session["last_seen"] = _now()
    g.employee = employee


def csrf_token() -> str:
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def check_csrf() -> None:
    if request.method == "POST" and current_app.config.get("CSRF_ENABLED", True):
        sent = request.form.get("csrf_token", "")
        if not sent or not secrets.compare_digest(sent, session.get("csrf_token", "")):
            abort(400, description="The form has expired. Reload the page and try again.")


def login_required(view):
    @functools.wraps(view)
    def wrapped(**kwargs):
        if g.employee is None:
            if getattr(g, "session_expired", False):
                flash("Your session ended after 30 minutes without activity. Sign in again.")
            return redirect(url_for("auth.login", next=request.path))
        return view(**kwargs)
    return wrapped


def permission_required(permission: Permission):
    """Reject any role without the permission, even when the address is typed directly."""
    def decorator(view):
        @functools.wraps(view)
        @login_required
        def wrapped(**kwargs):
            if not g.employee.can(permission):
                abort(403)
            return view(**kwargs)
        return wrapped
    return decorator


@bp.route("/login", methods=["GET", "POST"])
def login():
    error = None
    employee_id = ""
    if request.method == "POST":
        employee_id = request.form.get("employee_id", "").strip()
        employee = AuthService(get_db()).authenticate(employee_id,
                                                      request.form.get("password", ""))
        if employee is None:
            error = AuthService.GENERIC_ERROR
        else:
            session.clear()  # a fresh session on every sign-in
            session["employee_id"] = employee.employee_id
            session["last_seen"] = _now()
            next_path = request.args.get("next", "")
            if not next_path.startswith("/") or next_path.startswith("//"):
                next_path = url_for("main.home")
            return redirect(next_path)
    status = 401 if error else 200
    return render_template("login.html", error=error, employee_id=employee_id), status


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have signed out.")
    return redirect(url_for("auth.login"))


def init_app(app: Flask) -> None:
    app.before_request(check_csrf)
    app.before_request(load_session)
    app.jinja_env.globals["csrf_token"] = csrf_token
    app.jinja_env.globals["Permission"] = Permission
    app.register_blueprint(bp)
