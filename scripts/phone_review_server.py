"""Bounded direct-TLS WSGI phone review and public-certificate-only bootstrap."""
import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
import json
from pathlib import Path
import socket
import ssl
import sys
import threading
import time
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'web'))
sys.path.insert(0, str(ROOT))


class PeerBoundary:
    def get_request(self):
        connection, address = self.socket.accept()
        if address[0] not in self.allowed_peers:
            connection.close()
            raise OSError('Peer outside the approved phone session.')
        connection.settimeout(5)
        if getattr(self, 'tls_context', None):
            try:
                connection = self.tls_context.wrap_socket(connection, server_side=True)
            except (OSError, ssl.SSLError):
                connection.close()
                raise
        return connection, address


class TLSHandler(WSGIRequestHandler):
    def get_environ(self):
        environ = super().get_environ()
        environ['HTTPS'] = 'on'
        return environ

    def log_message(self, *args):
        pass  # Do not log paths, queries, credentials or recovery tokens.

    def log_request(self, code='-', size='-'):
        agent = self.headers.get('User-Agent', '')
        print(json.dumps({'event': 'phone_https', 'at': datetime.now(timezone.utc).isoformat(),
            'peer': self.client_address[0], 'method': self.command, 'status': str(code),
            'iphone_ua': 'iPhone' in agent, 'safari_ua': 'Safari' in agent}), flush=True)


class TLSServer(PeerBoundary, WSGIServer):
    pass


class CertificateServer(PeerBoundary, HTTPServer):
    pass


def serve(runtime, *, loopback=False, seconds=1800):
    if not 30 <= seconds <= 3600:
        raise ValueError('Review duration must be 30..3600 seconds.')
    if os.environ.get('LAB_PHONE_REVIEW') != '1':
        raise ValueError('Explicit phone review settings required.')
    os.environ['DJANGO_SETTINGS_MODULE'] = 'config.phone_settings'
    from django.conf import settings
    from django.core.wsgi import get_wsgi_application
    app = get_wsgi_application()
    bind = '127.0.0.1' if loopback else settings.PHONE_HOST
    peers = {settings.PHONE_HOST, settings.PHONE_CLIENT, '127.0.0.1'}
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(runtime / 'server.pem', runtime / 'server.key')
    public_cert = (runtime / 'review-ca.cer').read_bytes()

    class PublicCertificate(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != '/review-ca.cer':
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/x-x509-ca-cert')
            self.send_header('Content-Disposition', 'attachment; filename="HVL-Phone-Review.cer"')
            self.send_header('Content-Length', str(len(public_cert)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(public_cert)

    with TLSServer((bind, 8443), TLSHandler) as https, CertificateServer((bind, 8081), PublicCertificate) as bootstrap:
        https.allowed_peers = bootstrap.allowed_peers = peers
        https.tls_context = context
        https.set_app(app)
        https.timeout = bootstrap.timeout = .5
        stopped = threading.Event()

        def certificates():
            while not stopped.is_set():
                try:
                    bootstrap.handle_request()
                except (OSError, socket.timeout):
                    pass

        thread = threading.Thread(target=certificates, daemon=True)
        thread.start()
        print(f'Bounded phone review https://{bind}:8443/; public CA only http://{bind}:8081/review-ca.cer', flush=True)
        deadline = time.monotonic() + seconds
        try:
            while time.monotonic() < deadline and not (runtime / 'STOP').exists():
                try:
                    https.handle_request()
                except (OSError, socket.timeout):
                    pass
        finally:
            stopped.set()
            thread.join(timeout=6)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime', required=True, type=Path)
    parser.add_argument('--loopback', action='store_true', help='Local verification before LAN binding.')
    parser.add_argument('--seconds', type=int, default=1800)
    parser.add_argument('--confirm-trusted-lan', required=True, action='store_true')
    args = parser.parse_args()
    serve(args.runtime, loopback=args.loopback, seconds=args.seconds)
