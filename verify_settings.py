"""Check application HTTPS settings in-process without a network server."""
import re, secrets, tempfile
from pathlib import Path
from stockcontrol import create_app

with tempfile.TemporaryDirectory() as tmp:
    app = create_app(dict(DATABASE=str(Path(tmp)/'check.sqlite3'),
                          SECRET_KEY=secrets.token_hex(32), SESSION_COOKIE_SECURE=True))
    result = app.test_cli_runner().invoke(args=['seed'])
    assert result.exit_code == 0
    client = app.test_client()
    url = 'https://localhost'
    login = client.get('/login',base_url=url)
    cookie = login.headers['Set-Cookie']
    assert 'Secure' in cookie and 'HttpOnly' in cookie and 'SameSite=Lax' in cookie
    token = re.search(r'name="csrf_token" value="([^"]+)"',login.text)[1]
    home = client.post('/login',base_url=url,data=dict(employee_id='C001',password='Clerk#2026',
                       csrf_token=token))
    assert home.status_code == 302 and '/login' not in home.location
    assert client.get('/products/',base_url=url).status_code == 200
    print('PASS | Flask test client | HTTPS scheme | Secure, HttpOnly, SameSite=Lax | clerk login | products 200')
    print('In-process only. No TLS handshake or remote deployment tested.')
