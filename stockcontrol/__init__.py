"""Supermarket Stock Control System – Sprint 1 increment (PSI 1).

Run it with:  flask --app stockcontrol seed  then  flask --app stockcontrol run
"""
from __future__ import annotations

import os
from datetime import timedelta

import click
from flask import Flask

from . import auth, db
from .views import register_blueprints


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("STOCK_SECRET_KEY", "dev-only-change-me"),
        DATABASE=os.environ.get("STOCK_DATABASE",
                                os.path.join(app.instance_path, "stock.sqlite3")),
        IDLE_TIMEOUT=timedelta(minutes=30),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("STOCK_HTTPS", "0") == "1",
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    auth.init_app(app)
    register_blueprints(app)

    with app.app_context():  # the schema is always at the latest migration
        db.migrate(db.get_db())

    @app.cli.command("seed")
    def seed_command() -> None:
        """Create one pilot account for each role (T-09)."""
        from .services.auth import SEED_ACCOUNTS, seed_accounts

        created = seed_accounts(db.get_db())
        for employee_id, _first, _last, role, password in SEED_ACCOUNTS:
            state = "created" if employee_id in created else "already exists"
            click.echo(f"{employee_id:5} {role.label:14} password {password}  ({state})")

    return app
