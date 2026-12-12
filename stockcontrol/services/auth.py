"""US-01: sign-in with salted password hashes (T-06) and the seed accounts (T-09)."""
from __future__ import annotations

from werkzeug.security import check_password_hash, generate_password_hash

from ..domain import Employee, Role
from . import Service

# A hash for a password nobody has, so an unknown employee ID costs the same time
# as a wrong password and the two cases cannot be told apart.
_DUMMY_HASH = generate_password_hash("not-a-real-password")


def _employee(row) -> Employee:
    return Employee(employee_id=row["employee_id"], first_name=row["first_name"],
                    last_name=row["last_name"], phone_number=row["phone_number"],
                    hire_date=row["hire_date"], role=Role(row["role"]),
                    is_active=bool(row["is_active"]))


class AuthService(Service):
    GENERIC_ERROR = "Employee ID or password is incorrect."

    def authenticate(self, employee_id: str, password: str) -> Employee | None:
        """Return the employee for a valid, active ID-password pair, otherwise None."""
        row = self.conn.execute("SELECT * FROM employee WHERE employee_id = ?",
                                ((employee_id or "").strip(),)).fetchone()
        stored_hash = row["password_hash"] if row else _DUMMY_HASH
        password_ok = check_password_hash(stored_hash, password or "")
        if row is None or not password_ok or not row["is_active"]:
            return None
        return _employee(row)

    def find(self, employee_id: str) -> Employee | None:
        row = self.conn.execute("SELECT * FROM employee WHERE employee_id = ?",
                                (employee_id,)).fetchone()
        return _employee(row) if row else None

    def create_account(self, employee_id: str, first_name: str, last_name: str, role: Role,
                       password: str, hire_date: str, phone_number: str | None = None) -> Employee:
        with self.conn:
            self.conn.execute(
                "INSERT INTO employee (employee_id, first_name, last_name, phone_number,"
                " hire_date, role, password_hash) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (employee_id, first_name, last_name, phone_number, hire_date, role.value,
                 generate_password_hash(password)))
        return self.find(employee_id)


# T-09: one pilot account per role, until US-02 (Sprint 4) adds the staff screen.
SEED_ACCOUNTS = [
    ("M001", "Pilot", "Manager", Role.STORE_MANAGER, "Manager#2026"),
    ("C001", "Pilot", "Clerk", Role.STOCK_CLERK, "Clerk#2026"),
    ("K001", "Pilot", "Cashier", Role.CASHIER, "Cashier#2026"),
]


def seed_accounts(conn, hire_date: str = "2026-11-16") -> list[str]:
    service = AuthService(conn)
    created = []
    for employee_id, first, last, role, password in SEED_ACCOUNTS:
        if service.find(employee_id) is None:
            service.create_account(employee_id, first, last, role, password, hire_date)
            created.append(employee_id)
    return created
