"""One-time local credential entry. Run from the project root."""
import html
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

if len(sys.argv) != 2 or not re.fullmatch(r'[0-9]{1,30}', sys.argv[1]):
    raise SystemExit('Usage: python3 scripts/configure_instagram.py INSTAGRAM_ACCOUNT_ID')
account_id = sys.argv[1]
path = Path.cwd() / '.env'
if path.is_symlink():
    raise SystemExit('Refusing to write a symbolic link.')
nonce = secrets.token_urlsafe(32)
finished = False

def save_token(token):
    if path.is_symlink():
        raise ValueError('Unsafe configuration path')
    existing = path.read_text() if path.exists() else ''
    keys = {'INSTAGRAM_UNIFIED_USER_ID', 'INSTAGRAM_UNIFIED_ACCESS_TOKEN'}
    lines = [line for line in existing.splitlines() if line.split('=', 1)[0].strip() not in keys]
    lines += ['INSTAGRAM_UNIFIED_USER_ID=' + account_id, 'INSTAGRAM_UNIFIED_ACCESS_TOKEN=' + token]
    fd, temp = tempfile.mkstemp(prefix='.instagram-config-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            f.write('\n'.join(lines) + '\n')
        os.chmod(temp, 0o600)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def page(self, status, content):
        body = ('<!doctype html><meta charset="utf-8"><title>SkipComment Instagram setup</title>'
                '<main style="font:16px system-ui;max-width:480px;margin:12vh auto">'
                + content + '</main>').encode()
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def valid(self):
        return self.headers.get('Host') == '127.0.0.1:' + str(self.server.server_port) and self.path == '/' + nonce

    def do_GET(self):
        if not self.valid():
            return self.page(403, 'Forbidden')
        self.page(200, '<h1>SkipComment Instagram setup</h1><p>Paste the Meta token for trybingo.me. '
                  'It will be saved privately in this project’s .env file.</p>'
                  '<form method="post" autocomplete="off"><label>Access token '
                  '<input name="token" type="password" required autocomplete="new-password"></label> '
                  '<button type="submit">Save locally</button></form>')

    def do_POST(self):
        global finished
        origin = 'http://127.0.0.1:' + str(self.server.server_port)
        if not self.valid() or self.headers.get('Origin') != origin:
            return self.page(403, 'Forbidden')
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 1 <= size <= 8192:
                raise ValueError
            token = parse_qs(self.rfile.read(size).decode(), strict_parsing=True)['token'][0].strip()
            if not re.fullmatch(r'[A-Za-z0-9_-]{20,4096}', token):
                raise ValueError
            save_token(token)
        except (ValueError, KeyError, OSError, UnicodeError):
            return self.page(400, 'Could not save. Check the token and try again.')
        finished = True
        self.page(200, '<h1>Saved locally</h1><p>Restart SkipComment to load the configuration. '
                  'The token has not yet been verified against Meta.</p>')
        threading.Thread(target=self.server.shutdown, daemon=True).start()

server = HTTPServer(('127.0.0.1', 0), Handler)
print('Open http://127.0.0.1:' + str(server.server_port) + '/' + nonce, flush=True)
try:
    server.serve_forever()
finally:
    server.server_close()
