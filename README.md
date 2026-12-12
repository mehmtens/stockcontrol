# Supermarket Stock Control System — Sprint 1 increment (PSI 1)

CSE305 Software Engineering · Team: Armağan Aydoğan, Abdulkadir Kamil, Mehmet Enes Aldağ

Sprint goal: **staff can sign in and enter purchasing reference data.**
This increment delivers EN-01, US-01, US-05, US-07, US-06, US-08 and US-09 (20 SP).

## Run it

Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
flask --app stockcontrol seed      # one pilot account per role (T-09)
flask --app stockcontrol run       # http://127.0.0.1:5000
```

| Employee ID | Role | Password |
| --- | --- | --- |
| M001 | Store Manager | Manager#2026 |
| C001 | Stock Clerk | Clerk#2026 |
| K001 | Cashier | Cashier#2026 |

Change these passwords before any shared use. In production set `STOCK_SECRET_KEY`,
`STOCK_DATABASE` and `STOCK_HTTPS=1`, and serve the app behind HTTPS.

## Test it

```bash
python -m pytest
```

Each test gets its own temporary database, migrated and seeded (T-02). The tests are grouped by
backlog item: `test_en01_*`, `test_us01_*`, `test_us05_*`, `test_us06_*`, `test_us07_*`,
`test_us08_*`, `test_us09_*`, and `test_psi1_review_demo.py` runs the three PSI 1 review checks
end to end. GitHub Actions runs them on every push (`.github/workflows/ci.yml`) and deploys a
green `main` once the test server is configured.

## Structure

| Path | Contents | Tasks |
| --- | --- | --- |
| `stockcontrol/__init__.py` | Application factory, `seed` command | T-03, T-09 |
| `stockcontrol/db.py`, `migrations/` | SQLite connection, versioned migrations V1–V4 | T-04 |
| `stockcontrol/domain.py` | Domain classes refined from the HW01 model | T-17 |
| `stockcontrol/auth.py` | Sign-in, sign-out, 30-minute idle expiry, permission checks, CSRF | T-06, T-07 |
| `stockcontrol/services/` | One service per story; business rules and transactions | T-11, T-14, T-17, T-21, T-24 |
| `stockcontrol/views/`, `templates/` | Screens | T-08, T-12, T-15, T-18, T-19, T-22, T-25 |
| `tests/` | Acceptance tests per story | T-10, T-13, T-16, T-20, T-23, T-26 |

`stock_batch` and `purchase_order` exist in Sprint 1 only so that quantity on hand can be
derived and the delete rules of US-07 and US-09 can be enforced. Sprint 2 completes them.
## Sprint 1 verification

Board: https://trello.com/b/ik8fPl3k/cse305-supermarket-stock-control-agile

Run python -m pytest -v for the 79 tests (docs/pytest.txt).
Run python verify_settings.py for the independent cookie and sign-in check (docs/https.txt).
Optional: python verify_https.py starts an ephemeral loopback TLS server using OpenSSL
and a disposable database. It needs permission to connect to localhost. It is separate
from pytest and does not establish that the shared server is deployed.

## T-05 - shared test environment (pending)

Use a dedicated Linux test host with a trusted HTTPS reverse proxy, rsync and a
systemd service named stockcontrol. The service should run the Flask factory
stockcontrol:create_app() via a WSGI server from /srv/stockcontrol/venv with
/srv/stockcontrol as its working directory. Install the WSGI server separately.
Set STOCK_HTTPS=1, a private random STOCK_SECRET_KEY and STOCK_DATABASE pointing
to a persistent writable location outside the code directory. Do not expose the
sample accounts on a shared system. Give the deployment user write access to
the application folder and permission to restart only this service.

Set repository variables DEPLOY_HOST, DEPLOY_USER and TEST_URL (HTTPS base URL).
In the test-server environment set DEPLOY_SSH_KEY (Ed25519 private key) and
DEPLOY_KNOWN_HOSTS (verified host entry). Never commit these values.
A passing main build copies application files, restarts the service and checks
the live login form. Record the run URL and repeat the three PSI checks on the
shared server before closing T-05. The upload does not remove obsolete files.

## Disposable Render demo (alternative to the SSH job)

Use render.yaml as a Blueprint from main. Do not set DEPLOY_HOST for this route.
The service uses generated secrets and the /login health check. In the Render
dashboard, the values named DEMO_M001, DEMO_C001 and DEMO_K001 are the separate
passwords for the corresponding pilot IDs. Never share the environment screen.
Use fictitious data only. SQLite changes disappear on redeploy, sleep or restart.
Verify the shared URL and the three review scenarios before closing T-05.
GitHub Actions: https://github.com/mehmtens/stockcontrol/actions
