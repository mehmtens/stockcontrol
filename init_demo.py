"""Initialize only the disposable hosted demo, without printing credentials."""
import os
from stockcontrol import create_app
from stockcontrol.db import get_db
from stockcontrol.services.auth import AuthService, SEED_ACCOUNTS

def initialize():
    if len(os.environ.get("STOCK_SECRET_KEY", "")) < 32 or os.getenv("STOCK_HTTPS") != "1":
        raise RuntimeError("Configure the demo session key and HTTPS first")
    passwords = {uid: os.environ["DEMO_" + uid] for uid, *_ in SEED_ACCOUNTS}
    if len(set(passwords.values())) != 3 or any(len(p) < 16 for p in passwords.values()):
        raise RuntimeError("Use distinct generated demo passwords")
    with create_app().app_context():
        auth = AuthService(get_db())
        for uid, first, last, role, _ in SEED_ACCOUNTS:
            if auth.find(uid) is None:
                auth.create_account(uid, first, last, role, passwords[uid], "2026-11-16")
            if not auth.authenticate(uid, passwords[uid]):
                raise RuntimeError("Existing demo account has different credentials")

if __name__ == "__main__":
    initialize()
