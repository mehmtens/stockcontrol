"""Run a temporary, isolated HTTPS instance and verify sign-in over TLS."""
import http.cookiejar, re, secrets, ssl, subprocess, tempfile, threading
from pathlib import Path
from urllib.request import build_opener, HTTPSHandler, HTTPCookieProcessor
from urllib.parse import urlencode
from werkzeug.serving import make_server
from stockcontrol import create_app

def main():
    with tempfile.TemporaryDirectory() as tmp:
        cert, key = (str(Path(tmp) / name) for name in ('test.pem','test.key'))
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                        '-subj','/CN=localhost','-addext','subjectAltName=IP:127.0.0.1',
                        '-keyout',key,'-out',cert],check=True,stderr=subprocess.PIPE)
        app = create_app(dict(DATABASE=str(Path(tmp)/'demo.sqlite3'),
                              SECRET_KEY=secrets.token_hex(32), SESSION_COOKIE_SECURE=True))
        result = app.test_cli_runner().invoke(args=['seed'])
        if result.exit_code:
            raise RuntimeError(result.output)
        with make_server('127.0.0.1',0,app,ssl_context=(cert,key)) as server:
            worker = threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                root = f'https://127.0.0.1:{server.server_port}'
                jar = http.cookiejar.CookieJar()
                client = build_opener(HTTPSHandler(context=ssl.create_default_context(cafile=cert)),
                                      HTTPCookieProcessor(jar))
                page = client.open(root+'/login',timeout=10).read().decode()
                token = re.search(r'name="csrf_token" value="([^"]+)"',page)[1]
                data = urlencode(dict(employee_id='C001',password='Clerk#2026',csrf_token=token)).encode()
                home = client.open(root+'/login',data,timeout=10)
                if home.status != 200 or '/login' in home.url or not any(c.secure for c in jar):
                    raise RuntimeError('Sign-in or secure cookie check failed')
                products = client.open(root+'/products',timeout=10)
                if products.status != 200 or '/products' not in products.url:
                    raise RuntimeError('Products unavailable')
                print('PASS | Local HTTPS | verified certificate | clerk login | secure cookie | products HTTP 200')
            finally:
                server.shutdown()
                worker.join()

if __name__ == '__main__':
    main()
