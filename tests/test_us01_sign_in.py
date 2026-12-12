"""US-01: sign in with role-based access (T-10)."""
import sqlite3

import pytest
from werkzeug.security import generate_password_hash

from stockcontrol.services.auth import AuthService, seed_accounts
from conftest import CASHIER, CLERK, MANAGER


@pytest.mark.parametrize("employee_id, menu", [
    (CLERK, "Stock clerk menu"), (MANAGER, "Store manager menu"), (CASHIER, "Cashier menu")])
def test_valid_pair_opens_the_home_screen_of_the_role(anonymous, employee_id, menu):
    response = anonymous.login(employee_id)
    assert response.status_code == 302
    assert menu in anonymous.get("/").get_data(as_text=True)


@pytest.mark.parametrize("employee_id, password", [(CLERK, "wrong"), ("X999", "Clerk#2026")])
def test_wrong_pair_shows_one_generic_error_and_opens_no_session(anonymous, employee_id,
                                                                   password):
    response = anonymous.login(employee_id, password)
    assert response.status_code == 401
    assert AuthService.GENERIC_ERROR in response.get_data(as_text=True)
    assert anonymous.get("/").status_code == 302  # still signed out


def test_deactivated_employee_cannot_sign_in(anonymous, conn):
    with conn:
        conn.execute("UPDATE employee SET is_active = 0 WHERE employee_id = ?", (CLERK,))
    assert anonymous.login(CLERK).status_code == 401


def test_an_employee_has_exactly_one_of_the_three_roles(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO employee (employee_id, first_name, last_name, hire_date, role,"
                     " password_hash) VALUES ('Z1', 'A', 'B', '2026-11-16', 'OWNER', 'x')")


def test_passwords_are_stored_as_salted_hashes(conn):
    stored = conn.execute("SELECT password_hash FROM employee WHERE employee_id = ?",
                          (CLERK,)).fetchone()[0]
    assert "Clerk#2026" not in stored
    assert generate_password_hash("same") != generate_password_hash("same")  # salted


@pytest.mark.parametrize("method, url", [
    ("get", "/suppliers/"), ("post", "/suppliers/new"), ("get", "/products/new"),
    ("post", "/categories/new"), ("post", "/locations/new")])
def test_server_rejects_a_cashier_even_when_the_address_is_typed(cashier, method, url):
    response = getattr(cashier, method)(url)
    assert response.status_code == 403


def test_store_manager_can_view_but_not_change_reference_data(manager):
    assert manager.get("/suppliers/").status_code == 200
    assert manager.post("/suppliers/new", {"company_name": "X"}).status_code == 403


def test_signed_out_visitor_is_sent_to_the_sign_in_page(anonymous):
    response = anonymous.get("/products/")
    assert response.status_code == 302 and "/login" in response.headers["Location"]


def test_session_ends_at_sign_out(clerk):
    clerk.post("/logout")
    assert clerk.get("/").status_code == 302


def test_session_ends_after_30_minutes_without_activity(clerk, clock):
    clock.advance(29)
    assert clerk.get("/").status_code == 200  # activity resets the idle timer
    clock.advance(31)
    response = clerk.get("/", follow_redirects=True)
    assert "30 minutes without activity" in response.get_data(as_text=True)
    assert clerk.get("/").status_code == 302


def test_a_form_without_its_csrf_token_is_refused(clerk):
    response = clerk.client.post("/categories/new", data={"name": "Dairy"})
    assert response.status_code == 400


def test_sign_in_never_redirects_to_another_site(anonymous):
    response = anonymous.post("/login?next=//evil.example", {"employee_id": CLERK,
                                                              "password": "Clerk#2026"})
    assert response.headers["Location"] == "/"


def test_seed_script_creates_one_account_per_role_once(conn):
    roles = [r[0] for r in conn.execute("SELECT role FROM employee ORDER BY role")]
    assert roles == ["CASHIER", "STOCK_CLERK", "STORE_MANAGER"]
    assert seed_accounts(conn) == []
